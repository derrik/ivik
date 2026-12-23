"""Write safety of ivik_source_put: mandatory precondition, ambiguous outcomes, replays.

Every scenario drives a real ``ivik.py mcp`` subprocess. The service is a real
``ivik.py serve``, reached directly or through ``_Peer``, a small Unix-socket
peer that can answer, drop, or forward-and-drop each request while recording it.
Replays always send the same argument object again. Every wait is bounded.
"""

import fcntl
import http.client
import json
import os
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional
import unittest

from ivik.v0.mcp import McpConfig, McpServer, ToolSpec


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")
WAIT = 20.0

PUT_UNKNOWN = (
    "outcome unknown: the change may have been applied; an identical retry with the same "
    "expected_revision cannot append over a newer revision; if it conflicts, inspect and "
    "reconcile the current source before deciding on a new write"
)
DELETE_UNKNOWN = (
    "outcome unknown: the change may have been applied; retry with identical arguments"
)
MISSING = "missing argument: expected_revision"
BAD_TYPE = "argument expected_revision must be an integer >= 0"


def _adapter_error(code: str, message: str, outcome: str) -> Dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "origin": "adapter",
        "http_status": None,
        "mutation_outcome": outcome,
    }


def _conflict(source_id: str, latest: int) -> Dict[str, Any]:
    return {
        "code": "conflict",
        "message": f"revision conflict: {source_id} latest {latest}",
        "origin": "service",
        "http_status": 409,
        "mutation_outcome": "not_applied",
    }


def _env(root: str, **extra: str) -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("IVIK_")}
    env.update(
        IVIK_V0_STORE=os.path.join(root, "store"),
        IVIK_V0_SOCKET=os.path.join(root, "socket"),
        IVIK_V0_TOKEN_FILE=os.path.join(root, "token"),
    )
    env.update(extra)
    return env


def _write_token(path: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(secrets.token_hex(32) + "\n")


def _finish(proc: subprocess.Popen) -> None:
    """Reap a subprocess, killing it if it does not exit, and close its pipes."""
    try:
        proc.wait(timeout=WAIT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise
    finally:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()


def _start_service(env: Dict[str, str]) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, IVIK_PY, "serve"],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], WAIT)
    line = proc.stdout.readline() if ready else b""
    if not line.startswith(b"SERVING "):
        proc.kill()
        _finish(proc)
        raise AssertionError(f"serve failed to start: {line!r}")
    return proc


def _stop_service(proc: subprocess.Popen) -> None:
    proc.send_signal(signal.SIGTERM)
    _finish(proc)


