"""Tests for the IVIK V0 JSON API service and the api client."""

from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ivik.v0.assess import parse_records
from ivik.v0.errors import V0Error


class ServiceCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "store"
        self.sock = str(self.root / "sock")
        self.token_file = self.root / "token"
        self.env = dict(
            os.environ,
            IVIK_V0_STORE=str(self.store),
            IVIK_V0_SOCKET=self.sock,
            IVIK_V0_TOKEN_FILE=str(self.token_file),
        )
        for name in ("IVIK_V0_LOCK_TIMEOUT", "IVIK_V0_MAX_BODY"):
            self.env.pop(name, None)

    def run_cli(self, *args):
        p = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=REPO, env=self.env, capture_output=True, text=True, timeout=30,
        )
        return p.returncode, p.stdout, p.stderr

    def cli(self, *args):
        code, out, err = self.run_cli(*args)
        self.assertEqual((code, err), (0, ""))
        return out

    def start(self):
        server = subprocess.Popen(
            [sys.executable, "ivik.py", "serve"], cwd=REPO, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.reap, server)
        self.assertTrue(select.select([server.stdout], [], [], 10)[0])
        self.assertEqual(server.stdout.readline(), f"SERVING socket={self.sock}\n")
        return server

    @staticmethod
    def reap(server):
        if server.poll() is None:
            server.kill()
        server.communicate()

    def stop(self, server, sig=signal.SIGTERM):
        server.send_signal(sig)
        self.assertEqual(server.wait(10), 0)
        self.assertFalse(os.path.lexists(self.sock))

    def connect(self):
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.settimeout(10)
        sock.connect(self.sock)
        return sock

    def request(self, method, path, body=None, *, token=None, headers=None):
        conn = http.client.HTTPConnection("localhost", timeout=10)
        try:
            conn.sock = self.connect()
            if token is None:
                token = self.token_file.read_text().strip()
            head = {"Authorization": f"Bearer {token}"} if token else {}
            head.update(headers or {})
            if body is not None and not isinstance(body, bytes):
                body = json.dumps(body).encode()
            conn.request(method, path, body=body, headers=head)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read())
        finally:
            conn.close()

    def raw(self, data):
        sock = self.connect()
        sock.sendall(data)
        out = b""
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                return out
            out += chunk

    def assertError(self, result, status, code, message=None):
        self.assertEqual((result[0], result[1]["error"]["code"]), (status, code), result)
        self.assertEqual(set(result[1]), {"error"})
        self.assertEqual(set(result[1]["error"]), {"code", "message"})
        if message is not None:
            self.assertEqual(result[1]["error"]["message"], message)

    def put_cli(self, sid, text, *args):
        path = self.root / "input"
        path.write_text(text)
        return self.cli("source", "put", sid, "--file", path, *args)

    def tree(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))


