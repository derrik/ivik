"""PathfinderCandidate: explore, rank and select behind the worker interface."""

import time

from ivik.candidates.base import Candidate

from .pool import make_pool
from .rank import Ranker, rank_order
from .select import (DEFAULT_MAX_EXPANSIONS, SELECTORS, Request,
                     covered_concepts, query_concepts)

DEFAULT_TOP_K = 8


def _ms(start, end):
    return (end - start) * 1000.0


class PathfinderCandidate(Candidate):
    """'<pool>+<ranker>+<selector>'."""

    role = "baseline"
    instrumented = True
    supports_lifecycle = True
    ranked = True
    pathfinder = True

    def __init__(self, name):
        super().__init__()
        parts = name.split("+")
        if len(parts) != 3:
            raise KeyError(name)
        self.name = name
        pool_name, ranker_name, selector_name = parts
        self.selector = SELECTORS[selector_name]
        self.ranker = Ranker(ranker_name)
        self.model = ranker_name if ranker_name in ("hash", "minilm") else None
        self.pool = make_pool(pool_name)
        self.trailer = None
        self.trace = None
        self.evidence = []
        self.evidence_refs = []

    def ingest(self, corpus_dir, config):
        config = dict(config or {})
        self.top_k = int(config.get("top_k", DEFAULT_TOP_K))
        self.pool.ingest(corpus_dir, config)

    def add_document(self, name, text=None):
        self.pool.add_document(name, text)

    def remove_document(self, name):
        self.pool.remove_document(name)

    def storage_bytes(self):
        return self.pool.storage_bytes()

    def close(self):
        self.pool.close()

    def search(self, term, as_of, depth=None, token_budget=None,
               max_expansions=None):
        """Selected hits (year, doc, lineno, text, score), selection order."""
        if depth is None:
            depth = getattr(self, "top_k", DEFAULT_TOP_K)
        if max_expansions is None:
            max_expansions = DEFAULT_MAX_EXPANSIONS
        started = time.perf_counter()
        found = self.pool.explore(term, as_of)
        explored = time.perf_counter()
        ranked = rank_order(found.lines, self.ranker.scores(
            term, found.lines, self.pool.content_texts(as_of)))
        ranked_at = time.perf_counter()
        concepts = query_concepts(term)
        chosen = self.selector(Request(
            ranked, lines=depth, token_budget=token_budget,
            max_expansions=max_expansions, concepts=concepts,
            lexicon=found.lexicon, query_entities=found.initial_entities,
            max_length=found.hops))
        covered = len(covered_concepts(
            concepts, [line.text for line, _score in chosen.chosen]))
        selected_at = time.perf_counter()
        latency = {"explore": _ms(started, explored),
                   "rank": _ms(explored, ranked_at),
                   "select": _ms(ranked_at, selected_at),
                   "total": _ms(started, selected_at)}
        self.trailer = {
            "kind": "pathfind", "pool": len(found.lines),
            "duplicates": found.duplicates, "selected": len(chosen.chosen),
            "rejected_budget": chosen.rejected_budget,
            "rejected_tokens": chosen.rejected_tokens,
            "stopped_early": chosen.stopped_early,
            "future_dated": found.future_dated,
            "paths": len(chosen.paths), "stop": chosen.stop,
            "covered": covered, "concepts": len(concepts),
            "latency_ms": latency}
        if found.graph:
            self.trailer["graph"] = found.graph
        if found.identity:
            self.trailer["identity"] = found.identity
        self.trace = {
            "retriever": self.name, "query": term, "as_of": as_of,
            "budgets": {"lines": depth, "tokens": token_budget},
            "initial_entities": found.initial_entities,
            "initial_evidence": found.initial_evidence,
            "pool": [line.ref for line in found.lines],
            "duplicates": found.duplicates,
            "traversed_relationships": found.traversed_relationships,
            "explore_steps": found.explore_steps,
            "explore_stop": found.explore_stop,
            "paths": chosen.paths,
            "ranking": [{"ref": line.ref, "score": score}
                        for line, score in ranked],
            "selected": [line.ref for line, _score in chosen.chosen],
            "rejected_budget": chosen.rejected_budget,
            "rejected_tokens": chosen.rejected_tokens,
            "stopped_early": chosen.stopped_early,
            "future_dated": found.future_dated,
            "stop": chosen.stop,
            "sufficiency": "%d/%d" % (covered, len(concepts)),
            "entity_sources": found.entity_sources,
            "ambiguous": found.ambiguous,
            "latency_ms": latency}
        return [(line.year, line.document, line.line, line.text, score)
                for line, score in chosen.chosen]

    def search_multi(self, term, as_of, line_budgets=(), token_budgets=(),
                     max_expansions=None):
        """One exploration; one selection per budget, from the same ranked pool.

        ``line_budgets`` give the selections with L=k lines (key ``d<k>``) and
        ``token_budgets`` the selections with T=b tokens and no line limit
        (key ``b<t>``). Returns ``{"selections": {key: hits}, "pool":
        [{"document", "line"}], "duplicates": n, "stop": str, "latency_ms":
        {...}}``; ``stop`` is that of the widest line-budget selection (the
        widest token-budget selection when no line budget was given).
        """
        if max_expansions is None:
            max_expansions = DEFAULT_MAX_EXPANSIONS
        started = time.perf_counter()
        found = self.pool.explore(term, as_of)
        explored = time.perf_counter()
        ranked = rank_order(found.lines, self.ranker.scores(
            term, found.lines, self.pool.content_texts(as_of)))
        ranked_at = time.perf_counter()
        concepts = query_concepts(term)

        def select(lines, token_budget):
            return self.selector(Request(
                ranked, lines=lines, token_budget=token_budget,
                max_expansions=max_expansions, concepts=concepts,
                lexicon=found.lexicon, query_entities=found.initial_entities,
                max_length=found.hops))

        selections = {}
        stop = None
        stops = {}
        select_ms = {}
        paths = 0
        early = {}
        requested = ([("d%d" % v, v, None) for v in
                      sorted((int(v) for v in line_budgets), reverse=True)]
                     + [("b%d" % v, None, v) for v in
                        sorted((int(v) for v in token_budgets), reverse=True)])
        for key, lines, tokens in requested:
            begun = time.perf_counter()
            selection = select(lines, tokens)
            select_ms[key] = _ms(begun, time.perf_counter())
            selections[key] = self._hits(selection)
            stops[key] = selection.stop
            early[key] = selection.stopped_early
            paths = max(paths, len(selection.paths))
            if stop is None:
                stop = selection.stop
        selected_at = time.perf_counter()
        return {
            "selections": selections,
            "pool": [{"document": line.document, "line": line.line}
                     for line in found.lines],
            "duplicates": found.duplicates,
            "future_dated": found.future_dated,
            "stop": stop,
            # Audit additions: per-selection stop and adaptive early-stop
            # counts, candidate paths generated (independent of budgets) and
            # the latency of each selection; "select" stays the sum.
            "stops": stops,
            "stopped_early": early,
            "paths": paths,
            "latency_ms": {"explore": _ms(started, explored),
                           "rank": _ms(explored, ranked_at),
                           "select": _ms(ranked_at, selected_at),
                           "total": _ms(started, selected_at),
                           "select_by_selection": select_ms},
        }

    @staticmethod
    def _hits(selection):
        return [(line.year, line.document, line.line, line.text, score)
                for line, score in selection.chosen]

    def answer(self, question):
        hits = self.search(question["question"], question["as_of"])
        self.evidence = [hit[3] for hit in hits]
        self.evidence_refs = [{"document": h[1], "line": h[2]} for h in hits]
        return " ".join(self.evidence) if hits else "unknown"

    def last_evidence(self):
        return list(self.evidence)

    def last_evidence_refs(self):
        return list(self.evidence_refs)

    def last_trailer(self):
        return self.trailer

    def last_trace(self):
        return self.trace
