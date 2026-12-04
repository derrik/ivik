"""Local exploration retrievers (Experiment 005): gated-hash, explore-hash-hN
and adjacency-hN.

All three learn only from the permitted corpus (documents with
``Year <= as_of``), use the shared lexicon (:mod:`.lexicon`) and reuse the
existing ``dense-hash`` and ``sqlite-bm25`` implementations in-process. One
evidence unit is one content line, exactly as for the existing retrievers.

* ``gated-hash`` keeps only dense-hash lines (score > 0) that mention a
  query entity and lexically support the queried relation, and reports a
  gate verdict (supported / absent / no-entity).
* ``explore-hash-hN`` starts from the top 4 dense-hash lines and expands
  discovered entities with ``sqlite-bm25`` sub-searches (top 4 each) for at
  most N hops, with the documented branching limit.
* ``adjacency-hN`` traverses an entity-to-line adjacency index from the
  query's entities for at most N hops.

Each search records a trailer (hops, steps, entities, gate verdict) that the
worker returns alongside the hits; hop ``h`` hits are scored ``h`` (hop-0
lines score 0). Output order: hop ascending; hop-0 lines in dense-hash rank,
hops >= 1 by query-token overlap descending, then document, then line; the
first ``depth`` hits are returned.
"""

import re

from .base import Candidate
from .bm25 import SqliteBm25Candidate
from .common import (document_name, is_content_line, read_corpus,
                     year_of_lines)
from .dense import HashEmbedder, dot
from .lexicon import build_lexicon, frontier_rule, overlap, tokens

DEFAULT_TOP_K = 8
ENTRY_LINES = 4      #: dense-hash entry lines of explore-hash hop 0
SUBSEARCH_TOP_K = 4  #: lines kept per entity bm25 sub-search
_TOKEN = re.compile(r"[a-z0-9]+")

#: Query relation words that never count as the queried relation.
GATE_STOP = frozenset("a an the of in on at to for as by is are was what "
                      "which who whom where when does do did year has have"
                      .split())


class _ExplorerBase(Candidate):
    """Shared corpus bookkeeping for the exploration retrievers."""

    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    ranked = True
    hops = 1
    model = None

    def __init__(self):
        super().__init__()
        self.docs = {}
        self._vectors = {}
        self.evidence = []
        self.evidence_refs = []
        self.trailer = None

    def ingest(self, corpus_dir, config):
        config = dict(config or {})
        self.corpus_dir = corpus_dir
        self.top_k = int(config.get("top_k", DEFAULT_TOP_K))
        self.docs = read_corpus(corpus_dir)
        self._vectors = {}
        self.evidence = []
        self.evidence_refs = []
        self.trailer = None

    def _text_of(self, name, text):
        """Document text, read from the corpus directory when not given."""
        if text is not None:
            return text
        import os
        with open(name if os.path.isfile(name) else os.path.join(
                self.corpus_dir, name), encoding="utf-8") as handle:
            return handle.read()

    def add_document(self, name, text=None):
        """Index one new document incrementally (no corpus re-ingest)."""
        text = self._text_of(name, text)
        name = document_name(name)
        lines = text.split("\n")
        self.docs[name] = (year_of_lines(lines), lines)
        self._vectors.pop(name, None)

    def remove_document(self, name):
        """Drop one document incrementally (no corpus re-ingest)."""
        name = document_name(name)
        self.docs.pop(name, None)
        self._vectors.pop(name, None)

    def _as_of_docs(self, as_of):
        return {name: doc for name, doc in self.docs.items()
                if doc[0] <= as_of}

    def _entries(self, as_of):
        """Cached (year, doc, lineno, text, vector) for permitted lines."""
        entries = []
        embedder = HashEmbedder()
        for name in sorted(self.docs):
            year, lines = self.docs[name]
            if year > as_of:
                continue
            cached = self._vectors.get(name)
            if cached is None:
                cached = [(year, name, n + 1, line, embedder.embed(line))
                          for n, line in enumerate(lines)
                          if is_content_line(line)]
                self._vectors[name] = cached
            entries.extend(cached)
        return entries

    def _dense_ranked(self, term, as_of):
        """All dense-hash lines (score > 0), best first (never truncated)."""
        query = HashEmbedder().embed_query(term)
        if not any(query):
            return []
        hits = []
        for year, doc, lineno, text, vector in self._entries(as_of):
            score = dot(query, vector)
            if score > 0.0:
                hits.append((year, doc, lineno, text, score))
        hits.sort(key=lambda hit: (-hit[4], hit[1], hit[2]))
        return hits

    def _emit(self, ordered, depth):
        top = sorted(ordered)[:depth]
        return [(year, doc, lineno, text, float(score))
                for _sortkey, year, doc, lineno, text, score in top]

    def answer(self, question):
        self.evidence = []
        self.evidence_refs = []
        hits = self.search(question["question"], question["as_of"])
        self.evidence = [hit[3] for hit in hits]
        self.evidence_refs = [{"document": hit[1], "line": hit[2]}
                              for hit in hits]
        return " ".join(self.evidence) if hits else "unknown"

    def last_evidence(self):
        return list(self.evidence)

    def last_evidence_refs(self):
        return list(getattr(self, "evidence_refs", []))

    def last_trailer(self):
        """Per-search measurements: hops/steps/entities or the gate verdict."""
        return self.trailer


