import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class WorkloadSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(
            os.environ,
            IVIK_HOME=str(self.home),
            IVIK_MODEL_DIR=str(self.home / "models"),
            IVIK_LOCAL_LLM_MODEL="local",
        )
        self.env.pop("IVIK_LOCAL_LLM_URL", None)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_ac1_development_run_writes_report(self):
        stdout = self.run_cli("run-retrieval", "--workloads", "--seeds", "3")
        report = self.home / "beyond-facts/bf-0001/report.json"
        self.assertTrue(stdout.startswith(
            "WORKLOADS bf-0001 protocol=development reader=deterministic worlds=1 questions=42\n"
        ))
        self.assertTrue(stdout.endswith(f"REPORT {report}\n"))
        self.assertTrue(report.is_file())

    def test_ac10_freeze_writes_digest_addressed_config(self):
        stdout = self.run_cli("freeze-retrieval", "--workloads")
        self.assertRegex(stdout, r"\AFROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        digest = stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        config = self.home / "beyond-facts/configs" / f"{digest}.json"
        self.assertEqual(stdout, f"FROZEN {config} sha256={digest}\n")
        self.assertEqual(hashlib.sha256(config.read_bytes()).hexdigest(), digest)
