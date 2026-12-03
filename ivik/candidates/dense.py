"""Dense retrievers: exact cosine similarity over L2-normalised embeddings.

No vector database and no approximate index: every candidate line's vector is
compared with the query vector by a dot product (both are L2-normalised, so
the dot product is the cosine). ``HashEmbedder`` is the standard-library
reference embedding:

* tokens are the lowercase ``[a-z0-9]+`` matches of the text;
* each text's features are every token as ``w:<token>`` and every character
  trigram of ``#<token>#`` as ``c:<trigram>``;
* a feature hashes to ``int(sha256(feature utf-8).hexdigest(), 16) % 256`` and
  contributes +1 to that dimension;
* the count vector is L2-normalised.

A query without a single ``[a-z0-9]`` character embeds to the zero vector and
retrieves nothing; lines whose score is ``<= 0`` are excluded.
"""

import hashlib
import math
import re

from .base import Candidate
from .common import (document_name, is_content_line, read_corpus,
                     year_of_lines)

_TOKEN = re.compile(r"[a-z0-9]+")
DEFAULT_TOP_K = 8


class HashEmbedder:
    """The stdlib reference embedding: 256-d hashed token/trigram counts."""

    key = "hash"
    dim = 256

    @staticmethod
    def features(text):
        for token in _TOKEN.findall(text.lower()):
            yield "w:" + token
            padded = "#" + token + "#"
            for i in range(len(padded) - 2):
                yield "c:" + padded[i:i + 3]

    def embed_query(self, text):
        """Reference embedding has no query instruction: embed as-is."""
        return self.embed(text)

    def embed(self, text):
        """L2-normalised hashed feature-count vector (zero for no tokens)."""
        counts = [0.0] * self.dim
        for feature in self.features(text):
            index = int(hashlib.sha256(feature.encode("utf-8")).hexdigest(), 16) \
                % self.dim
            counts[index] += 1.0
        norm = math.sqrt(sum(value * value for value in counts))
        if norm == 0.0:
            return counts
        return [value / norm for value in counts]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class DenseCandidate(Candidate):
    """Exact cosine retrieval over an embedder; subclasses name the model."""

    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    ranked = True
    evidence = ()
    embedder_factory = HashEmbedder

    def ingest(self, corpus_dir, config):
        self.corpus_dir = corpus_dir
        self.top_k = int(config.get("top_k", DEFAULT_TOP_K))
        self.embedder = self.make_embedder()
        self.docs = read_corpus(corpus_dir)
        self.entries = []  # [year, doc, lineno, text, vector] best-first order
        pending = []
        for fname, (year, lines) in sorted(self.docs.items()):
            for n, line in enumerate(lines):
                if is_content_line(line):
                    pending.append([year, fname, n + 1, line])
        for entry, vector in zip(pending, self.embed_texts([e[3] for e in pending])):
            entry.append(vector)
            self.entries.append(entry)
        self.evidence = []

    def make_embedder(self):
        """Instantiate this retriever's embedder (override for model runs)."""
        return self.embedder_factory()

    def embed_texts(self, texts):
        """Embed a batch of documents; embedders may offer a fast path."""
        embed_many = getattr(self.embedder, "embed_many", None)
        if embed_many is not None:
            return embed_many(texts)
        return [self.embedder.embed(text) for text in texts]

    def _text_of(self, name, text):
        """Document text, read from the corpus directory when not given."""
        if text is not None:
            return text
        import os
        with open(name if os.path.isfile(name) else os.path.join(
                self.corpus_dir, name), encoding="utf-8") as handle:
            return handle.read()

    def add_document(self, name, text=None):
        """Embed one new document incrementally (no corpus re-embed)."""
        text = self._text_of(name, text)
        name = document_name(name)
        lines = text.split("\n")
        year = year_of_lines(lines)
        self.docs[name] = (year, lines)
        self.entries = [e for e in self.entries if e[1] != name]
        vectors = self.embed_texts([line for line in lines if is_content_line(line)])
        n = 0
        for line in lines:
            n += 1
            if is_content_line(line):
                self.entries.append([year, name, n, line, vectors.pop(0)])

    def remove_document(self, name):
        """Drop one document's vectors incrementally (no corpus re-embed)."""
        name = document_name(name)
        self.docs.pop(name, None)
        self.entries = [e for e in self.entries if e[1] != name]

    def search(self, term, as_of, depth=None):
        """Ranked hits: (year, doc, lineno, text, cosine score), best first.

        Lines with score ``<= 0`` and lines of documents newer than ``as_of``
        are excluded; a query without ``[a-z0-9]`` characters matches nothing.
        ``depth`` overrides the configured top-K (default 8).
        """
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        embed_query = getattr(self.embedder, "embed_query", self.embedder.embed)
        query = embed_query(term)
        if not any(query):
            return []
        hits = []
        for year, doc, lineno, text, vector in self.entries:
            if year > as_of:
                continue
            score = dot(query, vector)
            if score > 0.0:
                hits.append((year, doc, lineno, text, score))
        hits.sort(key=lambda hit: (-hit[4], hit[1], hit[2]))
        return hits[:depth]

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

    def storage_bytes(self):
        # Vectors live in the worker's memory; nothing is written to disk.
        return len(self.entries) * self.embedder.dim * 8 if self.entries else 0


class DenseHashCandidate(DenseCandidate):
    name = "dense-hash"
    model = "hash"


class DenseModelCandidate(DenseCandidate):
    """Dense retrieval with an optional local model (torch/transformers).

    The heavy inference dependencies are imported lazily by the embedder,
    only when a model-backed retriever actually runs inside the worker; the
    controller refuses to start such a worker unless the artifacts verified
    and the dependency is importable. The model directory and the device
    setting reach the worker through the setup message (as IVIK_MODEL_DIR /
    IVIK_EMBED_DEVICE), never through the candidate configuration.
    """

    model_key = None

    def make_embedder(self):
        from .embed import TorchModelEmbedder
        return TorchModelEmbedder(self.model_key)


class DenseMinilmCandidate(DenseModelCandidate):
    name = "dense-minilm"
    model = "minilm"
    model_key = "minilm"


class DenseBgeSmallCandidate(DenseModelCandidate):
    name = "dense-bge-small"
    model = "bge-small"
    model_key = "bge-small"


class DenseQwen3Candidate(DenseModelCandidate):
    name = "dense-qwen3-0.6b"
    model = "qwen3-0.6b"
    model_key = "qwen3-0.6b"
