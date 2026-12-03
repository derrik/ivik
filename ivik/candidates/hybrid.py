"""Hybrid retrievers: reciprocal rank fusion of sqlite-bm25 and dense-<model>.

Both component retrievers are run for the same query and as_of, each keeping
its own top 100. A line's fusion score is ``sum(1 / (60 + rank))`` over the
components that returned it (rank is 1-based; a line absent from a component
list contributes nothing). Fused lines are sorted by score descending, then
document name, then line number, and truncated to the configured top-K
(default 8).
"""

from .base import Candidate
from .bm25 import SqliteBm25Candidate
from .dense import (DenseBgeSmallCandidate, DenseHashCandidate,
                    DenseMinilmCandidate, DenseQwen3Candidate)

RRF_K = 60
COMPONENT_DEPTH = 100
DEFAULT_TOP_K = 8


class HybridCandidate(Candidate):
    """RRF fusion of two component retrievers (lexical and dense)."""

    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    ranked = True
    evidence = ()
    lexical_factory = SqliteBm25Candidate
    dense_factory = DenseHashCandidate

    def ingest(self, corpus_dir, config):
        self.corpus_dir = corpus_dir
        self.top_k = int(config.get("top_k", DEFAULT_TOP_K))
        self.lexical = self.lexical_factory()
        self.dense = self.dense_factory()
        self.lexical.ingest(corpus_dir, config)
        self.dense.ingest(corpus_dir, config)
        self.evidence = []

    def add_document(self, name, text=None):
        """Add one document to both component indices incrementally."""
        self.lexical.add_document(name, text)
        self.dense.add_document(name, text)

    def remove_document(self, name):
        """Remove one document from both component indices incrementally."""
        self.lexical.remove_document(name)
        self.dense.remove_document(name)

    def fuse(self, term, as_of, depth=None):
        """(fused hits, component rank maps) for one query; hits ranked."""
        lexical = self.lexical.search(term, as_of, depth=COMPONENT_DEPTH)
        dense = self.dense.search(term, as_of, depth=COMPONENT_DEPTH)
        ranks = {"sqlite-bm25": {}, "dense": {}}
        meta = {}
        scores = {}
        for source, hits in (("sqlite-bm25", lexical), ("dense", dense)):
            for rank, hit in enumerate(hits, 1):
                key = (hit[1], hit[2])
                ranks[source][key] = rank
                scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
                meta.setdefault(key, hit)
        fused = [(meta[key][0], key[0], key[1], meta[key][3], score)
                 for key, score in scores.items()]
        fused.sort(key=lambda hit: (-hit[4], hit[1], hit[2]))
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        return fused[:depth], ranks

    def search(self, term, as_of, depth=None):
        """Ranked hits: (year, doc, lineno, text, fusion score), best first."""
        fused, _ranks = self.fuse(term, as_of, depth=depth)
        return fused

    def answer(self, question):
        self.evidence = []
        self.evidence_refs = []
        hits = self.search(question["question"], question["as_of"])
        self.evidence = [hit[3] for hit in hits]
        self.evidence_refs = [{"document": hit[1], "line": hit[2]} for hit in hits]
        return " ".join(self.evidence) if hits else "unknown"

    def last_evidence(self):
        return list(self.evidence)

    def last_evidence_refs(self):
        return list(getattr(self, "evidence_refs", []))

    def close(self):
        self.lexical.close()
        self.dense.close()

    def storage_bytes(self):
        return self.lexical.storage_bytes() + self.dense.storage_bytes()


class HybridHashCandidate(HybridCandidate):
    name = "hybrid-hash"
    model = "hash"


class HybridMinilmCandidate(HybridCandidate):
    name = "hybrid-minilm"
    model = "minilm"
    dense_factory = DenseMinilmCandidate


class HybridBgeSmallCandidate(HybridCandidate):
    name = "hybrid-bge-small"
    model = "bge-small"
    dense_factory = DenseBgeSmallCandidate


class HybridQwen3Candidate(HybridCandidate):
    name = "hybrid-qwen3-0.6b"
    model = "qwen3-0.6b"
    dense_factory = DenseQwen3Candidate
