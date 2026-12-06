import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ComprehensionSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"))
        for key in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL", "IVIK_LLM_API_KEY"):
            self.env.pop(key, None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def acquire(self, sentence):
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "a.md").write_text(f"# A\nYear: 0\n{sentence}\n", encoding="utf-8")
        return self.cli("render-corpus", "--acquire", "--corpus", corpus,
                        "--out", self.root / "store")

    def test_ac1_acquire_reports_asserted_claims(self):
        lines = self.acquire("Mira Holt lives in Port Avel. Mira Holt works as a weaver.")
        self.assertIn("ACQUIRE extractor=deterministic documents=1 claims=2 entities=2", lines)
        self.assertIn(f"STORE {self.root / 'store' / 'knowledge.json'}", lines)

    def test_ac4_search_finds_non_latin_entity(self):
        self.acquire("Дмитрий Орлов lives in 東京.")
        self.assertEqual(
            self.cli("search-corpus", "--knowledge", self.root / "store",
                     "--entity", "дмитрий орлов"),
            ["ENTITY Дмитрий Орлов aliases=- as_of=latest",
             "FACT lives_in 東京 from=0 sources=a.md:3"],
        )

    def test_ac17_validate_reports_perfect_oracle_extraction(self):
        study = self.root / "study"
        self.cli("generate-benchmark", "--paired", "--publication", "matched",
                 "--seed", 1, "--out", study)
        corpus = study / "public/v4/corpus"
        annotations = study / "private/annotations-delayed"
        store = self.root / "store"
        self.cli("render-corpus", "--acquire", "--corpus", corpus, "--out", store,
                 "--extractor", "oracle", "--annotations", annotations)
        lines = self.cli("validate-benchmark", "--knowledge", store,
                         "--annotations", annotations, "--corpus", corpus)
        self.assertRegex(lines[0], r"^EXTRACTION gold=(\d+) extracted=\1 matched=\1 "
                                   r"precision=1\.000 recall=1\.000$")

    def test_ac20_comprehension_runs_selected_arms(self):
        lines = self.cli("run-retrieval", "--comprehension", "--seeds", 1,
                         "--arms", "raw-bm25,connected-deterministic", "--token-budget", 64)
        self.assertEqual([line.split()[1] for line in lines if line.startswith("ARM ")],
                         ["raw-bm25", "connected-deterministic"])
        self.assertIn("STATUS complete", lines)
