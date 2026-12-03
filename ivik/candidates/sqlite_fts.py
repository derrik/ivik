"""Baseline: SQLite full-text index over corpus lines."""

import os
import sqlite3

from .base import Candidate
from .common import compose_answer, is_content_line, read_corpus, vocabulary


class SqliteFtsCandidate(Candidate):
    name = "sqlite-fts"
    role = "baseline"
    instrumented = True
    evidence = ()

    def ingest(self, corpus_dir, config):
        work = config.get("work_dir") or corpus_dir
        os.makedirs(work, exist_ok=True)
        self.path = os.path.join(work, "sqlite-fts.db")
        if os.path.exists(self.path):
            os.remove(self.path)
        docs = read_corpus(corpus_dir)
        self.vocab = vocabulary(docs)
        self.db = sqlite3.connect(self.path)
        self.db.execute("CREATE VIRTUAL TABLE lines USING fts5("
                        "text, doc UNINDEXED, lineno UNINDEXED, year UNINDEXED)")
        rows = [(line, fname, n + 1, year)
                for fname, (year, lines) in docs.items()
                for n, line in enumerate(lines) if is_content_line(line)]
        self.db.executemany("INSERT INTO lines VALUES (?,?,?,?)", rows)
        self.db.commit()
        self.evidence = []

    def search(self, term, as_of):
        phrase = '"%s"' % term.replace('"', '""')
        cur = self.db.execute(
            "SELECT year, doc, lineno, text FROM lines WHERE lines MATCH ? "
            "AND CAST(year AS INTEGER) <= ? ORDER BY doc, lineno",
            ("text : " + phrase, as_of))
        return [(int(y), d, int(n), t) for y, d, n, t in cur.fetchall()]

    def answer(self, question):
        self.evidence = []
        return compose_answer(question, self.search, self.vocab, self.evidence)

    def last_evidence(self):
        return list(self.evidence)

    def storage_bytes(self):
        try:
            self.db.commit()
            return os.path.getsize(self.path)
        except (AttributeError, OSError):
            return 0