class LifecycleTests(ServiceCase):
    def test_start_use_stop(self):
        server = self.start()
        for path, mode in ((self.sock, 0o600), (self.token_file, 0o600), (self.store, 0o700)):
            self.assertEqual(os.stat(path).st_mode & 0o777, mode)
        self.assertRegex(self.token_file.read_text(), r"\A[0-9a-f]{64}\n\Z")
        self.assertEqual(self.cli("api", "GET", "/v1/health/live"), '{"status":"live"}\n')
        code, out, err = self.run_cli("api", "GET", "/v1/sources/nope")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out)["error"]["message"], "source not found: nope")
        self.assertEqual(self.run_cli("api", "GET", "/v1/sources/a b")[0], 1)
        idle = self.connect()  # an idle client must not hold up the shutdown
        self.stop(server)
        idle.close()
        logs = [json.loads(line) for line in server.stderr]
        self.assertEqual([row["status"] for row in logs], [200, 404, 400])
        self.assertTrue(all(row["event"] == "request" for row in logs))
        self.assertEqual(self.run_cli("api", "GET", "/v1/health/live"),
                         (2, "", f"error: service unavailable: {self.sock}\n"))

    def test_restart_live_and_dead_sockets(self):
        server = self.start()
        self.assertEqual(self.request("PUT", "/v1/sources/a", {"text": "one"})[0], 201)
        self.assertEqual(self.run_cli("serve"),
                         (2, "", f"error: socket already in use: {self.sock}\n"))
        self.assertEqual(self.request("GET", "/v1/health/live")[0], 200)
        server.kill()
        server.wait()
        self.assertTrue(os.path.lexists(self.sock))
        server = self.start()
        self.assertEqual(self.request("GET", "/v1/sources/a")[1]["text"], "one")
        self.stop(server, signal.SIGINT)

    def test_missing_parent_directories_are_created_private(self):
        self.sock = self.env["IVIK_V0_SOCKET"] = str(self.root / "run" / "sock")
        self.env["IVIK_V0_TOKEN_FILE"] = str(self.root / "conf" / "token")
        self.env["IVIK_V0_STORE"] = str(self.root / "data" / "store")
        self.stop(self.start())
        for name in ("run", "conf", "data"):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o700)

    def test_startup_errors(self):
        Path(self.sock).write_text("mine")
        self.assertEqual(self.run_cli("serve"),
                         (2, "", f"error: socket path is not a socket: {self.sock}\n"))
        self.assertEqual(Path(self.sock).read_text(), "mine")
        os.unlink(self.sock)
        for content, mode in (("a" * 64, 0o640), ("a" * 64, 0o604), ("a" * 31, 0o600)):
            self.token_file.write_text(content)
            self.token_file.chmod(mode)
            self.assertEqual(self.run_cli("serve"),
                             (2, "", f"error: insecure token file: {self.token_file}\n"))
        self.token_file.unlink()
        self.store.write_text("file")
        self.assertEqual(self.run_cli("serve"),
                         (2, "", f"error: cannot access store: {self.store}\n"))
        self.assertFalse(os.path.lexists(self.sock))
        self.env["IVIK_V0_MAX_BODY"] = "x"
        self.assertEqual(self.run_cli("serve"), (2, "", "error: invalid IVIK_V0_MAX_BODY: x\n"))

    def test_api_client_errors(self):
        self.assertEqual(self.run_cli("api", "GET", "/v1/sources"),
                         (2, "", f"error: cannot read token file: {self.token_file}\n"))
        self.token_file.write_text("t" * 64)
        self.assertEqual(self.run_cli("api", "PUT", "/x", "--data-file", self.root / "no"),
                         (2, "", f"error: cannot read file: {self.root / 'no'}\n"))
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(self.sock)
        listener.listen()
        replies = [
            b"",
            b"HTTP/1.1 200",
            b"HTTP/1.1 200 OK\r\nContent-Ty",
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{",
            b"HTTP/1.1 200 OK\r\nContent-Length: 17\r\n\r\n{\"status\"",
        ]

        def answer():
            for reply in replies:
                conn, _ = listener.accept()
                with conn:
                    conn.recv(65536)
                    conn.sendall(reply)

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        for reply in replies:
            with self.subTest(reply=reply):
                self.assertEqual(self.run_cli("api", "GET", "/v1/sources"),
                                 (3, "", f"error: outcome unknown: {self.sock}\n"))
        thread.join(10)


class SourceTests(ServiceCase):
    def show_cli(self, sid, *args):
        head, body = self.cli("source", "show", sid, *args).split("\n", 1)
        fields = dict(part.split("=", 1) for part in head.split()[2:])
        return fields, body

    def assertSameAsCli(self, sid, cli_args=(), query=""):
        status, got = self.request("GET", f"/v1/sources/{sid}{query}")
        self.assertEqual(status, 200)
        fields, body = self.show_cli(sid, *cli_args)
        want = {k: None if v == "-" else v for k, v in fields.items()}
        text = got.pop("text")
        self.assertEqual(got.pop("id"), sid)
        self.assertEqual({k: None if v is None else str(v) for k, v in got.items()}, want)
        # subprocess text mode has translated CRLF in the CLI output
        printed = (text[:-1] if text.endswith("\n") else text) + "\n"
        self.assertEqual(printed.replace("\r\n", "\n"), body)
        return text

    def test_agrees_with_cli(self):
        self.start()
        text = "発射 is Monday\r\n\n"
        code, out, err = self.run_cli(
            "api", "PUT", "/v1/sources/plan", "--data",
            json.dumps({"text": text, "author": "ann", "effective": "2025-01-02",
                        "observed": "2025-01-01T00:00:00Z"}))
        self.assertEqual((code, err), (0, ""))
        put = json.loads(out)
        self.assertEqual(set(put), {"result", "id", "revision", "sha256", "bytes"})
        self.assertEqual((put["result"], put["revision"]), ("stored", 1))
        self.assertEqual((self.store / "sources/plan/1.txt").read_bytes(), text.encode())
        self.put_cli("plan", "launch is Tuesday\n", "--observed", "2025-02-01T00:00:00Z")
        self.put_cli("chat", "ann: hi\nbob: yes\n", "--kind", "conversation")
        self.assertSameAsCli("plan")
        self.assertSameAsCli("chat")
        self.assertSameAsCli("plan", ("--revision", 2), "?revision=2")
        as_of = "2025-01-15T00:00:00Z"
        self.assertSameAsCli("plan", ("--as-of", as_of), f"?as_of={as_of.replace(':', '%3A')}")
        self.assertEqual(self.request("GET", "/v1/sources/plan?revision=1")[1]["text"], text)
        self.assertEqual(self.request("GET", "/v1/sources")[1], {
            "sources": [
                {"id": "chat", "kind": "conversation", "revisions": 1, "status": "active"},
                {"id": "plan", "kind": "document", "revisions": 2, "status": "active"},
            ], "active": 2, "deleted": 0})
        self.assertError(self.request("GET", "/v1/sources/plan?revision=3"), 404, "not_found",
                         "revision not found: plan 3")
        self.assertError(self.request("GET", "/v1/sources/plan?as_of=2024-01-01T00:00:00Z"),
                         404, "not_found")
        self.assertError(self.request("PUT", "/v1/sources/plan",
                                      {"text": "x", "observed": "2025-01-01T00:00:00Z"}),
                         409, "conflict", "observed time precedes revision 2 of plan")
        self.assertError(self.request("PUT", "/v1/sources/plan",
                                      {"text": "x", "kind": "conversation"}),
                         409, "conflict", "source kind cannot change: plan")

    def test_retries_and_expected_revision(self):
        self.start()
        url = "/v1/sources/a"
        first = {"text": "one", "expected_revision": 0}
        self.assertError(self.request("PUT", url, {"text": "x", "expected_revision": 1}),
                         409, "conflict", "revision conflict: a latest 0")
        status, stored = self.request("PUT", url, first)
        self.assertEqual(status, 201)
        for body in (first, {"text": "one"}, {"text": "one", "expected_revision": 1}):
            self.assertEqual(self.request("PUT", url, body),
                             (200, dict(stored, result="unchanged")))
        self.assertError(self.request("PUT", url, {"text": "two", "expected_revision": 0}),
                         409, "conflict", "revision conflict: a latest 1")
        self.assertError(self.request("PUT", url, {"text": "one", "author": "bo",
                                                   "expected_revision": 0}), 409, "conflict")
        self.assertError(self.request("PUT", url, dict(first, kind="conversation")),
                         409, "conflict", "revision conflict: a latest 1")
        self.assertEqual(self.request("PUT", url, {"text": "two", "expected_revision": 1})[1]
                         ["revision"], 2)
        self.assertError(self.request("PUT", url, first), 409, "conflict",
                         "revision conflict: a latest 2")
        self.assertEqual(self.request("GET", url)[1]["of"], 2)

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda n: self.request(
                "PUT", "/v1/sources/race", {"text": f"t{n}", "expected_revision": 0}), range(8)))
        self.assertEqual(sorted(r[0] for r in results), [201] + [409] * 7)
        self.assertEqual(self.request("GET", "/v1/sources/race")[1]["of"], 1)

    def test_delete(self):
        self.start()
        self.assertError(self.request("DELETE", "/v1/sources/a"), 404, "not_found")
        self.request("PUT", "/v1/sources/a", {"text": "secret launch"})
        self.request("PUT", "/v1/sources/b", {"text": "public launch"})
        done = threading.Event()

        def query():
            after = []
            while True:
                final = done.is_set()
                status, got = self.request("POST", "/v1/evidence", {"query": "launch"})
                self.assertEqual(status, 200)
                if final:
                    after.append({hit["source"] for hit in got["hits"]})
                    if len(after) == 3:
                        return after
                time.sleep(0.02)  # nonstop queries can keep the delete from ever getting the lock

        with ThreadPoolExecutor(4) as pool:
            futures = [pool.submit(query) for _ in range(4)]
            try:
                self.assertEqual(self.request("DELETE", "/v1/sources/a"),
                                 (200, {"result": "deleted", "id": "a", "revisions": 1}))
            finally:
                done.set()
            for future in futures:
                self.assertEqual(future.result(), [{"b"}] * 3)
        self.assertEqual(self.request("DELETE", "/v1/sources/a", {}),
                         (200, {"result": "already_deleted", "id": "a", "revisions": 1}))
        for result in (self.request("GET", "/v1/sources/a"),
                       self.request("PUT", "/v1/sources/a", {"text": "x"}),
                       self.request("POST", "/v1/evidence", {"query": "x", "source": "a"})):
            self.assertError(result, 410, "deleted", "source deleted: a")
        self.assertNotIn("source=a ", self.cli("evidence", "launch"))
        self.assertTrue(self.cli("source", "check").endswith("status=ok\n"))


