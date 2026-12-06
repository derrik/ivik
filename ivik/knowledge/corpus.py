"""Corpus documents: Year line parsing and sentence spans (constraint G1)."""

import hashlib
import os
import re

from ivik.knowledge import KnowledgeError

_YEAR = re.compile(r"^Year: (-?\d+)$")


class Document:
    def __init__(self, name, sha256, year, lines):
        self.name = name
        self.sha256 = sha256
        self.year = year
        self.lines = lines  # lines[0] is line 1

    def body(self):
        """Yield (line_number, text) for lines 3+."""
        for index in range(2, len(self.lines)):
            yield index + 1, self.lines[index]


def sentence_spans(line):
    """Return [(start, end)] of sentences in a line, spaces excluded."""
    spans = []
    start = 0
    n = len(line)
    while start < n and line[start] == " ":
        start += 1
    i = start
    while i < n:
        if line[i] in ".!?" and (i + 1 == n or line[i + 1] == " "):
            spans.append((start, i + 1))
            i += 1
            while i < n and line[i] == " ":
                i += 1
            start = i
        else:
            i += 1
    if start < n:
        end = n
        while end > start and line[end - 1] == " ":
            end -= 1
        if end > start:
            spans.append((start, end))
    return spans


def load_corpus(directory):
    if not os.path.isdir(directory):
        raise KnowledgeError("corpus not found: %s" % directory)
    names = sorted(n for n in os.listdir(directory)
                   if n.endswith(".md")
                   and os.path.isfile(os.path.join(directory, n)))
    if not names:
        raise KnowledgeError("corpus has no documents: %s" % directory)
    documents = []
    for name in names:
        with open(os.path.join(directory, name), "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8", errors="replace")
        lines = [l.rstrip("\r") for l in text.split("\n")]
        match = _YEAR.match(lines[1]) if len(lines) > 1 else None
        if not match:
            raise KnowledgeError("document has no Year line: %s" % name)
        documents.append(Document(name, hashlib.sha256(raw).hexdigest(),
                                  int(match.group(1)), lines))
    return documents
