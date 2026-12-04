"""Controller-side oracle ceilings and corpus statistics (Experiment 005E).

This module is imported only by the trusted controller. The worker never
sees an answer key: it returns pool references and selections, and the
oracle (could the supporting path have been selected within the budget at
all?) plus the failure classification are computed here from the private
proof.

For one question, hop *i* of the supporting path is *present in the pool*
when at least one line supporting that hop (``FactIndex.support`` under the
same semantics as ``retrieval_metrics``) is in the pool. The oracle ceiling
at ``k`` lines is 1 iff the pool admits a set of at most ``k`` distinct
lines meeting every hop — a minimum hitting set over the hop support sets.
An answerable question whose selection at ``k`` is incomplete is then
classified as exactly one of:

* ``discovery``  — no evidence of the first hop is in the pool;
* ``traversal``  — the first hop is present, some later hop is absent;
* ``budget``     — all hops are present, the minimum hitting set exceeds ``k``;
* ``selection``  — otherwise (the selector could have done better).
"""

import itertools
import re

#: The failure classes in reporting order.
FAILURE_CLASSES = ("discovery", "traversal", "budget", "selection")


def hop_pools(facts, path, as_of, pool_refs):
    """Per path hop, the supporting references that are in the pool.

    ``pool_refs`` is a set of ``(document, line)`` pairs as reported by the
    worker; ``facts`` is the controller's ``FactIndex`` for the world.
    """
    hops = []
    for edge in path:
        try:
            support = facts.support(edge, as_of)
        except (KeyError, TypeError):
            support = set()
        hops.append({ref for ref in support if ref in pool_refs})
    return hops


def minimum_hitting_size(hops):
    """Fewest distinct pool lines meeting every hop, or None when a hop is absent.

    Only supporting lines can help a hop, so a minimum hitting set picks one
    representative per hop and shares representatives between hops whenever a
    single line supports several; paths are at most a handful of hops long,
    so enumerating the choices is exact and cheap.
    """
    if not hops:
        return 0
    if any(not choices for choices in hops):
        return None
    best = len(hops)
    for picks in itertools.product(*(sorted(hop) for hop in hops)):
        distinct = len(set(picks))
        if distinct < best:
            best = distinct
            if best == 1:
                break
    return best


def minimum_hitting_tokens(hops, cost):
    """Fewest whitespace words of a pool line set meeting every hop, or None.

    ``cost`` maps a reference to its token cost (whitespace words of the line
    text, the selectors' token measure). Exact enumeration like
    :func:`minimum_hitting_size`.
    """
    if not hops:
        return 0
    if any(not choices for choices in hops):
        return None
    best = None
    for picks in itertools.product(*(sorted(hop) for hop in hops)):
        total = sum(cost(ref) for ref in set(picks))
        if best is None or total < best:
            best = total
    return best


def question_oracle(facts, path, as_of, pool_refs):
    """One question's oracle record: hop pool sets and the minimum size.

    ``minimum_tokens`` is the token-budget counterpart (added by the 005E
    pre-freeze audit): the fewest whitespace words of a complete supporting
    selection from the pool.
    """
    hops = hop_pools(facts, path, as_of, pool_refs)

    def cost(ref):
        return len(facts.lines[ref]["text"].split())

    return {"hops": hops, "minimum": minimum_hitting_size(hops),
            "minimum_tokens": minimum_hitting_tokens(hops, cost)}


def oracle_feasible(record, k):
    """True when the pool admits a supporting selection of at most ``k`` lines."""
    return record is not None and record["minimum"] is not None \
        and record["minimum"] <= k


def token_feasible(record, budget):
    """True when the pool admits a supporting selection of at most ``budget`` words."""
    return record is not None and record.get("minimum_tokens") is not None \
        and record["minimum_tokens"] <= budget


def token_failure_class(record, budget):
    """Failure class of an incomplete token-budget selection (``budget`` words)."""
    hops = record["hops"] if record is not None else []
    if not hops:
        return "selection"
    if not hops[0]:
        return "discovery"
    if any(not hop for hop in hops[1:]):
        return "traversal"
    if record.get("minimum_tokens") is None or record["minimum_tokens"] > budget:
        return "budget"
    return "selection"


def failure_class(record, k):
    """The failure class of an incomplete selection at ``k`` lines.

    Only called for answerable questions whose observed complete-path recall
    at ``k`` is 0; the classes are exhaustive and mutually exclusive.
    """
    hops = record["hops"] if record is not None else []
    if not hops:
        return "selection"
    if not hops[0]:
        return "discovery"
    if any(not hop for hop in hops[1:]):
        return "traversal"
    if record["minimum"] is None or record["minimum"] > k:
        return "budget"
    return "selection"


def corpus_statistics(documents):
    """Whole-corpus statistics for one world's report entry.

    ``documents`` maps document name to rendered text. Entity and relation
    counts come from a graph-id extraction over the whole corpus (every
    document permitted at the latest corpus year): headings, aliases and
    asserted entity-slot names give identity (``build_identity``), and the
    typed pattern edges give the relationships. ``lines``/``tokens`` count
    content lines and their whitespace words; ``mean_neighborhood`` is the
    mean number of distinct adjacent entities per entity and ``density`` the
    relationship count over the number of ordered entity pairs.
    """
    from ivik.candidates.common import is_content_line
    from ivik.candidates.graph import Graph, parse_line
    from ivik.candidates.identity import build_identity

    docs = {}
    parsed = []
    total_lines = 0
    total_tokens = 0
    for name in sorted(documents):
        text = documents[name]
        lines = text.splitlines()
        match = re.search(r"^Year: (\d+)$", text, re.M)
        year = int(match.group(1)) if match else 0
        docs[name] = (year, lines)
        for number, line in enumerate(lines):
            if not is_content_line(line):
                continue
            total_lines += 1
            total_tokens += len(line.split())
            parsed.append((name, number + 1, line, parse_line(year, line)))
    as_of = max((year for year, _lines in docs.values()), default=0)
    lexicon, _sources = build_identity(docs, parsed)
    graph = Graph(lexicon, parsed, as_of)
    entities = len(lexicon.names)
    relationships = len(graph.sources)
    neighborhood = 0
    for entity in lexicon.names:
        adjacent = {edge[2] if edge[0] == entity else edge[0]
                    for edge in graph.incident.get(entity, [])}
        neighborhood += len(adjacent)
    mean_neighborhood = neighborhood / entities if entities else 0.0
    pairs = entities * (entities - 1)
    density = relationships / pairs if pairs else 0.0
    return {"documents": len(docs), "lines": total_lines,
            "tokens": total_tokens, "entities": entities,
            "relationships": relationships,
            "mean_neighborhood": mean_neighborhood, "density": density}
