"""Unit tests for IVIK V0 MCP failure mapping, bounds, and isolation (AC14-AC23)."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import unittest

from ivik.v0.mcp import McpConfig, McpServer, ToolSpec
from ivik.v0.mcp_client import AdapterFailure, read_checked_token


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")
PUT_OUTCOME_UNKNOWN = (
    "outcome unknown: the change may have been applied; an identical retry with the same "
    "expected_revision cannot append over a newer revision; if it conflicts, inspect and "
    "reconcile the current source before deciding on a new write"
)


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
        self.raw_stdout_lines: List[bytes] = []

    def send_raw(self, data: bytes) -> Dict[str, Any]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(data)
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("unexpected EOF from mcp stdout")
        self.raw_stdout_lines.append(line)
        return json.loads(line.decode("ascii"))

    def request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        msg: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        resp = self.send_raw((json.dumps(msg) + "\n").encode("utf-8"))
        assert resp["id"] == req_id, f"mismatched id: expected {req_id}, got {resp}"
        return resp

    def initialize(self) -> Dict[str, Any]:
        resp = self.request("initialize", {"protocolVersion": "2025-11-25"})
        assert "result" in resp
        return resp["result"]

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params: Dict[str, Any] = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        resp = self.request("tools/call", params)
        assert "result" in resp, f"unexpected JSON-RPC error: {resp}"
        return resp["result"]

    def close(self) -> Tuple[int, bytes]:
        if self.proc.stdin:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        code = self.proc.wait(timeout=10)
        stderr = self.proc.stderr.read() if self.proc.stderr else b""
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream:
                stream.close()
        return code, stderr


class _FakeUnixPeer:
    """Small threaded Unix-socket peer for simulating transport and protocol faults."""

    def __init__(self, sock_path: str, handler: Callable[[socket.socket], None]):
        self.sock_path = sock_path
        self.handler = handler
        self.connections = 0
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(sock_path)
        self._sock.listen(8)
        self._sock.settimeout(0.1)
        self._threads: List[threading.Thread] = []
        self._accept_thread = threading.Thread(target=self._serve, daemon=True)
        self._accept_thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.connections += 1
            t = threading.Thread(target=self._run_conn, args=(conn,), daemon=True)
            self._threads.append(t)
            t.start()

    def _run_conn(self, conn: socket.socket) -> None:
        try:
            self.handler(conn)
        except OSError:
            pass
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
        self._accept_thread.join(timeout=2)
        for t in self._threads:
            t.join(timeout=2)


def _read_http_request(conn: socket.socket) -> bytes:
    """Read an HTTP request (headers + Content-Length body) from a fake peer connection."""
    conn.settimeout(5.0)
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            return bytes(buf)
        buf.extend(chunk)
    head_end = buf.index(b"\r\n\r\n")
    headers = buf[:head_end].decode("latin-1")
    content_length = 0
    for line in headers.split("\r\n")[1:]:
        if line.lower().startswith("content-length:"):
            content_length = int(line.split(":", 1)[1].strip())
    need = head_end + 4 + content_length
    while len(buf) < need:
        chunk = conn.recv(min(65536, need - len(buf)))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _snapshot_store_files(store_dir: Path) -> Dict[str, bytes]:
    """Return relative-path -> raw bytes for ledger.jsonl and all files under sources/."""
    snap: Dict[str, bytes] = {}
    ledger = store_dir / "ledger.jsonl"
    if ledger.is_file():
        snap["ledger.jsonl"] = ledger.read_bytes()
    sources = store_dir / "sources"
    if sources.is_dir():
        for path in sorted(sources.rglob("*")):
            if path.is_file():
                snap[str(path.relative_to(store_dir))] = path.read_bytes()
    return snap


class TestMcpFailures(unittest.TestCase):
    def test_ac14_strict_argument_checking(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # Extra forbidden/unknown arguments on read and mutation tools
                for extra in ("socket", "token", "token_file", "path", "url", "store"):
                    with self.subTest(extra=extra):
                        r_read = mcp.call_tool("ivik_source_list", {extra: "/tmp/evil"})
                        self.assertTrue(r_read["isError"])
                        self.assertEqual(
                            r_read["structuredContent"]["error"],
                            {
                                "code": "invalid_request",
                                "message": "unknown argument",
                                "origin": "adapter",
                                "http_status": None,
                            },
                        )
                        r_put = mcp.call_tool(
                            "ivik_source_put",
                            {"id": "s1", "text": "hello", extra: "/tmp/evil"},
                        )
                        self.assertTrue(r_put["isError"])
                        self.assertEqual(
                            r_put["structuredContent"]["error"],
                            {
                                "code": "invalid_request",
                                "message": "unknown argument",
                                "origin": "adapter",
                                "http_status": None,
                                "mutation_outcome": "not_applied",
                            },
                        )

                # Confirm nothing was stored
                listed = mcp.call_tool("ivik_source_list", {})
                self.assertFalse(listed["isError"])
                self.assertEqual(listed["structuredContent"]["sources"], [])

                # Missing required arguments
                missing_cases = [
                    ("ivik_source_get", {}, "missing argument: id", False),
                    ("ivik_evidence_search", {}, "missing argument: query", False),
                    ("ivik_assess", {"subject": "a", "relation": "b"}, "missing argument: bundle", False),
                    ("ivik_assess", {"bundle": {}, "relation": "b"}, "missing argument: subject", False),
                    ("ivik_assess", {"bundle": {}, "subject": "a"}, "missing argument: relation", False),
                    ("ivik_source_put", {"text": "hi"}, "missing argument: id", True),
                    ("ivik_source_put", {"id": "s1"}, "missing argument: text", True),
                    # Missing takes precedence over invalid source id / wrong type
                    ("ivik_source_put", {"id": "bad/id"}, "missing argument: text", True),
                    ("ivik_source_put", {"id": 123}, "missing argument: text", True),
                ]
                for tool, args, msg, is_mut in missing_cases:
                    with self.subTest(tool=tool, args=args):
                        res = mcp.call_tool(tool, args)
                        self.assertTrue(res["isError"])
                        err = res["structuredContent"]["error"]
                        self.assertEqual(err["code"], "invalid_request")
                        self.assertEqual(err["origin"], "adapter")
                        self.assertIsNone(err["http_status"])
                        self.assertEqual(err["message"], msg)
                        if is_mut:
                            self.assertEqual(err["mutation_outcome"], "not_applied")
                        else:
                            self.assertNotIn("mutation_outcome", err)

                # Wrongly typed arguments (null and booleans are not strings or integers)
                type_cases = [
                    ("ivik_source_get", {"id": None}, "argument id must be a string", False),
                    ("ivik_source_get", {"id": True}, "argument id must be a string", False),
                    ("ivik_source_get", {"id": "s1", "revision": True}, "argument revision must be an integer", False),
                    ("ivik_source_get", {"id": "s1", "revision": None}, "argument revision must be an integer", False),
                    ("ivik_source_get", {"id": "s1", "revision": 1.5}, "argument revision must be an integer", False),
                    ("ivik_source_get", {"id": "s1", "as_of": 123}, "argument as_of must be a string", False),
                    ("ivik_evidence_search", {"query": 42}, "argument query must be a string", False),
                    ("ivik_evidence_search", {"query": "x", "limit": False}, "argument limit must be an integer", False),
                    ("ivik_evidence_search", {"query": "x", "budget": "10"}, "argument budget must be an integer", False),
                    ("ivik_assess", {"bundle": [], "subject": "a", "relation": "b"}, "argument bundle must be an object", False),
                    ("ivik_assess", {"bundle": None, "subject": "a", "relation": "b"}, "argument bundle must be an object", False),
                    ("ivik_source_put", {"id": "s1", "text": "x", "expected_revision": -1}, "argument expected_revision must be an integer >= 0", True),
                    ("ivik_source_put", {"id": "s1", "text": "x", "expected_revision": False}, "argument expected_revision must be an integer >= 0", True),
                    ("ivik_source_put", {"id": "s1", "text": "x", "expected_revision": None}, "argument expected_revision must be an integer >= 0", True),
                    # Type check takes precedence over source id check
                    ("ivik_source_put", {"id": "bad/id", "text": 123, "expected_revision": 0}, "argument text must be a string", True),
                ]
                for tool, args, msg, is_mut in type_cases:
                    with self.subTest(tool=tool, args=args):
                        res = mcp.call_tool(tool, args)
                        self.assertTrue(res["isError"])
                        err = res["structuredContent"]["error"]
                        self.assertEqual(err["code"], "invalid_request")
                        self.assertEqual(err["origin"], "adapter")
                        self.assertIsNone(err["http_status"])
                        self.assertEqual(err["message"], msg)
                        if is_mut:
                            self.assertEqual(err["mutation_outcome"], "not_applied")

                # Invalid source ids
                for bad_id in ("../x", "a/b", "a?revision=1", "", "Upper", "a" * 65, "a\n"):
                    with self.subTest(bad_id=bad_id):
                        r_get = mcp.call_tool("ivik_source_get", {"id": bad_id})
                        self.assertTrue(r_get["isError"])
                        self.assertEqual(
                            r_get["structuredContent"]["error"],
                            {
                                "code": "invalid_request",
                                "message": f"invalid source id: {bad_id}",
                                "origin": "adapter",
                                "http_status": None,
                            },
                        )
                        r_put = mcp.call_tool("ivik_source_put", {"id": bad_id, "text": "x", "expected_revision": 0})
                        self.assertTrue(r_put["isError"])
                        self.assertEqual(
                            r_put["structuredContent"]["error"],
                            {
                                "code": "invalid_request",
                                "message": f"invalid source id: {bad_id}",
                                "origin": "adapter",
                                "http_status": None,
                                "mutation_outcome": "not_applied",
                            },
                        )

                # Unpaired surrogate -> invalid_request before sending
                raw_surrogate = (
                    b'{"jsonrpc":"2.0","id":9001,"method":"tools/call","params":'
                    b'{"name":"ivik_source_put","arguments":{"id":"s1","text":"bad\\ud800text","expected_revision":0}}}\n'
                )
                resp_sur = mcp.send_raw(raw_surrogate)["result"]
                self.assertTrue(resp_sur["isError"])
                self.assertEqual(
                    resp_sur["structuredContent"]["error"],
                    {
                        "code": "invalid_request",
                        "message": "arguments must be valid Unicode text",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                # Still nothing stored
                listed2 = mcp.call_tool("ivik_source_list", {})
                self.assertEqual(listed2["structuredContent"]["sources"], [])
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac15_credential_failures_and_recovery(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            tok_path = env["IVIK_V0_TOKEN_FILE"]
            good_token = _write_token(tok_path, mode=0o600)
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # 1. Absent token file -> credentials 'cannot read token file'
                os.unlink(tok_path)
                r_absent_read = mcp.call_tool("ivik_source_list", {})
                self.assertTrue(r_absent_read["isError"])
                self.assertEqual(
                    r_absent_read["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "cannot read token file",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                r_absent_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "v1", "expected_revision": 0})
                self.assertTrue(r_absent_put["isError"])
                self.assertEqual(
                    r_absent_put["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "cannot read token file",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                # 2. Mode 0644 -> credentials 'insecure token file'
                _write_token(tok_path, value=good_token, mode=0o644)
                r_mode_read = mcp.call_tool("ivik_source_list", {})
                self.assertEqual(
                    r_mode_read["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "insecure token file",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                r_mode_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "v1", "expected_revision": 0})
                self.assertEqual(
                    r_mode_put["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "insecure token file",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                # 3. Short token (< 32 chars) -> credentials 'insecure token file'
                _write_token(tok_path, value="short_token", mode=0o600)
                r_short_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "v1", "expected_revision": 0})
                self.assertEqual(
                    r_short_put["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "insecure token file",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                # 4. Well-formed wrong token -> unauthorized, origin service, http_status 401
                wrong_token = secrets.token_hex(32)
                _write_token(tok_path, value=wrong_token, mode=0o600)
                r_wrong_read = mcp.call_tool("ivik_source_list", {})
                self.assertEqual(
                    r_wrong_read["structuredContent"]["error"],
                    {
                        "code": "unauthorized",
                        "message": "unauthorized",
                        "origin": "service",
                        "http_status": 401,
                    },
                )
                r_wrong_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "v1", "expected_revision": 0})
                self.assertEqual(
                    r_wrong_put["structuredContent"]["error"],
                    {
                        "code": "unauthorized",
                        "message": "unauthorized",
                        "origin": "service",
                        "http_status": 401,
                        "mutation_outcome": "not_applied",
                    },
                )

                # 5. Restore right token -> same process succeeds and confirms nothing was stored
                _write_token(tok_path, value=good_token, mode=0o600)
                r_list = mcp.call_tool("ivik_source_list", {})
                self.assertFalse(r_list["isError"])
                self.assertEqual(r_list["structuredContent"]["sources"], [])

                r_ok = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "v1", "expected_revision": 0})
                self.assertFalse(r_ok["isError"])
                self.assertEqual(r_ok["structuredContent"]["result"], "stored")
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac16_corrupted_revision_and_busy_lock(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_V0_LOCK_TIMEOUT="0.2")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                r_put = mcp.call_tool("ivik_source_put", {"id": "doc1", "text": "original", "expected_revision": 0})
                self.assertFalse(r_put["isError"])

                # 1. Busy while store lock is held longer than IVIK_V0_LOCK_TIMEOUT
                store_fd = os.open(env["IVIK_V0_STORE"], os.O_RDONLY)
                try:
                    fcntl.flock(store_fd, fcntl.LOCK_EX)
                    r_busy = mcp.call_tool(
                        "ivik_source_put",
                        {"id": "doc1", "text": "blocked", "expected_revision": 1},
                    )
                finally:
                    fcntl.flock(store_fd, fcntl.LOCK_UN)
                    os.close(store_fd)

                self.assertTrue(r_busy["isError"])
                err_busy = r_busy["structuredContent"]["error"]
                self.assertEqual(err_busy["code"], "busy")
                self.assertEqual(err_busy["origin"], "service")
                self.assertEqual(err_busy["http_status"], 503)
                self.assertEqual(err_busy["mutation_outcome"], "not_applied")

                # 2. Corrupt revision 1 file -> ivik_source_get and ivik_assess return corrupt/500
                rev_file = Path(env["IVIK_V0_STORE"]) / "sources" / "doc1" / "1.txt"
                rev_file.write_bytes(b"tampered content")

                r_get = mcp.call_tool("ivik_source_get", {"id": "doc1"})
                self.assertTrue(r_get["isError"])
                self.assertEqual(
                    r_get["structuredContent"]["error"],
                    {
                        "code": "corrupt",
                        "message": "source corrupted: doc1 revision 1",
                        "origin": "service",
                        "http_status": 500,
                    },
                )

                r_assess = mcp.call_tool(
                    "ivik_assess",
                    {
                        "bundle": {
                            "scope": {"subjects": ["x"], "relations": ["y"]},
                            "coverage": {"complete": True, "missing": []},
                            "records": [
                                {
                                    "id": "r1",
                                    "subject": "x",
                                    "relation": "y",
                                    "value": "v",
                                    "modality": "assertion",
                                    "source": "doc1",
                                    "revision": 1,
                                }
                            ],
                        },
                        "subject": "x",
                        "relation": "y",
                    },
                )
                self.assertTrue(r_assess["isError"])
                self.assertEqual(
                    r_assess["structuredContent"]["error"],
                    {
                        "code": "corrupt",
                        "message": "source corrupted: doc1 revision 1",
                        "origin": "service",
                        "http_status": 500,
                    },
                )
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac17_close_early_and_500_unknown(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])

            # Peer 1: reads request and closes without sending a complete response
            def close_early(conn: socket.socket) -> None:
                _read_http_request(conn)
                # Close immediately with no response bytes

            peer1 = _FakeUnixPeer(env["IVIK_V0_SOCKET"], close_early)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                r_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "hello", "expected_revision": 0})
                self.assertTrue(r_put["isError"])
                self.assertEqual(
                    r_put["structuredContent"]["error"],
                    {
                        "code": "outcome_unknown",
                        "message": PUT_OUTCOME_UNKNOWN,
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "unknown",
                    },
                )
                self.assertEqual(peer1.connections, 1)

                r_list = mcp.call_tool("ivik_source_list", {})
                self.assertTrue(r_list["isError"])
                self.assertEqual(
                    r_list["structuredContent"]["error"],
                    {
                        "code": "unavailable",
                        "message": "no complete response from service",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                self.assertEqual(peer1.connections, 2)
            finally:
                peer1.close()
                if os.path.exists(env["IVIK_V0_SOCKET"]):
                    os.unlink(env["IVIK_V0_SOCKET"])

            # Peer 2: returns 500 with code 'unknown'
            def return_500_unknown(conn: socket.socket) -> None:
                _read_http_request(conn)
                body = json.dumps({"error": {"code": "unknown", "message": "unexpected fault"}}).encode("utf-8")
                resp = (
                    f"HTTP/1.1 500 Internal Server Error\r\n"
                    f"Content-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\n\r\n"
                ).encode("ascii") + body
                conn.sendall(resp)

            peer2 = _FakeUnixPeer(env["IVIK_V0_SOCKET"], return_500_unknown)
            try:
                r_500 = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "hello", "expected_revision": 0})
                self.assertTrue(r_500["isError"])
                self.assertEqual(
                    r_500["structuredContent"]["error"],
                    {
                        "code": "unknown",
                        "message": "unexpected fault",
                        "origin": "service",
                        "http_status": 500,
                        "mutation_outcome": "unknown",
                    },
                )
                self.assertEqual(peer2.connections, 1)
            finally:
                code, stderr = mcp.close()
                peer2.close()
                self.assertEqual((code, stderr), (0, b""))

    def test_ac18_timeout_during_locked_put_and_idempotent_retry(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            svc_env = _clean_env(root, IVIK_V0_LOCK_TIMEOUT="30")
            mcp_env = _clean_env(root, IVIK_MCP_TIMEOUT="1")
            _write_token(svc_env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(svc_env)
            mcp = _McpSession(mcp_env)
            try:
                mcp.initialize()
                # Create store directory by putting initial source
                r_init = mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "s1",
                        "text": "v1",
                        "observed": "2026-01-01T00:00:00Z",
                        "expected_revision": 0,
                    },
                )
                self.assertFalse(r_init["isError"])

                put_args = {
                    "id": "s1",
                    "text": "v2-after-lock",
                    "author": "alice",
                    "observed": "2026-03-01T00:00:00Z",
                    "expected_revision": 1,
                }
                store_fd = os.open(svc_env["IVIK_V0_STORE"], os.O_RDONLY)
                try:
                    fcntl.flock(store_fd, fcntl.LOCK_EX)
                    t0 = time.monotonic()
                    r_timeout = mcp.call_tool("ivik_source_put", put_args)
                    elapsed = time.monotonic() - t0
                finally:
                    fcntl.flock(store_fd, fcntl.LOCK_UN)
                    os.close(store_fd)

                self.assertLess(elapsed, 5.0)
                self.assertTrue(r_timeout["isError"])
                self.assertEqual(
                    r_timeout["structuredContent"]["error"],
                    {
                        "code": "outcome_unknown",
                        "message": PUT_OUTCOME_UNKNOWN,
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "unknown",
                    },
                )

                # Wait briefly for serve to finish applying the queued write after lock release
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    got = mcp.call_tool("ivik_source_get", {"id": "s1"})
                    if not got["isError"] and got["structuredContent"]["revision"] == 2:
                        break
                    time.sleep(0.05)

                # Repeating the call with identical arguments returns 'unchanged'
                r_retry = mcp.call_tool("ivik_source_put", put_args)
                self.assertFalse(r_retry["isError"])
                self.assertEqual(r_retry["structuredContent"]["result"], "unchanged")
                self.assertEqual(r_retry["structuredContent"]["revision"], 2)

                # Confirm source has exactly one new revision (revision 2)
                got_final = mcp.call_tool("ivik_source_get", {"id": "s1"})
                self.assertFalse(got_final["isError"])
                self.assertEqual(got_final["structuredContent"]["revision"], 2)
                self.assertEqual(got_final["structuredContent"]["text"], "v2-after-lock")
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac19_timeout_silent_and_dripping_peers(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_TIMEOUT="1")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            stop_peers = threading.Event()

            # Peer 1: never answers
            def silent_peer(conn: socket.socket) -> None:
                _read_http_request(conn)
                stop_peers.wait(timeout=10)

            peer1 = _FakeUnixPeer(env["IVIK_V0_SOCKET"], silent_peer)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                t0 = time.monotonic()
                r_silent = mcp.call_tool("ivik_source_list", {})
                elapsed = time.monotonic() - t0
                self.assertLess(elapsed, 5.0)
                self.assertTrue(r_silent["isError"])
                self.assertEqual(
                    r_silent["structuredContent"]["error"],
                    {
                        "code": "timeout",
                        "message": "no response within the time limit",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                ping = mcp.request("ping")
                self.assertEqual(ping["result"], {})
            finally:
                stop_peers.set()
                peer1.close()
                if os.path.exists(env["IVIK_V0_SOCKET"]):
                    os.unlink(env["IVIK_V0_SOCKET"])

            # Peer 2: drips 1 byte every 0.1s (exceeds monotonic 1s deadline even though each recv succeeds)
            stop_drip = threading.Event()

            def drip_peer(conn: socket.socket) -> None:
                _read_http_request(conn)
                payload = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 500\r\n\r\n" + (b" " * 500)
                for byte in payload:
                    if stop_drip.is_set():
                        break
                    try:
                        conn.sendall(bytes([byte]))
                    except OSError:
                        break
                    time.sleep(0.1)

            peer2 = _FakeUnixPeer(env["IVIK_V0_SOCKET"], drip_peer)
            try:
                t0 = time.monotonic()
                r_drip = mcp.call_tool("ivik_source_list", {})
                elapsed = time.monotonic() - t0
                self.assertLess(elapsed, 5.0)
                self.assertTrue(r_drip["isError"])
                self.assertEqual(
                    r_drip["structuredContent"]["error"],
                    {
                        "code": "timeout",
                        "message": "no response within the time limit",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                ping = mcp.request("ping")
                self.assertEqual(ping["result"], {})
            finally:
                stop_drip.set()
                code, stderr = mcp.close()
                peer2.close()
                self.assertEqual((code, stderr), (0, b""))

    def test_ac20_max_response_and_non_json_200(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root, IVIK_MCP_MAX_RESPONSE="1024")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                secret_marker = "UNIQUE_LARGE_SOURCE_MARKER_"
                big_text = (secret_marker + ("x" * 100)) * 45  # > 5000 chars
                self.assertGreater(len(big_text), 5000)

                r_put_big = mcp.call_tool("ivik_source_put", {"id": "big", "text": big_text, "expected_revision": 0})
                self.assertFalse(r_put_big["isError"])
                r_put_small = mcp.call_tool("ivik_source_put", {"id": "small", "text": "short ok", "expected_revision": 0})
                self.assertFalse(r_put_small["isError"])

                # Large source exceeds IVIK_MCP_MAX_RESPONSE=1024 -> response_too_large, none of source text
                r_get_big = mcp.call_tool("ivik_source_get", {"id": "big"})
                self.assertTrue(r_get_big["isError"])
                self.assertEqual(
                    r_get_big["structuredContent"]["error"],
                    {
                        "code": "response_too_large",
                        "message": "response exceeds IVIK_MCP_MAX_RESPONSE",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )
                self.assertNotIn(secret_marker, json.dumps(r_get_big))

                # Short source returned whole
                r_get_small = mcp.call_tool("ivik_source_get", {"id": "small"})
                self.assertFalse(r_get_small["isError"])
                self.assertEqual(r_get_small["structuredContent"]["text"], "short ok")
            finally:
                _stop_service(svc)
                if os.path.exists(env["IVIK_V0_SOCKET"]):
                    os.unlink(env["IVIK_V0_SOCKET"])

            # Non-JSON 200 peer -> bad_response for list, outcome_unknown for put
            def non_json_peer(conn: socket.socket) -> None:
                _read_http_request(conn)
                body = b"<html>not json</html>"
                resp = (
                    f"HTTP/1.1 200 OK\r\n"
                    f"Content-Type: text/html\r\n"
                    f"Content-Length: {len(body)}\r\n\r\n"
                ).encode("ascii") + body
                conn.sendall(resp)

            peer = _FakeUnixPeer(env["IVIK_V0_SOCKET"], non_json_peer)
            try:
                r_list = mcp.call_tool("ivik_source_list", {})
                self.assertTrue(r_list["isError"])
                self.assertEqual(
                    r_list["structuredContent"]["error"],
                    {
                        "code": "bad_response",
                        "message": "invalid response from service",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )

                r_put = mcp.call_tool("ivik_source_put", {"id": "s1", "text": "hi", "expected_revision": 0})
                self.assertTrue(r_put["isError"])
                self.assertEqual(
                    r_put["structuredContent"]["error"],
                    {
                        "code": "outcome_unknown",
                        "message": PUT_OUTCOME_UNKNOWN,
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "unknown",
                    },
                )
            finally:
                code, stderr = mcp.close()
                peer.close()
                self.assertEqual((code, stderr), (0, b""))

    def test_ac21_oversized_line_and_413_too_large(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            # Small IVIK_V0_MAX_BODY so a 300 KiB put triggers early 413 while exceeding socket buffer
            env = _clean_env(root, IVIK_V0_MAX_BODY="1024")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # 1. Input line over 8388608 bytes -> -32600 with id null, next request succeeds
                oversized = b'{"jsonrpc":"2.0","id":7,"method":"ping","pad":"' + (b"x" * 8388608) + b'"}\n'
                r_over = mcp.send_raw(oversized)
                self.assertIsNone(r_over["id"])
                self.assertEqual(r_over["error"]["code"], -32600)

                r_ping = mcp.request("ping")
                self.assertEqual(r_ping["result"], {})

                # 2. Put exceeding IVIK_V0_MAX_BODY (and > socket buffer) -> too_large, 413, not_applied
                big_text = "A" * 300000
                r_413 = mcp.call_tool("ivik_source_put", {"id": "huge", "text": big_text, "expected_revision": 0})
                self.assertTrue(r_413["isError"])
                err_413 = r_413["structuredContent"]["error"]
                self.assertEqual(err_413["code"], "too_large")
                self.assertEqual(err_413["origin"], "service")
                self.assertEqual(err_413["http_status"], 413)
                self.assertEqual(err_413["mutation_outcome"], "not_applied")

                # Confirm nothing was stored
                r_list = mcp.call_tool("ivik_source_list", {})
                self.assertFalse(r_list["isError"])
                self.assertEqual(r_list["structuredContent"]["sources"], [])
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac22_isolation_no_leaks_and_no_files_or_listeners(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            svc_store = os.path.join(root, "real_store")
            mcp_absent_store = os.path.join(root, "absent_mcp_store")
            sock_path = os.path.join(root, "socket")
            tok_path = os.path.join(root, "token")
            token = _write_token(tok_path, mode=0o600)

            svc_env = _clean_env(root, IVIK_V0_STORE=svc_store, IVIK_V0_SOCKET=sock_path, IVIK_V0_TOKEN_FILE=tok_path)
            mcp_env = _clean_env(
                root,
                IVIK_V0_STORE=mcp_absent_store,
                IVIK_V0_SOCKET=sock_path,
                IVIK_V0_TOKEN_FILE=tok_path,
            )

            svc = _start_service(svc_env)
            mcp = _McpSession(mcp_env)
            try:
                mcp.initialize()

                # Exercise all tools + several failures
                mcp.call_tool("ivik_health", {})
                mcp.call_tool("ivik_source_put", {"id": "s1", "text": "Launch is 2026-06-01", "expected_revision": 0})
                mcp.call_tool("ivik_source_list", {})
                mcp.call_tool("ivik_source_get", {"id": "s1"})
                mcp.call_tool("ivik_evidence_search", {"query": "Launch"})
                mcp.call_tool(
                    "ivik_assess",
                    {
                        "bundle": {
                            "scope": {"subjects": ["launch"], "relations": ["date"]},
                            "coverage": {"complete": True, "missing": []},
                            "records": [],
                        },
                        "subject": "launch",
                        "relation": "date",
                    },
                )
                # Failures: unknown arg, not_found, bad creds
                mcp.call_tool("ivik_health", {"socket": sock_path})
                mcp.call_tool("ivik_source_get", {"id": "missing"})
                os.chmod(tok_path, 0o644)
                mcp.call_tool("ivik_health", {})
                os.chmod(tok_path, 0o600)

                # Verify mcp process has no listening sockets in /proc/net/unix
                pid = mcp.proc.pid
                socket_inodes = set()
                fd_dir = f"/proc/{pid}/fd"
                if os.path.isdir(fd_dir):
                    for entry in os.listdir(fd_dir):
                        try:
                            target = os.readlink(os.path.join(fd_dir, entry))
                        except OSError:
                            continue
                        if target.startswith("socket:[") and target.endswith("]"):
                            socket_inodes.add(target[8:-1])
                    if os.path.isfile("/proc/net/unix") and socket_inodes:
                        with open("/proc/net/unix", "r", encoding="ascii", errors="replace") as f:
                            for line in f.readlines()[1:]:
                                parts = line.split()
                                if len(parts) >= 7:
                                    state = parts[5]
                                    inode = parts[6]
                                    if inode in socket_inodes:
                                        # 01 = SS_UNCONNECTED (or listening if flags has 00010000)
                                        flags = parts[3]
                                        self.assertNotEqual(
                                            int(flags, 16) & 0x00010000,
                                            0x00010000,
                                            f"mcp process has listening Unix socket: {line}",
                                        )

                # Absent IVIK_V0_STORE in mcp's env was never created
                self.assertFalse(os.path.exists(mcp_absent_store))
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)

            self.assertEqual(code, 0)
            self.assertEqual(stderr, b"")

            # Every stdout line is valid JSON-RPC, and no secrets or host paths appear anywhere
            all_stdout = b"".join(mcp.raw_stdout_lines).decode("ascii")
            for raw_line in mcp.raw_stdout_lines:
                parsed = json.loads(raw_line.decode("ascii"))
                self.assertEqual(parsed["jsonrpc"], "2.0")
            for secret in (token, sock_path, tok_path, svc_store, mcp_absent_store):
                self.assertNotIn(secret, all_stdout)

    def test_ac23_read_tools_leave_store_byte_identical(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                r_put = mcp.call_tool(
                    "ivik_source_put",
                    {"id": "s1", "text": "The launch date is 2026-07-01.\n", "expected_revision": 0},
                )
                self.assertFalse(r_put["isError"])

                store_dir = Path(env["IVIK_V0_STORE"])
                before = _snapshot_store_files(store_dir)
                self.assertIn("ledger.jsonl", before)
                self.assertTrue(any(k.startswith("sources/") for k in before))

                # Call all 5 read-only tools with both succeeding and failing requests
                mcp.call_tool("ivik_health", {})
                mcp.call_tool("ivik_health", {"extra": "bad"})
                mcp.call_tool("ivik_source_list", {})
                mcp.call_tool("ivik_source_get", {"id": "s1"})
                mcp.call_tool("ivik_source_get", {"id": "does-not-exist"})
                mcp.call_tool("ivik_source_get", {"id": "../bad"})
                mcp.call_tool("ivik_evidence_search", {"query": "launch"})
                mcp.call_tool("ivik_evidence_search", {"query": "launch", "limit": 999})
                mcp.call_tool(
                    "ivik_assess",
                    {
                        "bundle": {
                            "scope": {"subjects": ["launch"], "relations": ["date"]},
                            "coverage": {"complete": True, "missing": []},
                            "records": [
                                {
                                    "id": "r1",
                                    "subject": "launch",
                                    "relation": "date",
                                    "value": "2026-07-01",
                                    "modality": "assertion",
                                    "source": "s1",
                                    "revision": 1,
                                }
                            ],
                        },
                        "subject": "launch",
                        "relation": "date",
                    },
                )
                mcp.call_tool(
                    "ivik_assess",
                    {
                        "bundle": {"bad": True},
                        "subject": "launch",
                        "relation": "date",
                    },
                )

                after = _snapshot_store_files(store_dir)
                self.assertEqual(before, after)
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_unexpected_internal_exception_no_leak_and_mutation_outcome_unknown(self):
        config = McpConfig(allow_delete=False, timeout=5.0, max_response=8388608)
        server = McpServer(config)
        server.initialized = True

        def boom(_args: Dict[str, Any], _cfg: McpConfig) -> Dict[str, Any]:
            raise RuntimeError("secret_token_xyz /tmp/secret/path")

        server.tools["ivik_source_put"] = ToolSpec(
            name="ivik_source_put",
            description="x",
            input_schema={},
            annotations={},
            is_mutation=True,
            handler=boom,
        )
        server.tools["ivik_source_list"] = ToolSpec(
            name="ivik_source_list",
            description="x",
            input_schema={},
            annotations={},
            is_mutation=False,
            handler=boom,
        )

        resp_mut = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "ivik_source_put", "arguments": {"id": "s1", "text": "hi"}},
            }
        )
        assert resp_mut is not None
        err_mut = resp_mut["result"]["structuredContent"]["error"]
        self.assertEqual(err_mut["code"], "outcome_unknown")
        self.assertEqual(err_mut["mutation_outcome"], "unknown")
        self.assertNotIn("secret_token_xyz", json.dumps(resp_mut))
        self.assertNotIn("/tmp/secret/path", json.dumps(resp_mut))

        resp_read = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "ivik_source_list", "arguments": {}},
            }
        )
        assert resp_read is not None
        err_read = resp_read["result"]["structuredContent"]["error"]
        self.assertEqual(err_read["code"], "bad_response")
        self.assertNotIn("mutation_outcome", err_read)
        self.assertNotIn("secret_token_xyz", json.dumps(resp_read))

    def test_fifo_token_file_fails_promptly_without_native_request_and_stays_responsive(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            # Long exchange timeout so a blocking open would clearly exceed our prompt bound.
            env = _clean_env(root, IVIK_MCP_TIMEOUT="10")
            tok_path = env["IVIK_V0_TOKEN_FILE"]
            sock_path = env["IVIK_V0_SOCKET"]
            os.mkfifo(tok_path, 0o600)
            os.chmod(tok_path, 0o600)

            def ok_list_peer(conn: socket.socket) -> None:
                _read_http_request(conn)
                body = json.dumps({"sources": []}).encode("utf-8")
                resp = (
                    f"HTTP/1.1 200 OK\r\n"
                    f"Content-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\n"
                    f"Connection: close\r\n\r\n"
                ).encode("ascii") + body
                conn.sendall(resp)

            peer = _FakeUnixPeer(sock_path, ok_list_peer)
            mcp = _McpSession(env)

            def _bounded_request(
                method: str,
                params: Optional[Dict[str, Any]] = None,
                *,
                wait_seconds: float = 3.0,
            ) -> Tuple[Dict[str, Any], float]:
                assert mcp.proc.stdin is not None and mcp.proc.stdout is not None
                req_id = mcp._next_id
                mcp._next_id += 1
                msg: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
                if params is not None:
                    msg["params"] = params
                t0 = time.monotonic()
                mcp.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
                mcp.proc.stdin.flush()
                ready, _, _ = select.select([mcp.proc.stdout], [], [], wait_seconds)
                if not ready:
                    mcp.proc.kill()
                    self.fail(f"mcp blocked for > {wait_seconds}s on {method} with FIFO token path")
                line = mcp.proc.stdout.readline()
                elapsed = time.monotonic() - t0
                if not line:
                    self.fail("unexpected EOF from mcp stdout")
                mcp.raw_stdout_lines.append(line)
                resp = json.loads(line.decode("ascii"))
                self.assertEqual(resp["id"], req_id)
                return resp, elapsed

            try:
                init_resp, _ = _bounded_request("initialize", {"protocolVersion": "2025-11-25"})
                self.assertIn("result", init_resp)

                # Read tool against FIFO with no writer must fail promptly with credentials error.
                r_list_msg, elapsed_list = _bounded_request(
                    "tools/call", {"name": "ivik_source_list", "arguments": {}}
                )
                self.assertLess(elapsed_list, 2.0)
                r_list = r_list_msg["result"]
                self.assertTrue(r_list["isError"])
                self.assertEqual(
                    r_list["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "cannot read token file",
                        "origin": "adapter",
                        "http_status": None,
                    },
                )

                # Mutation tool against FIFO with no writer must also fail promptly with not_applied.
                r_put_msg, elapsed_put = _bounded_request(
                    "tools/call",
                    {
                        "name": "ivik_source_put",
                        "arguments": {"id": "s1", "text": "hi", "expected_revision": 0},
                    },
                )
                self.assertLess(elapsed_put, 2.0)
                r_put = r_put_msg["result"]
                self.assertTrue(r_put["isError"])
                self.assertEqual(
                    r_put["structuredContent"]["error"],
                    {
                        "code": "credentials",
                        "message": "cannot read token file",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                # No native socket request was made.
                self.assertEqual(peer.connections, 0)

                # Adapter remains responsive immediately afterwards.
                ping_msg, elapsed_ping = _bounded_request("ping")
                self.assertLess(elapsed_ping, 2.0)
                self.assertEqual(ping_msg["result"], {})

                # Replacing the FIFO with a valid 0600 regular token file allows normal operation.
                os.unlink(tok_path)
                token = _write_token(tok_path, mode=0o600)
                r_ok_msg, elapsed_ok = _bounded_request(
                    "tools/call", {"name": "ivik_source_list", "arguments": {}}
                )
                self.assertLess(elapsed_ok, 2.0)
                r_ok = r_ok_msg["result"]
                self.assertFalse(r_ok["isError"])
                self.assertEqual(r_ok["structuredContent"], {"sources": []})
                self.assertEqual(peer.connections, 1)
            finally:
                if mcp.proc.poll() is None:
                    code, stderr = mcp.close()
                else:
                    mcp.proc.wait(timeout=5)
                    code = mcp.proc.returncode
                    stderr = mcp.proc.stderr.read() if mcp.proc.stderr else b""
                peer.close()

            self.assertEqual((code, stderr), (0, b""))
            all_stdout = b"".join(mcp.raw_stdout_lines).decode("ascii")
            for secret in (tok_path, sock_path, token):
                self.assertNotIn(secret, all_stdout)

    def test_read_checked_token_rejects_fifo_and_directory_without_blocking(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            fifo_600 = os.path.join(root, "fifo600")
            os.mkfifo(fifo_600, 0o600)
            os.chmod(fifo_600, 0o600)
            t0 = time.monotonic()
            res_fifo = read_checked_token(fifo_600)
            self.assertLess(time.monotonic() - t0, 1.0)
            self.assertEqual(res_fifo, AdapterFailure("credentials", "cannot read token file"))

            fifo_644 = os.path.join(root, "fifo644")
            os.mkfifo(fifo_644, 0o644)
            os.chmod(fifo_644, 0o644)
            res_fifo_644 = read_checked_token(fifo_644)
            self.assertEqual(res_fifo_644, AdapterFailure("credentials", "cannot read token file"))

            subdir = os.path.join(root, "dir_tok")
            os.mkdir(subdir, 0o700)
            res_dir = read_checked_token(subdir)
            self.assertEqual(res_dir, AdapterFailure("credentials", "cannot read token file"))

            reg_path = os.path.join(root, "good_tok")
            expected = _write_token(reg_path, mode=0o600)
            self.assertEqual(read_checked_token(reg_path), expected)


if __name__ == "__main__":
    unittest.main()