class _Mcp:
    """A live, initialized ``ivik.py mcp`` subprocess."""

    def __init__(self, env: Dict[str, str]):
        self.proc = subprocess.Popen(
            [sys.executable, IVIK_PY, "mcp"],
            cwd=REPO_ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._next_id = 0
        try:
            self.request("initialize", {"protocolVersion": "2025-11-25"})
        except BaseException:
            self.proc.kill()
            _finish(self.proc)
            raise

    def request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self._next_id += 1
        msg = {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params}
        self.proc.stdin.write(json.dumps(msg).encode("ascii") + b"\n")
        self.proc.stdin.flush()
        ready, _, _ = select.select([self.proc.stdout], [], [], WAIT)
        if not ready:
            self.proc.kill()
            raise AssertionError(f"mcp gave no answer to {method} within {WAIT}s")
        resp = json.loads(self.proc.stdout.readline())
        assert resp["id"] == self._next_id and "result" in resp, resp
        return resp["result"]

    def call(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
        return result

    def put(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return self.call("ivik_source_put", arguments)

    def close(self) -> None:
        assert self.proc.stdin is not None and self.proc.stderr is not None
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=WAIT)
            stderr = self.proc.stderr.read()
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
            _finish(self.proc)
        assert (self.proc.returncode, stderr) == (0, b""), (self.proc.returncode, stderr)


def _read_request(conn: socket.socket) -> bytes:
    """Read one request: headers plus a Content-Length body."""
    buf = b""
    need: Optional[int] = None
    while need is None or len(buf) < need:
        chunk = conn.recv(65536)
        if not chunk:
            break
        buf += chunk
        if need is None and b"\r\n\r\n" in buf:
            head = buf.split(b"\r\n\r\n", 1)[0]
            length = 0
            for line in head.split(b"\r\n")[1:]:
                name, _, value = line.partition(b":")
                if name.strip().lower() == b"content-length":
                    length = int(value)
            need = len(head) + 4 + length
    return buf


class _Peer:
    """Unix-socket peer: records each request and sends what ``respond`` returns."""

    def __init__(self, path: str, respond: Callable[[bytes], bytes]):
        self.path = path
        self.respond = respond
        self.connections = 0
        self.requests: List[bytes] = []
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(path)
        self._sock.listen(8)
        self._sock.settimeout(0.05)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            self.connections += 1
            with conn:
                conn.settimeout(WAIT)
                try:
                    request = _read_request(conn)
                    self.requests.append(request)
                    conn.sendall(self.respond(request))
                except OSError:
                    pass  # the adapter hung up first, or the service is gone

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=WAIT)
        self._sock.close()
        os.unlink(self.path)


def _drop(_request: bytes) -> bytes:
    return b""


def _http(status: str, body: bytes) -> bytes:
    head = f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    return head.encode("ascii") + body


class _Relay(_Peer):
    """Forwards each request to the real service, keeps the response, sends nothing."""

    def __init__(self, path: str, target: str):
        self.target = target
        self.responses: List[bytes] = []
        super().__init__(path, self._forward_and_drop)

    def _forward_and_drop(self, request: bytes) -> bytes:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as upstream:
            upstream.settimeout(WAIT)
            upstream.connect(self.target)
            upstream.sendall(request)
            response = b""
            while chunk := upstream.recv(65536):
                response += chunk
        self.responses.append(response)
        return b""


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=WAIT)
        self._path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


class _Case(unittest.TestCase):
    def assertError(self, result: Dict[str, Any], expected: Dict[str, Any]) -> None:
        self.assertIs(result["isError"], True)
        self.assertEqual(result["structuredContent"], {"error": expected})

    def assertPut(self, result: Dict[str, Any], outcome: str, revision: int) -> Dict[str, Any]:
        self.assertIs(result["isError"], False, result)
        body = result["structuredContent"]
        self.assertEqual((body["result"], body["revision"]), (outcome, revision))
        return body

    def mcp(self, env: Dict[str, str]) -> _Mcp:
        session = _Mcp(env)
        self.addCleanup(session.close)
        return session

    def tempdir(self) -> str:
        root = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root


