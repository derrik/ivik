"""``ivik-alpha`` command line: a thin client of the local service.

Every command accepts ``--json`` (machine-readable output, one JSON
document on stdout). Exit codes: 0 ok, 1 request rejected or failed,
2 usage error, 3 service unavailable.
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

from ivik_alpha import config

UNIT = "ivik-alpha.service"
UNIT_PATH = os.path.join(config.HOME, ".config", "systemd", "user", UNIT)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Down(RuntimeError):
    pass


class Client:
    def __init__(self, cfg):
        self.cfg = cfg
        self.base = "http://%s:%d" % (cfg["host"], cfg["port"])

    def call(self, method, path, body=None, timeout=None):
        token = config.read_token(self.cfg)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data,
                                     method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(
                    req, timeout=timeout or self.cfg["request_timeout_s"] + 30
            ) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read())
            except ValueError:
                return exc.code, {"ok": False, "error": {
                    "code": "http_%d" % exc.code, "message": str(exc)}}
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            raise Down(str(getattr(exc, "reason", exc)))

    def up(self):
        try:
            code, _ = self.call("GET", "/v1/health", timeout=2)
            return code == 200
        except Down:
            return False


# -- output -------------------------------------------------------------------
def emit(args, payload, human=None):
    if args.json or human is None:
        print(json.dumps(payload, indent=None if args.json else 2))
    else:
        human(payload)


def result(args, client, method, path, body=None, human=None):
    try:
        code, resp = client.call(method, path, body)
    except Down as exc:
        emit(args, {"ok": False, "error": {"code": "service_down",
                                           "message": str(exc)}})
        return 3
    if resp.get("ok"):
        emit(args, resp if args.json else resp["result"], human)
        return 0
    emit(args, resp)
    return 3 if code == 503 else 1


# -- lifecycle ----------------------------------------------------------------
INSTANCE_VARS = ("IVIK_ALPHA_CONFIG", "IVIK_ALPHA_PORT", "IVIK_ALPHA_HOST",
                 "IVIK_ALPHA_DATA_DIR", "IVIK_ALPHA_TOKEN_FILE")


def unit_installed():
    """systemd manages only the default instance: any override of where
    the service lives means a separate instance run as a plain process."""
    return os.path.isfile(UNIT_PATH) and not any(
        v in os.environ for v in INSTANCE_VARS)


def _systemctl(*a):
    return subprocess.run(["systemctl", "--user", *a], capture_output=True,
                          text=True)


def our_pid(cfg):
    try:
        with open(cfg["pid_file"]) as f:
            pid = int(f.read().strip())
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            if b"ivik_alpha.service" in f.read():
                return pid
    except (OSError, ValueError):
        pass
    return None


def cmd_start(args, cfg, client):
    already = client.up()
    how = "systemd" if unit_installed() else "process"
    if not already:
        if how == "systemd":
            r = _systemctl("start", UNIT)
            if r.returncode:
                emit(args, {"ok": False, "error": {
                    "code": "start_failed", "message": r.stderr.strip()}})
                return 1
        else:
            os.makedirs(cfg["data_dir"], exist_ok=True)
            log = open(os.path.join(cfg["data_dir"], "service.log"), "ab")
            env = dict(os.environ, PYTHONPATH=REPO, CUDA_VISIBLE_DEVICES="")
            subprocess.Popen([sys.executable, "-m", "ivik_alpha.service"],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             env=env, start_new_session=True, cwd=REPO)
        deadline = time.time() + 30
        while not client.up():
            if time.time() > deadline:
                emit(args, {"ok": False, "error": {
                    "code": "start_timeout",
                    "message": "service did not answer within 30 s"}})
                return 3
            time.sleep(0.2)
    if args.wait_ready:
        deadline = time.time() + args.timeout
        while True:
            _, st = client.call("GET", "/v1/status")
            states = [(st["result"].get(k) or {}).get("state")
                      for k in ("reader", "neural")]
            if all(x in (None, "ready", "failed") for x in states) or \
                    time.time() > deadline:
                break
            time.sleep(1)
    _, st = client.call("GET", "/v1/status")
    out = {"ok": True, "result": {"already_running": already, "via": how,
                                  "status": st.get("result")}}
    emit(args, out, lambda p: print("ivik-alpha %s (via %s); %s" % (
        "already running" if already else "started", how, ", ".join(
            "%s %s" % (k, ((p["result"]["status"] or {}).get(k) or {}).get(
                "state", "disabled")) for k in ("reader", "neural")))))
    return 0


def cmd_stop(args, cfg, client):
    was = client.up()
    how = "process"
    if unit_installed() and _systemctl("is-active", UNIT).stdout.strip() in (
            "active", "activating"):
        how = "systemd"
        _systemctl("stop", UNIT)
    else:
        pid = our_pid(cfg)
        if pid:
            os.kill(pid, signal.SIGTERM)
    deadline = time.time() + 30
    while client.up() and time.time() < deadline:
        time.sleep(0.2)
    stopped = not client.up()
    emit(args, {"ok": stopped, "result": {"was_running": was, "via": how}},
         lambda p: print("ivik-alpha %s" % (
             "stopped" if was else "already stopped")))
    return 0 if stopped else 1


def cmd_install(args, cfg, client):
    """Write the user unit and the launcher symlink (does not start or
    enable anything)."""
    venv_py = sys.executable
    os.makedirs(os.path.dirname(UNIT_PATH), exist_ok=True)
    tpl = open(os.path.join(REPO, "ivik_alpha", "deploy", UNIT)).read()
    unit = tpl.replace("@PYTHON@", venv_py).replace("@REPO@", REPO)
    with open(UNIT_PATH, "w") as f:
        f.write(unit)
    _systemctl("daemon-reload")
    link = os.path.join(config.HOME, ".local", "bin", "ivik-alpha")
    os.makedirs(os.path.dirname(link), exist_ok=True)
    target = os.path.join(REPO, "ivik_alpha", "scripts", "ivik-alpha")
    if os.path.islink(link) or not os.path.exists(link):
        if os.path.islink(link):
            os.remove(link)
        os.symlink(target, link)
    config.read_token(cfg, create=True)
    emit(args, {"ok": True, "result": {"unit": UNIT_PATH, "launcher": link,
                                       "python": venv_py}},
         lambda p: print("installed %s and %s" % (UNIT_PATH, link)))
    return 0


# -- knowledge commands -------------------------------------------------------
def cmd_add(args, cfg, client):
    if args.file:
        h = sys.stdin if args.file == "-" else open(args.file)
        items = [json.loads(l) for l in h if l.strip()]
        body = {"memories": items}
    else:
        if not args.text:
            print("add: give TEXT or --file", file=sys.stderr)
            return 2
        body = {"text": args.text, "origin": args.origin}
        for k in ("kind", "subject", "attribute", "value", "modality",
                  "basis", "valid_from", "valid_to", "observed_at",
                  "supersedes", "idempotency_key", "id"):
            v = getattr(args, k)
            if v is not None:
                body[k] = v
        if args.source_system or args.source_ref:
            body["source"] = {"system": args.source_system,
                              "ref": args.source_ref, "actor": args.actor}

    def human(r):
        for x in r.get("results", [r]):
            line = "%-10s %s" % (x["outcome"], x.get("id") or "")
            if x.get("reason"):
                line += " (%s)" % x["reason"]
            if x.get("restates_forgotten"):
                line += " restates a memory forgotten %s" % (
                    x["restates_forgotten"]["deleted_at"][:10])
            if x.get("error"):
                line += " " + x["error"]
            print(line)
    return result(args, client, "POST", "/v1/memories", body, human)


def _fmt_mem(m):
    tags = [m["kind"]]
    if m["modality"] != "asserted":
        tags.append(m["modality"])
    key = ""
    if m.get("subject"):
        key = " {%s%s%s}" % (m["subject"], " / " + m["attribute"]
                             if m.get("attribute") else "",
                             " = " + m["value"] if m.get("value") else "")
    return "%s [%s] %s%s" % (m["id"], ", ".join(tags), m["text"], key)


def cmd_list(args, cfg, client):
    q = {k: getattr(args, k) for k in ("kind", "subject", "attribute",
                                       "modality", "limit", "offset")
         if getattr(args, k) is not None}
    from urllib.parse import urlencode

    def human(r):
        for m in r["memories"]:
            print(_fmt_mem(m))
        print("(%d of %d)" % (len(r["memories"]), r["total"]))
    return result(args, client, "GET", "/v1/memories?" + urlencode(q),
                  human=human)


def cmd_inspect(args, cfg, client):
    return result(args, client, "GET", "/v1/memories/" + args.id)


def cmd_delete(args, cfg, client):
    body = {"ids": args.ids, "subject": args.subject,
            "attribute": args.attribute, "reason": args.reason,
            "block_future": args.block_future}
    return result(args, client, "POST", "/v1/delete", body, lambda r: print(
        "forgot %d memor%s%s" % (len(r["deleted"]), "y" if len(
            r["deleted"]) == 1 else "ies", "; future statements blocked"
            if args.block_future else "")))


def cmd_lift(args, cfg, client):
    return result(args, client, "POST", "/v1/blocks/%s/lift" % args.tombstone)


def cmd_query(args, cfg, client):
    body = {k: getattr(args, k) for k in (
        "question", "mode", "verify", "subject", "attribute", "presumed",
        "as_of", "at", "limit", "assist") if getattr(args, k) is not None}

    def human(r):
        ev = r["evidence"]
        print("status: %s   (known as of %s, about %s)" % (
            r["status"], ev["as_of"], ev["at"]))
        for a in ev["assessments"]:
            line = "  %s / %s: %s" % (a["subject"], a["attribute"],
                                      a["status"])
            if a.get("value"):
                line += " = %s" % a["value"]
            if a.get("candidates"):
                line += " (candidates: %s)" % ", ".join(a["candidates"])
            if a.get("premise"):
                line += "; premise %s" % a["premise"]["result"]
            print(line)
            for role, ids in a["roles"].items():
                for i in ids:
                    print("      %-16s %s" % (role, ev["memories"][i]["text"]))
        for u in ev["unstructured"]:
            print("  evidence: %s" % ev["memories"][u["id"]]["text"])
        if ev.get("summary", {}).get("queried_key_without_records"):
            print("  (no records for the queried key)")
        if r.get("assist"):
            print("\nassist: %s. %s" % (r["assist"]["mode"],
                                       r["assist"]["note"]))
        pairs = []
        if "reader" in r:
            pairs = [(r["reader"], r["verification"])]
        elif "readers" in r:
            pairs = [(r["readers"][k], r["verifications"][k])
                     for k in ("text", "neural")]
        for rd, v in pairs:
            extra = ""
            if rd["delivery"] == "neural":
                extra = ", artifacts %s" % rd["artifacts"]
            print("\nanswer (%s, %.1f s, first token %.2f s%s): %s" % (
                rd["delivery"], rd["total_s"], rd["ttft_s"], extra,
                rd["answer"]))
            print("verification (%s): %s" % (v["level"], v["outcome"]))
            for c in v["checks"]:
                if not c["ok"]:
                    print("  failed: %s" % json.dumps(c))
        if "comparison" in r:
            c = r["comparison"]
            print("\ncomparison: same values %s, same abstention %s (%s)" % (
                c["same_values"], c["same_abstention"], c["note"]))
    return result(args, client, "POST", "/v1/query", body, human)


def cmd_status(args, cfg, client):
    def human(s):
        r = s["reader"] or {}
        print("ivik-alpha %s up %ss on %s, pid %s, rss %s MiB" % (
            s["version"], s["uptime_s"], s["listen"], s["pid"], s["rss_mib"]))
        print("memories %d, tombstones %d, compile queue %s" % (
            s["store"]["memories"], s["store"]["tombstones"],
            s["store"]["compile_queue"]))
        print("backends %s" % s["backends"])
        if r:
            print("reader %s%s" % (r["state"], " (%s)" % r["error"]
                                   if r.get("error") else ""))
        n = s.get("neural")
        if n:
            print("neural %s%s" % (n["state"], " (%s)" % n["error"]
                                   if n.get("error") else ""))
            if n.get("cache"):
                c = n["cache"]
                print("artifacts %d on disk (%.1f of %d MiB), %d in RAM" % (
                    c["artifacts"], c["bytes"] / 2**20,
                    c["limit_bytes"] // 2**20, c["ram_artifacts"]))
    return result(args, client, "GET", "/v1/status", human=human)


def cmd_doctor(args, cfg, client):
    from ivik_alpha.service import run_doctor
    if client.up():
        code = result(args, client, "GET", "/v1/doctor",
                      human=_doctor_human)
        return code
    rep = run_doctor(cfg)
    rep["service"] = "down"
    emit(args, {"ok": True, "result": rep} if args.json else rep,
         _doctor_human)
    return 0 if rep["healthy"] else 1


def _doctor_human(r):
    for c in r["checks"]:
        mark = "ok  " if c["ok"] else ("WARN" if c["level"] == "warning"
                                       else "FAIL")
        print("%s %s %s" % (mark, c["check"], c["detail"] if c["detail"]
                            is not None else ""))
    print("healthy" if r["healthy"] else "unhealthy")


def cmd_export(args, cfg, client):
    try:
        code, resp = client.call("GET", "/v1/export")
    except Down as exc:
        emit(args, {"ok": False, "error": {"code": "service_down",
                                           "message": str(exc)}})
        return 3
    if not resp.get("ok"):
        emit(args, resp)
        return 1
    recs = resp["result"]["records"]
    out = open(args.out, "w") if args.out else sys.stdout
    for r in recs:
        out.write(json.dumps(r) + "\n")
    if args.out:
        out.close()
        print(json.dumps({"ok": True, "result": {"records": len(recs),
                                                 "path": args.out}}))
    return 0


def cmd_demo(args, cfg, client):
    from ivik_alpha import demo
    return demo.main(args)


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true",
                        help="machine-readable output (anywhere on the line)")
    ap = argparse.ArgumentParser(prog="ivik-alpha", parents=[common])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, help):
        p = sub.add_parser(name, parents=[common], help=help)
        p.set_defaults(fn=fn)
        return p
    p = cmd("start", cmd_start, "start the service (idempotent)")
    p.add_argument("--wait-ready", action="store_true",
                   help="also wait for the reader to load")
    p.add_argument("--timeout", type=float, default=180)
    cmd("stop", cmd_stop, "stop the service (idempotent)")
    cmd("status", cmd_status, "service, store and backend status")
    cmd("install", cmd_install, "write the systemd user unit and launcher")
    p = cmd("add", cmd_add, "add or revise a memory")
    p.add_argument("text", nargs="?")
    p.add_argument("--file", help="JSON lines of memories ('-' for stdin)")
    p.add_argument("--kind")
    p.add_argument("--subject")
    p.add_argument("--attribute")
    p.add_argument("--value")
    p.add_argument("--modality")
    p.add_argument("--basis")
    p.add_argument("--valid-from")
    p.add_argument("--valid-to")
    p.add_argument("--observed-at")
    p.add_argument("--supersedes")
    p.add_argument("--id", help="revise this memory")
    p.add_argument("--idempotency-key")
    p.add_argument("--origin", default="explicit",
                   choices=("explicit", "automatic"))
    p.add_argument("--source-system")
    p.add_argument("--source-ref")
    p.add_argument("--actor")
    p = cmd("query", cmd_query, "ask the memory")
    p.add_argument("question", nargs="?")
    p.add_argument("--mode", choices=("evidence", "text", "neural",
                                      "compare"))
    p.add_argument("--verify", choices=("none", "light", "contract"))
    p.add_argument("--assist", choices=("none", "assessment"),
                   help="reader modes only: give the reader the contract's "
                        "assessment with values (labelled in the answer; "
                        "not evidence of reading memory)")
    p.add_argument("--subject")
    p.add_argument("--attribute")
    p.add_argument("--presumed", help="value the question presupposes")
    p.add_argument("--as-of", help="knowledge time: use only memories "
                   "observed by then")
    p.add_argument("--at", help="world time the answer is about "
                   "(default: --as-of, else now)")
    p.add_argument("--limit", type=int)
    p = cmd("delete", cmd_delete, "forget memories")
    p.add_argument("ids", nargs="*")
    p.add_argument("--subject")
    p.add_argument("--attribute")
    p.add_argument("--reason", default="user_request")
    p.add_argument("--block-future", action="store_true",
                   help="also suppress later automatic statements on this key")
    p = cmd("lift-block", cmd_lift, "lift a block_future tombstone")
    p.add_argument("tombstone")
    p = cmd("list", cmd_list, "list memories")
    for k in ("kind", "subject", "attribute", "modality"):
        p.add_argument("--" + k)
    p.add_argument("--limit", type=int)
    p.add_argument("--offset", type=int)
    p = cmd("inspect", cmd_inspect, "one memory with revisions and provenance")
    p.add_argument("id")
    cmd("doctor", cmd_doctor, "health checks")
    p = cmd("demo", cmd_demo, "guided demo on an isolated fictional "
            "instance")
    p.add_argument("--port", type=int, default=8098)
    p.add_argument("--keep", action="store_true",
                   help="leave the demo instance running")
    p.add_argument("--skip-neural", action="store_true")
    p = cmd("export", cmd_export, "export knowledge as JSON lines")
    p.add_argument("--out")
    return ap


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    args = parser().parse_args([a for a in argv if a != "--json"])
    args.json = as_json
    cfg = config.load()
    return args.fn(args, cfg, Client(cfg))


if __name__ == "__main__":
    sys.exit(main())
