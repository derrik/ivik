"""IVIK Alpha HTTP service (standard library only).

Binds to loopback only and refuses any other address. Every endpoint
except ``GET /v1/health`` (which returns no content) requires
``Authorization: Bearer <token>``, the token being the file at
``token_file`` (created with mode 0600 on first start).

All responses are JSON: ``{"ok": true, "result": ...}`` or
``{"ok": false, "error": {"code": ..., "message": ...}}``. The endpoint
set mirrors the CLI one to one; see ``docs/API.md``.
"""

import argparse
import ipaddress
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ivik_alpha import __version__, config, query
from ivik_alpha import telemetry as tel
from ivik_alpha.store import NotFound, Store, StoreError

MAX_BODY = 1 << 20
MAX_BATCH = 100
LOOPBACK_NAMES = {"localhost"}


def is_loopback(host):
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Service:
    def __init__(self, cfg):
        self.cfg = cfg
        self.started = time.time()
        self.store = Store(cfg["db_path"])
        self.token = config.read_token(cfg, create=True)
        self.reader = None
        self.neural = None
        self.queries = threading.BoundedSemaphore(
            cfg["max_waiting_queries"] + 1)
        self.counts = {"queries": 0, "busy_rejections": 0,
                       "reader_failures": 0}
        if cfg["load_reader"]:
            from ivik_alpha.reader import Reader
            self.reader = Reader(cfg["model_dir"], cfg["threads"],
                                 cfg["max_new_tokens"])
            if cfg["load_neural"]:
                from ivik_alpha.neural import Neural
                self.neural = Neural(
                    self.reader, self.store, cfg["c2_path"],
                    os.path.join(cfg["data_dir"], "artifacts"),
                    cfg["artifact_cache_mib"], cfg["compile_pause_s"])
            threading.Thread(target=self._load, daemon=True,
                             name="model-load").start()

    def _load(self):
        with tel.span("load.reader", component="reader") as sp:
            self.reader.load()
            sp.set(state=self.reader.state)
            if self.reader.state != "ready":
                sp.error("load_failed")
        tel.event("reader %s" % self.reader.state,
                  20 if self.reader.state == "ready" else 40,
                  component="reader", state=self.reader.state,
                  seconds=self.reader.load_seconds)
        if self.neural is None:
            return
        if self.reader.state != "ready":
            self.neural.state = "failed"
            self.neural.error = "reader not ready"
            return
        with tel.span("load.neural", component="neural") as sp:
            self.neural.load()
            sp.set(state=self.neural.state)
            if self.neural.state != "ready":
                sp.error("load_failed")
        tel.event("neural %s" % self.neural.state,
                  20 if self.neural.state == "ready" else 40,
                  component="neural", state=self.neural.state)
        if self.neural.state == "ready":
            self.neural.start_worker()

    # -- operations (each returns a JSON-serialisable result) ----------------
    def status(self):
        r, n = self.reader, self.neural
        text_state = "disabled" if r is None else r.state
        neural_state = "disabled" if n is None else n.state
        return {
            "service": "ivik-alpha", "version": __version__,
            "pid": os.getpid(), "uptime_s": round(time.time() - self.started),
            "listen": "%s:%d" % (self.cfg["host"], self.cfg["port"]),
            "data_dir": self.cfg["data_dir"],
            "store": self.store.stats(),
            "reader": None if r is None else {
                "state": r.state, "error": r.error,
                "load_seconds": r.load_seconds, "threads": r.threads,
                "identity": r.identity},
            "neural": None if n is None else {
                "state": n.state, "error": n.error, "identity": n.identity,
                "cache": n.disk_usage() if n.state == "ready" else None,
                "counters": dict(n.counts)},
            "backends": {"evidence": "ready", "text": text_state,
                         "neural": neural_state,
                         "compare": neural_state if text_state == "ready"
                         else text_state},
            "limits": {k: self.cfg[k] for k in (
                "max_memories_per_query", "max_new_tokens",
                "request_timeout_s", "max_waiting_queries", "threads")},
            "counters": dict(self.counts),
            "rss_mib": rss_mib(),
        }

    def add(self, body):
        if "memories" not in body:
            out = self.store.add(body)           # errors map to 400/404
            self._ingested(out, body)
            self._wake()
            return out
        items = body["memories"]
        if not isinstance(items, list) or not items:
            raise StoreError("give a memory object or {\"memories\": [...]}")
        if len(items) > MAX_BATCH:
            raise StoreError("at most %d memories per request" % MAX_BATCH)
        results = []
        for m in items:          # each one atomic and durable on its own
            try:
                results.append(self.store.add(m))
            except (StoreError, NotFound) as exc:
                results.append({"outcome": "rejected", "error": str(exc)})
            self._ingested(results[-1], m)
        self._wake()
        return {"results": results}

    @staticmethod
    def _ingested(out, m):
        origin = m.get("origin") if isinstance(m, dict) else None
        tel.count("ingest", outcome=out.get("outcome"),
                  reason=out.get("reason") or "none",
                  origin=origin or "automatic",
                  replayed=bool(out.get("replayed")))

    def _wake(self):
        if self.neural is not None:
            self.neural.wake.set()

    def delete(self, body):
        out = self.store.delete(
            ids=body.get("ids"), subject=body.get("subject"),
            attribute=body.get("attribute"),
            reason=body.get("reason") or "user_request",
            actor=body.get("actor"),
            block_future=bool(body.get("block_future")))
        tel.count("forget", len(out["deleted"]),
                  block_future=bool(body.get("block_future")))
        return out

    def query(self, body):
        if not self.queries.acquire(blocking=False):
            self.counts["busy_rejections"] += 1
            tel.count("rejections")
            raise query.Unavailable("busy", "too many queries waiting")
        try:
            self.counts["queries"] += 1
            try:
                return query.run(self.store, self.reader, self.cfg, body,
                                 self.neural)
            except query.Unavailable:
                raise
            except (StoreError, NotFound):
                raise
            except Exception as exc:          # never an answer
                self.counts["reader_failures"] += 1
                tel.event("backend failed", 40,
                          **{"error.type": type(exc).__name__})
                raise query.Unavailable(
                    "backend_failed", "%s: %s" % (type(exc).__name__, exc))
        finally:
            self.queries.release()

    def doctor(self):
        return run_doctor(self.cfg, self)


