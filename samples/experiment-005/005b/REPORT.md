# Experiment 005B — knowledge lifecycle: report

Retrieval only, offline. The preregistration is `PREREGISTRATION.md`,
committed with the harness (`1b20e3ff`) before the worlds were drawn.

## What was run

- **Worlds and retrievers.** 10 fresh worlds (`seeds.txt`, drawn from
  system entropy by `scripts/run.sh` after the commit) × 27 retrievers.
  The script contains 12 steps; 314 probes are scripted in total (28–34
  per world). That gives **3,746 measured ranked lists per retriever**.
- **Probe kinds.** Changed scenario probes (188 per retriever), unchanged
  scenario probes (1,615), including every historical probe, and
  unrelated-knowledge probes (1,489, the steps after base).
- **Timing.** 05:36–07:23Z.
- **Failures.** None: no retriever reported an error.
- **Persistent workers.** One sandboxed worker per (world, retriever)
  ingested once. Every change went through
  `add_document` / `remove_document`, and after every step a fresh worker
  rebuilt the same corpus for comparison.
- **Truth.** `FactIndex` over the documents visible at that step. The
  harness's self-check (the visible corpus states exactly what the script
  intends) passed at every step of every world.

Raw records are in `evaluation/world-<seed>/`: one JSON per retriever, plus
`script.json` with the entities, documents and probes. The pooled summary is
`evaluation/summary.json` / `summary.txt`, and the scenario tables are
`evaluation/tables.txt`.

## Coverage of the objective's ten cases

| Objective case | 005B step(s) |
|---|---|
| 1. New entity | `new-entity` (a character with its own document) |
| 2. New relationship between known entities | covered only as a superseding relocation (`move-1`, `sources-add`): every V3 relation is single-valued, so a new one replaces the old. **Not tested as a purely additive edge.** |
| 3. Correction of an existing relationship | `move-1` (A→B), `delete-move-2` (B restored for year 2) |
| 4. Supersession by a later event | `move-2` (B→A, a later document overrides) |
| 5. Deletion of a fact or source | `delete-move-*`, `sources-drop-*` |
| 6. Deletion invalidating a multi-hop conclusion | `move-*` / `delete-move-*` change the system multi-hop answer; `hub-delete` |
| 7. Alias | `alias` |
| 8. Contradictory evidence | `contradiction` (two same-year documents) |
| 9. Historical queries | `*-hist` probes, asked at every step |
| 10. Unrelated knowledge unchanged | the world's own benchmark questions not touching scripted entities |

Explicit deletion vs supersession: `move-2` supersedes, and the old document
stays visible for history. `delete-move-2` deletes, and the year-2 truth
returns to B, still supported by `r1`.

Multiple sources: `sources-add` adds the same relocation in two documents.
`sources-drop-1` deletes one, and the fact stays supported by the other.

## 1. Integrity and rebuild consistency (all 27 retrievers)

- **Ghost lines: 0.** No retriever, at any step, returned a line from a
  deleted document or with text that differs from the visible document.
  This holds at depth 16 and, for the hop explorers, at unlimited depth.
- **Future-dated lines: 0.**
- **Incremental equals rebuild: 3,746 / 3,746 for every retriever.**
  Every ranked list from the incrementally updated worker equals a fresh
  ingest of the same corpus. This includes bm25, whose statistics change
  with every document, and the three neural models.

Within this script, incremental maintenance has no correctness cost for any
retriever. For the graph and adjacency explorers this is by construction:
they keep only per-document parse caches and rebuild the lexicon and graph
at every query. An incremental update is therefore a cache edit (≈ 0.1 ms),
and the query pays for the rebuild (005A §3).

## 2. Correctness after change

Path recall@16 on the 188 changed probes per retriever, i.e. probes whose
evidence truth differs from base at that step:

