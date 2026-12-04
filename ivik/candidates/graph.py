"""Typed temporal knowledge graph retrievers (Experiment 005):
graph-hN and hybrid-graph-hash-hN.

Typed, directed edges are extracted deterministically from the permitted
corpus (documents with ``Year <= as_of``) by whole-line patterns. A leading
``From year <Y>, `` sets the line's ``valid_from``; otherwise the document
year does. An edge ``(subject, predicate, object)`` keeps every source line
(provenance) and exists while one remains; its ``valid_from`` is the minimum
over its sources.

Currency (Experiment 005 audit fix): an edge's assertion year is the latest
``valid_from`` among its sources dated on or before ``as_of``, and an ending
cancels it only if the ending is dated on or after that assertion, so a
relation that returns to an earlier value (A -> B -> A) is current again. For
functional predicates (all but ``member_of``) only the objects with the
greatest assertion year per subject are current; two or more current objects
are one conflict. A statement or ending dated after ``as_of`` is not yet in
effect, and a source line dated after ``as_of`` is never returned as
provenance.

Lines that are neither pattern nor ending lines are attribute lines of every
entity they mention. Documents can be added and removed one at a time; each
document's lines are parsed once and the graph is re-linked from those parses
(a new heading or alias can change how other documents' lines resolve).
"""

import re

from .common import document_name, is_content_line
from .explore import DEFAULT_TOP_K, ENTRY_LINES, _ExplorerBase
from .lexicon import (BRANCHING_LIMIT, build_lexicon, frontier_rule, overlap,
                      tokens)

MULTI_VALUED = frozenset(["member_of"])

_FROM_YEAR = re.compile(r"^From year (\d+), (.+)$")
_LIST_SPLIT = re.compile(r", | and ")


def _pattern(regex, predicate, subject, obj):
    return re.compile("^" + regex + r"\.$"), ((predicate, subject, obj),)


# (regex, ((predicate, subject group, object group), ...)); a group named
# ``list`` is split into items.
_PATTERNS = (
    _pattern(r"(?P<x>.+?) is a member of the (?P<y>.+)", "member_of", "x", "y"),
    _pattern(r"Members of the (?P<y>.+?): (?P<list>.+)",
             "member_of", "list", "y"),
    (re.compile(r"^(?P<x>.+?) lives in (?P<y>.+?) on the planet (?P<z>.+)\.$"),
     (("lives_in", "x", "y"), ("located_on", "y", "z"))),
    _pattern(r"Residents of (?P<y>.+?): (?P<list>.+)", "lives_in", "list", "y"),
    _pattern(r"(?P<x>.+?) is located on (?P<y>.+)", "located_on", "x", "y"),
    _pattern(r"Settlements on (?P<y>.+?): (?P<list>.+)",
             "located_on", "list", "y"),
    _pattern(r"(?P<x>.+?) is controlled by the (?P<y>.+)",
             "controlled_by", "x", "y"),
    _pattern(r"Settlements controlled by the (?P<y>.+?): (?P<list>.+)",
             "controlled_by", "list", "y"),
    _pattern(r"(?P<x>.+?) is led by (?P<y>.+)", "led_by", "x", "y"),
    _pattern(r"The leader of the (?P<x>.+?) is (?P<y>.+)", "led_by", "x", "y"),
    _pattern(r"The planet (?P<x>.+?) orbits within the (?P<y>.+?) system",
             "in_system", "x", "y"),
    _pattern(r"The planets of the (?P<y>.+?) system are (?P<list>.+)",
             "in_system", "list", "y"),
)

# (regex, predicate); groups ``x`` is the subject and ``y`` the object.
_ENDINGS = (
    (re.compile(r"^(?P<x>.+?) no longer lives in (?P<y>.+)\.$"), "lives_in"),
    (re.compile(r"^The (?P<y>.+?) no longer controls (?P<x>.+)\.$"),
     "controlled_by"),
    (re.compile(r"^(?P<y>.+?) is no longer the leader of the (?P<x>.+)\.$"),
     "led_by"),
)