def rss_mib():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS"):
                    return int(line.split()[1]) // 1024
    except OSError:
        return None


def run_doctor(cfg, svc=None):
    """Checks that do not need the reader to answer anything."""
    checks = []

    def add(name, ok, detail=None, level="error"):
        checks.append({"check": name, "ok": bool(ok), "detail": detail,
                       "level": level})
    add("loopback_bind", is_loopback(cfg["host"]), cfg["host"])
    tok = cfg["token_file"]
    if os.path.exists(tok):
        mode = os.stat(tok).st_mode & 0o777
        add("token_file_private", mode & 0o077 == 0, oct(mode))
    else:
        add("token_file_private", False, "missing (created on first start)",
            "warning")
    store = svc.store if svc else (Store(cfg["db_path"]) if os.path.exists(
        cfg["db_path"]) else None)
    if store is not None:
        add("store_integrity", store.integrity() == "ok", store.integrity())
        add("store_journal_wal", store.db.execute(
            "PRAGMA journal_mode").fetchone()[0] == "wal")
    else:
        add("store_exists", False, "no store yet", "warning")
    model_cfg = os.path.join(cfg["model_dir"], "config.json")
    add("model_present", os.path.isfile(model_cfg), cfg["model_dir"])
    add("compiler_present", os.path.isfile(cfg["c2_path"]) and
        os.path.isfile(cfg["c2_path"] + ".json"), cfg["c2_path"],
        "warning" if not cfg["load_neural"] else "error")
    if svc and svc.neural:
        n = svc.neural
        add("neural_ready", n.state == "ready", n.error or n.state,
            "error" if n.state == "failed" else "warning")
    art_dir = os.path.join(cfg["data_dir"], "artifacts")
    if store is not None and os.path.isdir(art_dir):
        current = store.active_versions()
        orphans = 0
        for name in os.listdir(art_dir):
            mid, _, rest = name.partition(".")
            ver = rest.split(".")[0][1:]
            if not ver.isdigit() or current.get(mid) != int(ver):
                orphans += 1
        add("no_artifacts_of_forgotten_or_stale_memories", orphans == 0,
            orphans)
    if svc and svc.reader:
        add("reader_ready", svc.reader.state == "ready",
            svc.reader.error or svc.reader.state,
            "error" if svc.reader.state == "failed" else "warning")
    try:
        import torch
        add("cpu_only_torch", not torch.cuda.is_available(),
            torch.__version__)
    except ImportError as exc:
        add("torch_importable", False, str(exc))
    st = os.statvfs(cfg["data_dir"]) if os.path.isdir(cfg["data_dir"]) \
        else None
    if st:
        free = st.f_bavail * st.f_frsize / 2**30
        add("disk_free_gib", free > 5, round(free, 1), "warning")
    ok = all(c["ok"] or c["level"] != "error" for c in checks)
    return {"healthy": ok, "checks": checks}


