"""Factor K retrieval: claims extracted at ingestion, indexed beside the messages.

A claim points at the messages it cites (its sources). Arms:
  K1  claims as a second candidate generator: claim hits map to their first
      source; the pool is the RRF of message and claim candidates; the
      reranker reads message text.
  K2  K1's pool, but the reranker reads each message prefixed with the
      statements of the claims that cite it (document expansion).
  K3  the claim store alone: claims ranked (hybrid, then reranked on claim
      text), each hit shows the claim's first source message.
Replies stay single messages, so reply sizes stay comparable with the controls.
"""
import sqlite3
import time

from . import acquire
from .common import HOME
from .lexical import tokens


class Claims:
    def __init__(self, c, exs=None, require_complete=True):
        cache = acquire.Cache()
        self.c = c
        # look replies up by window key, not by the set label: a window whose text is identical in
        # two sets (e.g. untranslated code in sharegpt-en/zh) is extracted once, labelled with the first set
        import hashlib
        import json
        rows, self.missing = [], 0
        for ex in acquire.exchanges(c):
            for win in acquire.windows(c, ex):
                first, last = win[0][0], win[-1][0]
                user = "\n\n".join(p for _, p in win)
                key = hashlib.sha256(f"{acquire.prompt_sha()}|{c.sid[first]}|{user}".encode()).hexdigest()
                hit = cache.db.execute("SELECT reply FROM r WHERE key=?", (key,)).fetchone()
                if hit is None:
                    self.missing += 1
                    continue
                rows.append((c.sid[first], c.pos[first], c.pos[last], hit[0]))
        if require_complete and self.missing:
            raise RuntimeError(f"{c.name}: {self.missing} windows not extracted; K arms need the whole corpus")
        self.items = []  # (text, [corpus rows])
        for sid, first, last, reply in rows:
            for cl in json.loads(reply)["claims"]:
                src = [c.row[(sid, p)] for p in cl["sources"] if (sid, p) in c.row]
                if src:
                    text = f"{cl['subject']}: {cl['statement']}"
                    if cl.get("status") in ("proposed", "rejected", "uncertain"):
                        text += f" ({cl['status']})"
                    self.items.append((text, src))
        self.by_row = {}
        for text, src in self.items:
            for r in src:
                self.by_row.setdefault(r, []).append(text)
        self.covered = {(sid, p) for sid, first, last, _ in rows for p in range(first, last + 1)}
        self._bm = self._dense = None

    @property
    def bm(self):
        if self._bm is None:
            self._bm = sqlite3.connect(":memory:")
            self._bm.execute("CREATE VIRTUAL TABLE t USING fts5(tokens, i UNINDEXED)")
            self._bm.executemany("INSERT INTO t VALUES (?, ?)",
                                 [(" ".join(tokens(t)), i) for i, (t, _) in enumerate(self.items)])
        return self._bm

    @property
    def dense(self):
        if self._dense is None:
            from .neural import Dense
            texts = [t for t, _ in self.items]
            self._dense = Dense(self.c, texts=texts, tag=f"claims-{acquire.prompt_sha()}-{len(texts)}")
        return self._dense

    def search(self, question, k=100):
        terms = sorted(set(tokens(question)))
        lex = [i for (i,) in self.bm.execute(
            "SELECT i FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?",
            (" OR ".join(f'"{t}"' for t in terms), k))] if terms else []
        den = self.dense.search(question, k)
        from .arms import rrf
        return rrf(lex, den)

    def expanded(self, r, cap=1500):
        stm = self.by_row.get(r, [])
        head = "\n".join(stm)[:cap]
        return (head + "\n---\n" + self.c.text[r]) if head else self.c.text[r]
