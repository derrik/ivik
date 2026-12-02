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
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"))
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def make_world(self):
        world = self.root / "world"
        self.run_cli("generate-world", "--seed", "7", "--size", "4",
                     "--mutations", "3", "--out", str(world))
        return world

    def test_ac1_generate_world_reports_file_hash(self):
        world = self.root / "world"
        stdout = self.run_cli("generate-world", "--seed", "7", "--size", "4",
                              "--mutations", "3", "--out", str(world))
        data = (world / "world.json").read_bytes()
        self.assertEqual(stdout.splitlines(), [f"WORLD {hashlib.sha256(data).hexdigest()}"])
        self.assertEqual(len(json.loads(data)["systems"]), 4)

    def test_ac4_render_corpus_creates_markdown(self):
        world = self.make_world()
        corpus = self.root / "corpus"
        stdout = self.run_cli("render-corpus", "--world", str(world), "--out", str(corpus))
        self.assertRegex(stdout.strip(), r"^CORPUS 41 [0-9a-f]{64}$")
        self.assertEqual(len(list(corpus.glob("*.md"))), 41)

    def test_ac6_generate_benchmark_creates_questions(self):
        world = self.make_world()
        benchmark = self.root / "benchmark"
        self.run_cli("generate-benchmark", "--world", str(world),
                     "--out", str(benchmark), "--per-category", "3")
        self.assertEqual(len(json.loads((benchmark / "questions.json").read_bytes())), 18)

    def test_ac9_list_candidates_shows_roles(self):
        self.assertEqual(self.run_cli("list-candidates").splitlines(), [
            "none control", "grep baseline", "sqlite-fts baseline",
            "llm optional", "oracle validation",
        ])

    def test_ac10_run_experiment_writes_result(self):
        self.run_cli("run-experiment", "--seed", "1")
        self.assertTrue((Path(self.env["IVIK_HOME"]) / "runs/run-0001/result.json").is_file())

    def test_ac16_list_runs_shows_saved_experiment(self):
        self.run_cli("run-experiment", "--seed", "1")
        self.assertEqual(self.run_cli("list-runs").splitlines(), [
            "run-0001 seed=1 size=5 candidates=none,grep,sqlite-fts",
        ])

    def test_ac17_export_results_returns_saved_record(self):
        self.run_cli("run-experiment", "--seed", "1")
        result = Path(self.env["IVIK_HOME"]) / "runs/run-0001/result.json"
        self.assertEqual(json.loads(self.run_cli("export-results", "--format", "json")),
                         [json.loads(result.read_bytes())])