def format_evidence(got):
    """Render an API evidence response the way the CLI prints it."""
    lines = ["EVIDENCE status={status} as_of={as_of} sources={sources} segments={segments} "
             "matched={matched} hits={n} chars={chars} budget={budget} truncated={truncated}"
             .format(n=len(got["hits"]), **got)]
    for h in got["hits"]:
        lines.append("HIT %d source=%s revision=%d observed=%s hit=%d-%d context=%d-%d score=%.4f"
                     % (h["rank"], h["source"], h["revision"], h["observed"], *h["hit"],
                        *h["context"], h["score"]))
        lines.extend("  %d| %s" % (row["line"], row["text"]) for row in h["lines"])
    if not got["matched"]:
        lines.append("NOMATCH sources=%d segments=%d absence not established"
                     % (got["sources"], got["segments"]))
    return "\n".join(lines) + "\n"


def format_assessment(got):
    """Render an API assessment response the way the CLI prints it."""
    lines = ["ASSESSMENT status=%s subject=%s relation=%s as_of=%s value=%s" % (
        got["status"], got["subject"], got["relation"], got["as_of"],
        "-" if got["value"] is None else got["value"])]
    reason = got["reason"]
    if reason is not None:
        line = "REASON " + reason["code"]
        for key, ids in list(reason.items())[1:]:
            line += " %s=%s" % (key.replace("_", "-"), ",".join(ids) or "-")
        lines.append(line)
    for r in got["records"]:
        if r["decision"] == "excluded":
            assert r["modality"] is None and r["value"] is None
            lines.append("EXCLUDED {id} reason={reason} source={source} revision={revision}"
                         .format(**r))
        else:
            assert r["reason"] is None
            lines.append("SUPPORT {id} modality={modality} source={source} "
                         "revision={revision} value={value}".format(**r))
    return "\n".join(lines) + "\n"


