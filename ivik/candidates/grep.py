"""Baseline: line search over Markdown files with ripgrep (or pure Python)."""

import os
import shutil
import subprocess

from .base import Candidate
from .common import (compose_answer, document_name, is_content_line,
                     read_corpus, vocabulary, year_of_lines)


class GrepCandidate(Candidate):
    name = "grep"
    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    evidence = ()

    def ingest(self, corpus_dir, config):
        self.dir = corpus_dir
        self.docs = read_corpus(corpus_dir)
        self.vocab = vocabulary(self.docs)
        self.rg = shutil.which("rg")
        self.evidence = []

    def _text_of(self, name, text):
        """Document text, read from disk when it was not handed over."""
        if text is not None:
            return text
        path = name if os.path.isfile(name) else os.path.join(self.dir, name)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def add_document(self, name, text=None):
        """Index one new document incrementally (no corpus re-ingest)."""
        text = self._text_of(name, text)
        name = document_name(name)
        lines = text.split("\n")
        self.docs[name] = (year_of_lines(lines), lines)
        self.vocab = self.vocab | vocabulary({name: self.docs[name]})
        # Keep the on-disk corpus in step so line search finds the new file.
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as handle:
            handle.write(text)

    def remove_document(self, name):
        """Drop one document from the index incrementally (no re-ingest)."""
        name = document_name(name)
        self.docs.pop(name, None)
        self.vocab = vocabulary(self.docs)
        path = os.path.join(self.dir, name)
        if os.path.isfile(path):
            os.remove(path)

    def _search_rg(self, term):
        proc = subprocess.run(
            [self.rg, "-F", "-i", "-n", "--no-heading", "--with-filename",
             "--glob", "*.md", "-e", term, self.dir],
            capture_output=True, text=True, check=False)
        if proc.returncode not in (0, 1):
            raise RuntimeError("rg failed: %s" % proc.stderr.strip())
        found = []
        prefix = self.dir.rstrip("/") + "/"
        for row in proc.stdout.splitlines():
            if not row.startswith(prefix):
                continue
            fname, _, rest = row[len(prefix):].partition(":")
            num, _, text = rest.partition(":")
            found.append((fname, int(num), text))
        return found

    def _search_py(self, term):
        low = term.lower()
        return [(fname, n + 1, line)
                for fname, (_y, lines) in self.docs.items()
                for n, line in enumerate(lines) if low in line.lower()]

    def search(self, term, as_of):
        raw = self._search_rg(term) if self.rg else self._search_py(term)
        out = []
        for fname, num, text in raw:
            if fname not in self.docs or not is_content_line(text):
                continue
            year = self.docs[fname][0]
            if year <= as_of:
                out.append((year, fname, num, text))
        return out

    def answer(self, question):
        self.evidence = []
        self.evidence_refs = []
        return compose_answer(question, self.search, self.vocab, self.evidence, self.evidence_refs)

    def last_evidence(self):
        return list(self.evidence)

    def last_evidence_refs(self):
        return list(getattr(self, 'evidence_refs', []))