class AdjacencyCandidate(_ExplorerBase):
    """adjacency-hN: entity-to-line adjacency traversal from Q."""

    def search(self, term, as_of, depth=None):
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        lexicon = build_lexicon(self._as_of_docs(as_of))
        query_entities = lexicon.mentions(term)
        if not query_entities:
            self.trailer = {"kind": "explore", "hops": 0, "steps": 0,
                            "entities": 0}
            return []
        entries = self._entries(as_of)
        line_mentions = {(doc, lineno): lexicon.mentions(text)
                         for _year, doc, lineno, text, _v in entries}
        visited = set(query_entities)
        frontier = sorted(query_entities)  # Q, name ascending
        query_token_set = set(tokens(term))
        ordered = []  # (sortkey, year, doc, lineno, text, score)
        seen = set()
        hops = 0
        for hop in range(1, self.hops + 1):
            if not frontier:
                break
            hops = hop
            new_texts = []
            for year, doc, lineno, text, _vector in entries:
                key = (doc, lineno)
                if key in seen:
                    continue
                if any(entity in frontier for entity in line_mentions[key]):
                    seen.add(key)
                    new_texts.append(text)
                    sortkey = (hop, -overlap(query_token_set, text),
                               doc, lineno)
                    ordered.append((sortkey, year, doc, lineno, text, hop))
            if hop < self.hops:
                # The frontier rule applies only when another hop follows.
                frontier = frontier_rule(new_texts, lexicon.mentions, visited)
        self.trailer = {"kind": "explore", "hops": hops, "steps": hops,
                        "entities": len(visited)}
        return self._emit(ordered, depth)


