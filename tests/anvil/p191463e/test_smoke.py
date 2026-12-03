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

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def world(self):
        world = self.root / "world"
        self.cli("generate-world", "--seed", 1, "--out", world)
        return world

    def test_ac1_validate_generated_benchmark(self):
        world = self.world()
        corpus = self.root / "corpus"
        self.cli("render-corpus", "--world", world, "--out", corpus)
        benchmark = self.root / "benchmark"
        self.cli("generate-benchmark", "--world", world, "--out", benchmark,
                 "--benchmark-version", 2)
        lines = self.cli("validate-benchmark", "--world", world,
                         "--benchmark", benchmark, "--corpus", corpus)
        self.assertEqual(lines[-1], "VALID")

    def test_ac6_generate_version_two_benchmark(self):
        benchmark = self.root / "benchmark"
        lines = self.cli("generate-benchmark", "--world", self.world(), "--out", benchmark,
                         "--benchmark-version", 2)
        manifest = json.loads((benchmark / "manifest.json").read_bytes())
        self.assertEqual(manifest["benchmark_version"], 2)
        self.assertEqual(lines[-1], f"UNIQUE {manifest['unique_total']}/30")

    def test_ac8_run_versioned_experiment(self):
        self.cli("run-experiment", "--seed", 1, "--candidates", "none", "--benchmark-version", 2)
        result = json.loads((self.home / "runs/run-0001/result.json").read_bytes())
        self.assertEqual(result["benchmark_version"], 2)

    def test_ac13_run_incremental_lifecycle(self):
        lines = self.cli("run-lifecycle", "--seed", 2, "--candidates", "grep")
        self.assertIn("INGEST grep full=1 incremental=2", lines)

    def test_ac16_diagnose_baseline_retrieval(self):
        lines = self.cli("diagnose-retrieval", "--seed", 1)
        self.assertIn("SHARED ivik.candidates.common.compose_answer", lines)

    def test_ac17_run_five_seed_study(self):
        lines = self.cli("run-multiseed", "--seeds", "1,2,3,4,5", "--candidates", "none")
        self.assertEqual(lines[0], "MULTISEED ms-0001 seeds=5")
        self.assertTrue((self.home / "multiseed/ms-0001/report.json").is_file())
