"""graph-id-hN (Experiment 005E): graph-hN with source-independent identity.

Besides document headings and aliases, the text of every entity slot of a
relationship pattern (after an optional 'the ') that starts with ``[A-Z]`` and
is not an ambiguous alias names an entity, so an entity without its own
document keeps its edges. Entity sources (heading, alias lines, assertion
lines) are tracked apart from edge provenance (``Graph.sources``).
Traversal, currency and incremental re-linking are those of graph-hN.
"""

import re

from .common import is_content_line
from .graph import _LIST_SPLIT, Graph, GraphCandidate, _variant
from .lexicon import build_lexicon, canonical_name, heading_of

_ALIAS_LINE = re.compile(r"^(.+?) is also known as (.+?)\.$")
_CAPITAL = re.compile(r"[A-Z]")


def _slot_names(matches):
    """Surface text of every entity slot of the matched patterns."""
    for groups, _edges in matches:
        for group, value in groups.items():
            if group == "list":
                yield from _LIST_SPLIT.split(value)
            else:
                yield value


def build_identity(docs, parsed):
    """(lexicon, {entity: {kind: set of source keys}}).

    ``docs``: as_of-filtered ``{name: (year, lines)}``; ``parsed``: their
    [(doc, lineno, text, parse_line result)]. A source key is (doc, lineno),
    with lineno 0 for the heading.
    """
    lexicon = build_lexicon(docs)
    sources = {}

    def record(entity, kind, key):
        sources.setdefault(entity, {}).setdefault(kind, set()).add(key)

    for doc in sorted(docs):
        heading = heading_of(docs[doc][1])
        if heading is not None and canonical_name(heading):
            record(canonical_name(heading), "heading", (doc, 0))
        for n, line in enumerate(docs[doc][1]):
            match = is_content_line(line) and _ALIAS_LINE.match(line.strip())
            if not match:
                continue
            named = lexicon.mentions(match.group(1).strip())
            canonical = named[0] if named else match.group(1).strip()
            record(canonical, "alias", (doc, n + 1))

    for doc, lineno, _text, (_year, matches, _endings) in parsed:
        for surface in _slot_names(matches):
            if surface[:4] in ("the ", "The ") \
                    and surface not in lexicon.names \
                    and surface not in lexicon.aliases:
                surface = surface[4:]
            if surface in lexicon.names:
                entity = surface
            elif surface in lexicon.aliases:
                entity = lexicon.aliases[surface]
            elif _CAPITAL.match(surface) and surface not in lexicon.ambiguous:
                lexicon.add_name(surface)
                entity = surface
            else:
                continue
            record(entity, "assertion", (doc, lineno))
    return lexicon, sources


def _ref(key):
    return "%s:%s" % (key[0], key[1] or "heading")


class IdentityGraphCandidate(GraphCandidate):
    """graph-id-hN. After a search, ``last_lexicon``, ``last_identity``
    (counts) and ``last_entity_sources`` describe the identity used."""

    def _build(self, as_of):
        docs = self._as_of_docs(as_of)
        parsed = [entry for name in sorted(docs)
                  for entry in self._parsed[name]]
        lexicon, sources = build_identity(docs, parsed)
        self.last_lexicon = lexicon
        self.last_entity_sources = {
            entity: [_ref(key) for key in sorted(set().union(
                *sources.get(entity, {}).values()))]
            for entity in sorted(lexicon.names)}
        kinds = [set(sources.get(entity, ())) for entity in lexicon.names]
        self.last_identity = {
            "entities": len(lexicon.names),
            "heading": sum(1 for k in kinds if "heading" in k),
            "assertion_only": sum(1 for k in kinds if k == {"assertion"}),
            "ambiguous": len(lexicon.ambiguous)}
        return lexicon, Graph(lexicon, parsed, as_of)


(GraphIdH1Candidate, GraphIdH2Candidate,
 GraphIdH3Candidate, GraphIdH4Candidate) = (
    _variant(IdentityGraphCandidate, "graph-id", h) for h in (1, 2, 3, 4))

BY_NAME = {cls.name: cls for cls in (
    GraphIdH1Candidate, GraphIdH2Candidate,
    GraphIdH3Candidate, GraphIdH4Candidate)}