| Retriever | @8 | @16 | Unlimited (explorers) | Stale@16 |
|---|---|---|---|---|
| graph-h2 | .670 | **.793** | **1.000** | 0 |
| hybrid-graph-hash-h1 | .606 | .766 | .963 | 0 |
| adjacency-h2 | .559 | .739 | .963 | 0 |
| dense-bge-small | .606 | .729 | — | 0 |
| dense-qwen3-0.6b | .596 | .718 | — | 0 |
| dense-minilm | .628 | .707 | — | 0 |
| dense-hash | .585 | .702 | — | 0 |
| explore-hash-h1 | .548 | .580 | .734 | **.027** |
| sqlite-bm25 | .527 | .569 | — | 0 |
| hybrid-minilm | .527 | .559 | — | 0 |
| gated-hash | .527 | .527 | — | 0 |
| sqlite-fts | 0 | 0 | — | 0 |

h3/h4 equal h2 at K ≤ 16 (see `summary.txt`), as in 005A.

Scenario detail is in `evaluation/tables.txt`. Pooled over 10 worlds (14
hub probes in 7 worlds), path@16 is:

- **Single-hop updates are handled by every retriever except exact phrase.**
  - A→B, B→A (reactivation), deleting the later move (B restored), deleting
    both (A restored): 1.00 for all 26 ranked retrievers.
  - Two sources and dropping both: 1.00 for all 26.
  - Exception: **explore-hash-h1 after one of two sources is dropped: .80.**
    In 2 of 10 worlds it returns the superseded residence lines but not the
    remaining census line. These are its only stale@16 cases (5
    probe-steps, including the dependent multi-hop probes).
- **The multi-hop conclusion after a relocation** (the system of C1's
  current settlement):

  | Retriever | After move-1 | After move-2 |
  |---|---|---|
  | graph-h2 | **1.00** | **1.00** |
  | hybrid-graph-hash-h1 | **1.00** | **1.00** |
  | adjacency-h2 | .90 | .90 |
  | dense retrievers | .00–.30 | .00–.30 |
  | bm25 | 0 | 0 |

  Graph traversal follows the changed edge. Similarity retrieval does not
  deliver the new settlement's planet and system lines within K = 16.
- **Alias** ("C3 is also known as Z"; question asked with Z):

  | Question | graph-h2, adjacency-h2, gated-hash | Dense | Unlimited (graph, adjacency) |
  |---|---|---|---|
  | Residence | **1.00** | .10–.50 | — |
  | Multi-hop via the alias | ≤ .20 | ≤ .20 | **1.00** |

  hybrid-minilm reaches .70 on the residence question. For the multi-hop
  case, no retriever reaches .20 at K = 16.
- **New entity.** Its residence: 1.00 for every ranked retriever. Its
  settlement's controlling faction:

  | Retriever | @16 | Unlimited |
  |---|---|---|
  | dense-minilm | .70 | — |
  | dense-bge-small | .60 | — |
  | dense-hash | .60 | — |
  | graph-h2 | .20 | 1.00 |

  This is the 005A budget effect again.
- **Contradiction.** Both conflicting lines are in the top 8 for every
  ranked retriever (1.00), so a reader can see the conflict. Every
  retriever also returns them for the contradictory current question. None
  flags the conflict; the explorers' graph drops a conflicting edge only
  internally.
