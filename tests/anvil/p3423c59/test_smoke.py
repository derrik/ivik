import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest


class Smoke(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "store"
        self.sock = str(self.root / "sock")
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_V0_STORE=str(self.store), IVIK_V0_SOCKET=self.sock,
                        IVIK_V0_TOKEN_FILE=str(self.root / "token"),
                        IVIK_V0_METRICS_FILE=str(self.root / "metrics"),
                        IVIK_V0_LOCK_TIMEOUT="10", IVIK_V0_MAX_CONCURRENCY="8",
                        IVIK_V0_MAX_BODY="1048576")

    def cli(self, *args):
        p = subprocess.run([sys.executable, "ivik.py", *args], cwd=os.getcwd(),
                           env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return p.stdout

    def seed(self):
        path = self.root / "input"
        path.write_text("launch")
        return self.cli("source", "put", "plan", "--file", path)

    def test_ac3_private_store(self):
        self.assertTrue(self.seed().startswith("STORED plan revision=1 "))
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o700)

    def test_ac1_evidence(self):
        self.seed()
        self.assertIn("  1| launch\n", self.cli("evidence", "launch"))

    def test_ac1_assess(self):
        self.seed()
        path = self.root / "records"
        path.write_text(json.dumps(dict(scope=dict(subjects=["launch"], relations=["date"]),
                                        coverage=dict(complete=True, missing=[]), records=[])))
        self.assertEqual(self.cli("assess", "--records", path, "--subject", "launch",
                                  "--relation", "date"),
                         "ASSESSMENT status=unknown subject=launch relation=date as_of=latest value=-\n")

    def test_ac4_serve_and_api(self):
        with subprocess.Popen([sys.executable, "ivik.py", "serve"], cwd=os.getcwd(),
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as server:
            try:
                self.assertTrue(select.select([server.stdout], [], [], 10)[0])
                self.assertEqual(server.stdout.readline(), f"SERVING socket={self.sock}\n")
                self.assertEqual(json.loads(self.cli("api", "GET", "/v1/health/live")),
                                 {"status": "live"})
            finally:
                server.terminate()
                try:
                    server.wait(10)
                except subprocess.TimeoutExpired:
                    server.kill()
            self.assertEqual(server.returncode, 0)

    def test_ac22_backup_and_restore(self):
        self.seed()
        copy = self.root / "backup"
        counts = " sources=1 revisions=1 deleted=0\n"
        self.assertEqual(self.cli("backup", "--out", copy), "BACKUP" + counts)
        self.env["IVIK_V0_STORE"] = str(self.root / "restored")
        self.assertEqual(self.cli("restore", "--from", copy), "RESTORE" + counts)
        self.assertTrue(self.cli("source", "show", "plan").endswith("\nlaunch\n"))

    def test_ac24_bench(self):
        out = self.root / "report"
        self.assertEqual(self.cli("bench", "--out", out, "--sources", "5",
                                  "--clients", "2", "--requests", "10"),
                         f"BENCH sources=5 clients=2 requests=10 out={out}\n")
        self.assertEqual(json.loads(out.read_text())["errors"], 0)
