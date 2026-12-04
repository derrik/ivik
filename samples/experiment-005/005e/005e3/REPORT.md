# 005E.3 — lifecycle: report

Retrieval only, offline, V3 worlds (size 5, mutations 4). The 005B
lifecycle harness (`samples/experiment-005/005b/scripts/lifecycle.py`) was
used unchanged.

## What was run

**Lifecycle (preregistered).**
- 10 fresh worlds (`seeds.txt`, drawn by `secrets` after the freeze commit
  `62948c1a`) and 11 retrievers (`retrievers.txt`).
- One sandboxed worker per world and retriever ingests once. The scripted
  operations are applied incrementally, never as a re-ingest:
  - move ×2 and delete ×2;
  - two sources, then drop each;
  - alias, new entity, same-year contradiction;
  - hub-document deletion.
- After every step, every probe is searched at depth 16 and scored against
  the visible corpus with `FactIndex`.
- Output: `evaluation/`, with one directory per world and
  `lifecycle.log`, `summary.json`, `summary.txt` and `tables.txt` (by
  `scripts/tables.py`).
- 1,320 world × retriever × step cells; 3,960 probe searches per retriever.
- **0 errors.**

**Single-event checks (preregistered).**
- `run-lifecycle` on seeds 1–5 and events 1–4 with six candidates
  (`single-event.log`; result files copied to `single-event/`; summarized
  by `scripts/single_event.py` into `single-event-summary.txt`).

**Fixture checks (preregistered, plus one addition).**
- `scripts/fixtures.py` writes hand-made corpora and queries every
  lifecycle retriever through `search-corpus --depth 8 --trace`.
- Output: `fixtures/fixtures.json` and `fixtures.txt`.
- The fourth fixture, `hub-deleted`, was not in the preregistration. It is
  a designed version of the H6 case.

**Exploratory, not preregistered (`exploratory-h3/`).** The same 10
seeds were re-run with three-hop pools (`graph-h3+bm25+path`,
`graph-id-h3+bm25+path`, `graph-id-h3+hop+top`) plus two h2 references.
This tests the hop-depth diagnosis below. The h2 references reproduce the
main run's values exactly.

## Integrity

| Check | Result |
|---|---|
| Ghost lines (removed document or changed text) | 0 for every retriever |
| Future-dated lines (after `as_of`) | 0 for every retriever |
| Incremental state = fresh rebuild (ranked lists) | 3,960 / 3,960 for every retriever (rate 1.000) |
| Single-event `REBUILD` comparisons | 120 / 120 `match=yes` |
| Single-event runs | 20 / 20 exit 0 |
| Contradiction visible (both same-year lines in top 8 and 16) | 1.00 for every retriever |

Incremental `add_document` / `remove_document` leave every pathfinder in
the same state as a fresh ingest.

## Changed, unchanged and historical knowledge

The 190 changed probes cover the moves, sources and alias/new-entity
probes after each step. The unchanged probes are the probes of the
script's entities that a step does not affect.

| Retriever | Changed path@8 | path@16 | path@all | stale@16 | Unchanged path@16 | Historical @16 |
|---|---|---|---|---|---|---|
| `graph-h2` | .621 | .737 | 1.000 | 0 | .705 | 1.00 |
| `adjacency-h2` | .532 | .716 | .979 | 0 | .711 | 1.00 |
| `graph-h2+hop+top` | .621 | .737 | 1.000 | 0 | .705 | 1.00 |
| `graph-h2+hop+path` | 1.000 | 1.000 | 1.000 | 0 | .890 | 1.00 |
| `graph-h2+bm25+path` | 1.000 | 1.000 | 1.000 | 0 | .890 | 1.00 |
| `graph-h2+hash+path` | 1.000 | 1.000 | 1.000 | 0 | .890 | 1.00 |
| `graph-id-h2+hop+top` | .621 | .737 | 1.000 | 0 | .705 | 1.00 |
| `graph-id-h2+hop+path` | 1.000 | 1.000 | 1.000 | 0 | .896 | 1.00 |
| `graph-id-h2+bm25+path` | 1.000 | 1.000 | 1.000 | 0 | .896 | 1.00 |
| `adjacency-h2+bm25+path` | .979 | .979 | .979 | 0 | .896 | 1.00 |
| `hybrid-graph-hash-h1+hop-bm25+adaptive` | .511 | .511 | .511 | .005 | .352 | .77 |