- **Hub deletion** (a settlement's own document removed; its residents' and
  faction's lines remain):

  | Retriever | System path @16, before → after | System path unlimited, before → after |
  |---|---|---|
  | graph-h2 | **1.00 → 0.00** | **1.00 → 0.00** |
  | adjacency-h2 | 1.00 → .71 | 1.00 → .71 |
  | hybrid-graph-hash-h1 | .79 → .79 | .79 → .79 |
  | dense-qwen3-0.6b | .50 → .50 | — |

  graph-h2's faction path at unlimited depth also falls, from 1.00 to .50.
  The typed graph's entities come only from document headings. Once the
  settlement's document is gone, residence lines naming it no longer
  resolve, and the graph loses every edge through it. The evidence is
  still in the corpus: dense retrievers that reached it before still do.
  This is the identity dependency the audit predicted, now measured.

## 3. Preservation

- **Historical probes:** path@16 is 1.00 at every step for every ranked
  retriever except explore-hash-h1 (.96). The superseded documents remain,
  and the as-of filter keeps answering the past correctly.
- **Unrelated knowledge.** Path recall on unrelated probes changed by
  **exactly 0** at every step for every retriever. The ranked lists
  themselves changed for some retrievers:

  | Retriever | Lists identical to base | When they changed |
  |---|---|---|
  | sqlite-bm25 | .68 | every step (IDF shifts with each document) |
  | hybrid-minilm, hybrid-bge-small, hybrid-qwen3, hybrid-hash | .70–.73 | every step (the same bm25 effect) |
  | dense retrievers | .98 | only at `hub-delete` |
  | graph-h2 | .987 | only at `hub-delete` |
  | explore-hash | .99 | only at `hub-delete` |

  At `hub-delete` the deleted settlement's own lines leave the ranking:
  20 of 129 unrelated lists changed for graph-h2, 26 for MiniLM. This is
  interference in ranking, but none of it removed path evidence from the
  top 8 or 16.

## 4. Update cost

Median wall time per call through the worker, with the machine shared with
other workloads (load average about 10–14 on 16 threads):

| Retriever | Add | Remove | Search | Full ingest (rebuild) | Storage per world, base → end |
|---|---|---|---|---|---|
| graph-h2 | 0.1 ms | 0.0 ms | 1.2 ms | 2 ms | 0 (in memory) |
| adjacency-h2 | 0.0 ms | 0.0 ms | 2.1 ms | 2 ms | 0 (in memory) |
| explore-hash-h1 | 7.5 ms | 7.6 ms | 1.7 ms | 30 ms | 53 → 57 KB |
| sqlite-bm25 | 7.5 ms | 7.6 ms | 0.3 ms | 25 ms | 53 → 57 KB |
| dense-hash | 0.1 ms | 0.0 ms | 1.2 ms | 9 ms | 387 → 391 KB |
| dense-minilm | 4.7 ms | 0.1 ms | 6.9 ms | 1.9 s | 581 → 587 KB |
| dense-bge-small | 8.2 ms | 0.1 ms | 10.8 ms | 2.1 s | 581 → 587 KB |
| dense-qwen3-0.6b | 101 ms | 0.2 ms | 99.9 ms | 9.6 s | 1.55 → 1.56 MB |

Incremental updates are 2–3 orders of magnitude cheaper than a rebuild for
the neural retrievers. For the graph explorers they are nearly free, but
only because the work moves to query time.

## Conclusions

1. **Every retriever's incremental state equals a rebuild, and none leaks
   deleted or future evidence**, under twelve scripted mutation steps in 10
   worlds. Explicit deletion and supersession are both handled correctly
   at the evidence level. Knowledge with a second supporting source
   survives deleting one source in every case except explore-hash in 2 of
   10 worlds.
2. **Typed graph traversal is the best at following a changed relationship
   into a multi-hop conclusion.** graph-h2 reaches 1.00 at K = 16 after
   both relocations, against ≤ .30 for every dense retriever. It is also
   the best on changed probes overall (.793 @16).
3. **Its weakness is identity.** Removing an entity's own document breaks
   every path through that entity (1.00 → 0.00), even though the
   relationships are still stated elsewhere. Untyped adjacency degrades
   less (→ .71).
4. **Aliases help only lexicon-based retrievers on direct questions.**
   Multi-hop through an alias is lost to the K = 16 budget for everyone.
5. **No retriever detects contradiction.** Every one surfaces both sides.
6. **Unrelated knowledge is preserved at the evidence level** by every
   retriever. bm25-based rankings drift with corpus statistics.

## Limitations

- All scripted documents use template forms that both `FactIndex` and the
  graph extractor parse. Paraphrased updates belong to 005D.
- Case 2 is tested only as superseding relocations.
- Probes are designed cases, so the results are descriptive with no
  inferential test (as preregistered). Hub probes exist in 7 of 10 worlds
  (14 probes).
- The latencies are wall time on a shared machine.
