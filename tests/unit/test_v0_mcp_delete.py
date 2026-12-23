"""Unit tests for opt-in deletion via ivik_source_delete (AC24-AC26)."""

import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from typing import Any, Callable, Dict, List, Optional, Tuple


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")

DEFAULT_TOOLS = [
    "ivik_health",
    "ivik_source_list",
    "ivik_source_get",
    "ivik_evidence_search",
    "ivik_assess",
    "ivik_source_put",
]


def _clean_env(root: str, **extra: str) -> Dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("IVIK_V0_", "IVIK_MCP_"))
    }
    env.update(
        IVIK_V0_STORE=os.path.join(root, "store"),
        IVIK_V0_SOCKET=os.path.join(root, "socket"),
        IVIK_V0_TOKEN_FILE=os.path.join(root, "token"),
    )
    env.update(extra)
    return env


def _write_token(path: str, value: Optional[str] = None, mode: int = 0o600) -> str:
    token = value if value is not None else secrets.token_hex(32)
    with open(path, "wb") as handle:
        handle.write(token.encode("ascii") + b"\n")
    os.chmod(path, mode)
    return token


def _start_service(env: Dict[str, str]) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, IVIK_PY, "serve"],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    line = proc.stdout.readline()
    if not line.startswith("SERVING "):
        err = proc.stderr.read() if proc.stderr else ""
        proc.terminate()
        proc.wait(timeout=5)
        raise AssertionError(f"serve failed to start: stdout={line!r} stderr={err!r}")
    return proc


def _stop_service(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=10)
    if proc.stdout:
        proc.stdout.close()
    if proc.stderr:
        proc.stderr.close()


class _McpSession:
    """Helper driving a live ``ivik.py mcp`` subprocess over pipes."""

    def __init__(self, env: Dict[str, str]):
        self.proc = subprocess.Popen(
            [sys.executable, IVIK_PY, "mcp"],
            cwd=REPO_ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._next_id = 1

    def request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        msg: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("unexpected EOF from mcp stdout")
        resp = json.loads(line.decode("ascii"))
        assert resp["id"] == req_id
        return resp

    def initialize(self) -> Dict[str, Any]:
        return self.request("initialize", {"protocolVersion": "2025-11-25"})

    def list_tools(self) -> List[Dict[str, Any]]:
        resp = self.request("tools/list")
        assert "result" in resp, resp
        return resp["result"]["tools"]

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params: Dict[str, Any] = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        resp = self.request("tools/call", params)
        assert "result" in resp, resp
        return resp["result"]

    def close(self) -> Tuple[int, str]:
        if self.proc.stdin and not self.proc.stdin.closed:
            self.proc.stdin.close()
        stderr = b""
        if self.proc.stderr:
            stderr = self.proc.stderr.read()
            self.proc.stderr.close()
        if self.proc.stdout:
            self.proc.stdout.close()
        rc = self.proc.wait(timeout=10)
        return rc, stderr.decode("utf-8", errors="replace")


class _FakeUnixPeer:
    """Single-threaded Unix socket peer counting connections and running a handler."""

    def __init__(self, socket_path: str, handler: Callable[[socket.socket], None]):
        self.socket_path = socket_path
        self.handler = handler
        self.connections = 0
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(socket_path)
        os.chmod(socket_path, 0o600)
        self._sock.listen(5)
        self._sock.settimeout(0.1)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.connections += 1
            try:
                self.handler(conn)
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def close(self) -> None:
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=5)


def _read_http_request(conn: socket.socket) -> bytes:
    conn.settimeout(2.0)
    data = bytearray()
    while b"\r\n\r\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


