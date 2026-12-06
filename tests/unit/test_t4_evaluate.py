"""T4: oracle extractor and validate-benchmark --knowledge scoring."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


def _dump(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


class KnowledgeEvaluationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"))
        for key in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL",
                    "IVIK_LLM_API_KEY"):
            self.env.pop(key, None)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "a.md").write_text(
            "# A\nYear: 0\nMira Holt lives in Port Avel.\n", encoding="utf-8")
        self.corpus = corpus
        annotations = self.root / "annotations"
        annotations.mkdir()
        sentence = "Mira Holt lives in Port Avel."
        span = {"document": "a.md", "line": 3, "start": 0,
                "end": len(sentence), "text": sentence, "polarity": "positive",
                "source": None, "effective_to": None, "published": 0,
                "support_group": 1, "family": "dev-narrative"}
        (annotations / "entities.json").write_text(_dump([
            {"id": "e1", "type": "person", "name": "Mira Holt",
             "aliases": ["Grey Mira"]},
        ]), encoding="utf-8")
        (annotations / "claims.json").write_text(_dump([
            {"claim_id": "c1", "subject": "e1", "predicate": "lives_in",
             "object": "Port Avel", "valid_from": 0, "valid_to": None,
             "truth": True, "documented": True},
            {"claim_id": "c2", "subject": "e1", "predicate": "alias",
             "object": "Grey Mira", "valid_from": 0, "valid_to": None,
             "truth": True, "documented": True},
        ]), encoding="utf-8")
        evidence = [dict(span, claim_id="c1", modality="asserted"),
                    dict(span, claim_id="c2", modality="asserted")]
        (annotations / "evidence.json").write_text(_dump(evidence),
                                                    encoding="utf-8")
        self.annotations = annotations

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, code,
                         result.stdout + result.stderr)
        return result

    def test_oracle_scores_perfectly(self):
        store = self.root / "store"
        self.cli("render-corpus", "--acquire", "--corpus", self.corpus,
                 "--out", store, "--extractor", "oracle",
                 "--annotations", self.annotations)
        self.assertTrue((store / "knowledge.json").is_file())
        out = self.cli("validate-benchmark", "--knowledge", store,
                       "--annotations", self.annotations,
                       "--corpus", self.corpus).stdout.splitlines()
        self.assertIn("EXTRACTION gold=2 extracted=2 matched=2 "
                      "precision=1.000 recall=1.000", out)
        self.assertIn("MODALITY quoted gold=0 extracted=0 matched=0", out)
        self.assertIn("UNCERTAIN_AS_FACT 0", out)
        self.assertIn("IDENTITY pairs=1 resolved=1 accuracy=1.000 "
                      "false_merges=0", out)
        self.assertEqual([line.split()[0] for line in out
                          if line.startswith("MODALITY ")],
                         ["MODALITY"] * 5)
        self.assertIn("PROVENANCE claims=2 verified=2", out)

    def test_deterministic_store_scores_with_zero_quoted(self):
        store = self.root / "store"
        self.cli("render-corpus", "--acquire", "--corpus", self.corpus,
                 "--out", store)
        out = self.cli("validate-benchmark", "--knowledge", store,
                       "--annotations", self.annotations,
                       "--corpus", self.corpus).stdout.splitlines()
        self.assertIn("MODALITY quoted gold=0 extracted=0 matched=0", out)
        self.assertIn("PROVENANCE claims=1 verified=1", out)

    def test_uncertain_as_fact(self):
        # An asserted store claim over gold-hedged evidence.
        store = self.root / "store"
        self.cli("render-corpus", "--acquire", "--corpus", self.corpus,
                 "--out", store, "--extractor", "oracle",
                 "--annotations", self.annotations)
        path = store / "knowledge.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["claims"][0]["modality"] = "asserted"  # already asserted
        data["claims"][0]["id"] = "kc-0001"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        # Make the gold hedged: then the store claim is asserted over a
        # hedged unit and must be reported as UNCERTAIN_AS_FACT.
        evidence = self.annotations / "evidence.json"
        items = json.loads(evidence.read_text(encoding="utf-8"))
        items[0]["modality"] = "hedged"
        evidence.write_text(_dump(items), encoding="utf-8")
        out = self.cli("validate-benchmark", "--knowledge", store,
                       "--annotations", self.annotations,
                       "--corpus", self.corpus).stdout.splitlines()
        self.assertIn("UNCERTAIN_AS_FACT 1", out)
        self.assertIn("MODALITY hedged gold=1 extracted=0 matched=0", out)

    def test_error_cases(self):
        other = self.root / "other"
        other.mkdir()
        (other / "a.md").write_text(
            "# A\nYear: 0\nSomeone else lives in Nowhere.\n",
            encoding="utf-8")
        store = self.root / "store"
        self.cli("render-corpus", "--acquire", "--corpus", self.corpus,
                 "--out", store, "--extractor", "oracle",
                 "--annotations", self.annotations)
        result = self.cli("render-corpus", "--acquire", "--corpus", self.corpus,
                          "--out", self.root / "x", "--extractor", "oracle",
                          code=2)
        self.assertEqual(result.stderr.strip(),
                         "error: oracle extractor requires --annotations")
        self.assertFalse((self.root / "x").exists() or
                         os.path.exists(self.root / "x"))
        result = self.cli("validate-benchmark", "--knowledge", store,
                          "--annotations", self.annotations, "--corpus", other,
                          code=2)
        self.assertEqual(result.stderr.strip(),
                         "error: corpus does not match the store")
        result = self.cli("validate-benchmark", "--knowledge", store,
                          "--annotations", self.root / "missing",
                          "--corpus", self.corpus, code=2)
        self.assertEqual(result.stderr.strip(),
                         "error: annotations not found: %s"
                         % (self.root / "missing"))
        result = self.cli("validate-benchmark", "--knowledge", store,
                          "--annotations", self.annotations, code=2)
        self.assertEqual(
            result.stderr.strip(),
            "error: the following arguments are required: --corpus")
        result = self.cli("validate-benchmark", "--knowledge",
                          self.root / "missing", "--annotations",
                          self.annotations, "--corpus", self.corpus, code=2)
        self.assertEqual(result.stderr.strip(),
                         "error: knowledge store not found: %s"
                         % (self.root / "missing"))


if __name__ == "__main__":
    unittest.main()