import json
import os
import subprocess
import sys
import tempfile
import unittest


class Smoke(unittest.TestCase):
    def test_ac1_put_requires_revision(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = {k: v for k, v in os.environ.items() if not k.startswith("IVIK_")}
            env.update(IVIK_V0_STORE=root + "/store", IVIK_V0_SOCKET=root + "/sock",
                       IVIK_V0_TOKEN_FILE=root + "/token")
            requests = [
                dict(jsonrpc="2.0", id=1, method="initialize",
                     params={"protocolVersion": "2025-11-25"}),
                dict(jsonrpc="2.0", id=2, method="tools/list"),
            ]
            proc = subprocess.run(
                [sys.executable, "ivik.py", "mcp"], cwd=os.getcwd(), env=env,
                capture_output=True, text=True, timeout=30,
                input="".join(json.dumps(r) + "\n" for r in requests))
            self.assertEqual((proc.returncode, proc.stderr), (0, ""))
            init, listing = map(json.loads, proc.stdout.splitlines())
            self.assertIn("result", init)
            tools = {t["name"]: t for t in listing["result"]["tools"]}
            self.assertEqual(tools["ivik_source_put"]["inputSchema"]["required"],
                             ["id", "text", "expected_revision"])
