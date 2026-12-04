# IVIK Experiment 005 — Nexus: executive summary

Experiment 005 tests whether local knowledge **exploration** beats
similarity retrieval for multi-hop, temporally changing knowledge. The
explorers are the 17 architectures implemented at `5ac4f14`:
- gated retrieval;
- associative (explore-hash);
- entity adjacency;
- typed graph;
- hybrid graph.

Every number below is a measurement archived in this directory. Acceptance
tests are not used as measurements anywhere.

| Part | What | Status | Report |
|---|---|---|---|
| Audit | Pre-freeze audit of the explorers | fixes committed (`d332bbe4`) | `audit/AUDIT.md` |
| 005A | Retrieval tournament, 27 retrievers, 20 + 15 fresh worlds | done | `005a/REPORT.md` |
| 005B | Knowledge lifecycle, 27 retrievers, 10 fresh worlds | done | `005b/REPORT.md` |
| 005C | Frontier tournament, Sonnet 4.6, 9 arms, 7 fresh worlds | done | `005c/REPORT.md` |
| 005D | Benchmark realism | **scoped, not executed** | `005d/SCOPE.md` |
| 005E | Pathfinder: evidence composition, scaling, lifecycle (005E.1–3); frontier 005E.4 | 005E.1–3 done; **005E.4 blocked (account credit)** | `005e/README.md` |

## Audit (before any freeze)

**Defects found and fixed** (17 new unit tests, 11 of which fail on the old
code):
- **Temporal reactivation (A→B→A).** A relationship ended and later
  re-asserted stayed ended in the typed graph. This was reachable in 112 of
  1,000 V3 worlds.
- **Future-dated provenance** in graph traversal.
- **Alias collisions and nested-name matching.**

Together the fixes changed 56 of 1,020 development (world, explorer)
outputs, all graph or hybrid-graph.

**Measured but not changed**, because it is the specified design: the
hop-ordered output lets earlier hops consume the whole evidence budget, so
h2–h4 return identical lists at K ≤ 16.

## 005A — what explorers retrieve

- **At V3's primary size, within a reader-sized budget, no explorer beats
  neural dense retrieval.**
  - Multi-hop complete-path recall@8: MiniLM .36, graph-h2 .27; the
    difference is −.09 [−.23, +.04].
  - At K = 16, bge-small reaches .69 and graph-h2 .46.
  - graph and adjacency traversal **reach 100% of complete paths** at
    unlimited depth (median 39–58 lines). The deficit is ranking and
    budget, not reachability.
- **Typed vs untyped traversal:** +.04 multi-hop at K = 8, nothing at
  K = 16.
- **Semantic (hash) entry points lower recall** within the budget.
- **Unanswerable questions.** The structural sufficiency gate judges *no*
  unanswerable question absent. A development-calibrated score threshold on
  Qwen3 reaches .92 balanced accuracy.
- **Scaling** (descriptive, 5 worlds each): at sizes 10 and 20 and with 12
  mutations, graph/adjacency multi-hop recall@16 holds at .56–.64, while
  MiniLM falls to .32 and .16. This is the clearest signal for
  connectivity, and the first thing to test properly next.
- **Cost.** The graph is rebuilt from per-document parse caches **at every
  query**; it is not a materialized incremental index. Query time grows
  with corpus size: graph-h2 takes 1.1 ms at size 5 and 10.7 ms at size 20.

## 005B — keeping knowledge correct as the world changes

- **Integrity.** For all 27 retrievers across 10 worlds × 12 scripted
  steps, incremental state equals a rebuild (3,746 / 3,746 lists each), and
  no deleted or future-dated evidence is ever returned.
- **Updates.**
  - Every ranked retriever handles supersession, deletion, reactivation and
    multi-source deletion for single-hop facts. explore-hash went stale in
    2 of 10 worlds.
  - **Typed graph traversal best follows a changed relationship into a
    multi-hop conclusion:** 1.00 at K = 16, against ≤ .30 for dense.
- **Typed graph weaknesses.** It is fragile to entity identity: deleting an
  entity's own document breaks every path through it (1.00 → 0.00).
  Aliases help the lexicon-based retrievers on direct questions only.
- **Contradictions** are surfaced by every retriever and flagged by none.

## 005C — end to end with Claude Sonnet 4.6

Setup:
- Structured outputs (`json-schema`) were investigated on development data
  and preregistered for every arm. **0 malformed responses in 1,827
  records**, against 45/145 for 004B's full corpus.
- 9 arms × 7 fresh worlds × 29 questions.
- Every run replays offline, and all verification checks pass.

Overall correctness, with abstention included (primary outcome):

| Arm | Overall | Multi-hop | Abstention | $/q | e2e p50 |
|---|---|---|---|---|---|
| full corpus | **.951** | **34/35** | .743 (9 unsupported answers) | .0142 | 1.30 s |
| graph-h2 | **.901** | 15/35 | **1.000** | .0019 | 0.92 s |
| adjacency-h2 | .892 | 13/35 | 1.000 | .0019 | 0.90 s |
| dense-minilm | .862 | 12/35 | 1.000 | .0017 | 1.09 s |
| hybrid-graph-hash-h1 | .852 | 9/35 | .914 | .0019 | 0.85 s |
| dense-hash | .833 | 6/35 | .886 | .0018 | 1.00 s |
| explore-hash-h1 | .823 | 8/35 | .914 | .0017 | 0.87 s |
| iterative exact-phrase FTS | .818 | 19/35 | .771 (8 tool-limit stops) | .0069 | 2.45 s |
| gated-hash | .680 | 0/35 | .971 | .0014 | 0.93 s |

- **Typed graph and adjacency traversal are the best local arms end to
  end.** graph-h2 beats dense-hash by +.069 (p = .004). Against MiniLM it
  is +.039, not significant (p = .20), and five of MiniLM's misses are
  non-atomic answers ("Settlement on the planet Planet") that the unchanged
  strict scorer rejects.
- **Typed vs untyped:** +.010 (2/0).
- **Hashing entry points and the gate hurt.** gated-hash is −.182 vs
  MiniLM, and 0/35 on multi-hop.
- **The full corpus is still the best reader** at 7.6× the cost per
  question. It is the worst abstainer: it infers settlement leaders the
  corpus never states.
- **Multi-hop at depth 8 remains the explorers' weak point.** 005A shows
  the evidence is reachable, so this is budget and ordering.

## What this does not show

- **Realistic prose.** The explorers' extraction depends on template forms
  and heading-derived identity, so performance on realistic prose is
  unknown. That is 005D.
- **Statistical power.** The scaling and lifecycle results are descriptive,
  and 005C's seven worlds give coarse intervals.
- **Relevance ordering.** No relevance-ordered explorer output was tested.
  005A shows that the hop-ordered design, not traversal, limits explorer
  recall at K ≤ 16.

## Deviations (all documented in place)

- **005A worker timeouts.**
  - The size-10 scaling run was aborted once by a 30 s worker timeout,
    caused by my concurrent analysis.
  - Size 20 was re-frozen without the two Qwen3 retrievers after a second
    timeout under shared machine load.
  - Details: `005a/deviations/`.
- **005C role label.** Its worlds are entropy-drawn but passed as explicit
  seeds, so the runs carry `role=development`, as in 004B.
- **005C preflight.** No separate preflight was made; the format
  investigation's live calls served as one.
- **005D** is not executed.

## Spend

- **Frontier API: $7.23 of the $10 ceiling.** $0.46 for the format
  investigation and $6.77 for 005C execution.
- **005A and 005B:** local and offline, no API spend.
