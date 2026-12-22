"""Unit tests for the IVIK V0 MCP stdio protocol core and ivik_health tool."""

import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import unittest


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")


def _clean_env(root: str, **extra: str) -> dict:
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


def _write_token(path: str, value: str = None, mode: int = 0o600) -> str:
    token = value if value is not None else secrets.token_hex(32)
    with open(path, "wb") as handle:
        handle.write(token.encode("ascii") + b"\n")
    os.chmod(path, mode)
    return token


def _start_mcp(env: dict) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, IVIK_PY, "mcp"],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _send(proc: subprocess.Popen, obj: object) -> None:
    assert proc.stdin is not None
    proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
    proc.stdin.flush()


def _recv(proc: subprocess.Popen) -> dict:
    assert proc.stdout is not None
    line = proc.stdout.readline()
    if not line:
        raise AssertionError("unexpected EOF on mcp stdout")
    return json.loads(line.decode("ascii"))


def _start_service(env: dict) -> subprocess.Popen:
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


class TestMcpProtocol(unittest.TestCase):
    def test_ac1_initialize_versions_notifications_and_ping(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            for requested, expected in (
                ("2025-11-25", "2025-11-25"),
                ("2025-06-18", "2025-06-18"),
                ("1999-01-01", "2025-11-25"),
            ):
                with self.subTest(requested=requested):
                    requests = [
                        {
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "initialize",
                            "params": {"protocolVersion": requested},
                        },
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": "p1", "method": "ping"},
                    ]
                    proc = subprocess.run(
                        [sys.executable, IVIK_PY, "mcp"],
                        cwd=REPO_ROOT,
                        env=env,
                        input="".join(json.dumps(r) + "\n" for r in requests),
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    self.assertEqual(proc.returncode, 0)
                    self.assertEqual(proc.stderr, "")
                    lines = proc.stdout.splitlines()
                    self.assertEqual(len(lines), 2)
                    init_resp, ping_resp = (json.loads(line) for line in lines)
                    self.assertEqual(init_resp["jsonrpc"], "2.0")
                    self.assertEqual(init_resp["id"], 1)
                    result = init_resp["result"]
                    self.assertEqual(result["protocolVersion"], expected)
                    self.assertEqual(result["capabilities"], {"tools": {}})
                    self.assertEqual(result["serverInfo"]["name"], "ivik-v0")
                    self.assertIsInstance(result["serverInfo"]["version"], str)
                    self.assertTrue(result["serverInfo"]["version"])
                    self.assertIsInstance(result["instructions"], str)
                    self.assertTrue(result["instructions"].strip())
                    self.assertEqual(
                        ping_resp, {"jsonrpc": "2.0", "id": "p1", "result": {}}
                    )

    def test_ac2_lifecycle_and_unknown_methods(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            requests = [
                # Before initialize
                {"jsonrpc": "2.0", "id": 1, "method": "ping"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "server/discover"},
                # Invalid initialize does not mark initialized
                {"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/list"},
                # Valid initialize
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                },
                # After initialize
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                },
                {"jsonrpc": "2.0", "id": 8, "method": "no/such/method"},
                # Unknown notification & cancelled notification & response -> no reply
                {"jsonrpc": "2.0", "method": "notifications/unknown"},
                {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
                {"jsonrpc": "2.0", "id": 99, "result": {}},
                # Final ping succeeds
                {"jsonrpc": "2.0", "id": 9, "method": "ping"},
            ]
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input="".join(json.dumps(r) + "\n" for r in requests),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            responses = [json.loads(line) for line in proc.stdout.splitlines()]
            self.assertEqual(len(responses), 9)
            self.assertEqual(responses[0], {"jsonrpc": "2.0", "id": 1, "result": {}})
            self.assertEqual(responses[1]["id"], 2)
            self.assertEqual(responses[1]["error"]["code"], -32600)
            self.assertEqual(responses[2]["id"], 3)
            self.assertEqual(responses[2]["error"]["code"], -32601)
            self.assertEqual(responses[3]["id"], 4)
            self.assertEqual(responses[3]["error"]["code"], -32602)
            self.assertEqual(responses[4]["id"], 5)
            self.assertEqual(responses[4]["error"]["code"], -32600)
            self.assertEqual(responses[5]["id"], 6)
            self.assertIn("result", responses[5])
            self.assertEqual(responses[6]["id"], 7)
            self.assertEqual(responses[6]["error"]["code"], -32600)
            self.assertEqual(responses[7]["id"], 8)
            self.assertEqual(responses[7]["error"]["code"], -32601)
            self.assertEqual(responses[8], {"jsonrpc": "2.0", "id": 9, "result": {}})

    def test_ac3_malformed_framing_and_params(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            raw_lines = [
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {"protocolVersion": "2025-11-25"},
                    }
                ).encode("utf-8"),
                b"",  # blank line ignored
                b"   ",  # whitespace line ignored
                b"{not valid json",  # -32700, id null
                b"\xff\xfe",  # invalid UTF-8 -> -32700, id null
                b"[1, 2, 3]",  # JSON array -> -32600, id null
                json.dumps({"jsonrpc": "2.0", "id": None, "method": "ping"}).encode("utf-8"),
                json.dumps({"jsonrpc": "2.0", "id": True, "method": "ping"}).encode("utf-8"),
                json.dumps({"jsonrpc": "1.0", "id": 42, "method": "ping"}).encode("utf-8"),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 43,
                        "method": "tools/list",
                        "params": {"cursor": "next"},
                    }
                ).encode("utf-8"),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 44,
                        "method": "tools/call",
                        "params": {"name": "ivik_health", "arguments": []},
                    }
                ).encode("utf-8"),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 45,
                        "method": "tools/call",
                        "params": {"name": "no_such_tool", "arguments": {}},
                    }
                ).encode("utf-8"),
                json.dumps({"jsonrpc": "2.0", "id": 46, "method": "ping"}).encode("utf-8"),
            ]
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input=b"\n".join(raw_lines) + b"\n",
                capture_output=True,
                timeout=15,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, b""))
            responses = [json.loads(line) for line in proc.stdout.decode("ascii").splitlines()]
            self.assertEqual(len(responses), 11)
            self.assertEqual(responses[0]["id"], 1)
            self.assertIn("result", responses[0])
            # Invalid JSON
            self.assertIsNone(responses[1]["id"])
            self.assertEqual(responses[1]["error"]["code"], -32700)
            # Invalid UTF-8
            self.assertIsNone(responses[2]["id"])
            self.assertEqual(responses[2]["error"]["code"], -32700)
            # JSON array
            self.assertIsNone(responses[3]["id"])
            self.assertEqual(responses[3]["error"]["code"], -32600)
            # id null
            self.assertIsNone(responses[4]["id"])
            self.assertEqual(responses[4]["error"]["code"], -32600)
            # id bool
            self.assertIsNone(responses[5]["id"])
            self.assertEqual(responses[5]["error"]["code"], -32600)
            # jsonrpc 1.0 echoes id
            self.assertEqual(responses[6]["id"], 42)
            self.assertEqual(responses[6]["error"]["code"], -32600)
            # tools/list with cursor
            self.assertEqual(responses[7]["id"], 43)
            self.assertEqual(responses[7]["error"]["code"], -32602)
            # tools/call with array arguments
            self.assertEqual(responses[8]["id"], 44)
            self.assertEqual(responses[8]["error"]["code"], -32602)
            # tools/call with unknown tool
            self.assertEqual(responses[9]["id"], 45)
            self.assertEqual(responses[9]["error"]["code"], -32602)
            self.assertEqual(responses[9]["error"]["message"], "Unknown tool")
            # Following ping succeeds
            self.assertEqual(responses[10], {"jsonrpc": "2.0", "id": 46, "result": {}})

    def test_ac4_ordering_id_types_eof_and_signals(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            ids = [0, "0", 1, "1", -5, "alpha"]
            requests = [
                {
                    "jsonrpc": "2.0",
                    "id": "init",
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                }
            ] + [{"jsonrpc": "2.0", "id": rid, "method": "ping"} for rid in ids]
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input="".join(json.dumps(r) + "\n" for r in requests),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            responses = [json.loads(line) for line in proc.stdout.splitlines()]
            self.assertEqual(len(responses), 1 + len(ids))
            self.assertEqual(responses[0]["id"], "init")
            for expected_id, resp in zip(ids, responses[1:]):
                self.assertEqual(resp["id"], expected_id)
                self.assertIs(type(resp["id"]), type(expected_id))
                self.assertEqual(resp["result"], {})

            # Idle SIGTERM exits 0 with empty stderr.
            for sig in (signal.SIGTERM, signal.SIGINT):
                with self.subTest(signal=sig.name):
                    p = _start_mcp(env)
                    try:
                        _send(
                            p,
                            {
                                "jsonrpc": "2.0",
                                "id": 1,
                                "method": "initialize",
                                "params": {"protocolVersion": "2025-11-25"},
                            },
                        )
                        _recv(p)
                        p.send_signal(sig)
                        code = p.wait(timeout=5)
                        stderr = p.stderr.read() if p.stderr else b""
                        self.assertEqual(code, 0)
                        self.assertEqual(stderr, b"")
                    finally:
                        if p.poll() is None:
                            p.kill()
                            p.wait()
                        for stream in (p.stdin, p.stdout, p.stderr):
                            if stream:
                                stream.close()

    def test_broken_pipe_exits_cleanly(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            p = _start_mcp(env)
            try:
                assert p.stdout is not None and p.stdin is not None and p.stderr is not None
                # Close reader side of stdout before mcp tries to write.
                p.stdout.close()
                _send(p, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
                p.stdin.close()
                code = p.wait(timeout=5)
                stderr = p.stderr.read()
                self.assertEqual(code, 0)
                self.assertEqual(stderr, b"")
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                for stream in (p.stdin, p.stderr):
                    if stream:
                        stream.close()

    def test_oversized_line_discarded_and_server_continues(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            oversized = b'{"jsonrpc":"2.0","id":1,"method":"ping","x":"' + (b"a" * 8388608) + b'"}\n'
            ping = b'{"jsonrpc":"2.0","id":2,"method":"ping"}\n'
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input=oversized + ping,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, b""))
            responses = [json.loads(line) for line in proc.stdout.decode("ascii").splitlines()]
            self.assertEqual(len(responses), 2)
            self.assertIsNone(responses[0]["id"])
            self.assertEqual(responses[0]["error"]["code"], -32600)
            self.assertEqual(responses[1], {"jsonrpc": "2.0", "id": 2, "result": {}})

    def test_ac5_invalid_env_configuration(self):
        cases = [
            ("IVIK_MCP_ALLOW_DELETE", "yes"),
            ("IVIK_MCP_TIMEOUT", "0"),
            ("IVIK_MCP_TIMEOUT", "abc"),
            ("IVIK_MCP_TIMEOUT", "601"),
            ("IVIK_MCP_TIMEOUT", "-1"),
            ("IVIK_MCP_MAX_RESPONSE", "10"),
            ("IVIK_MCP_MAX_RESPONSE", "67108865"),
            ("IVIK_MCP_MAX_RESPONSE", "abc"),
        ]
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            for name, val in cases:
                with self.subTest(name=name, value=val):
                    env = _clean_env(root, **{name: val})
                    proc = subprocess.run(
                        [sys.executable, IVIK_PY, "mcp"],
                        cwd=REPO_ROOT,
                        env=env,
                        input="",
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    self.assertEqual(proc.returncode, 2)
                    self.assertEqual(proc.stdout, "")
                    self.assertEqual(proc.stderr, f"error: invalid {name}: {val}\n")

    def test_ac6_ivik_health_healthy_unready_and_unavailable(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])

            mcp = _start_mcp(env)
            svc = None
            try:
                _send(
                    mcp,
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {"protocolVersion": "2025-11-25"},
                    },
                )
                init = _recv(mcp)
                self.assertIn("result", init)

                # 1. No service running -> adapter unavailable.
                _send(
                    mcp,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "ivik_health", "arguments": {}},
                    },
                )
                r_unavail = _recv(mcp)["result"]
                self.assertTrue(r_unavail["isError"])
                self.assertEqual(
                    r_unavail["structuredContent"],
                    {
                        "error": {
                            "code": "unavailable",
                            "message": "service unavailable",
                            "origin": "adapter",
                            "http_status": None,
                        }
                    },
                )
                self.assertEqual(
                    json.loads(r_unavail["content"][0]["text"]),
                    r_unavail["structuredContent"],
                )

                # 2. Start service -> same mcp process succeeds and matches api GET /v1/health/ready.
                svc = _start_service(env)
                _send(
                    mcp,
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "ivik_health"},
                    },
                )
                r_ok = _recv(mcp)["result"]
                api_res = subprocess.run(
                    [sys.executable, IVIK_PY, "api", "GET", "/v1/health/ready"],
                    cwd=REPO_ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(api_res.returncode, 0)
                api_body = json.loads(api_res.stdout)
                self.assertFalse(r_ok["isError"])
                self.assertEqual(r_ok["structuredContent"], api_body)
                self.assertEqual(json.loads(r_ok["content"][0]["text"]), api_body)

                # 3. Put a source, corrupt its revision bytes -> ivik_health returns isError false,
                #    status 'unready', store 'corrupt'.
                put_res = subprocess.run(
                    [
                        sys.executable,
                        IVIK_PY,
                        "api",
                        "PUT",
                        "/v1/sources/s1",
                        "--data",
                        json.dumps({"text": "hello world"}),
                    ],
                    cwd=REPO_ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(put_res.returncode, 0)

                rev_file = Path(env["IVIK_V0_STORE"]) / "sources" / "s1" / "1.txt"
                self.assertTrue(rev_file.is_file(), "expected revision 1 file in store")
                rev_file.write_bytes(b"corrupted bytes")

                _send(
                    mcp,
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "ivik_health", "arguments": {}},
                    },
                )
                r_corrupt = _recv(mcp)["result"]
                self.assertFalse(r_corrupt["isError"])
                self.assertEqual(r_corrupt["structuredContent"]["status"], "unready")
                self.assertEqual(r_corrupt["structuredContent"]["store"], "corrupt")
                self.assertEqual(
                    json.loads(r_corrupt["content"][0]["text"]),
                    r_corrupt["structuredContent"],
                )

                assert mcp.stdin is not None and mcp.stderr is not None
                mcp.stdin.close()
                self.assertEqual(mcp.wait(timeout=5), 0)
                self.assertEqual(mcp.stderr.read(), b"")
            finally:
                if svc is not None:
                    _stop_service(svc)
                if mcp.poll() is None:
                    mcp.kill()
                    mcp.wait()
                for stream in (mcp.stdin, mcp.stdout, mcp.stderr):
                    if stream:
                        stream.close()

    def test_health_unknown_argument_and_credentials_checks(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            requests = [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "ivik_health", "arguments": {"socket": "/tmp/other"}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "ivik_health", "arguments": {}},
                },
            ]
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input="".join(json.dumps(r) + "\n" for r in requests),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            responses = [json.loads(line) for line in proc.stdout.splitlines()]
            # Extra argument rejected before credentials/socket
            err_arg = responses[1]["result"]
            self.assertTrue(err_arg["isError"])
            self.assertEqual(
                err_arg["structuredContent"]["error"],
                {
                    "code": "invalid_request",
                    "message": "unknown argument",
                    "origin": "adapter",
                    "http_status": None,
                },
            )
            # Missing token file -> credentials
            err_cred = responses[2]["result"]
            self.assertTrue(err_cred["isError"])
            self.assertEqual(
                err_cred["structuredContent"]["error"],
                {
                    "code": "credentials",
                    "message": "cannot read token file",
                    "origin": "adapter",
                    "http_status": None,
                },
            )

            # Insecure token file (0644) -> credentials 'insecure token file'
            _write_token(env["IVIK_V0_TOKEN_FILE"], mode=0o644)
            proc2 = subprocess.run(
                [sys.executable, IVIK_PY, "mcp"],
                cwd=REPO_ROOT,
                env=env,
                input="".join(json.dumps(r) + "\n" for r in (requests[0], requests[2])),
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual((proc2.returncode, proc2.stderr), (0, ""))
            err_mode = [json.loads(line) for line in proc2.stdout.splitlines()][1]["result"]
            self.assertTrue(err_mode["isError"])
            self.assertEqual(
                err_mode["structuredContent"]["error"],
                {
                    "code": "credentials",
                    "message": "insecure token file",
                    "origin": "adapter",
                    "http_status": None,
                },
            )

    def test_mcp_extra_cli_arg_and_lazy_import(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            proc = subprocess.run(
                [sys.executable, IVIK_PY, "mcp", "--unknown"],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertTrue(proc.stderr.startswith("error: "))

            # Non-mcp CLI commands must not import ivik.v0.mcp or ivik.v0.mcp_client.
            check = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys, ivik.cli; ivik.cli.main(['list-candidates']); "
                        "assert 'ivik.v0.mcp' not in sys.modules; "
                        "assert 'ivik.v0.mcp_client' not in sys.modules"
                    ),
                ],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(check.returncode, 0, check.stderr)


if __name__ == "__main__":
    unittest.main()