ROUTES = []


def route(method, pattern, template=None, operation=None):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn,
                       template or pattern, operation))
        return fn
    return deco


@route("GET", "/v1/status", operation="status")
def _status(svc, m, q, body):
    return svc.status()


@route("GET", "/v1/doctor", operation="doctor")
def _doctor(svc, m, q, body):
    return svc.doctor()


@route("POST", "/v1/memories", operation="add")
def _add(svc, m, q, body):
    return svc.add(body)


@route("GET", "/v1/memories", operation="list")
def _list(svc, m, q, body):
    args = {k: q[k][0] for k in ("kind", "subject", "attribute", "modality",
                                 "limit", "offset") if k in q}
    return svc.store.list(**args)


@route("GET", r"/v1/memories/(m_[0-9a-f]{12})", "/v1/memories/{id}",
       "inspect")
def _inspect(svc, m, q, body):
    return svc.store.inspect(m.group(1))


@route("DELETE", r"/v1/memories/(m_[0-9a-f]{12})", "/v1/memories/{id}",
       "delete")
def _delete_one(svc, m, q, body):
    return svc.delete(dict(body or {}, ids=[m.group(1)]))


@route("POST", "/v1/delete", operation="delete")
def _delete(svc, m, q, body):
    return svc.delete(body)


@route("POST", r"/v1/blocks/(t_[0-9a-f]{12})/lift", "/v1/blocks/{id}/lift",
       "lift_block")
def _lift(svc, m, q, body):
    return svc.store.lift_block(m.group(1))


@route("POST", "/v1/query", operation="query")
def _query(svc, m, q, body):
    return svc.query(body)


@route("GET", "/v1/export", operation="export")
def _export(svc, m, q, body):
    return {"records": svc.store.export()}


