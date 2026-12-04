import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ExplorerSmoke(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"),
                        IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_ac1_lists_explorers_with_all_flag(self):
        lines = self.cli("list-retrievers", "--all")
        self.assertEqual(len(lines), 27)
        self.assertEqual(lines[10], "RETRIEVER gated-hash architecture=gated model=hash "
                                    "status=available")

    def test_ac2_searches_one_adjacency_hop(self):
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "a.md").write_text("# Alpha\nYear: 0\n\nAlpha is tall.\n", encoding="utf-8")
        self.assertEqual(self.cli("search-corpus", "--corpus", corpus, "--retriever",
                                  "adjacency-h1", "--query", "Alpha", "--as-of", 0), [
            "SEARCH adjacency-h1 hits=1",
            "HIT 1 a.md:4 score=1.000000 Alpha is tall.",
            "EXPLORE adjacency-h1 hops=1 steps=1 entities=1",
        ])

    def test_ac10_runs_retrieval_with_an_explorer(self):
        lines = self.cli("run-retrieval", "--seeds", 1, "--candidates", "adjacency-h2",
                         "--depths", 8, "--token-budgets", 64, "--bootstrap-replicates", 100)
        self.assertTrue(any(line.startswith("EXPLORE adjacency-h2 steps_mean=")
                            for line in lines), lines)

    def test_ac11_freezes_retrieval_with_an_explorer(self):
        output = self.root / "retrieval.json"
        lines = self.cli("freeze-retrieval", "--out", output, "--candidates", "graph-h2")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(output.read_bytes()).hexdigest()}"])

    def test_ac12_runs_incremental_explorer_lifecycle(self):
        lines = self.cli("run-lifecycle", "--seed", 1, "--candidates", "adjacency-h2")
        self.assertIn("INGEST adjacency-h2 full=1 incremental=2", lines)

    def test_ac13_runs_one_shot_frontier_with_an_explorer(self):
        lines = self.cli("run-frontier", "--seed", 1, "--provider", "mock",
                         "--candidates", "llm-graph-h2")
        self.assertTrue(any(line.startswith("CANDIDATE llm-graph-h2 mode=one-shot ")
                            for line in lines), lines)

    def test_ac13_freezes_one_shot_frontier_with_an_explorer(self):
        output = self.root / "frontier.json"
        lines = self.cli("freeze-frontier", "--out", output, "--candidates", "llm-graph-h2")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(output.read_bytes()).hexdigest()}"])
