"""The six conventional arms and the deterministic reader.

An evidence line is ``(year, document, line number, text)``.  Each arm exposes
what it ingested, what its queryable index holds and what it delivers for a
question; it is given only the question text and the as-of year (the
gold-evidence arm alone is handed the gold line references).
"""

import re

from ivik.candidates.bm25 import SqliteBm25Candidate
from ivik.candidates.common import is_content_line, read_corpus
from ivik.candidates.dense import DenseHashCandidate
from ivik.candidates.graph import GraphH3Candidate
from ivik.knowledge import grammar, identity
from ivik.knowledge.corpus import Document
from ivik.knowledge.store import facts
from ivik.world.generator import _OCCUPATIONS

from .generator import TEMPLATES

RETRIEVAL_BUDGET = 256       #: words: bm25, dense-hash, connected
FULL_CONTEXT_BUDGET = 4096   #: words: full-context
_ALL = 10 ** 9               #: search depth: rank everything, then budget


def words(text):
    return len(text.split())


def within_budget(lines, budget):
    """The longest prefix of ``lines`` with at most ``budget`` words."""
    chosen, used = [], 0
    for line in lines:
        used += words(line[3])
        if used > budget:
            break
        chosen.append(line)
    return chosen


class Arm:
    """Base arm: holds every content line, delivers nothing (``none``)."""

    def __init__(self, corpus_dir, work_dir):
        self.lines = {}  # (document, number) -> line, in document order
        for name, (year, lines) in sorted(read_corpus(corpus_dir).items()):
            for number, text in enumerate(lines, 1):
                if is_content_line(text):
                    self.lines[(name, number)] = (year, name, number, text)

    def ingested(self):
        return set(self.lines)

    def indexed(self, as_of):
        return self.ingested()

    def deliver(self, question, as_of, gold=None):
        return []

    def close(self):
        pass


class Bm25Arm(Arm):
    def __init__(self, corpus_dir, work_dir):
        super().__init__(corpus_dir, work_dir)
        self.retriever = SqliteBm25Candidate()
        self.retriever.ingest(corpus_dir, {"work_dir": work_dir})
        self._index = {(d, int(n)) for d, n in self.retriever.db.execute(
            "SELECT doc, lineno FROM lines")}

    def ingested(self):
        return self._index

    def deliver(self, question, as_of, gold=None):
        hits = self.retriever.search(question, as_of, depth=_ALL)
        return within_budget([hit[:4] for hit in hits], RETRIEVAL_BUDGET)

    def close(self):
        self.retriever.close()


class DenseHashArm(Arm):
    def __init__(self, corpus_dir, work_dir):
        super().__init__(corpus_dir, work_dir)
        self.retriever = DenseHashCandidate()
        self.retriever.ingest(corpus_dir, {})
        self._index = {(e[1], e[2]) for e in self.retriever.entries}

    def ingested(self):
        return self._index

    def deliver(self, question, as_of, gold=None):
        hits = self.retriever.search(question, as_of, depth=_ALL)
        return within_budget([hit[:4] for hit in hits], RETRIEVAL_BUDGET)


class _CachedGraph(GraphH3Candidate):
    """graph-h3 over a fixed corpus: one lexicon and graph per as-of year."""

    def ingest(self, corpus_dir, config):
        super().ingest(corpus_dir, config)
        self._built = {}

    def _build(self, as_of):
        if as_of not in self._built:
            self._built[as_of] = super()._build(as_of)
        return self._built[as_of]


class ConnectedArm(Arm):
    """Knowledge-store facts about the question's entities, then graph-h3."""

    def __init__(self, corpus_dir, work_dir):
        super().__init__(corpus_dir, work_dir)
        self.graph = _CachedGraph()
        self.graph.ingest(corpus_dir, {})
        self.claims = []  # (document year, raw claims) per document
        for name, (year, lines) in sorted(self.graph.docs.items()):
            document = Document(name, "", year, lines)
            self.claims.append((year, grammar.extract(document)[0]))
        self._stores = {}

    def ingested(self):
        return {(name, number)
                for parsed in self.graph._parsed.values()
                for name, number, _text, _parse in parsed}

    def _store(self, as_of):
        if as_of not in self._stores:
            raw = [claim for year, claims in self.claims if year <= as_of
                   for claim in claims]
            self._stores[as_of] = {"claims": identity.resolve(raw)[1]}
        return self._stores[as_of]

    def indexed(self, as_of):
        _lexicon, graph = self.graph._build(as_of)
        keys = set()
        for sources in graph.sources.values():
            keys.update(sources)
        for attributes in graph.attributes.values():
            keys.update(attributes)
        for claim in self._store(as_of)["claims"]:
            keys.update((p["document"], p["line"]) for p in claim["provenance"])
        return keys

    def deliver(self, question, as_of, gold=None):
        lexicon, _graph = self.graph._build(as_of)
        keys = []
        for entity in lexicon.mentions(question):
            for fact in facts(self._store(as_of), {"name": entity}, as_of)[0]:
                for source in fact[3]:
                    document, _, number = source.rpartition(":")
                    keys.append((document, int(number)))
        keys.extend((hit[1], hit[2]) for hit in
                    self.graph.search(question, as_of, depth=_ALL))
        return within_budget([self.lines[key] for key in dict.fromkeys(keys)],
                             RETRIEVAL_BUDGET)


