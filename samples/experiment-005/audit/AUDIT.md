# Experiment 005 — pre-freeze audit of the explorer retrievers

Performed on 2026-12-03 against commit `5ac4f14` (the anvil implementation
of the 17 explorers), before any Experiment 005 configuration was frozen.
All measurements here are diagnostics on development seeds or on worlds that
will never be drawn as evaluation worlds (evaluation seeds come from system
entropy, between 1 and 2^61). They are not experimental results.

Scripts: `scripts/probes.py` (synthetic corpora), `scripts/audit.py`
(generated worlds; `audit-results.json`), `scripts/output_hashes.py`
(explorer output hashes before/after the fixes). Regression tests:
`tests/unit/test_explorer_audit.py` (17 tests; 11 fail on `5ac4f14`).

## Summary

| Item | Verdict | Action |
|---|---|---|
| Temporal reactivation (A→B→A) | **Defect** in the typed graph: the relation was permanently ended or superseded | Fixed |
| Future-dated documents | Correct for all 17 explorers (document `Year` filter) | Regression tests only |
| Future-dated statements inside a permitted document | Graph currency correct; graph **provenance leaked** the future line | Fixed for graph traversal; line retrievers unchanged (limitation) |
| Alias collisions | **Defect**: an alias claimed by two entities silently resolved to whichever document sorted first; an alias equal to another entity's name was mentioned as both | Fixed (ambiguous aliases resolve to nothing) |
| Nested names ('Port Zed' in 'Port Zed North') | **Defect**: both mentioned | Fixed (longest match claims its span) |
| Earlier hops consuming the evidence budget | **Design property**, large effect | Not changed; measured in 005A |
| Deleting an entity's own document | Architectural property: drops all its relations even if other documents state them | Not changed; measured in 005B |
| Graph reconstruction during queries | Lexicon and graph are rebuilt on every query | Documented; latency measured as such |