class TestPutAgainstRealService(_Case):
    """One real service shared by the class; each test uses its own source ids."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.root = tempfile.mkdtemp(dir="/tmp")
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.env = _env(cls.root, IVIK_V0_LOCK_TIMEOUT="30")
        _write_token(cls.env["IVIK_V0_TOKEN_FILE"])
        cls.addClassCleanup(_stop_service, _start_service(cls.env))
        cls.direct = _Mcp(cls.env)
        cls.addClassCleanup(cls.direct.close)

    def native(self, path: str) -> Dict[str, Any]:
        """GET from the native API, bypassing the adapter."""
        with open(self.env["IVIK_V0_TOKEN_FILE"], encoding="ascii") as handle:
            token = handle.read().strip()
        conn = _UnixHTTPConnection(self.env["IVIK_V0_SOCKET"])
        try:
            conn.request("GET", path, headers={"Authorization": f"Bearer {token}"})
            resp = conn.getresponse()
            body = json.loads(resp.read())
        finally:
            conn.close()
        self.assertEqual(resp.status, 200, body)
        return body

    def texts(self, source_id: str) -> List[str]:
        """Text of every stored revision, oldest first; empty for an unknown source."""
        listed = {s["id"]: s for s in self.native("/v1/sources")["sources"]}
        if source_id not in listed:
            return []
        return [
            self.native(f"/v1/sources/{source_id}?revision={n}")["text"]
            for n in range(1, listed[source_id]["revisions"] + 1)
        ]

    def assertLatest(self, args: Dict[str, Any], revision: int) -> None:
        """The latest revision is ``revision`` and holds exactly the values of ``args``."""
        got = self.direct.call("ivik_source_get", {"id": args["id"]})
        self.assertIs(got["isError"], False)
        body = got["structuredContent"]
        self.assertEqual((body["revision"], body["of"]), (revision, revision))
        for key in ("text", "author", "observed", "effective"):
            self.assertEqual(body[key], args[key])
        self.assertEqual(self.native(f"/v1/sources/{args['id']}"), body)

    def faulty(self, peer_class: Callable[..., _Peer], *args: Any) -> tuple:
        """A peer on its own socket and an adapter that talks to it."""
        path = os.path.join(self.tempdir(), "peer")
        peer = peer_class(path, *args)
        self.addCleanup(peer.close)
        return peer, self.mcp(dict(self.env, IVIK_V0_SOCKET=path))

    def relay(self) -> tuple:
        return self.faulty(_Relay, self.env["IVIK_V0_SOCKET"])

    def test_missing_or_invalid_precondition_changes_nothing(self):
        self.assertPut(
            self.direct.put({"id": "guard", "text": "kept", "expected_revision": 0}), "stored", 1
        )
        for source_id in ("guard-new", "guard"):
            args = {"id": source_id, "text": "stale"}
            with self.subTest(id=source_id, value="omitted"):
                self.assertError(
                    self.direct.put(args), _adapter_error("invalid_request", MISSING, "not_applied")
                )
            for value in (None, True, False, -1, 1.5, 1.0, "0", [], {}):
                with self.subTest(id=source_id, value=value):
                    self.assertError(
                        self.direct.put(dict(args, expected_revision=value)),
                        _adapter_error("invalid_request", BAD_TYPE, "not_applied"),
                    )
        self.assertEqual(self.texts("guard-new"), [])
        self.assertEqual(self.texts("guard"), ["kept"])

    def test_create_revise_and_replay(self):
        self.assertPut(
            self.direct.put({"id": "basic", "text": "one", "expected_revision": 0}), "stored", 1
        )
        second = {"id": "basic", "text": "two", "expected_revision": 1}
        stored = self.assertPut(self.direct.put(second), "stored", 2)
        replay = self.assertPut(self.direct.put(second), "unchanged", 2)
        self.assertEqual(replay["sha256"], stored["sha256"])
        without = {k: v for k, v in second.items() if k != "expected_revision"}
        self.assertError(
            self.direct.put(without), _adapter_error("invalid_request", MISSING, "not_applied")
        )
        self.assertEqual(self.texts("basic"), ["one", "two"])

    def _race(self, source_id: str, base: int) -> None:
        """A's committed put loses its response, B writes next, A replays."""
        for n in range(base):
            self.assertPut(
                self.direct.put(
                    {
                        "id": source_id,
                        "text": f"seed {n + 1}",
                        "observed": "2026-01-01T00:00:00Z",
                        "expected_revision": n,
                    }
                ),
                "stored",
                n + 1,
            )
        writer_a = {
            "id": source_id,
            "text": "from A",
            "author": "alice",
            "observed": "2026-01-02T00:00:00Z",
            "effective": "2026-01-02",
            "expected_revision": base,
        }
        writer_b = {
            "id": source_id,
            "text": "from B",
            "author": "bob",
            "observed": "2026-01-03T00:00:00Z",
            "effective": "2026-02-03",
            "expected_revision": base + 1,
        }
        relay, through_relay = self.relay()
        self.assertError(
            through_relay.put(writer_a), _adapter_error("outcome_unknown", PUT_UNKNOWN, "unknown")
        )
        self.assertEqual(relay.connections, 1)
        self.assertLatest(writer_a, base + 1)  # committed although A was not told

        self.assertPut(self.direct.put(writer_b), "stored", base + 2)
        self.assertError(self.direct.put(writer_a), _conflict(source_id, base + 2))
        self.assertLatest(writer_b, base + 2)
        self.assertEqual(
            self.texts(source_id), [f"seed {n + 1}" for n in range(base)] + ["from A", "from B"]
        )

    def test_creation_race_replay_conflicts(self):
        self._race("race-create", 0)

    def test_update_race_replay_conflicts(self):
        self._race("race-update", 1)

    def test_lost_response_replay_converges(self):
        relay, through_relay = self.relay()
        for base, text in enumerate(("one", "two")):
            args = {"id": "lost-response", "text": text, "expected_revision": base}
            with self.subTest(base=base):
                self.assertError(
                    through_relay.put(args),
                    _adapter_error("outcome_unknown", PUT_UNKNOWN, "unknown"),
                )
                self.assertEqual(relay.connections, base + 1)
                self.assertTrue(relay.responses[base].startswith(b"HTTP/1.1 20"))
                self.assertPut(self.direct.put(args), "unchanged", base + 1)
                self.assertEqual(self.texts("lost-response"), ["one", "two"][: base + 1])

    def test_lost_request_replay_stores_or_conflicts(self):
        peer, through_peer = self.faulty(_Peer, _drop)
        for base in (0, 1):
            for intervening in (False, True):
                source_id = f"lost-request-{base}-{'raced' if intervening else 'alone'}"
                with self.subTest(source_id):
                    before = ["seed"][:base]
                    for text in before:
                        self.assertPut(
                            self.direct.put({"id": source_id, "text": text, "expected_revision": 0}),
                            "stored",
                            1,
                        )
                    args = {"id": source_id, "text": "from A", "expected_revision": base}
                    seen = peer.connections
                    self.assertError(
                        through_peer.put(args),
                        _adapter_error("outcome_unknown", PUT_UNKNOWN, "unknown"),
                    )
                    self.assertEqual(peer.connections, seen + 1)
                    self.assertEqual(self.texts(source_id), before)
                    if intervening:
                        other = {"id": source_id, "text": "from B", "expected_revision": base}
                        self.assertPut(self.direct.put(other), "stored", base + 1)
                        self.assertError(self.direct.put(args), _conflict(source_id, base + 1))
                        self.assertEqual(self.texts(source_id), before + ["from B"])
                    else:
                        self.assertPut(self.direct.put(args), "stored", base + 1)
                        self.assertEqual(self.texts(source_id), before + ["from A"])

    def test_timeout_under_store_lock_replay_converges(self):
        self.assertPut(
            self.direct.put({"id": "locked", "text": "one", "expected_revision": 0}), "stored", 1
        )
        args = {"id": "locked", "text": "two", "expected_revision": 1}
        # test_ac18 in test_v0_mcp_failures.py covers a timeout of 1; a shorter one keeps this quick.
        impatient = self.mcp(dict(self.env, IVIK_MCP_TIMEOUT="0.3"))
        store_fd = os.open(self.env["IVIK_V0_STORE"], os.O_RDONLY)
        try:
            fcntl.flock(store_fd, fcntl.LOCK_EX)
            started = time.monotonic()
            result = impatient.put(args)
            elapsed = time.monotonic() - started
        finally:
            os.close(store_fd)  # also releases the lock
        self.assertError(result, _adapter_error("outcome_unknown", PUT_UNKNOWN, "unknown"))
        self.assertLess(elapsed, 5.0)

        deadline = time.monotonic() + WAIT
        while self.native("/v1/sources/locked")["revision"] != 2:
            self.assertLess(time.monotonic(), deadline, "pending write never finished")
            time.sleep(0.05)
        self.assertPut(self.direct.put(args), "unchanged", 2)
        self.assertEqual(self.texts("locked"), ["one", "two"])