def parse_line(year, text):
    """Lexicon-independent parse: (valid_from, pattern matches, endings)."""
    body = text.strip()
    dated = _FROM_YEAR.match(body)
    if dated:
        year, body = int(dated.group(1)), dated.group(2)
    matches = []
    for regex, edges in _PATTERNS:
        match = regex.match(body)
        if match:
            matches.append((match.groupdict(), edges))
    endings = []
    for regex, predicate in _ENDINGS:
        match = regex.match(body)
        if match:
            endings.append((match.group("x"), predicate, match.group("y")))
    return year, matches, endings


def _resolve(lexicon, surface):
    """Canonical entity of a name or alias (optional 'the '), else None."""
    candidates = [surface]
    if surface[:4] in ("the ", "The "):
        candidates.append(surface[4:])
    for candidate in candidates:
        if candidate in lexicon.names:
            return candidate
        if candidate in lexicon.aliases:
            return lexicon.aliases[candidate]
    return None


def _edges_of(lexicon, groups, edges):
    """Edges of one matched pattern; [] when a required entity is unknown."""
    out = []
    for predicate, subject, obj in edges:
        target = _resolve(lexicon, groups[obj])
        if target is None:
            return []
        if subject == "list":
            items = [_resolve(lexicon, item)
                     for item in _LIST_SPLIT.split(groups[subject])]
            out.extend((item, predicate, target)
                       for item in items if item is not None)
        else:
            source = _resolve(lexicon, groups[subject])
            if source is None:
                return []
            out.append((source, predicate, target))
    return out


class Graph:
    """The graph over one as_of-filtered set of parsed documents."""

    def __init__(self, lexicon, parsed, as_of):
        """``parsed``: [(doc, lineno, text, parse_line result)]."""
        self.sources = {}     # edge -> {(doc, lineno): valid_from}
        self.attributes = {}  # entity -> [(doc, lineno)]
        ended = {}            # edge -> latest ending year <= as_of
        for doc, lineno, text, (valid_from, matches, endings) in parsed:
            found = []
            for groups, edges in matches:
                found = _edges_of(lexicon, groups, edges)
                if found:
                    break
            for edge in found:
                self.sources.setdefault(edge, {})[(doc, lineno)] = valid_from
            if found:
                continue
            is_ending = False
            for x, predicate, y in endings:
                subject = _resolve(lexicon, x)
                obj = _resolve(lexicon, y)
                if subject is not None and obj is not None:
                    is_ending = True
                    if valid_from <= as_of:
                        edge = (subject, predicate, obj)
                        ended[edge] = max(valid_from, ended.get(edge, valid_from))
            if not is_ending:
                for entity in lexicon.mentions(text):
                    self.attributes.setdefault(entity, []).append(
                        (doc, lineno))
        self.current, self.conflicts = self._currency(ended, as_of)
        self.incident = {}    # entity -> current edges, either direction
        for edge in sorted(self.current):
            for entity in {edge[0], edge[2]}:
                self.incident.setdefault(entity, []).append(edge)
        self.summary = {"entities": len(lexicon.names),
                        "edges": len(self.sources),
                        "current": len(self.current),
                        "conflicts": self.conflicts}

    def permitted_sources(self, edge, as_of):
        """Source lines of ``edge`` dated on or before ``as_of``."""
        return [key for key, year in self.sources.get(edge, {}).items()
                if year <= as_of]

    def _currency(self, ended, as_of):
        """(current edges, number of conflicts)."""
        asserted = {}
        for edge, lines in self.sources.items():
            years = [year for year in lines.values() if year <= as_of]
            if years:
                asserted[edge] = max(years)
        latest = {}
        for (subject, predicate, _obj), year in asserted.items():
            key = (subject, predicate)
            latest[key] = max(year, latest.get(key, year))
        current = set()
        objects = {}
        for edge, year in asserted.items():
            subject, predicate, _obj = edge
            if edge in ended and ended[edge] >= year:
                continue
            if predicate not in MULTI_VALUED:
                if year < latest[(subject, predicate)]:
                    continue
                key = (subject, predicate)
                objects[key] = objects.get(key, 0) + 1
            current.add(edge)
        return current, sum(1 for count in objects.values() if count >= 2)


