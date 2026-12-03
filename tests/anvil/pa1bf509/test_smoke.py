import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home))
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_ac1_experiment_defaults_to_v3(self):
        self.run_cli("run-experiment", "--seed", "1")
        result = json.loads((self.home / "runs/run-0001/result.json").read_bytes())
        self.assertEqual(result["benchmark_version"], 3)

    def test_ac2_multiseed_defaults_to_v3(self):
        self.run_cli("run-multiseed", "--seeds", "1,2,3,4,5", "--candidates", "none")
        report = json.loads((self.home / "multiseed/ms-0001/report.json").read_bytes())
        self.assertEqual(report["benchmark_version"], 3)

    def test_ac3_mock_frontier_reports_closed_book_and_full_corpus(self):
        lines = self.run_cli("run-frontier", "--seed", "1",
                             "--candidates", "llm-none,llm-corpus")
        self.assertEqual(lines[0], "FRONTIER fr-0001 role=development "
                                  "provider=mock model=mock-1 mode=one-shot live=no")
        self.assertTrue(any(line.startswith("CANDIDATE llm-none mode=closed-book ")
                            for line in lines))
        self.assertTrue(any(line.startswith("CANDIDATE llm-corpus mode=full-corpus ")
                            for line in lines))

    def test_ac22_freeze_reports_configuration_hash(self):
        config = self.root / "config.json"
        lines = self.run_cli("freeze-frontier", "--out", str(config),
                             "--candidates", "llm-none", "--trials", "2")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(config.read_bytes()).hexdigest()}"])

    def test_ac24_replay_matches_mock_run(self):
        self.run_cli("run-frontier", "--seed", "1", "--candidates", "llm-none")
        lines = self.run_cli("replay-frontier", "--run", "fr-0001")
        self.assertEqual(lines[0], "REPLAY fr-0001")
        self.assertEqual(lines[-1], "MATCH yes")
