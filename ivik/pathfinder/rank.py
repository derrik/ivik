"""Ranking stage: one score per pool line (higher is better)."""

import math

from ivik.candidates.dense import (DenseMinilmCandidate, HashEmbedder, dot)
from ivik.candidates.lexicon import tokens

K1 = 1.2
B = 0.75


def bm25_scores(query, texts, corpus_texts):
    """Okapi BM25 of ``texts``, statistics over ``corpus_texts``."""
    documents = [set(tokens(text)) for text in corpus_texts]
    count = len(documents)
    average = (sum(len(tokens(t)) for t in corpus_texts) / count) if count else 0.0
    terms = sorted(set(tokens(query)))
    idf = {}
    for term in terms:
        n = sum(1 for document in documents if term in document)
        idf[term] = math.log(1.0 + (count - n + 0.5) / (n + 0.5))
    scores = []
    for text in texts:
        words = tokens(text)
        norm = K1 * (1.0 - B + B * (len(words) / average if average else 0.0))
        score = 0.0
        for term in terms:
            tf = words.count(term)
            if tf:
                score += idf[term] * tf * (K1 + 1.0) / (tf + norm)
        scores.append(score)
    return scores


class Ranker:
    """``scores(query, pool lines, all permitted texts)`` for one ranker."""

    def __init__(self, name):
        if name not in ("hop", "bm25", "hash", "minilm", "hop-bm25"):
            raise KeyError(name)
        self.name = name
        self._embedder = None
        self._vectors = {}  # text -> embedding

    def _dense(self, query, texts):
        if self._embedder is None:
            self._embedder = (HashEmbedder() if self.name == "hash"
                              else DenseMinilmCandidate().make_embedder())
        if not texts:
            return []
        missing = sorted(set(texts) - set(self._vectors))
        if missing:
            many = getattr(self._embedder, "embed_many", None)
            vectors = (many(missing) if many is not None
                       else [self._embedder.embed(t) for t in missing])
            self._vectors.update(zip(missing, vectors))
        wanted = self._embedder.embed_query(query)
        return [dot(wanted, self._vectors[text]) for text in texts]

    def scores(self, query, lines, corpus_texts):
        texts = [item.text for item in lines]
        if self.name == "hop":
            return [1.0 / (1 + item.hop) for item in lines]
        if self.name in ("hash", "minilm"):
            return self._dense(query, texts)
        lexical = bm25_scores(query, texts, corpus_texts)
        if self.name == "bm25":
            return lexical
        top = max(lexical, default=0.0)
        return [(0.5 * score / top if top > 0 else 0.0) + 0.5 / (1 + item.hop)
                for score, item in zip(lexical, lines)]


def rank_order(lines, scores):
    """[(line, score)] best first; ties keep explorer order."""
    return sorted(zip(lines, scores), key=lambda p: (-p[1], p[0].index))