**Path selection keeps changed knowledge within the budget.**
- Changed probes reach path@16 1.000, against .737 for hop order on the
  same pool.
- Hop order reaches 1.000 only at unlimited depth. Path selection does not
  alter what the pool holds; it changes what fits in 16 lines.

**No ranker or selector introduced a stale conclusion**, except the
adaptive selector: stale@16 .005, i.e. one probe where a superseded line
was selected without the current one.

**Unrelated knowledge is preserved.** For every retriever, 0.98–0.99 of
unrelated probes keep their base-step ranked list after each operation
(`urSame`), and none loses path recall (`urD@8` = 0).

**Adaptive** (`hybrid-graph-hash-h1+hop-bm25+adaptive`) loses changed and
historical knowledge:
- Changed probes: .511.
- Historical probes: .77.
- Every system probe after a move: 0.

This repeats its 005E.1 failure (H4). Its stopping rule ends before the
second hop.

## Single-event checks

`run-lifecycle` classifies `correction` and `deletion` by **answer exact
match**. For a retrieval candidate, the "answer" is the concatenated
retrieved lines, so every candidate gets `correction=fail deletion=fail`.

Those verdicts are a property of the harness, not of the candidates, and
are not used. The retrieval metric was computed from the same result
files instead:

| Candidate | Before: historical | After update: historical / current | After delete: historical |
|---|---|---|---|
| `graph-h2+hop+top` | .90 | .90 / 1.00 | .90 |
| `graph-h2+hop+path` | 1.00 | 1.00 / 1.00 | 1.00 |
| `graph-h2+hash+path` | 1.00 | 1.00 / 1.00 | 1.00 |
| `graph-h2+bm25+path` | 1.00 | 1.00 / 1.00 | 1.00 |
| `graph-id-h2+bm25+path` | 1.00 | 1.00 / 1.00 | 1.00 |
| `adjacency-h2+hash+mmr` | 1.00 | 1.00 / 1.00 | 1.00 |

- Each cell is complete-path recall over 20 events.
- The "current" probe is unavailable before the event document is added
  and after it is removed, by construction. It is therefore scored only
  after the update.

## Fixture checks (designed corpora, depth 8)

These are functional checks, not population measurements.

- **Ambiguous alias** ("Where does Red live?" when two people are "Red"):
  - every graph, graph-id and adjacency retriever returns **nothing**;
  - `graph-id` reports `ambiguous=1` in its identity trace;
  - the adaptive hybrid returns 8 lines by hash similarity.
  - No retriever presents one person's residence as the answer.
- **Unique alias** ("Zed"): complete for every retriever except the
  adaptive hybrid.
- **Additive membership** (a second membership in a later register, not a
  replacement):
  - complete at as_of 1, where only the first membership exists and the
    second is correctly absent;
  - complete at as_of 3, where both memberships are present, for every
    retriever.
  - The mutable-predicate rule does not suppress an additive relation.