def record(rid, value="mon", source="a", revision=2, modality="assertion", **extra):
    return dict(id=rid, subject="s", relation="r", value=value, source=source,
                revision=revision, modality=modality, **extra)


def bundle(*records, complete=True, missing=()):
    return {"scope": {"subjects": ["s"], "relations": ["r"]},
            "coverage": {"complete": complete, "missing": list(missing)},
            "records": list(records)}


class QueryTests(ServiceCase):
    def seed(self):
        self.put_cli("a", "launch monday\n\nother launch\n", "--observed", "2025-01-01T00:00:00Z")
        self.put_cli("a", "launch tuesday\n\nlaunch pad launch\n\nend\n",
                     "--observed", "2025-02-01T00:00:00Z")
        self.put_cli("b", "ann: when is launch?\nbob: launch soon " + "x" * 80 + "\nann: ok\n",
                     "--kind", "conversation", "--observed", "2025-01-10T00:00:00Z")

    def test_evidence_matches_cli(self):
        self.seed()
        self.start()
        cases = [
            {}, {"limit": 1}, {"limit": 2}, {"budget": 100}, {"source": "a"},
            {"as_of": "2025-01-05T00:00:00Z"}, {"as_of": "2024-01-01T00:00:00Z"},
            {"as_of": "2025-01-15T00:00:00Z", "source": "b", "budget": 150, "limit": 1},
        ]
        truncated = set()
        for query in ("launch", "launch pad ok", "absent"):
            for case in cases:
                with self.subTest(query=query, case=case):
                    status, got = self.request("POST", "/v1/evidence", dict(case, query=query))
                    self.assertEqual(status, 200)
                    args = [a for k, v in case.items() for a in ("--" + k.replace("_", "-"), v)]
                    self.assertEqual(format_evidence(got), self.cli("evidence", query, *args))
                    truncated.add(got["truncated"])
        self.assertEqual(truncated, {"no", "limit", "budget"})
        self.assertError(self.request("POST", "/v1/evidence", {"query": "x", "limit": 0}),
                         400, "invalid_request", "--limit must be between 1 and 50")
        self.assertError(self.request("POST", "/v1/evidence", {"query": "x", "source": "zz"}),
                         404, "not_found", "source not found: zz")

    def test_assess_matches_cli(self):
        self.seed()
        self.put_cli("gone", "x")
        self.cli("source", "delete", "gone")
        self.start()
        cases = {
            "supported": (bundle(record("1"), record("2", "tue", modality="denial")), "supported"),
            "dash value": (bundle(record("1", "-")), "supported"),
            "conflict": (bundle(record("2"), record("1", "tue", "b", 1)), "conflict"),
            "unconfirmed": (bundle(record("1", modality="hedge")), "unconfirmed"),
            "unknown": (bundle(record("1", modality="denial")), "unknown"),
            "empty": (bundle(), "unknown"),
            "deleted": (bundle(record("1", source="gone", revision=1)), "unknown"),
            "incomplete": (bundle(record("1"), complete=False, missing=["x", "y"]), "unassessed"),
            "incomplete unnamed": (bundle(complete=False), "unassessed"),
            "missing source": (bundle(record("1", source="zz"), record("2")), "unassessed"),
            "stale": (bundle(record("1", revision=1), record("2", source="b", revision=1)),
                      "unassessed"),
            "replacement": (bundle(record("1", revision=1),
                                   record("2", "tue", supersedes=["1"])), "supported"),
            "superseded": (bundle(record("1", source="b", revision=1),
                                  record("2", "tue", supersedes=["1"])), "supported"),
        }
        path = self.root / "records"
        for name, (records, want) in cases.items():
            for as_of in (None, "2025-01-15T00:00:00Z"):
                with self.subTest(name=name, as_of=as_of):
                    path.write_text(json.dumps(records))
                    body = {"bundle": records, "subject": "s", "relation": "r"}
                    args = ["assess", "--records", path, "--subject", "s", "--relation", "r"]
                    if as_of:
                        body["as_of"] = as_of
                        args += ["--as-of", as_of]
                    status, got = self.request("POST", "/v1/assess", body)
                    self.assertEqual(status, 200)
                    self.assertEqual(format_assessment(got), self.cli(*args))
                    if as_of is None:
                        self.assertEqual(got["status"], want)
                        self.assertEqual(got["value"] is None, want != "supported")
        self.assertEqual(
            self.request("POST", "/v1/assess",
                         {"bundle": bundle(record("1")), "subject": "zz", "relation": "r"})[1],
            {"status": "unassessed", "subject": "zz", "relation": "r", "as_of": "latest",
             "value": None, "reason": {"code": "outside-scope"}, "records": []})

        for records in (bundle(record("1", supersedes=["1"])),
                        bundle(record("1", supersedes=["nope"])),
                        bundle(record("1", source="b", revision=1, supersedes=["2"]), record("2")),
                        {"scope": 1}):
            path.write_text(json.dumps(records))
            code, out, err = self.run_cli(
                "assess", "--records", path, "--subject", "s", "--relation", "r")
            self.assertEqual((code, out), (2, ""))
            self.assertTrue(err.startswith("error: invalid records: "))
            self.assertError(
                self.request("POST", "/v1/assess",
                             {"bundle": records, "subject": "s", "relation": "r"}),
                400, "invalid_request", err[len("error: "):-1])

    def test_corruption(self):
        self.seed()
        self.start()
        (self.store / "sources/a/2.txt").write_text("altered launch")
        message = "source corrupted: a revision 2"
        self.assertEqual(self.run_cli("source", "show", "a"), (2, "", f"error: {message}\n"))
        for result in (
            self.request("GET", "/v1/sources/a"),
            self.request("POST", "/v1/evidence", {"query": "launch"}),
            self.request("POST", "/v1/assess",
                         {"bundle": bundle(record("1")), "subject": "s", "relation": "r"}),
        ):
            self.assertError(result, 500, "corrupt", message)
        self.assertEqual(self.request("GET", "/v1/sources/b")[0], 200)
        (self.store / "ledger.jsonl").write_text("{nope")
        for result in (self.request("GET", "/v1/sources"),
                       self.request("PUT", "/v1/sources/new", {"text": "x"})):
            self.assertError(result, 500, "corrupt", "cannot access store")

    def test_long_supersession_chain(self):
        records = [record(str(n), supersedes=[str(n + 1)]) for n in range(3000)]
        records.append(record("3000"))
        self.assertEqual(len(parse_records(bundle(*records)).records), 3001)
        records[-1]["supersedes"] = ["0"]
        with self.assertRaisesRegex(V0Error, "supersession cycle involving 0"):
            parse_records(bundle(*records))


