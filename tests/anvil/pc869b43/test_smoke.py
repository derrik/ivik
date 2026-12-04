import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class PathfinderSmoke(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        models = self.root / "models"
        models.mkdir()
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(models), IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=os.getcwd(), env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_ac1_lists_pathfinder_components(self):
        lines = self.cli("list-retrievers", "--components")
        self.assertEqual(len(lines), 29)
        self.assertIn("POOL graph-id-h1 architecture=graph-id", lines)
        self.assertIn("RANKER bm25 model=-", lines)
        self.assertIn("SELECTOR top", lines)

    def test_ac3_search_deduplicates_evidence(self):
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "a.md").write_text(
            "# Alpha\nYear: 0\n\nAlpha is tall.\nAlpha knows Beta.\n", encoding="utf-8")
        (corpus / "b.md").write_text(
            "# Beta\nYear: 0\n\nAlpha is tall.\nBeta is old.\n", encoding="utf-8")
        name = "adjacency-h1+bm25+top"
        lines = self.cli("search-corpus", "--corpus", corpus, "--retriever", name,
                         "--query", "Alpha", "--as-of", 0, "--depth", 10)
        self.assertEqual(lines[0], f"SEARCH {name} hits=2")
        self.assertTrue(any(line.startswith(f"PATHFIND {name} pool=2 duplicates=1 ")
                            for line in lines), lines)

    def test_ac13_study_prints_pathfinder_oracle(self):
        name = "adjacency-h2+hop+top"
        lines = self.cli("run-retrieval", "--seeds", 1, "--candidates", name,
                         "--depths", 1, "--token-budgets", 64, "--bootstrap-replicates", 100)
        self.assertTrue(any(line.startswith(f"ORACLE {name} k=1 ") for line in lines), lines)

    def test_ac15_freezes_pathfinder_retrieval(self):
        path = self.root / "retrieval.json"
        lines = self.cli("freeze-retrieval", "--out", path,
                         "--candidates", "graph-id-h2+bm25+path")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(path.read_bytes()).hexdigest()}"])

    def test_ac16_rebuild_matches_incremental_lifecycle(self):
        name = "adjacency-h2+hash+mmr"
        lines = self.cli("run-lifecycle", "--seed", 1, "--candidates", name)
        self.assertIn(f"REBUILD {name} match=yes", lines)

    def test_ac17_runs_mock_one_shot_frontier(self):
        name = "llm-graph-id-h2+bm25+path"
        lines = self.cli("run-frontier", "--seed", 1, "--provider", "mock", "--candidates", name)
        self.assertTrue(any(line.startswith(f"CANDIDATE {name} mode=one-shot ")
                            for line in lines), lines)

    def test_ac17_freezes_frontier_pathfinder(self):
        path = self.root / "frontier.json"
        lines = self.cli("freeze-frontier", "--out", path, "--provider", "mock",
                         "--candidates", "llm-adjacency-h2+bm25+mmr")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(path.read_bytes()).hexdigest()}"])
