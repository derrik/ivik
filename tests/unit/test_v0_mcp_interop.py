"""Interoperability test using the official 'mcp' Python SDK client.

Skips cleanly when the optional ``mcp`` package is not installed.
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from typing import Dict

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    HAS_MCP_SDK = True
except ImportError:
    HAS_MCP_SDK = False


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")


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


@unittest.skipUnless(HAS_MCP_SDK, "official 'mcp' Python SDK is not installed")
class TestMcpOfficialSdkInterop(unittest.TestCase):
    """Verify interoperability with the official Python MCP SDK stdio client."""

    def test_official_sdk_client_lifecycle_and_tools(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            svc = _start_service(env)
            try:
                async def _exercise() -> None:
                    params = StdioServerParameters(
                        command=sys.executable,
                        args=[IVIK_PY, "mcp"],
                        env=env,
                        cwd=REPO_ROOT,
                    )
                    async with stdio_client(params) as (read_stream, write_stream):
                        async with ClientSession(read_stream, write_stream) as session:
                            init = await session.initialize()
                            self.assertEqual(init.serverInfo.name, "ivik-v0")
                            self.assertIn(init.protocolVersion, ("2025-11-25", "2025-06-18"))

                            await session.send_ping()

                            listed = await session.list_tools()
                            names = [t.name for t in listed.tools]
                            self.assertEqual(
                                names,
                                [
                                    "ivik_health",
                                    "ivik_source_list",
                                    "ivik_source_get",
                                    "ivik_evidence_search",
                                    "ivik_assess",
                                    "ivik_source_put",
                                ],
                            )

                            health = await session.call_tool("ivik_health", {})
                            self.assertFalse(health.isError)
                            health_body = json.loads(health.content[0].text)
                            self.assertEqual(health_body["status"], "ready")

                            missing_rev = await session.call_tool(
                                "ivik_source_put",
                                {"id": "sdk-doc", "text": "hello from mcp sdk"},
                            )
                            self.assertTrue(missing_rev.isError)
                            missing_body = json.loads(missing_rev.content[0].text)
                            self.assertEqual(
                                missing_body["error"],
                                {
                                    "code": "invalid_request",
                                    "message": "missing argument: expected_revision",
                                    "origin": "adapter",
                                    "http_status": None,
                                    "mutation_outcome": "not_applied",
                                },
                            )

                            put_args = {
                                "id": "sdk-doc",
                                "text": "hello from mcp sdk",
                                "expected_revision": 0,
                            }
                            put_res = await session.call_tool("ivik_source_put", put_args)
                            self.assertFalse(put_res.isError)
                            put_body = json.loads(put_res.content[0].text)
                            self.assertEqual(put_body["result"], "stored")
                            self.assertEqual(put_body["revision"], 1)

                            replay_res = await session.call_tool("ivik_source_put", put_args)
                            self.assertFalse(replay_res.isError)
                            replay_body = json.loads(replay_res.content[0].text)
                            self.assertEqual(replay_body["result"], "unchanged")
                            self.assertEqual(replay_body["revision"], 1)
                            self.assertEqual(replay_body["sha256"], put_body["sha256"])

                            get_res = await session.call_tool("ivik_source_get", {"id": "sdk-doc"})
                            self.assertFalse(get_res.isError)
                            get_body = json.loads(get_res.content[0].text)
                            self.assertEqual(get_body["text"], "hello from mcp sdk")
                            self.assertEqual(get_body["revision"], 1)

                asyncio.run(_exercise())
            finally:
                _stop_service(svc)


if __name__ == "__main__":
    unittest.main()
