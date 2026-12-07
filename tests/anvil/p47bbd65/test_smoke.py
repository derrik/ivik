import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class NeuralMemorySmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"),
                        IVIK_EMBED_DEVICE="cpu", IVIK_LOCAL_LLM_MODEL="local")
        self.env.pop("IVIK_LOCAL_LLM_URL", None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_ac1_freeze_cpu_config(self):
        output = self.cli("freeze-retrieval", "--neural-memory")
        self.assertRegex(output, r"^FROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        self.assertTrue(Path(output.split(" sha256=")[0].removeprefix("FROZEN ")).is_file())

    def test_ac2_run_one_development_world(self):
        output = self.cli("run-retrieval", "--neural-memory", "--seeds", "1")
        self.assertTrue(output.startswith(
            "NEURAL-MEMORY nm-0001 protocol=development profile=cpu worlds=1\nWORLD 1\n"
        ))
        report = self.home / "neural-memory/nm-0001/report.json"
        self.assertEqual(output.splitlines()[-1], f"REPORT {report}")
        self.assertTrue(report.is_file())
