"""Shared retrieval-and-answer logic for the baseline candidates.

Baselines differ only in how they locate lines mentioning a term; the
answer is composed from the most relevant retrieved lines.  Documents whose
``Year`` is greater than the question's ``as_of`` are ignored.
"""

import os
import re

STOP = set("""a an the of in on at to is are was were be by for from with and or
as year what which who whom whose where when how does do did that this these
those it its their his her there than then into out kind type living has have
had""".split())
_NAME = re.compile(r"[A-Z][A-Za-z']+(?: [A-Z][A-Za-z']+)*")
_WORD = re.compile(r"[a-z0-9]+")
_LEAD = {"as", "which", "what", "who", "in", "is", "the", "does", "how", "where", "when"}
MAX_LINES = 8


def stem(word):
    return word[:4]


def document_name(name):
    """Bare file name of a document reference (a path is accepted too)."""
    return os.path.basename(os.path.normpath(str(name)))


def year_of_lines(lines):
    """Year declared by a document's ``Year: <int>`` line (0 when absent)."""
    if len(lines) > 1 and lines[1].startswith("Year:"):
        try:
            return int(lines[1][5:].strip())
        except ValueError:
            return 0
    return 0


def read_corpus(corpus_dir):
    """Return {file name: (year, [lines])} for every Markdown document."""
    docs = {}
    for fname in sorted(os.listdir(corpus_dir)):
        if not fname.endswith(".md"):
            continue
        with open(os.path.join(corpus_dir, fname), encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        docs[fname] = (year_of_lines(lines), lines)
    return docs


def vocabulary(docs):
    vocab = set()
    for _year, lines in docs.values():
        for line in lines:
            vocab.update(stem(w) for w in _WORD.findall(line.lower()))
    return vocab


def names_in(text):
    found = []
    for match in _NAME.findall(text):
        words = match.split()
        while words and words[0].lower() in _LEAD:
            words = words[1:]
        if words:
            name = " ".join(words)
            if name not in found:
                found.append(name)
    return found


def compose_answer(question, search, vocab, evidence=None, evidence_refs=None):
    """search(term, as_of) -> list of (year, doc, lineno, text).

    When ``evidence`` is a list, the corpus lines the answer is composed from
    are appended to it (nothing is appended when no line is used), which is how
    instrumented candidates report evidence in their traces.
    """
    text = question["question"]
    as_of = question["as_of"]
    entities = names_in(text)
    ent_words = set()
    for ent in entities:
        ent_words.update(stem(w) for w in _WORD.findall(ent.lower()))
    content = [stem(w) for w in _WORD.findall(text.lower())
               if w not in STOP and not w.isdigit()]
    content = [s for s in content if s not in ent_words]
    if any(s not in vocab for s in content):
        return _emit("unknown", (), evidence)

    hits = {}
    seen_terms = set()
    first = []
    for ent in entities:
        for hit in search(ent, as_of):
            hits[(hit[1], hit[2])] = hit
            first.append(hit)
        seen_terms.add(ent)
    if not hits:
        return _emit("unknown", (), evidence)
    if " where " in " " + text.lower() + " ":
        for hit in list(first):
            for name in names_in(hit[3]):
                if name in seen_terms:
                    continue
                seen_terms.add(name)
                for h2 in search(name, as_of):
                    hits.setdefault((h2[1], h2[2]), h2)
    qstems = set(content)

    def score(hit):
        lstems = {stem(w) for w in _WORD.findall(hit[3].lower())}
        return (-len(qstems & lstems), -hit[0], hit[1], hit[2])

    best = sorted(hits.values(), key=score)[:MAX_LINES]
    if evidence_refs is not None:
        evidence_refs.extend({'document': h[1], 'line': h[2]} for h in best)
    return _emit(" ".join(h[3] for h in best), [h[3] for h in best], evidence)


def _emit(answer, lines, evidence):
    if evidence is not None:
        evidence.extend(lines)
    return answer


def is_content_line(line):
    return bool(line.strip()) and not line.startswith("# ") and not line.startswith("Year:")
