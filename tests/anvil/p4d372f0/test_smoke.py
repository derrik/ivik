"""Public CLI smoke tests for the application suite."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ApplicationSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"))
        for name in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL",
                     "IVIK_LOCAL_LLM_SHA256"):
            self.env.pop(name, None)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_ac1_application_writes_report(self):
        output = self.run_cli("run-retrieval", "--application", "--seeds", "3")
        report = self.home / "applied/ap-0001/report.json"
        self.assertTrue(output.startswith(
            "APPLICATION ap-0001 protocol=development reader=deterministic worlds=1 questions=36\n"
        ))
        self.assertTrue(output.endswith(f"REPORT {report}\n"))
        self.assertTrue(report.is_file())

    def test_ac14_freeze_writes_digest_addressed_config(self):
        output = self.run_cli("freeze-retrieval", "--application")
        self.assertRegex(output, r"\AFROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        digest = output.strip().rsplit(" sha256=", 1)[1]
        config = self.home / "applied/configs" / f"{digest}.json"
        self.assertEqual(output, f"FROZEN {config} sha256={digest}\n")
        self.assertEqual(hashlib.sha256(config.read_bytes()).hexdigest(), digest)
