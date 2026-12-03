"""Unit tests for the ranked retrieval candidates (T1).

Covers sqlite-bm25 ranking and tie-breaking, dense-hash normalisation,
hybrid-hash reciprocal rank fusion, Year filtering, and incremental
add/remove for all three, plus the registry and search-corpus errors.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ivik.candidates.bm25 import SqliteBm25Candidate, bm25_query
from ivik.candidates.dense import DenseHashCandidate, HashEmbedder, dot
from ivik.candidates.hybrid import HybridHashCandidate
from ivik.retrieval import registry

ROOT = Path(__file__).resolve().parents[2]


def write_corpus(directory, documents):
    os.makedirs(directory, exist_ok=True)
    for name, text in documents.items():
        with open(os.path.join(directory, name), "w", encoding="utf-8") as handle:
            handle.write(text)


class CorpusFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        self.corpus = os.path.join(self.root, "corpus")
        self.work = os.path.join(self.root, "work")

    def ingest(self, candidate, documents):
        write_corpus(self.corpus, documents)
        candidate.ingest(self.corpus, {"work_dir": self.work})
        self.addCleanup(candidate.close)
        return candidate


class TestBm25(CorpusFixture):
    DOCUMENTS = {
        "a.md": "# A\nYear: 1\nZorvath commands the fleet.\nThe fleet sails north.\n",
        "b.md": "# B\nYear: 1\nKestrel Reach is a moon.\n",
        "c.md": "# C\nYear: 9\nKestrel Reach is a future moon.\n",
    }

    def candidate(self):
        return self.ingest(SqliteBm25Candidate(), dict(self.DOCUMENTS))

    def test_or_of_tokens_query(self):
        self.assertEqual(bm25_query("Who Commands zorvath? fleet zorvath"),
                         '"who" OR "commands" OR "zorvath" OR "fleet"')
        self.assertEqual(bm25_query("!!!"), "")

    def test_ranking_multiword(self):
        hits = self.candidate().search("who commands zorvath fleet", 5)
        self.assertEqual([(h[1], h[2]) for h in hits], [("a.md", 3), ("a.md", 4)])
        self.assertGreater(hits[0][4], 0.0)
        self.assertGreater(hits[0][4], hits[1][4])

    def test_empty_token_query_has_no_hits(self):
        self.assertEqual(self.candidate().search("!!! ???", 5), [])

    def test_year_filter(self):
        hits = self.candidate().search("kestrel", 1)
        self.assertEqual([(h[1], h[2]) for h in hits], [("b.md", 3)])
        self.assertEqual(self.candidate().search("kestrel", 0), [])
        hits = self.candidate().search("kestrel", 9)
        self.assertEqual([(h[1], h[2]) for h in hits], [("b.md", 3), ("c.md", 3)])

    def test_equal_scores_tie_broken_by_document_then_line(self):
        docs = {"a.md": "# A\nYear: 1\nKestrel Reach is a moon.\n",
                "b.md": "# B\nYear: 1\nKestrel Reach is a moon.\n"}
        hits = self.ingest(SqliteBm25Candidate(), docs).search("kestrel", 1)
        self.assertEqual([(h[1], h[2]) for h in hits], [("a.md", 3), ("b.md", 3)])
        self.assertEqual(hits[0][4], hits[1][4])

    def test_top_k_default_and_override(self):
        docs = {"a.md": "\n".join(["Year: 1"] + ["kappa line %d." % i for i in range(20)])}
        cand = self.ingest(SqliteBm25Candidate(), docs)
        self.assertEqual(len(cand.search("kappa", 1)), 8)
        self.assertEqual(len(cand.search("kappa", 1, depth=3)), 3)
        self.assertEqual(len(cand.search("kappa", 1, depth=100)), 20)

    def test_incremental_add_and_remove(self):
        cand = self.candidate()
        self.assertEqual(cand.search("oracle", 5), [])
        cand.add_document("d.md", "# D\nYear: 2\nThe oracle speaks of the kestrel.\n")
        hits = cand.search("oracle", 5)
        self.assertEqual([(h[1], h[2]) for h in hits], [("d.md", 3)])
        self.assertEqual([(h[1], h[2]) for h in cand.search("kestrel", 5)],
                         [("b.md", 3), ("d.md", 3)])
        cand.remove_document("d.md")
        self.assertEqual(cand.search("oracle", 5), [])
        self.assertEqual([(h[1], h[2]) for h in cand.search("kestrel", 5)],
                         [("b.md", 3)])

    def test_answer_reports_at_most_eight_refs(self):
        cand = self.ingest(SqliteBm25Candidate(), dict(
            self.DOCUMENTS, **{"e.md": "# E\nYear: 1\n" + "\n".join(
                "fleet note %d." % i for i in range(30))}))
        answer = cand.answer({"question": "fleet note", "as_of": 5})
        self.assertEqual(len(cand.last_evidence_refs()), 8)
        self.assertEqual(len(cand.last_evidence()), 8)
        self.assertEqual(answer, " ".join(cand.last_evidence()))
        empty = cand.answer({"question": "nothing matches zzz", "as_of": 5})
        self.assertEqual(empty, "unknown")
        self.assertEqual(cand.last_evidence_refs(), [])


class TestDenseHash(CorpusFixture):
    def test_embedding_is_l2_normalised(self):
        vector = HashEmbedder().embed("Orin Vale rules Tarsis!")
        self.assertEqual(len(vector), 256)
        self.assertAlmostEqual(dot(vector, vector), 1.0, places=12)

    def test_query_without_tokens_is_zero_vector(self):
        embedder = HashEmbedder()
        self.assertEqual(embedder.embed("!!! ??? ..."), [0.0] * 256)
        self.assertEqual(list(embedder.features("!!!")), [])

    def test_features_are_token_plus_padded_trigrams(self):
        # 'ab' -> '#ab#': trigrams '#ab' and 'ab#'.
        self.assertEqual(list(HashEmbedder().features("AB!")),
                         ["w:ab", "c:#ab", "c:ab#"])

    def test_identical_line_scores_one(self):
        cand = self.ingest(DenseHashCandidate(), {
            "a.md": "# A\nYear: 1\nOrin Vale rules Tarsis.\nThe fleet sails.\n"})
        hits = cand.search("Orin Vale rules Tarsis.", 5)
        self.assertEqual((hits[0][1], hits[0][2]), ("a.md", 3))
        self.assertAlmostEqual(hits[0][4], 1.0, places=12)
        for hit in hits:
            self.assertLessEqual(hit[4], 1.0 + 1e-12)

    def test_empty_token_query_no_hits(self):
        cand = self.ingest(DenseHashCandidate(), {"a.md": "# A\nYear: 1\nOrin Vale rules.\n"})
        self.assertEqual(cand.search("!!!", 5), [])

    def test_year_filter_and_zero_scores_excluded(self):
        cand = self.ingest(DenseHashCandidate(), {
            "a.md": "# A\nYear: 1\nZorvath commands the fleet.\n",
            "b.md": "# B\nYear: 8\nOrin Vale rules Tarsis.\n"})
        hits = cand.search("Orin Vale rules Tarsis.", 5)
        self.assertTrue(all(h[0] <= 5 for h in hits))
        self.assertNotIn("b.md", [h[1] for h in hits])

    def test_incremental_add_and_remove(self):
        cand = self.ingest(DenseHashCandidate(), {"a.md": "# A\nYear: 1\nAlpha alpha.\n"})
        self.assertEqual([h[1] for h in cand.search("omega", 5)], [])
        cand.add_document("b.md", "# B\nYear: 1\nOmega omega omega.\n")
        hits = cand.search("omega", 5)
        self.assertEqual([(h[1], h[2]) for h in hits], [("b.md", 3)])
        cand.remove_document("b.md")
        self.assertEqual(cand.search("omega", 5), [])
        self.assertEqual([h[1] for h in cand.search("alpha", 5)], ["a.md"])


class TestHybridHash(CorpusFixture):
    DOCUMENTS = {
        "a.md": "# A\nYear: 1\nOrin Vale rules Tarsis.\nThe fleet sails north.\n",
        "b.md": "# B\nYear: 2\nZorvath commands the fleet.\n",
        "c.md": "# C\nYear: 1\nTarsis is ruled by Orin.\n",
    }
    QUERY = "orin vale tarsis fleet"

    def test_fusion_scores_match_component_ranks(self):
        lexical = self.ingest(SqliteBm25Candidate(), dict(self.DOCUMENTS))
        dense = self.ingest(DenseHashCandidate(), dict(self.DOCUMENTS))
        hybrid = self.ingest(HybridHashCandidate(), dict(self.DOCUMENTS))
        lex = [(h[1], h[2]) for h in lexical.search(self.QUERY, 5, depth=100)]
        den = [(h[1], h[2]) for h in dense.search(self.QUERY, 5, depth=100)]
        expected = {}
        for rank, key in enumerate(lex, 1):
            expected[key] = expected.get(key, 0.0) + 1.0 / (60 + rank)
        for rank, key in enumerate(den, 1):
            expected[key] = expected.get(key, 0.0) + 1.0 / (60 + rank)
        fused = hybrid.search(self.QUERY, 5, depth=100)
        self.assertEqual({(h[1], h[2]) for h in fused}, set(expected))
        for hit in fused:
            self.assertAlmostEqual(hit[4], expected[(hit[1], hit[2])], places=12)
        keys = [(h[1], h[2]) for h in fused]
        self.assertEqual(keys, sorted(keys, key=lambda k: (-expected[k], k[0], k[1])))

    def test_depth_truncation(self):
        hybrid = self.ingest(HybridHashCandidate(), dict(self.DOCUMENTS))
        total = len(hybrid.search(self.QUERY, 5, depth=100))
        self.assertEqual(len(hybrid.search(self.QUERY, 5, depth=3)), min(3, total))
        self.assertEqual(len(hybrid.search(self.QUERY, 5)), min(8, total))

    def test_year_filter(self):
        hybrid = self.ingest(HybridHashCandidate(), dict(self.DOCUMENTS))
        hits = hybrid.search("zorvath commands fleet", 1)
        self.assertNotIn("b.md", [h[1] for h in hits])

    def test_incremental_add_and_remove(self):
        hybrid = self.ingest(HybridHashCandidate(), dict(self.DOCUMENTS))
        before = {(h[1], h[2]) for h in hybrid.search("oracle whispers", 5)}
        self.assertNotIn(("d.md", 3), before)
        hybrid.add_document("d.md", "# D\nYear: 1\nThe oracle whispers of old tarsis.\n")
        hits = hybrid.search("oracle whispers", 5)
        self.assertEqual((hits[0][1], hits[0][2]), ("d.md", 3))
        hybrid.remove_document("d.md")
        after = {(h[1], h[2]) for h in hybrid.search("oracle whispers", 5)}
        self.assertEqual(after, before)
        self.assertIn("c.md", [h[1] for h in hybrid.search(self.QUERY, 5)])


class TestRegistry(unittest.TestCase):
    def test_ten_retrievers_in_documented_order(self):
        self.assertEqual(registry.RETRIEVER_NAMES, (
            "sqlite-fts", "sqlite-bm25", "dense-hash", "dense-minilm",
            "dense-bge-small", "dense-qwen3-0.6b", "hybrid-hash",
            "hybrid-minilm", "hybrid-bge-small", "hybrid-qwen3-0.6b"))

    def test_architectures_and_models(self):
        architectures = {s.name: (s.architecture, s.model) for s in registry.RETRIEVERS}
        self.assertEqual(architectures["sqlite-fts"], ("exact-phrase", "-"))
        self.assertEqual(architectures["sqlite-bm25"], ("bm25", "-"))
        self.assertEqual(architectures["dense-hash"], ("dense", "hash"))
        self.assertEqual(architectures["hybrid-hash"], ("hybrid", "hash"))
        self.assertEqual(architectures["dense-qwen3-0.6b"], ("dense", "qwen3-0.6b"))
        self.assertEqual(architectures["hybrid-minilm"], ("hybrid", "minilm"))

    def test_availability_without_model_artifacts(self):
        environ = {"IVIK_MODEL_DIR": os.path.join(tempfile.mkdtemp(), "models")}
        for name in ("sqlite-fts", "sqlite-bm25", "dense-hash", "hybrid-hash"):
            self.assertIsNone(registry.unavailable_reason(name, environ))
        self.assertEqual(registry.unavailable_reason("dense-minilm", environ),
                         "model artifacts missing: minilm")
        self.assertEqual(registry.unavailable_reason("hybrid-bge-small", environ),
                         "model artifacts missing: bge-small")

    def test_manifest_mismatch_is_reported(self):
        model_dir = tempfile.mkdtemp()
        environ = {"IVIK_MODEL_DIR": model_dir}
        key = "minilm"
        os.makedirs(os.path.join(model_dir, key, "files"))
        file_path = os.path.join(model_dir, key, "files", "weights.bin")
        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write("weights")
        manifest = {"model": key, "files": {"weights.bin": "0" * 64}}
        with open(os.path.join(model_dir, key, "manifest.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(manifest, handle)
        self.assertEqual(registry.unavailable_reason("dense-minilm", environ),
                         "model artifacts do not match manifest: minilm")


class TestCli(unittest.TestCase):
    def cli(self, home, *args):
        env = dict(os.environ, IVIK_HOME=home,
                   IVIK_MODEL_DIR=os.path.join(home, "models"))
        return subprocess.run(
            [sys.executable, str(ROOT / "ivik.py")] + [str(a) for a in args],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.corpus = self.root / "corpus"
        write_corpus(str(self.corpus), {
            "a.md": "# A\nYear: 1\nZorvath commands the fleet.\nThe fleet sails north.\n"})

    def test_search_corpus_errors(self):
        result = self.cli(self.home, "search-corpus", "--corpus", self.corpus,
                          "--retriever", "nope", "--query", "x", "--as-of", 5)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), "error: unknown retriever: nope")
        result = self.cli(self.home, "search-corpus", "--corpus", self.corpus,
                          "--retriever", "sqlite-bm25", "--query", "x",
                          "--as-of", 5, "--depth", "0")
        self.assertEqual(result.stderr.strip(), "error: --depth must be at least 1")
        result = self.cli(self.home, "search-corpus", "--corpus", self.root / "missing",
                          "--retriever", "sqlite-bm25", "--query", "x", "--as-of", 5)
        self.assertEqual(result.stderr.strip(),
                         "error: corpus not found: %s" % (self.root / "missing"))

    def test_sqlite_fts_remains_unranked_with_na_scores(self):
        result = self.cli(self.home, "search-corpus", "--corpus", self.corpus,
                          "--retriever", "sqlite-fts", "--query", "fleet", "--as-of", 5)
        self.assertEqual(result.returncode, 0)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "SEARCH sqlite-fts hits=2")
        self.assertTrue(all("score=n/a" in line for line in lines[1:]))

    def test_search_corpus_depth(self):
        result = self.cli(self.home, "search-corpus", "--corpus", self.corpus,
                          "--retriever", "sqlite-bm25", "--query", "fleet",
                          "--as-of", "5", "--depth", "1")
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "SEARCH sqlite-bm25 hits=1")
        self.assertEqual(len(lines), 2)

    def test_list_retrievers_lines(self):
        result = self.cli(self.home, "list-retrievers")
        self.assertEqual(result.returncode, 0)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 10)
        self.assertEqual(lines[0], "RETRIEVER sqlite-fts architecture=exact-phrase "
                                   "model=- status=available")
        self.assertEqual(lines[1], "RETRIEVER sqlite-bm25 architecture=bm25 "
                                   "model=- status=available")
        self.assertEqual(lines[6], "RETRIEVER hybrid-hash architecture=hybrid "
                                   "model=hash status=available")

    def test_unavailable_retriever_search_reports_reason(self):
        result = self.cli(self.home, "search-corpus", "--corpus", self.corpus,
                          "--retriever", "dense-minilm", "--query", "fleet", "--as-of", 5)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(),
                         "error: retriever unavailable: dense-minilm: "
                         "model artifacts missing: minilm")


if __name__ == "__main__":
    unittest.main()