class TestMcpDeleteOptIn(unittest.TestCase):
    """AC24: opt-in gating, listing, annotations, and rejection when disabled."""

    def test_ac24_disabled_when_unset_empty_or_zero(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            base_env = _clean_env(root)
            svc = _start_service(base_env)
            try:
                # Seed a source so we can verify it remains readable.
                seed_session = _McpSession(base_env)
                try:
                    seed_session.initialize()
                    put_res = seed_session.call_tool(
                        "ivik_source_put",
                        {"id": "keep-me", "text": "important content", "expected_revision": 0},
                    )
                    self.assertFalse(put_res["isError"])
                finally:
                    self.assertEqual(seed_session.close(), (0, ""))

                for label, extra in (
                    ("unset", {}),
                    ("empty", {"IVIK_MCP_ALLOW_DELETE": ""}),
                    ("zero", {"IVIK_MCP_ALLOW_DELETE": "0"}),
                ):
                    with self.subTest(allow_delete=label):
                        env = _clean_env(root, **extra)
                        session = _McpSession(env)
                        try:
                            session.initialize()
                            tools = session.list_tools()
                            names = [t["name"] for t in tools]
                            self.assertEqual(names, DEFAULT_TOOLS)
                            self.assertNotIn("ivik_source_delete", names)

                            resp = session.request(
                                "tools/call",
                                {"name": "ivik_source_delete", "arguments": {"id": "keep-me"}},
                            )
                            self.assertIn("error", resp)
                            self.assertEqual(resp["error"]["code"], -32602)
                            self.assertEqual(resp["error"]["message"], "Unknown tool")

                            get_res = session.call_tool("ivik_source_get", {"id": "keep-me"})
                            self.assertFalse(get_res["isError"])
                            self.assertEqual(get_res["structuredContent"]["text"], "important content")
                        finally:
                            self.assertEqual(session.close(), (0, ""))
            finally:
                _stop_service(svc)

    def test_ac24_enabled_lists_seventh_tool_with_schema_and_annotations(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_ALLOW_DELETE="1")
            session = _McpSession(env)
            try:
                session.initialize()
                tools = session.list_tools()
                names = [t["name"] for t in tools]
                self.assertEqual(names, DEFAULT_TOOLS + ["ivik_source_delete"])

                delete_tool = tools[-1]
                self.assertEqual(delete_tool["name"], "ivik_source_delete")
                self.assertTrue(delete_tool["description"])
                self.assertNotIn("outputSchema", delete_tool)

                schema = delete_tool["inputSchema"]
                self.assertEqual(schema["type"], "object")
                self.assertEqual(set(schema["properties"].keys()), {"id", "observed"})
                self.assertEqual(schema["properties"]["id"]["type"], "string")
                self.assertEqual(schema["properties"]["observed"]["type"], "string")
                self.assertEqual(schema["required"], ["id"])
                self.assertIs(schema["additionalProperties"], False)

                self.assertEqual(
                    delete_tool["annotations"],
                    {
                        "readOnlyHint": False,
                        "destructiveHint": True,
                        "idempotentHint": True,
                        "openWorldHint": False,
                    },
                )
            finally:
                self.assertEqual(session.close(), (0, ""))


class TestMcpDeleteLifecycle(unittest.TestCase):
    """AC25: delete semantics, idempotency, unknown id, and post-delete visibility."""

    def test_ac25_delete_idempotency_and_post_delete_behavior(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_ALLOW_DELETE="1")
            svc = _start_service(env)
            try:
                session = _McpSession(env)
                try:
                    session.initialize()

                    # Create two revisions of doc-del and one of doc-other.
                    r1 = session.call_tool(
                        "ivik_source_put",
                        {
                            "id": "doc-del",
                            "text": "unique deletion marker alpha",
                            "observed": "2026-01-01T00:00:00Z",
                            "expected_revision": 0,
                        },
                    )
                    self.assertFalse(r1["isError"])
                    r2 = session.call_tool(
                        "ivik_source_put",
                        {
                            "id": "doc-del",
                            "text": "unique deletion marker beta",
                            "observed": "2026-01-02T00:00:00Z",
                            "expected_revision": 1,
                        },
                    )
                    self.assertFalse(r2["isError"])
                    r_other = session.call_tool(
                        "ivik_source_put",
                        {
                            "id": "doc-other",
                            "text": "unrelated surviving source",
                            "expected_revision": 0,
                        },
                    )
                    self.assertFalse(r_other["isError"])

                    # First delete -> deleted with revision count 2.
                    d1 = session.call_tool(
                        "ivik_source_delete",
                        {"id": "doc-del", "observed": "2026-01-03T00:00:00Z"},
                    )
                    self.assertFalse(d1["isError"])
                    self.assertEqual(
                        d1["structuredContent"],
                        {"result": "deleted", "id": "doc-del", "revisions": 2},
                    )
                    self.assertEqual(
                        json.loads(d1["content"][0]["text"]),
                        d1["structuredContent"],
                    )

                    # Repeat delete -> already_deleted.
                    d2 = session.call_tool("ivik_source_delete", {"id": "doc-del"})
                    self.assertFalse(d2["isError"])
                    self.assertEqual(
                        d2["structuredContent"],
                        {"result": "already_deleted", "id": "doc-del", "revisions": 2},
                    )

                    # Unknown id -> not_found (404), mutation_outcome not_applied.
                    d_missing = session.call_tool("ivik_source_delete", {"id": "no-such-source"})
                    self.assertTrue(d_missing["isError"])
                    err = d_missing["structuredContent"]["error"]
                    self.assertEqual(err["code"], "not_found")
                    self.assertEqual(err["origin"], "service")
                    self.assertEqual(err["http_status"], 404)
                    self.assertEqual(err["mutation_outcome"], "not_applied")

                    # Post-delete get -> deleted (410).
                    g = session.call_tool("ivik_source_get", {"id": "doc-del"})
                    self.assertTrue(g["isError"])
                    self.assertEqual(g["structuredContent"]["error"]["code"], "deleted")
                    self.assertEqual(g["structuredContent"]["error"]["http_status"], 410)
                    self.assertEqual(g["structuredContent"]["error"]["origin"], "service")

                    # Post-delete put -> deleted (410), mutation_outcome not_applied.
                    p = session.call_tool(
                        "ivik_source_put",
                        {"id": "doc-del", "text": "cannot resurrect", "expected_revision": 2},
                    )
                    self.assertTrue(p["isError"])
                    self.assertEqual(p["structuredContent"]["error"]["code"], "deleted")
                    self.assertEqual(p["structuredContent"]["error"]["http_status"], 410)
                    self.assertEqual(p["structuredContent"]["error"]["origin"], "service")
                    self.assertEqual(p["structuredContent"]["error"]["mutation_outcome"], "not_applied")

                    # Evidence search has no hit from deleted source.
                    ev = session.call_tool(
                        "ivik_evidence_search",
                        {"query": "unique deletion marker"},
                    )
                    self.assertFalse(ev["isError"])
                    self.assertEqual(ev["structuredContent"]["status"], "unassessed")
                    self.assertEqual(ev["structuredContent"]["hits"], [])

                    # Source list shows doc-del with status deleted.
                    lst = session.call_tool("ivik_source_list", {})
                    self.assertFalse(lst["isError"])
                    by_id = {item["id"]: item for item in lst["structuredContent"]["sources"]}
                    self.assertEqual(by_id["doc-del"]["status"], "deleted")
                    self.assertEqual(by_id["doc-other"]["status"], "active")
                finally:
                    self.assertEqual(session.close(), (0, ""))
            finally:
                _stop_service(svc)


class TestMcpDeleteFailures(unittest.TestCase):
    """AC26: ambiguous delete failures and native incomplete error relay."""

    def test_ac26_peer_close_returns_outcome_unknown_after_one_connection(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_ALLOW_DELETE="1")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            seen_requests: List[bytes] = []

            def close_immediately(conn: socket.socket) -> None:
                seen_requests.append(_read_http_request(conn))

            peer = _FakeUnixPeer(env["IVIK_V0_SOCKET"], close_immediately)
            try:
                session = _McpSession(env)
                try:
                    session.initialize()
                    res = session.call_tool("ivik_source_delete", {"id": "doc-x"})
                    self.assertTrue(res["isError"])
                    err = res["structuredContent"]["error"]
                    self.assertEqual(err["code"], "outcome_unknown")
                    self.assertEqual(err["origin"], "adapter")
                    self.assertIsNone(err["http_status"])
                    self.assertEqual(err["mutation_outcome"], "unknown")
                    self.assertEqual(peer.connections, 1)
                    self.assertEqual(len(seen_requests), 1)
                    self.assertTrue(seen_requests[0].startswith(b"DELETE /v1/sources/doc-x HTTP/1.1"))
                finally:
                    self.assertEqual(session.close(), (0, ""))
            finally:
                peer.close()

    def test_ac26_native_500_incomplete_relayed_with_unknown_outcome(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_ALLOW_DELETE="1")
            _write_token(env["IVIK_V0_TOKEN_FILE"])

            def respond_incomplete(conn: socket.socket) -> None:
                _read_http_request(conn)
                body = json.dumps(
                    {"error": {"code": "incomplete", "message": "deletion incomplete: doc-y"}}
                ).encode("utf-8")
                header = (
                    "HTTP/1.1 500 Internal Server Error\r\n"
                    "Content-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode("latin-1")
                conn.sendall(header + body)

            peer = _FakeUnixPeer(env["IVIK_V0_SOCKET"], respond_incomplete)
            try:
                session = _McpSession(env)
                try:
                    session.initialize()
                    res = session.call_tool("ivik_source_delete", {"id": "doc-y"})
                    self.assertTrue(res["isError"])
                    err = res["structuredContent"]["error"]
                    self.assertEqual(err["code"], "incomplete")
                    self.assertEqual(err["message"], "deletion incomplete: doc-y")
                    self.assertEqual(err["origin"], "service")
                    self.assertEqual(err["http_status"], 500)
                    self.assertEqual(err["mutation_outcome"], "unknown")
                    self.assertEqual(peer.connections, 1)
                finally:
                    self.assertEqual(session.close(), (0, ""))
            finally:
                peer.close()

    def test_delete_argument_and_credential_errors_report_not_applied(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_ALLOW_DELETE="1")
            session = _McpSession(env)
            try:
                session.initialize()

                # Invalid id before connecting.
                bad_id = session.call_tool("ivik_source_delete", {"id": "../bad"})
                self.assertTrue(bad_id["isError"])
                err = bad_id["structuredContent"]["error"]
                self.assertEqual(err["code"], "invalid_request")
                self.assertEqual(err["message"], "invalid source id: ../bad")
                self.assertEqual(err["origin"], "adapter")
                self.assertIsNone(err["http_status"])
                self.assertEqual(err["mutation_outcome"], "not_applied")

                # Missing token file before connecting.
                no_tok = session.call_tool("ivik_source_delete", {"id": "doc-z"})
                self.assertTrue(no_tok["isError"])
                err = no_tok["structuredContent"]["error"]
                self.assertEqual(err["code"], "credentials")
                self.assertEqual(err["message"], "cannot read token file")
                self.assertEqual(err["origin"], "adapter")
                self.assertIsNone(err["http_status"])
                self.assertEqual(err["mutation_outcome"], "not_applied")
            finally:
                self.assertEqual(session.close(), (0, ""))


if __name__ == "__main__":
    unittest.main()