class TestPutAgainstPeers(_Case):
    """No service: a recording peer shows exactly what the adapter sends."""

    def setUp(self) -> None:
        self.env = _env(self.tempdir(), IVIK_MCP_ALLOW_DELETE="1", IVIK_MCP_MAX_RESPONSE="1024")
        _write_token(self.env["IVIK_V0_TOKEN_FILE"])
        self.peer = _Peer(self.env["IVIK_V0_SOCKET"], _drop)
        self.addCleanup(self.peer.close)
        self.session = self.mcp(self.env)

    def test_argument_errors_precede_credentials_and_connection(self):
        base = {"id": "s1", "text": "x"}
        cases = [
            (base, MISSING),
            (dict(base, expected_revision=None), BAD_TYPE),
            (dict(base, expected_revision=True), BAD_TYPE),
            (dict(base, expected_revision=-1), BAD_TYPE),
            ({"id": "../x", "text": "x"}, MISSING),
            ({"id": "../x", "text": "x", "expected_revision": 0}, "invalid source id: ../x"),
            ({"id": "s1"}, "missing argument: text"),
            (dict(base, extra=1), "unknown argument"),
        ]
        for token_present in (True, False):
            if not token_present:
                os.unlink(self.env["IVIK_V0_TOKEN_FILE"])
            for args, message in cases:
                with self.subTest(args=args, token_present=token_present):
                    self.assertError(
                        self.session.put(args),
                        _adapter_error("invalid_request", message, "not_applied"),
                    )
        # A valid call does get as far as the missing token.
        self.assertError(
            self.session.put(dict(base, expected_revision=0)),
            _adapter_error("credentials", "cannot read token file", "not_applied"),
        )
        self.assertEqual(self.peer.connections, 0)

    def test_invalid_responses_are_unknown_after_one_connection(self):
        args = {"id": "s1", "text": "x", "expected_revision": 3}
        responses = {
            "closed": b"",
            "non-json": _http("200 OK", b"not json"),
            "too large": _http("200 OK", json.dumps({"pad": "x" * 2048}).encode("ascii")),
            "error without envelope": _http("500 Internal Server Error", b"{}"),
        }
        for count, (name, response) in enumerate(responses.items(), 1):
            with self.subTest(name):
                self.peer.respond = lambda _request, response=response: response
                self.assertError(
                    self.session.put(args),
                    _adapter_error("outcome_unknown", PUT_UNKNOWN, "unknown"),
                )
                self.assertEqual(self.peer.connections, count)

    def test_delete_keeps_its_message(self):
        self.assertError(
            self.session.call("ivik_source_delete", {"id": "s1"}),
            _adapter_error("outcome_unknown", DELETE_UNKNOWN, "unknown"),
        )
        self.assertEqual(self.peer.connections, 1)

    def test_conflict_is_relayed_without_lookup_or_retry(self):
        body = {"error": {"code": "conflict", "message": "revision conflict: s1 latest 7"}}
        self.peer.respond = lambda _request: _http("409 Conflict", json.dumps(body).encode("ascii"))
        values = {
            "text": "caf\u00e9\n",
            "kind": "document",
            "author": "alice",
            "observed": "2026-01-02T00:00:00Z",
            "effective": "2026-01-01",
        }
        self.session.put(dict(values, id="s1"))
        self.assertEqual(self.peer.connections, 0)

        result = self.session.put(dict(values, id="s1", expected_revision=3))
        self.assertError(result, _conflict("s1", 7))
        self.assertEqual(self.peer.connections, 1)
        head, _, sent = self.peer.requests[0].partition(b"\r\n\r\n")
        self.assertEqual(head.split(b"\r\n")[0], b"PUT /v1/sources/s1 HTTP/1.1")
        self.assertEqual(json.loads(sent), dict(values, expected_revision=3))


class TestInternalError(unittest.TestCase):
    def test_unexpected_exception_uses_the_message_of_its_tool(self):
        server = McpServer(McpConfig(allow_delete=True, timeout=5.0, max_response=1024))
        server.initialized = True

        def boom(_args: Dict[str, Any], _config: McpConfig) -> Dict[str, Any]:
            raise RuntimeError("boom")

        for name, message in (
            ("ivik_source_put", PUT_UNKNOWN),
            ("ivik_source_delete", DELETE_UNKNOWN),
        ):
            with self.subTest(name):
                server.tools[name] = ToolSpec(name, "x", {}, {}, True, boom)
                resp = server.handle_message(
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name}}
                )
                self.assertEqual(
                    resp["result"]["structuredContent"]["error"],
                    _adapter_error("outcome_unknown", message, "unknown"),
                )


if __name__ == "__main__":
    unittest.main()
