"""Exploration stage: an existing explorer run in-process at unlimited depth.

Two pool rules apply on top of the explorer's output (Experiment 005E
pre-freeze audit):

* a line whose own date prefix (``From year Y, `` / ``In year Y, ``) is after
  ``as_of`` is not yet evidence and is dropped (counted in ``future_dated``),
  whatever the date of its document; the graph explorers already apply this
  rule, the adjacency and hash explorers do not;
* a duplicate is a line whose token list *and* document year equal an
  earlier pool line's. The same sentence restated in a later document is a
  later assertion (e.g. A -> B -> A), not redundant evidence, so it is kept.
"""

import re
import sys

from ivik.candidates import CANDIDATES
from ivik.candidates.common import is_content_line
from ivik.candidates.identity import BY_NAME as IDENTITY_EXPLORERS
from ivik.candidates.lexicon import build_lexicon, tokens

_DATED = re.compile(r"^(?:From|In) year (\d+), ")


def statement_year(year, text):
    """The year a line asserts from: its own date prefix, else its document's."""
    dated = _DATED.match(text.strip())
    return int(dated.group(1)) if dated else year


class PoolLine:
    """One deduplicated evidence line; ``index`` is its explorer order."""

    __slots__ = ("index", "year", "document", "line", "text", "hop")

    def __init__(self, index, year, document, line, text, hop):
        self.index = index
        self.year = year
        self.document = document
        self.line = line
        self.text = text
        self.hop = hop

    @property
    def ref(self):
        return "%s:%d" % (self.document, self.line)


class Exploration:
    """Everything one exploration produced; independent of ranker/selector."""

    def __init__(self, **values):
        self.__dict__.update(values)


class ExplorerPool:
    """A pool backed by one of the existing explorers (unchanged)."""

    def __init__(self, name):
        self.name = name
        factory = IDENTITY_EXPLORERS.get(name) or CANDIDATES[name]
        self.explorer = factory()

    def ingest(self, corpus_dir, config):
        self.explorer.ingest(corpus_dir, config)

    def add_document(self, name, text=None):
        self.explorer.add_document(name, text)

    def remove_document(self, name):
        self.explorer.remove_document(name)

    def storage_bytes(self):
        return self.explorer.storage_bytes()

    def close(self):
        self.explorer.close()

    def permitted_docs(self, as_of):
        return {name: doc for name, doc in self.explorer.docs.items()
                if doc[0] <= as_of}

    def content_texts(self, as_of):
        """Every permitted content line (ranking statistics)."""
        docs = self.permitted_docs(as_of)
        return [line for name in sorted(docs) for line in docs[name][1]
                if is_content_line(line)]

    def explore(self, term, as_of):
        hits = self.explorer.search(term, as_of, depth=sys.maxsize)
        trailer = self.explorer.last_trailer() or {}
        lines = []
        seen = set()
        duplicates = 0
        future_dated = 0
        for year, document, lineno, text, hop in hits:
            if statement_year(year, text) > as_of:
                future_dated += 1
                continue
            key = (year, tuple(tokens(text)))
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            lines.append(PoolLine(len(lines), year, document, lineno, text,
                                  int(hop)))
        # graph-id explorers expose the identity lexicon of this search.
        lexicon = getattr(self.explorer, "last_lexicon", None) \
            or build_lexicon(self.permitted_docs(as_of))
        first = min((item.hop for item in lines), default=0)
        return Exploration(
            lines=lines,
            duplicates=duplicates,
            future_dated=future_dated,
            lexicon=lexicon,
            initial_entities=sorted(lexicon.mentions(term)),
            initial_evidence=[i.ref for i in lines if i.hop == first],
            traversed_relationships=[
                list(edge) for edge in
                getattr(self.explorer, "last_traversed", ())],
            explore_steps=trailer.get("steps", 0),
            explore_stop=("frontier-exhausted"
                          if trailer.get("hops", 0) < self.explorer.hops
                          else "hop-limit"),
            graph=trailer.get("graph"),
            identity=getattr(self.explorer, "last_identity", None),
            entity_sources=getattr(self.explorer, "last_entity_sources", {}),
            hops=self.explorer.hops,
            ambiguous=sorted(lexicon.ambiguous))


def make_pool(name):
    """Pool by name."""
    return ExplorerPool(name)