- **Dated statement inside a permitted document** ("From year 3, Port Zed
  is controlled by the Blue Guild." in a year-0 document):
  - **at as_of 2**, every pathfinder excludes the line. The pool-level
    filter added by the pre-freeze audit (audit §2) works as designed. Only
    the plain `adjacency-h2` control, which has no such filter, returns it.
  - **at as_of 3**, every retriever returns the dated line.
    `adjacency-h2` and `adjacency-h2+bm25+path` also return the superseded
    Red Guild line, leaving the conflict to the reader. The graph pools
    return only the current line.
- **Hub deleted** (Port Zed has no document; the faction's list and the
  residence line still state the path): complete for the three `graph-id`
  retrievers only. Their trace reports `assertion_only=1`, an entity known
  only from assertions. Every `graph-h2` and adjacency retriever returns
  an incomplete path.

## H6: does source-independent identity solve hub deletion?

There are 17 hub probes per kind (10 for the first resident and 7 for the
second, which some worlds lack), all answerable before and after deletion.

| Retriever | Faction @16: before → after | System @16: before → after | Faction @all after | System @all after |
|---|---|---|---|---|
| `graph-h2+bm25+path` | 1.00 → .41 | 1.00 → 0.00 | .41 | 0.00 |
| `graph-id-h2+bm25+path` | 1.00 → **1.00** | 1.00 → 0.00 | 1.00 | 0.00 |
| `graph-h2+hop+path` | 1.00 → .41 | 1.00 → 0.00 | .41 | 0.00 |
| `graph-id-h2+hop+path` | 1.00 → **1.00** | 1.00 → 0.00 | 1.00 | 0.00 |
| `graph-h2+hop+top` | 0.00 → 0.00 | 1.00 → 0.00 | .41 | 0.00 |
| `graph-id-h2+hop+top` | 0.00 → 0.00 | 1.00 → 0.00 | **1.00** | 0.00 |
| `adjacency-h2+bm25+path` | 1.00 → .47 | 1.00 → .59 | .47 | .59 |

**For the faction path, H6 is supported: identity fixes the graph's
loss.**
- `graph-h2` loses the hub entity with its document. It then recovers the
  path only when the resident's line happens to lead to the faction list
  by another route (.41).
- `graph-id-h2` keeps the hub as an entity known from the remaining
  assertions. It recovers every faction path, under the same ranker and
  selector (path selectors 1.00 at depth 16; hop order 1.00 at unlimited
  depth).
- The designed fixture shows the same result.

**For the system path, identity does not help at h2.**
- After deletion, the settlement → planet fact survives only in residence
  lines, and the planet → system fact only in the planet's document.
- With the hub's document gone, the system line is three hops from the
  person, beyond an h2 pool. Every failing probe supports 2 of 3 hops
  (recall@16 = .67).
- Plain adjacency (.59) does better because it connects lines through any
  shared name, so the planet document joins earlier.

**Exploratory h3 re-run, same seeds:**

| Retriever | System @16 after deletion | Faction @16 after deletion |
|---|---|---|
| `graph-h2+bm25+path` | 0.00 | .41 |
| `graph-h3+bm25+path` | .35 | .41 |
| `graph-id-h2+bm25+path` | 0.00 | 1.00 |
| `graph-id-h3+bm25+path` | **.65** | 1.00 |
| `graph-id-h3+hop+top` | 0.00 (.65 at @all) | 0.00 (1.00 at @all) |

- A third hop recovers part of the system loss, more with identity (.65)
  than without (.35).
- The remaining failures still support 2 of 3 hops in every case. The
  missing hop was not diagnosed further.
- In return, the h3 pools are larger (60–90 lines against about 30). The
  h3 search takes 4.4–4.5 ms against 2.9–3.1 ms, and the share of
  unrelated probes whose ranked list is unchanged falls slightly (.96
  against .98).

**Conclusion on H6.** Source-independent identity is necessary but not
sufficient after hub deletion:
- It solves the loss when the remaining assertions still lie within the
  pool's hop limit (faction).
- It does not solve it when deletion lengthens the remaining path beyond
  the limit (system).
- Raising the hop limit to 3 recovers part of that, at a larger pool.

## Cost (median per operation, through the worker)

| Retriever | Add | Remove | Search (depth 16) |
|---|---|---|---|
| `graph-h2` | 0.1 ms | 0.0 ms | 1.2 ms |
| `graph-h2+hop+path` | 0.1 ms | 0.0 ms | 2.5 ms |
| `graph-id-h2+hop+path` | 0.1 ms | 0.0 ms | 2.7 ms |
| `adjacency-h2+bm25+path` | 0.0 ms | 0.0 ms | 4.2 ms |

At size 5, updates are effectively free because the per-document parse
cache is updated and nothing else is materialized. The cost moves to query
time (005E.2).
