"""Baseline: SQLite full-text index over corpus lines."""

import os
import sqlite3

from .base import Candidate
from .common import (compose_answer, document_name, is_content_line,
                     read_corpus, vocabulary, year_of_lines)


class SqliteFtsCandidate(Candidate):
    name = "sqlite-fts"
    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    evidence = ()

    def ingest(self, corpus_dir, config):
        work = config.get("work_dir") or corpus_dir
        os.makedirs(work, exist_ok=True)
        self.path = os.path.join(work, "sqlite-fts.db")
        if os.path.exists(self.path):
            os.remove(self.path)
        self.corpus_dir = corpus_dir
        docs = read_corpus(corpus_dir)
        self.docs = docs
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
        self.vocab = self.vocab | vocabulary({name: self.docs[name]})

    def remove_document(self, name):
        """Drop one document from the index incrementally (no re-ingest)."""
        name = document_name(name)
        self.docs.pop(name, None)
        self.db.execute("DELETE FROM lines WHERE doc = ?", (name,))
        self.db.commit()
        self.vocab = vocabulary(self.docs)

    def search(self, term, as_of):
        phrase = '"%s"' % term.replace('"', '""')
        cur = self.db.execute(
            "SELECT year, doc, lineno, text FROM lines WHERE lines MATCH ? "
            "AND CAST(year AS INTEGER) <= ? ORDER BY doc, lineno",
            ("text : " + phrase, as_of))
        return [(int(y), d, int(n), t) for y, d, n, t in cur.fetchall()]

    def answer(self, question):
        self.evidence = []
        self.evidence_refs = []
        return compose_answer(question, self.search, self.vocab, self.evidence, self.evidence_refs)

    def last_evidence(self):
        return list(self.evidence)

    def last_evidence_refs(self):
        return list(getattr(self, 'evidence_refs', []))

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