class Handler(BaseHTTPRequestHandler):
    server_version = "ivik-alpha/" + __version__
    protocol_version = "HTTP/1.1"
    svc = None

    def log_message(self, fmt, *args):      # no request lines with content
        pass

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return code

    def _err(self, code, kind, message):
        self._error_kind = kind
        return self._send(code, {"ok": False, "error": {
            "code": kind, "message": message}})

    def _handle(self, method):
        url = urllib.parse.urlsplit(self.path)
        if method == "GET" and url.path == "/v1/health":
            return self._send(200, {"ok": True, "result": {"status": "up"}})
        found = None
        for meth, pat, fn, template, op in ROUTES:
            mt = pat.match(url.path)
            if mt and meth == method:
                found = (fn, mt, template, op)
                break
        template = found[2] if found else "unmatched"
        op = found[3] if found else "unknown"
        self._error_kind = None
        with tel.timer() as t, tel.span(
                "%s %s" % (method, template), kind="SERVER",
                context=tel.extract(self.headers), operation=op,
                **{"http.request.method": method,
                   "http.route": template}) as sp:
            code = self._dispatch(method, url, found)
            outcome = ("ok" if code < 400 else "unauthorized" if code == 401
                       else "not_found" if code == 404 else "unavailable"
                       if code == 503 else "error" if code >= 500
                       else "client_error")
            sp.set(**{"http.response.status_code": code, "outcome": outcome})
            if code >= 500:
                sp.error(self._error_kind or "error")
        tel.count("requests", operation=op, outcome=outcome)
        tel.record("request_duration", t.s, operation=op, outcome=outcome)

    def _dispatch(self, method, url, found):
        auth = self.headers.get("Authorization", "")
        import hmac
        if not hmac.compare_digest(auth.encode(),
                                   ("Bearer " + self.svc.token).encode()):
            return self._err(401, "unauthorized", "missing or wrong token")
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._err(413, "too_large", "request body over 1 MiB")
        body = {}
        if n:
            try:
                body = json.loads(self.rfile.read(n))
            except ValueError:
                return self._err(400, "bad_json", "body is not JSON")
            if not isinstance(body, dict):
                return self._err(400, "bad_json", "body must be an object")
        if found is None:
            return self._err(404, "no_route", "%s %s" % (method, url.path))
        fn, mt = found[0], found[1]
        try:
            res = fn(self.svc, mt, urllib.parse.parse_qs(url.query), body)
            return self._send(200, {"ok": True, "result": res})
        except StoreError as exc:
            return self._err(400, "invalid", str(exc))
        except NotFound as exc:
            return self._err(404, "not_found", exc.args[0])
        except query.Unavailable as exc:
            return self._err(503, exc.code, str(exc))
        except Exception as exc:
            tel.event("internal error", 40, **{"error.type":
                                               type(exc).__name__})
            return self._err(500, "internal", type(exc).__name__)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_DELETE(self):
        self._handle("DELETE")


def serve(cfg):
    if not is_loopback(cfg["host"]):
        sys.exit("ivik-alpha binds to loopback only; refusing %s" % cfg["host"])
    os.makedirs(cfg["data_dir"], exist_ok=True)
    import logging
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(name)s %(message)s")
    for noisy in ("httpx", "urllib3", "transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    tel.init(cfg)
    svc = Service(cfg)
    tel.observe(svc)
    Handler.svc = svc
    httpd = ThreadingHTTPServer((cfg["host"], cfg["port"]), Handler)
    httpd.daemon_threads = True
    with open(cfg["pid_file"], "w") as f:
        f.write(str(os.getpid()))

    def stop(signum, frame):
        threading.Thread(target=httpd.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(json.dumps({"event": "listening", "host": cfg["host"],
                      "port": cfg["port"], "pid": os.getpid(),
                      "telemetry": tel.S.enabled}), flush=True)
    tel.event("service started")
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
        if svc.neural is not None:
            svc.neural.shutdown()
        with svc.store.lock:
            svc.store.close()
        try:
            os.remove(cfg["pid_file"])
        except OSError:
            pass
        tel.event("service stopped")
        tel.shutdown()
        print(json.dumps({"event": "stopped"}), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ivik-alpha-serve")
    ap.add_argument("--port", type=int)
    ap.add_argument("--data-dir")
    ap.add_argument("--no-reader", action="store_true")
    a = ap.parse_args(argv)
    over = {}
    if a.port:
        over["port"] = a.port
    if a.data_dir:
        over["data_dir"] = a.data_dir
    if a.no_reader:
        over["load_reader"] = False
    serve(config.load(over))


if __name__ == "__main__":
    main()
