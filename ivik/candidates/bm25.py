"""Ranked lexical baseline: SQLite FTS5 BM25 over corpus content lines.

One evidence unit is one content line. A query is turned into its distinct
lowercase ``[a-z0-9]+`` tokens, each phrase-quoted and joined by ``OR``;
``sqlite-fts`` exact-phrase behavior is untouched. The BM25 score is
``-bm25()`` (SQLite defaults k1=1.2, b=0.75); hits are ranked by score
descending, then document name, then line number, and truncated to the
configured top-K (default 8). Documents whose ``Year`` exceeds ``as_of``
never produce hits.
"""

import os
import re
import sqlite3

from .base import Candidate
from .common import (document_name, is_content_line, read_corpus,
                     year_of_lines)

_TOKEN = re.compile(r"[a-z0-9]+")
DEFAULT_TOP_K = 8


def bm25_tokens(text):
    """Distinct lowercase ``[a-z0-9]+`` tokens, first-seen order."""
    seen = []
    for token in _TOKEN.findall(text.lower()):
        if token not in seen:
            seen.append(token)
    return seen


def bm25_query(text):
    """OR of the quoted tokens of ``text`` ('' when it has none)."""
    return " OR ".join('"%s"' % token for token in bm25_tokens(text))


class SqliteBm25Candidate(Candidate):
    name = "sqlite-bm25"
    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    ranked = True
    evidence = ()

    def ingest(self, corpus_dir, config):
        work = config.get("work_dir") or corpus_dir
        os.makedirs(work, exist_ok=True)
        self.path = os.path.join(work, "%s.db" % self.name)
        if os.path.exists(self.path):
            os.remove(self.path)
        self.corpus_dir = corpus_dir
        self.top_k = int(config.get("top_k", DEFAULT_TOP_K))
        docs = read_corpus(corpus_dir)
        self.docs = docs
        self.db = sqlite3.connect(self.path)
        self.db.execute("CREATE VIRTUAL TABLE lines USING fts5("
                        "text, doc UNINDEXED, lineno UNINDEXED, year UNINDEXED)")
        rows = [(line, fname, n + 1, year)
                for fname, (year, lines) in docs.items()
                for n, line in enumerate(lines) if is_content_line(line)]
        self.db.executemany("INSERT INTO lines VALUES (?,?,?,?)", rows)
        self.db.commit()
        self.evidence = []

    def _text_of(self, name, text):
        """Document text, read from the corpus directory when not given."""
        if text is not None:
            return text
        with open(name if os.path.isfile(name) else os.path.join(
                self.corpus_dir, name), encoding="utf-8") as handle:
            return handle.read()

    def add_document(self, name, text=None):
        """Index one new document incrementally (no corpus re-ingest)."""
        text = self._text_of(name, text)
        name = document_name(name)
        lines = text.split("\n")
        year = year_of_lines(lines)
        self.docs[name] = (year, lines)
        self.db.executemany("INSERT INTO lines VALUES (?,?,?,?)",
                            [(line, name, n + 1, year) for n, line in enumerate(lines)
                             if is_content_line(line)])
        self.db.commit()

    def remove_document(self, name):
        """Drop one document from the index incrementally (no re-ingest)."""
        name = document_name(name)
        self.docs.pop(name, None)
        self.db.execute("DELETE FROM lines WHERE doc = ?", (name,))
        self.db.commit()

    def search(self, term, as_of, depth=None):
        """Ranked hits: (year, doc, lineno, text, score), best first.

        ``depth`` overrides the configured top-K; the default is the
        ingest-time top_k (8). An empty-token query matches nothing.
        """
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        query = bm25_query(term)
        if not query:
            return []
        cur = self.db.execute(
            "SELECT year, doc, lineno, text, bm25(lines) AS s FROM lines "
            "WHERE lines MATCH ? AND CAST(year AS INTEGER) <= ?",
            (query, as_of))
        hits = [(int(y), d, int(n), t, -s) for y, d, n, t, s in cur.fetchall()]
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

    def close(self):
        """Close the index database (it stays on disk)."""
        db, self.db = getattr(self, "db", None), None
        if db is not None:
            try:
                db.close()
            except sqlite3.Error:
                pass

    def storage_bytes(self):
        try:
            if self.db is not None:
                self.db.commit()
            return os.path.getsize(self.path)
        except (AttributeError, OSError, sqlite3.Error):
            return 0
