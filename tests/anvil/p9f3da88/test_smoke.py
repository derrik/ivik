import json
import os
import subprocess
import sys
import tempfile
import unittest


class McpSmoke(unittest.TestCase):
    def test_ac1_initialize_and_ping_without_service(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("IVIK_V0_", "IVIK_MCP_"))}
            env.update(IVIK_V0_STORE=root + "/store", IVIK_V0_SOCKET=root + "/socket",
                       IVIK_V0_TOKEN_FILE=root + "/token")
            requests = [
                dict(jsonrpc="2.0", id=1, method="initialize",
                     params={"protocolVersion": "2025-11-25"}),
                dict(jsonrpc="2.0", method="notifications/initialized"),
                dict(jsonrpc="2.0", id="ok", method="ping"),
            ]
            proc = subprocess.run(
                [sys.executable, "ivik.py", "mcp"], cwd=os.getcwd(), env=env,
                input="".join(json.dumps(r) + "\n" for r in requests),
                capture_output=True, text=True, timeout=30)
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            init, ping = map(json.loads, proc.stdout.splitlines())
            self.assertEqual(init["id"], 1)
            self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
            self.assertEqual(init["result"]["serverInfo"]["name"], "ivik-v0")
            self.assertEqual(ping, dict(jsonrpc="2.0", id="ok", result={}))