class BoundaryTests(ServiceCase):
    ROUTES = [("GET", "/v1/health/live"), ("GET", "/v1/sources"), ("GET", "/v1/sources/a"),
              ("PUT", "/v1/sources/a"), ("DELETE", "/v1/sources/a"), ("POST", "/v1/evidence"),
              ("POST", "/v1/assess"), ("GET", "/nope"), ("PATCH", "/v1/sources")]

    def test_unauthorized(self):
        self.start()
        self.request("PUT", "/v1/sources/a", {"text": "secret"})
        token = self.token_file.read_text().strip()
        want = (401, {"error": {"code": "unauthorized", "message": "unauthorized"}})
        for method, path in self.ROUTES:
            for headers in ({}, {"Authorization": "Bearer " + "0" * 64},
                            {"Authorization": token}, {"Authorization": f"Basic {token}"},
                            {"Authorization": "Bearer "}, {"Authorization": "Bearer \xff"}):
                with self.subTest(method=method, path=path, headers=headers):
                    self.assertEqual(self.request(method, path, {"text": "new"}, token="",
                                                  headers=headers), want)
        self.assertEqual(self.request("GET", "/v1/sources/a")[1]["text"], "secret")
        self.assertEqual(self.request("GET", "/v1/sources/a")[1]["of"], 1)

    def test_invalid_requests(self):
        server = self.start()
        before = self.tree()
        text = {"text": "x"}
        ok = {"bundle": bundle(), "subject": "s", "relation": "r"}
        bad = [
            *[("PUT", f"/v1/sources/{sid}", text) for sid in
              ("..", "%2e%2e", "a%2fb", "%2Fetc", "A", ".x", "a%00", "%ff", "a%0a")],
            ("GET", "/v1/sources/..", None), ("DELETE", "/v1/sources/%2e%2e", None),
            *[("PUT", "/v1/sources/a", dict(text, **extra)) for extra in (
                {"file": "/etc/passwd"}, {"path": "x"}, {"text": 1}, {"text": None},
                {"text": " \n"}, {"text": "\ud800"}, {"kind": "x"}, {"author": None},
                {"author": "a b"}, {"observed": "now"}, {"effective": 5},
                {"expected_revision": -1}, {"expected_revision": True},
                {"expected_revision": "0"}, {"expected_revision": 1.0})],
            *[("PUT", "/v1/sources/a", raw) for raw in (
                None, b"", b"{", b"[]", b'"x"', b"{}", b'{"text":NaN}', b'{"text":"\xff"}',
                b"[" * 100000, b'{"text":"x"} x')],
            ("GET", "/v1/sources/a?file=x", None), ("GET", "/v1/sources?x=1", None),
            ("GET", "/v1/sources/a?revision=x", None), ("GET", "/v1/sources/a?revision=", None),
            ("GET", "/v1/sources/a?revision=1&revision=1", None),
            ("GET", "/v1/sources/a?as_of=2025-01-01T00%253A00:00Z", None),
            ("GET", "/v1/sources/a?revision=1&as_of=2025-01-01T00:00:00Z", None),
            ("GET", "/v1/sources", {"path": "x"}), ("DELETE", "/v1/sources/a", {"force": True}),
            ("POST", "/v1/evidence", {}), ("POST", "/v1/evidence", {"query": "x", "limit": "5"}),
            ("POST", "/v1/evidence", {"query": "x", "limit": True}),
            ("POST", "/v1/evidence", {"query": "?!"}),
            ("POST", "/v1/evidence", {"query": "x", "source": "../a"}),
            ("POST", "/v1/assess", dict(ok, records="/etc/passwd")),
            ("POST", "/v1/assess", dict(ok, bundle="/etc/passwd")),
            ("POST", "/v1/assess", dict(ok, as_of="x")),
        ]
        for method, path, body in bad:
            with self.subTest(method=method, path=path, body=str(body)[:60]):
                self.assertError(self.request(method, path, body), 400, "invalid_request")
        for path in ("/", "/v1/sources/", "/v1/sources/a/b", "/v1/sources/../../etc", "/v2/x",
                     "/v1/sources/{id}/", "/v1/health/live/"):
            self.assertError(self.request("GET", path), 404, "not_found")
        self.assertError(self.request("POST", "/v1/sources"), 405, "method_not_allowed")
        self.assertEqual(self.tree(), before)
        self.stop(server)
        logs = [json.loads(line) for line in server.stderr]
        self.assertEqual([row["status"] for row in logs], [400] * len(bad) + [404] * 7 + [405])
        self.assertTrue(all(row["event"] == "request" for row in logs))

    def test_framing(self):
        self.start()
        auth = f"Authorization: Bearer {self.token_file.read_text().strip()}\r\n".encode()
        put = b"PUT /v1/sources/a HTTP/1.1\r\n" + auth
        body = b'{"text":"x"}'
        for data in (
            put + b"Transfer-Encoding: chunked\r\n\r\nc\r\n" + body + b"\r\n0\r\n\r\n",
            put + b"Content-Length: -1\r\n\r\n",
            put + b"Content-Length: 12\r\nContent-Length: 12\r\n\r\n" + body,
            b"GARBAGE\r\n\r\n",
            b"GET /v1/sources HTTP/9.9\r\n\r\n",
            b"GET /" + b"a" * 70000,
        ):
            with self.subTest(data=data[:40]):
                self.assertTrue(self.raw(data).startswith(b"HTTP/1.1 400 "))
        self.assertTrue(self.raw(put + b"Content-Length: " + b"9" * 5000 + b"\r\n\r\n")
                        .startswith(b"HTTP/1.1 413 "))
        sock = self.connect()  # cut off in the middle of the body
        sock.sendall(put + b"Content-Length: 50\r\n\r\n" + body)
        sock.shutdown(socket.SHUT_WR)
        self.assertTrue(sock.recv(65536).startswith(b"HTTP/1.1 400 "))
        self.assertEqual(self.request("GET", "/v1/sources")[1]["sources"], [])
        sock = self.connect()
        sock.sendall(put + b"Expect: 100-continue\r\nContent-Length: 12\r\n\r\n")
        self.assertEqual(sock.recv(65536), b"HTTP/1.1 100 Continue\r\n\r\n")
        sock.sendall(body)
        self.assertTrue(sock.recv(65536).startswith(b"HTTP/1.1 201 "))

    def test_body_limit(self):
        self.env["IVIK_V0_MAX_BODY"] = "100"
        self.start()
        overhead = len(b'{"text": ""}')
        self.assertEqual(
            self.request("PUT", "/v1/sources/fits", {"text": "x" * (100 - overhead)})[0], 201)
        for size in (101 - overhead, 5_000_000):
            self.assertError(self.request("PUT", "/v1/sources/big", {"text": "x" * size}),
                             413, "too_large")
        path = self.root / "big"
        path.write_text(json.dumps({"text": "x" * 5_000_000}))
        code, out, err = self.run_cli("api", "PUT", "/v1/sources/big", "--data-file", path)
        self.assertEqual((code, err, json.loads(out)["error"]["code"]), (1, "", "too_large"))
        self.assertEqual(self.request("GET", "/v1/sources")[1]["active"], 1)

    def test_shutdown_finishes_received_request(self):
        import fcntl
        server = self.start()
        fd = os.open(self.store, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(self.request, "PUT", "/v1/sources/a", {"text": "kept"})
                time.sleep(0.5)
                server.terminate()
                time.sleep(1.5)
                self.assertFalse(future.done())
                self.assertIsNone(server.poll())
                fcntl.flock(fd, fcntl.LOCK_UN)
                self.assertEqual(future.result()[0], 201)
        finally:
            os.close(fd)
        self.assertEqual(server.wait(10), 0)
        self.assertIn("\nkept\n", self.cli("source", "show", "a"))


if __name__ == "__main__":
    unittest.main()
