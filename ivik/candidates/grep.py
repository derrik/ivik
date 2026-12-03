"""Baseline: line search over Markdown files with ripgrep (or pure Python)."""

import shutil
import subprocess

from .base import Candidate
from .common import compose_answer, is_content_line, read_corpus, vocabulary


class GrepCandidate(Candidate):
    name = "grep"
    role = "baseline"
    instrumented = True
    evidence = ()

    def ingest(self, corpus_dir, config):
        self.dir = corpus_dir
        self.docs = read_corpus(corpus_dir)
        self.vocab = vocabulary(self.docs)
        self.rg = shutil.which("rg")
        self.evidence = []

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
        return compose_answer(question, self.search, self.vocab, self.evidence)

    def last_evidence(self):
        return list(self.evidence)
