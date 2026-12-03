import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


class SmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.models = self.root / "models"
        self.models.mkdir()
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.models), IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(), env=self.env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_ac1_search_ranks_keyword_match_first(self):
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "a.md").write_text(
            "# A\nYear: 1\nZorvath commands the fleet.\nThe fleet sails north.\n",
            encoding="utf-8",
        )
        lines = self.cli("search-corpus", "--corpus", corpus, "--retriever", "sqlite-bm25",
                         "--query", "who commands zorvath fleet", "--as-of", 5)
        self.assertEqual(lines[0], "SEARCH sqlite-bm25 hits=2")
        self.assertRegex(lines[1], r"^HIT 1 a\.md:3 score=\d+\.\d{6} Zorvath commands the fleet\.$")

    def test_ac5_list_retrievers_shows_available_bm25(self):
        self.assertIn("RETRIEVER sqlite-bm25 architecture=bm25 model=- status=available",
                      self.cli("list-retrievers"))

    def test_ac7_fetch_model_copies_local_files(self):
        listing = self.cli("list-models")
        line = next(line for line in listing if line.startswith("MODEL minilm "))
        names = re.search(r" files=(\S+)", line)[1].split(",")
        source = self.root / "source"
        for name in names:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")
        lines = self.cli("fetch-model", "--model", "minilm", "--source", source)
        manifest = self.models / "minilm" / "manifest.json"
        self.assertEqual(lines, [f"FETCHED minilm files={len(names)} "
                                 f"manifest={hashlib.sha256(manifest.read_bytes()).hexdigest()}"])

    def test_ac9_list_models_shows_builtin_hash(self):
        self.assertIn("MODEL hash repo=- revision=- dim=256 pooling=hashing "
                      "normalize=l2 query_prefix=no files=- status=builtin",
                      self.cli("list-models"))

    def test_ac11_lifecycle_updates_bm25_incrementally(self):
        lines = self.cli("run-lifecycle", "--seed", 2, "--candidates", "sqlite-bm25")
        self.assertIn("INGEST sqlite-bm25 full=1 incremental=2", lines)

    def test_ac12_multiseed_reports_bm25(self):
        lines = self.cli("run-multiseed", "--seeds", "1,2,3,4,5", "--candidates", "sqlite-bm25")
        self.assertTrue(any(line.startswith("CANDIDATE sqlite-bm25 mean=") for line in lines))

    def test_ac12_experiment_reports_bm25(self):
        lines = self.cli("run-experiment", "--seed", 1, "--candidates", "sqlite-bm25")
        self.assertTrue(any(line.startswith("CANDIDATE sqlite-bm25 accuracy=") for line in lines))

    def test_ac13_retrieval_tournament_writes_report(self):
        lines = self.cli("run-retrieval", "--seeds", 1)
        self.assertTrue(lines[-1].startswith("REPORT "))
        self.assertTrue(Path(lines[-1].removeprefix("REPORT ")).is_file())

    def test_ac17_freeze_retrieval_reports_config_hash(self):
        config = self.root / "retrieval.json"
        lines = self.cli("freeze-retrieval", "--out", config, "--candidates", "sqlite-bm25")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(config.read_bytes()).hexdigest()}"])

    def test_ac19_frontier_reports_bm25(self):
        lines = self.cli("run-frontier", "--seed", 1, "--candidates", "llm-sqlite-bm25")
        self.assertTrue(any(line.startswith("CANDIDATE llm-sqlite-bm25 ") for line in lines))

    def test_ac22_freeze_frontier_reports_config_hash(self):
        config = self.root / "frontier.json"
        lines = self.cli("freeze-frontier", "--out", config, "--candidates", "llm-sqlite-bm25",
                         "--retrieval-depth", 5, "--search-description", "accurate")
        self.assertEqual(lines, [f"FROZEN {hashlib.sha256(config.read_bytes()).hexdigest()}"])