class ExploreHashCandidate(_ExplorerBase):
    """explore-hash-hN: dense-hash entry lines, then bm25 sub-searches."""

    model = "hash"

    def ingest(self, corpus_dir, config):
        super().ingest(corpus_dir, config)
        self.bm25 = SqliteBm25Candidate()
        self.bm25.ingest(corpus_dir, config)

    def add_document(self, name, text=None):
        text = self._text_of(name, text)
        super().add_document(name, text)
        self.bm25.add_document(name, text)

    def remove_document(self, name):
        super().remove_document(name)
        self.bm25.remove_document(name)

    def close(self):
        bm25 = getattr(self, "bm25", None)
        if bm25 is not None:
            bm25.close()

    def storage_bytes(self):
        bm25 = getattr(self, "bm25", None)
        return bm25.storage_bytes() if bm25 is not None else 0

    def search(self, term, as_of, depth=None):
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        lexicon = build_lexicon(self._as_of_docs(as_of))
        query_token_set = set(tokens(term))
        ordered = []
        seen = set()
        # Hop 0: top 4 dense-hash lines, kept in dense-hash rank.
        entry_texts = []
        for rank, (year, doc, lineno, text, _score) in enumerate(
                self._dense_ranked(term, as_of)[:ENTRY_LINES]):
            seen.add((doc, lineno))
            entry_texts.append(text)
            ordered.append(((0, rank), year, doc, lineno, text, 0.0))
        visited = set()
        frontier = frontier_rule(entry_texts, lexicon.mentions, visited)
        hops = 0
        steps = 0
        for hop in range(1, self.hops + 1):
            if not frontier:
                break
            hops = hop
            new_texts = []
            for entity in frontier:
                steps += 1
                for year, doc, lineno, text, _score in self.bm25.search(
                        entity, as_of, depth=SUBSEARCH_TOP_K):
                    if (doc, lineno) in seen:
                        continue
                    seen.add((doc, lineno))
                    new_texts.append(text)
                    sortkey = (hop, -overlap(query_token_set, text),
                               doc, lineno)
                    ordered.append((sortkey, year, doc, lineno, text, hop))
            if hop < self.hops:
                frontier = frontier_rule(new_texts, lexicon.mentions, visited)
        self.trailer = {"kind": "explore", "hops": hops, "steps": steps,
                        "entities": len(visited)}
        return self._emit(ordered, depth)


class GatedHashCandidate(_ExplorerBase):
    """gated-hash: dense-hash lines that mention a query entity and support
    the queried relation; reports supported / absent / no-entity."""

    model = "hash"

    def search(self, term, as_of, depth=None):
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        lexicon = build_lexicon(self._as_of_docs(as_of))
        details = lexicon.mention_details(term)
        query_entities = []
        for canonical, _surface in details:
            if canonical not in query_entities:
                query_entities.append(canonical)
        if not query_entities:
            self.trailer = {"kind": "gate", "query_entities": 0,
                            "passed": 0, "verdict": "no-entity"}
            return []
        # Relation tokens: query tokens minus matched-mention tokens, digits
        # and the gate stop list.
        mention_tokens = set()
        for _canonical, surface in details:
            mention_tokens.update(tokens(surface))
        relation = {token for token in tokens(term)
                    if token not in mention_tokens and not token.isdigit()
                    and token not in GATE_STOP}
        query_set = set(query_entities)
        passed = []
        for year, doc, lineno, text, score in self._dense_ranked(term, as_of):
            if not any(entity in query_set
                       for entity in lexicon.mentions(text)):
                continue
            if not relation or self._relation_supported(
                    set(tokens(text)), relation):
                passed.append((year, doc, lineno, text, score))
        verdict = "supported" if passed else "absent"
        self.trailer = {"kind": "gate", "query_entities": len(query_entities),
                        "passed": len(passed), "verdict": verdict}
        return passed[:depth]

    @staticmethod
    def _relation_supported(line_tokens, relation):
        """Some line token equals a relation token, or both are length >= 4
        and share their first four characters."""
        for token in line_tokens:
            for wanted in relation:
                if token == wanted:
                    return True
                if len(token) >= 4 and len(wanted) >= 4 \
                        and token[:4] == wanted[:4]:
                    return True
        return False


class AdjacencyH1Candidate(AdjacencyCandidate):
    name = "adjacency-h1"
    hops = 1


class AdjacencyH2Candidate(AdjacencyCandidate):
    name = "adjacency-h2"
    hops = 2


class AdjacencyH3Candidate(AdjacencyCandidate):
    name = "adjacency-h3"
    hops = 3


class AdjacencyH4Candidate(AdjacencyCandidate):
    name = "adjacency-h4"
    hops = 4


class ExploreHashH1Candidate(ExploreHashCandidate):
    name = "explore-hash-h1"
    hops = 1


class ExploreHashH2Candidate(ExploreHashCandidate):
    name = "explore-hash-h2"
    hops = 2


class ExploreHashH3Candidate(ExploreHashCandidate):
    name = "explore-hash-h3"
    hops = 3


class ExploreHashH4Candidate(ExploreHashCandidate):
    name = "explore-hash-h4"
    hops = 4