class FullContextArm(Arm):
    def deliver(self, question, as_of, gold=None):
        return within_budget([line for line in self.lines.values()
                              if line[0] <= as_of], FULL_CONTEXT_BUDGET)


class GoldEvidenceArm(Arm):
    def deliver(self, question, as_of, gold=None):
        return [self.lines[tuple(ref)] for ref in gold]


ARM_CLASSES = {"none": Arm, "bm25": Bm25Arm, "dense-hash": DenseHashArm,
               "connected": ConnectedArm, "full-context": FullContextArm,
               "gold-evidence": GoldEvidenceArm}


# -- deterministic reader ----------------------------------------------------

_FROM_YEAR = re.compile(r"^From year (\d+), (.+)$")
_JOBS = "|".join(_OCCUPATIONS)

# (relation, pattern); group ``v`` is the value, the other groups the key.
_FACTS = tuple((relation, re.compile(pattern)) for relation, pattern in (
    ("leader", r"[Tt]he (?P<a>.+?) is led by (?P<v>.+)\."),
    ("leader", r"[Tt]he leader of the (?P<a>.+?) is (?P<v>.+)\."),
    ("residence", r"(?P<a>.+?) lives in (?P<v>.+?) on the planet .+\."),
    ("control", r"(?P<a>.+?) is controlled by the (?P<v>.+)\."),
    ("occupation", r"(?P<a>.+?) is an? (?P<v>%s)\." % _JOBS),
    ("climate", r"The climate of (?P<a>.+?) is (?P<v>.+)\."),
    ("star", r"The star of the (?P<a>.+?) system is an? (?P<v>.+)\."),
    ("first", r"The (?P<a>.+?) procedure begins when you (?P<v>.+)\."),
    ("next", r"Once the (?P<a>.+?) is \w+, (?P<v>.+)\."),
    ("instance", r"(?P<a>.+?) is catalogued as a (?P<v>.+)\."),
    ("parent", r"Every (?P<a>.+?) is a type of (?P<v>.+)\."),
    ("coolant", r"Every (?P<a>.+?) must be cooled with (?P<v>.+)\."),
    ("lantern", r"(?P<a>.+?) carries the (?P<v>.+?) lantern\."),
    ("shelter", r"Whoever carries the (?P<a>.+?) lantern is sheltered by the "
                r"(?P<v>.+?) guild\."),
    ("gathers", r"The (?P<a>.+?) guild gathers at (?P<v>.+)\."),
    ("title", r"In (?P<b>.+?), the title (?P<a>.+?) refers to (?P<v>.+)\."),
    ("keeps", r"(?P<a>.+?) keeps a tame (?P<v>.+)\."),
    ("sealed", r"The (?P<a>.+?) vault is sealed with the (?P<v>.+?) cipher\."),
    ("ledger", r"[Tt]he (?P<a>.+?) vault ledger records code (?P<v>\d+) for "
               r"the (?P<b>.+?) cipher\."),
    ("attribute", r"[Tt]he (?P<b>.+?) of (?P<a>.+?) is (?P<v>.+)\."),
))


def _template_regex(template):
    parts = re.split(r"(\{[ab]\})", template)
    return re.compile("".join(
        "(?P<%s>.+?)" % part[1] if part in ("{a}", "{b}") else re.escape(part)
        for part in parts))


# The generic attribute templates also match more specific questions: try last.
_QUESTIONS = tuple((kind, _template_regex(template))
                   for kind in sorted(TEMPLATES, key="attribute".__eq__)
                   for template in TEMPLATES[kind])


def _known_facts(evidence, as_of):
    """{(relation, a[, b]): value}; the latest statement in effect wins."""
    found = {}
    for year, _document, _number, text in evidence:
        dated = _FROM_YEAR.match(text)
        if dated:
            year, text = int(dated.group(1)), dated.group(2)
        if year > as_of:
            continue
        for relation, pattern in _FACTS:
            match = pattern.fullmatch(text)
            if match:
                groups = match.groupdict()
                value = groups.pop("v")
                key = (relation,) + tuple(groups[g] for g in sorted(groups))
                if key not in found or year >= found[key][0]:
                    found[key] = (year, value)
                break
    return {key: value for key, (_year, value) in found.items()}


def _solve(kind, a, b, known):
    get = known.get
    if kind in ("residence", "control", "leader", "occupation", "climate",
                "star"):
        return get((kind, a))
    if kind == "procedure":
        action = get(("first", a))
        for _ in range({"second": 1, "third": 2, "fourth": 3}[b]):
            if action is None:
                return None
            action = get(("next", action.split(" the ", 1)[-1]))
        return action
    if kind == "coolant":
        concept, seen = get(("instance", a)), set()
        while concept is not None and concept not in seen:
            seen.add(concept)
            if ("coolant", concept) in known:
                return known[("coolant", concept)]
            concept = get(("parent", concept))
        return None
    if kind == "guild":
        return get(("gathers", get(("shelter", get(("lantern", a))))))
    if kind == "attribute":
        return get(("attribute", a, b))
    if kind == "keeper":
        return get(("keeps", get(("title", a, b))))
    return get(("ledger", a, get(("sealed", a))))


def read(question, as_of, evidence):
    """Answer from the evidence alone, or None to abstain."""
    for kind, pattern in _QUESTIONS:
        match = pattern.fullmatch(question)
        if match:
            groups = match.groupdict()
            return _solve(kind, groups.get("a"), groups.get("b"),
                          _known_facts(evidence, as_of))
    return None
