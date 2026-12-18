"""Lexical retrievers.

`Bm25` is recall-eval baseline.py's retriever (SQLite FTS5, k1=1.2, b=0.75,
CJK runs split into character pairs), with its index kept on disk per set.

`AlphaBm25` is the IVIK Alpha's lexical scoring (ivik_alpha.retrieval:
stop list, light s-stemming, [a-z0-9]+ tokens, its own BM25 formula), over
an inverted index so it runs on corpora of 10^5 messages. Only its
`tokens` function is imported from the alpha; the alpha service, its
environment and its store are not touched.
"""
import collections
import math
import re
import sqlite3
import sys
import time

from .common import HERE, HOME

CJK = "぀-ヿ㐀-䶿一-鿿豈-﫿"
TOKEN = re.compile(f"[{CJK}]+|[^\\W_{CJK}]+")
CJK_RUN = re.compile(f"[{CJK}]+")


def tokens(text):
    """baseline.py's tokens, verbatim."""
    out = []
    for t in TOKEN.findall(text.lower()):
        if CJK_RUN.fullmatch(t):
            out += [t[i:i + 2] for i in range(len(t) - 1)] or [t]
        else:
            out.append(t)
    return out


class Bm25:
    def __init__(self, corpus):
        self.c = corpus
        path = HOME / "cache" / "bm25" / f"{corpus.name}.sqlite"
        fresh = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        if fresh:
            t0, c0 = time.time(), time.process_time()
            self.db.execute("CREATE VIRTUAL TABLE messages USING fts5(tokens, row UNINDEXED)")
            rows = [(" ".join(tokens(t)), i) for i, t in enumerate(corpus.text) if t]
            self.db.executemany("INSERT INTO messages VALUES (?, ?)", rows)
            self.db.commit()
            from .costs import record
            record(corpus.name, {"step": "bm25_index", "wall_s": round(time.time() - t0, 1),
                                 "cpu_s": round(time.process_time() - c0, 1), "rows": len(rows),
                                 "bytes": path.stat().st_size})

    def search(self, text, k):
        """Corpus rows of the k best messages, best first (FTS5 rank order)."""
        terms = sorted(set(tokens(text)))
        if not terms:
            return []
        query = " OR ".join(f'"{t}"' for t in terms)
        return [r for (r,) in self.db.execute(
            "SELECT row FROM messages WHERE messages MATCH ? ORDER BY bm25(messages) LIMIT ?", (query, k))]


def _alpha_tokens():
    sys.path.insert(0, str(HERE.parent.parent))  # ~/Code/ivik, for ivik_alpha
    try:
        from ivik_alpha.retrieval import tokens as alpha_tokens
    finally:
        sys.path.pop(0)
    return alpha_tokens


class AlphaBm25:
    """ivik_alpha.retrieval.bm25's scores, computed through an inverted index."""

    def __init__(self, corpus, k1=1.2, b=0.75):
        self.tok = _alpha_tokens()
        t0, c0 = time.time(), time.process_time()
        self.rows = [i for i, t in enumerate(corpus.text) if t]
        self.k1, self.b = k1, b
        self.len = []
        self.post = collections.defaultdict(list)
        for j, i in enumerate(self.rows):
            toks = self.tok(corpus.text[i])
            self.len.append(len(toks))
            for t, n in collections.Counter(toks).items():
                self.post[t].append((j, n))
        self.n = len(self.rows)
        self.avg = (sum(self.len) / self.n or 1.0) if self.n else 1.0
        self.build = {"step": "alpha_index", "wall_s": round(time.time() - t0, 1),
                      "cpu_s": round(time.process_time() - c0, 1), "rows": self.n}

    def scores(self, query):
        s = collections.defaultdict(float)
        for t in set(self.tok(query)):
            p = self.post.get(t)
            if not p:
                continue
            idf = math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5))
            for j, tf in p:
                s[j] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.len[j] / self.avg))
        return s

    def search(self, query, k):
        """Rows of the k best, as the alpha orders them (score, then id)."""
        s = self.scores(query)
        best = sorted(((v, j) for j, v in s.items() if v > 0), key=lambda x: (-x[0], x[1]))[:k]
        return [self.rows[j] for _, j in best]
