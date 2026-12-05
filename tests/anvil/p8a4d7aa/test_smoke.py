import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ChronicleSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"), IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)
        self.world = self.root / "world"
        self.corpus = self.root / "corpus"
        self.annotations = self.root / "annotations"
        self.benchmark = self.root / "benchmark"
        self.study = self.root / "study"

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result.stdout.splitlines()

    def render_narrative(self):
        self.cli("generate-world", "--seed", 7, "--out", self.world)
        return self.cli("render-corpus", "--world", self.world, "--renderer", "narrative",
                        "--out", self.corpus, "--annotations", self.annotations)

    def generate_v4(self):
        self.render_narrative()
        return self.cli("generate-benchmark", "--world", self.world, "--out", self.benchmark,
                        "--benchmark-version", 4, "--annotations", self.annotations,
                        "--corpus", self.corpus, "--per-category", 3)

    def paired(self):
        return self.cli("generate-benchmark", "--paired", "--seed", 7, "--out", self.study,
                        "--per-category", 3)

    def test_ac1_renders_documents_and_private_annotations(self):
        corpus, annotations = self.render_narrative()
        self.assertRegex(corpus, r"^CORPUS \d+ [0-9a-f]{64}$")
        self.assertRegex(annotations, r"^ANNOTATIONS claims=\d+ evidence=\d+ entities=\d+$")
        self.assertTrue(list(self.corpus.glob("doc-*.md")))
        self.assertTrue((self.annotations / "claims.json").is_file())

    def test_ac8_generates_version_four_questions(self):
        benchmark, unique = self.generate_v4()
        self.assertRegex(benchmark, r"^BENCHMARK \d+ [0-9a-f]{64}$")
        self.assertRegex(unique, r"^UNIQUE \d+/42$")
        self.assertTrue((self.benchmark / "questions.json").is_file())

    def test_ac12_validates_an_intact_version_four_benchmark(self):
        self.generate_v4()
        lines = self.cli("validate-benchmark", "--world", self.world, "--corpus", self.corpus,
                         "--annotations", self.annotations, "--benchmark", self.benchmark)
        self.assertRegex(lines[0], r"^VALIDATION narrative-v1 checked=\d+ issues=0$")
        self.assertEqual(lines[-1], "VALID")

    def test_ac15_generates_all_paired_conditions(self):
        lines = self.paired()
        self.assertEqual([line.split()[:2] for line in lines[:-1]],
                         [["CONDITION", c] for c in ("control", "A", "B", "C", "v4")])
        self.assertRegex(lines[-1], r"^PAIRS [1-9]\d*$")

    def test_ac18_retrieval_writes_a_study_report(self):
        self.paired()
        lines = self.cli("run-retrieval", "--study", self.study,
                         "--candidates", "sqlite-fts", "--depths", 1)
        self.assertEqual(lines[0], "NARRATIVE-STUDY nv-0001")
        self.assertTrue(lines[-1].startswith("REPORT "))
        self.assertTrue(Path(lines[-1].split(" ", 1)[1]).is_file())

    def test_ac21_mock_renderer_admits_a_faithful_letter(self):
        claims = self.root / "claims.json"
        script = self.root / "responses.json"
        claims.write_text(json.dumps({
            "known_entities": ["Ana Vo", "Port Kel"],
            "documents": [{
                "id": "d1", "genre": "letter", "year": 3,
                "claims": [{
                    "id": "c1", "subject": "Ana Vo", "predicate": "lives_in",
                    "object": "Port Kel", "year": 2,
                }],
            }],
        }), encoding="utf-8")
        script.write_text(json.dumps(["In year 2 Ana Vo lived in Port Kel."]), encoding="utf-8")
        lines = self.cli("render-corpus", "--renderer", "llm", "--claims", claims,
                         "--mock-script", script, "--out", self.corpus)
        self.assertEqual(lines[0], "DOCUMENT d1 admitted attempts=1")
        self.assertTrue((self.corpus / "corpus/d1.md").is_file())