On V3 template worlds the fixes change explorer output **only** where a
relation reactivates: 56 of 1,020 (world, explorer) output hashes differ over
worlds 1–60. All 56 are graph or hybrid-graph explorers in the 7 worlds that
contain a reactivation (10, 11, 20, 35, 43, 55, 58). Every other explorer
output is byte-identical (`output-hashes-{before,after}-fix.json`). All test
suites pass (unit, public, and the four anvil acceptance suites, including
p9c873ad's).

## 1. Temporal relationship reactivation

The graph took an edge's `valid_from` as the *earliest* of its sources, and
treated an ending ("X no longer lives in S") as permanent. When a relation
returned to an earlier value, the old edge kept its year-0 `valid_from` and
stayed ended. Synthetic probe: Ann Lee lives in Port Zed (year 0), moves to
Bay (year 3), and moves back (year 6). At year 6 the graph had **no** current
residence for her.

Generated V3 worlds contain such events: 112 reactivation events in worlds
1–1,000, about one world in ten. In worlds 1–60 the defect hid 6 settlement
control edges and 2 faction leaders at some year.

Fix (`ivik/candidates/graph.py`): an edge's assertion year is the *latest*
source dated on or before `as_of`. An ending cancels the edge only if it is
dated on or after that assertion, and supersession compares assertion years.
Tests cover residence, control and leadership reactivation, traversal of the
reactivated edge with its provenance, and incremental add/remove of the
reactivating event.

## 2. Future-dated evidence

Documents whose `Year` exceeds `as_of` are invisible to every explorer, for
lexicon, adjacency, graph edges, endings and returned lines alike. A
regression test covers all five explorer families.

A statement dated later than its document, e.g. "From year 9, …" inside a
year-0 document, cannot occur in V3, because event documents carry their own
year. For robustness it was still probed. Graph currency was already
correct, but such a line could be returned as *provenance* of an edge that
another source made current. `Graph.permitted_sources(edge, as_of)` now
returns only sources dated on or before `as_of`.

Line retrievers work at document level, so they return such a line. This
covers bm25, the dense models, adjacency, explore-hash, and the hybrids'
hop-0 entry lines. It is the existing permitted-document contract for every
retriever and is recorded as a limitation, not changed.

## 3. Alias collisions and nested names

V3 corpora contain no aliases, and the world namer guarantees that no name
is a substring of another. So these defects cannot affect 005A–005C on V3;
they matter for 005B probes and 005D.

- An alias claimed for two different entities ("Ann Lee is also known as
  Red." / "Bo Ray is also known as Red.") resolved to the entity whose
  document sorted first. It is now **ambiguous**: recorded in
  `Lexicon.ambiguous` and resolved to nothing. Resolution no longer depends
  on document order (tested by renaming files).
- An alias equal to another entity's name ("Bo Ray is also known as Kor.")
  made every mention of the planet Kor also a mention of Bo Ray. Such an
  alias is now ambiguous and ignored.
- `mentions("Port Zed North is cold.")` returned both 'Port Zed North' and
  'Port Zed'. Longer surfaces now claim their characters first.

## 4. Earlier hops consuming the evidence budget

Explorers emit lines hop by hop: every hop-1 line precedes every hop-2 line,
and the first K are returned. Hop 1 from a person returns every line
mentioning that person. Hop 2 adds every line mentioning up to 8 discovered
entities, and that frontier often includes unrelated people from faction
member lists. Complete-path recall on development seeds 1–5, answerable
multi-hop questions (n = 25):

| Explorer | K = 8 | K = 16 | Unlimited | Median lines (unlimited) |
|---|---|---|---|---|
| adjacency-h2 / h3 / h4 | 0.32 | 0.52 | **1.00** | 56 / 111 / 138 |
| graph-h2 / h3 / h4 | 0.48 | 0.52 | **1.00** | 36 / 69 / 103 |
| hybrid-graph-hash-h2 / h3 / h4 | 0.20 | 0.48 | **1.00** | 93 / 121 / 142 |
| explore-hash-h2 / h3 / h4 | 0.16 | 0.28 | 0.68 / 0.72 / 0.72 | 49 / 63 / 78 |
| adjacency-h1, graph-h1 | 0.00 | 0.00 | 0.00 | 5 |

Traversal *finds* the complete path in every case for adjacency and graph at
two or more hops. At realistic budgets, the hop-ordered output buries it
behind dozens of hop-1 and hop-2 lines. A further consequence: **h2, h3 and
h4 return identical top-16 lists**, because deeper hops only append lines.
The 1–4 hop grid is therefore degenerate at K ≤ 16 by construction.

This is the specified ordering of the explorers (anvil spec R2–R6), not a
defect. Changing it means choosing a cross-hop relevance model, which is a
new candidate architecture and belongs in its own preregistered comparison.
It was **not** changed for 005A. Instead 005A reports the full depth and
token-budget grid. It also reports the same unlimited-depth diagnostic on
the evaluation worlds, so the gap between "traversal reached the path" and
"the reader received it" is measured, not assumed.

## 5. Other observations

- **Entity identity is heading-derived.** An entity exists only while a
  document whose heading names it is permitted. Deleting a person's own
  document therefore removes that person's residence and membership edges,
  even though a residents list in another document still states them
  (characterization test). Deleting a redundant source whose endpoints keep
  their own documents leaves the edge intact (provenance test). 005B
  measures both.
- **Graph reconstruction during queries.** `graph-hN` and
  `hybrid-graph-hash-hN` parse each document once, at ingest or on
  `add_document`, and cache the parse. Every query then rebuilds the lexicon
  and the whole graph from those cached parses for the query's `as_of`:
  edges, currency, conflicts and incidence. Adjacency and explore-hash
  likewise rebuild the lexicon and line-mention table per query. "Incremental
  update" therefore means updating the parse and vector caches, not
  maintaining a materialized index. Query latencies include this
  reconstruction and are reported as such.
- **Extraction accuracy on V3** (worlds 1–60, every event year, after the
  fix) is exact for every relation the corpus asserts: residence,
  membership, settlement control, location, system and leadership. The only
  mismatches are 186 planet-control edges. The template corpus states a
  planet's controller only in year 0 and never re-renders it after a control
  event, which the simulator applies to the planet too. This is corpus
  staleness, not an extraction error, and no V3 question asks about planet
  control. Consequently a perfect-extraction **diagnostic oracle** graph
  would equal the extracted graph on V3. Its upper-bound role becomes
  informative only for a realistic corpus (005D).
- **The gate has no thresholds.** `gated-hash` is rule-based (query entity
  plus relation-token match), so there is nothing to calibrate on
  development worlds. Its verdicts are measured as specified.