class GraphCandidate(_ExplorerBase):
    """graph-hN: traversal of current typed edges from the query entities."""

    def ingest(self, corpus_dir, config):
        super().ingest(corpus_dir, config)
        self._parsed = {}
        for name in self.docs:
            self._parse_document(name)

    def _parse_document(self, name):
        year, lines = self.docs[name]
        self._parsed[name] = [(name, n + 1, line, parse_line(year, line))
                              for n, line in enumerate(lines)
                              if is_content_line(line)]

    def add_document(self, name, text=None):
        text = self._text_of(name, text)
        super().add_document(name, text)
        self._parse_document(document_name(name))

    def remove_document(self, name):
        super().remove_document(name)
        self._parsed.pop(document_name(name), None)

    def _build(self, as_of):
        docs = self._as_of_docs(as_of)
        lexicon = build_lexicon(docs)
        parsed = [entry for name in sorted(docs)
                  for entry in self._parsed[name]]
        return lexicon, Graph(lexicon, parsed, as_of)

    def _start(self, term, as_of, query_entities, lexicon):
        """(hop-0 hits, first frontier, visited entities)."""
        return [], sorted(query_entities), set(query_entities)

    def search(self, term, as_of, depth=None):
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        lexicon, graph = self._build(as_of)
        ordered, frontier, visited = self._start(
            term, as_of, lexicon.mentions(term), lexicon)
        lines = {(doc, lineno): (year, text)
                 for year, doc, lineno, text in self._content_lines(as_of)}
        seen = {(item[2], item[3]) for item in ordered}
        query_token_set = set(tokens(term))
        hops = 0
        all_traversed = set()
        for hop in range(1, self.hops + 1):
            if not frontier:
                break
            hops = hop
            traversed = set()
            added = set()
            for entity in frontier:
                added.update(graph.attributes.get(entity, ()))
                for edge in graph.incident.get(entity, ()):
                    traversed.add(edge)
                    added.update(graph.permitted_sources(edge, as_of))
            all_traversed |= traversed
            for key in sorted(added - seen):
                doc, lineno = key
                year, text = lines[key]
                seen.add(key)
                sortkey = (hop, -overlap(query_token_set, text), doc, lineno)
                ordered.append((sortkey, year, doc, lineno, text, hop))
            if hop < self.hops:
                frontier = self._next_frontier(traversed, visited)
        #: Edges traversed by the last search (pathfinder traces).
        self.last_traversed = sorted(all_traversed)
        self.trailer = {"kind": "explore", "hops": hops, "steps": hops,
                        "entities": len(visited), "graph": graph.summary}
        return self._emit(ordered, depth)

    def _content_lines(self, as_of):
        for name, (year, lines) in self._as_of_docs(as_of).items():
            for n, line in enumerate(lines):
                if is_content_line(line):
                    yield year, name, n + 1, line

    @staticmethod
    def _next_frontier(edges, visited):
        """Frontier rule over the traversed edges' endpoints."""
        return frontier_rule(sorted(edges), lambda edge: (edge[0], edge[2]),
                             visited)


class HybridGraphHashCandidate(GraphCandidate):
    """hybrid-graph-hash-hN: dense-hash entry lines, then graph traversal."""

    model = "hash"

    def _start(self, term, as_of, query_entities, lexicon):
        ordered = []
        texts = []
        for rank, (year, doc, lineno, text, _score) in enumerate(
                self._dense_ranked(term, as_of)[:ENTRY_LINES]):
            texts.append(text)
            ordered.append(((0, rank), year, doc, lineno, text, 0.0))
        frontier = sorted(query_entities)[:BRANCHING_LIMIT]
        visited = set(frontier)
        frontier += frontier_rule(texts, lexicon.mentions, visited,
                                  limit=BRANCHING_LIMIT - len(frontier))
        return ordered, frontier, visited


def _variant(base, prefix, hops):
    name = "%s-h%d" % (prefix, hops)
    return type(name, (base,), {"name": name, "hops": hops})


GraphH1Candidate, GraphH2Candidate, GraphH3Candidate, GraphH4Candidate = (
    _variant(GraphCandidate, "graph", h) for h in (1, 2, 3, 4))
(HybridGraphHashH1Candidate, HybridGraphHashH2Candidate,
 HybridGraphHashH3Candidate, HybridGraphHashH4Candidate) = (
    _variant(HybridGraphHashCandidate, "hybrid-graph-hash", h)
    for h in (1, 2, 3, 4))
