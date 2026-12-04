# 005E.2 — scaling tournament: report

Retrieval only, offline, V3 benchmark, mutations 4, identical depths and
token budgets at every size.

## What was run

**Configurations.** Three frozen configurations, one per primary size
(`config-size{5,10,20}.json`), were committed in `62948c1a` before any
world was drawn.

**Representatives.**
- `sqlite-bm25` (lexical);
- `dense-minilm` (dense);
- `graph-h2` and `adjacency-h2` (original traversal);
- the two selected path candidates: `graph-h2+hop+path` (rule 1) and
  `graph-h2+hash+path` (rule 2).

**Runs.** Each size had **20 fresh worlds**, drawn independently, so the
sizes are not paired:

| Size | Run | Questions | Wall time | Max RSS of the run |
|---|---|---|---|---|
| 5 | `rt-0003` | 580 | 1:07 | 535 MB |
| 10 | `rt-0004` | 580 | 1:20 | 536 MB |
| 20 | `rt-0005` | 580 | 2:04 | 560 MB |

Max RSS comes from `/usr/bin/time -v`: the largest of the controller and
its workers, which is the MiniLM worker.

There were no failures, skips or worker timeouts. The stress conditions
are reported separately below.

**Archive.** `size*/report.json` (gzip), `run.log`, `run.time`;
`analysis.json` / `analysis.txt` from `../scripts/analyze_scaling.py`.

## Corpus growth

Means per world are from `worlds[].corpus_stats`, using graph-id extraction
over the whole corpus.

| Size (systems) | Documents | Content lines | Words | Entities | Relationships | Mean neighbourhood | Density |
|---|---|---|---|---|---|---|---|
| 5 | 51 | 189 | 1,531 | 50.7 | 86.0 | 3.16 | 0.0341 |
| 10 | 99 | 372 | 2,981 | 98.7 | 168.9 | 3.24 | 0.0175 |
| 20 | 194 | 732 | 5,834 | 193.9 | 334.0 | 3.30 | 0.0089 |

V3 grows by adding more, similarly connected regions. The mean
neighbourhood is almost constant, and density falls roughly as 1/size.
"Distractor density" therefore grows only in the sense that there is more
unrelated text for similarity retrieval to confuse. Relationship density
independent of size is **not covered**, because the generator has no
density control.

## Retrieval quality

### Multi-hop complete-path recall

| Candidate | Size 5 @3 / @8 / @16 | Size 10 @3 / @8 / @16 | Size 20 @3 / @8 / @16 |
|---|---|---|---|
| `sqlite-bm25` | .01 / .02 / .04 | .00 / .01 / .02 | .00 / .02 / .02 |
| `dense-minilm` | .00 / .20 / .49 | .00 / .17 / .33 | .00 / .10 / .23 |
| `graph-h2` | .00 / .44 / .60 | .00 / .47 / .55 | .00 / .44 / .54 |
| `adjacency-h2` | .00 / .38 / .60 | .00 / .45 / .54 | .00 / .43 / .52 |
| `graph-h2+hop+path` | .43 / **1.00** / 1.00 | .46 / **1.00** / 1.00 | .50 / **1.00** / 1.00 |
| `graph-h2+hash+path` | .99 / **1.00** / 1.00 | 1.00 / **1.00** / 1.00 | .99 / **1.00** / 1.00 |

### Overall recall @8

| Candidate | Size 5 | Size 10 | Size 20 |
|---|---|---|---|
| `sqlite-bm25` | .746 | .723 | .746 |
| `dense-minilm` | .833 | .827 | .812 |
| `graph-h2` | .879 | .890 | .883 |
| `adjacency-h2` | .863 | .885 | .881 |
| path candidates | 1.000 | 1.000 | 1.000 |

### Comparisons within each size

Multi-hop @8, 20 worlds, paired:

| Contrast | Size 5 | Size 10 | Size 20 |
|---|---|---|---|
| `graph-h2` − MiniLM | +.24 [+.13, +.35] | +.30 [+.15, +.43] | +.34 [+.21, +.47] |
| rule 1 − MiniLM | +.80 [+.74, +.86] | +.83 [+.75, +.90] | +.90 [+.85, +.95] |
| rule 1 − `graph-h2` | +.56 [+.47, +.64] | +.53 [+.44, +.62] | +.56 [+.45, +.67] |

### H5: does the connectivity advantage grow with size?

The estimate is the change in the paired difference from size 5 to size
20, with independent bootstraps per size:

| Pair | Metric | Δ size 5 | Δ size 20 | Change [95% CI] |
|---|---|---|---|---|
| `graph-h2` − MiniLM | multi-hop @8 | +.24 | +.34 | +.10 [−.07, +.27] — no difference detected |
| `graph-h2` − MiniLM | multi-hop @16 | +.11 | +.31 | +.20 [−.02, +.44] — no difference detected |
| rule 1 − MiniLM | multi-hop @8 | +.80 | +.90 | **+.10 [+.02, +.18]** |
| rule 1 − MiniLM | multi-hop @16 | +.51 | +.77 | **+.26 [+.14, +.39]** |
| rule 1 − MiniLM | overall @8 | +.167 | +.188 | **+.021 [+.004, +.038]** |
| `adjacency-h2` − MiniLM | overall @8 | +.029 | +.069 | **+.040 [+.004, +.075]** |
| rule 1 − `graph-h2` | multi-hop @8 | +.56 | +.56 | .00 [−.14, +.14] — no difference detected |

**H5 is supported for path selection against dense retrieval.** The
advantage grows because MiniLM's multi-hop recall falls with size (@16:
.49 → .33 → .23) while path selection stays at its ceiling.

**For hop-ordered traversal against MiniLM, the change is in the same
direction but no difference was detected.** 005A's exploratory scaling
signal, from 5 worlds per size, therefore only partly reproduces at 20
worlds:
- It reproduces in direction for `graph-h2`.
- It is detected for path selection.
- It is detected for adjacency's *overall* recall.

**Sample variability.** The size-5 condition here (20 new worlds) gives
`graph-h2` multi-hop @8 = .44. The 005E.1 evaluation (20 other worlds of
the same size) gave .27, and MiniLM gave .20 against .30.

At 20 worlds, multi-hop recall rests on 100 questions per condition and
moves by ±.1–.2 between samples. This is why H5 is tested within each
size's own paired differences, and why absolute levels should not be
compared across studies.

## Computational scaling

### Per query, through the worker

p50 values; the p95 is in brackets.

| Size | `graph-h2` warm | `adjacency-h2` warm | MiniLM warm | bm25 warm | Rule 1: explore | rank | select (d8) | full request (11 selections) |
|---|---|---|---|---|---|---|---|---|
| 5 | 1.17 ms | 2.12 ms | 3.99 ms | 0.26 ms | 1.40 (1.49) ms | 0.04 ms | 0.90 ms | 11.7 ms |
| 10 | 3.30 ms | 6.72 ms | 5.55 ms | 0.43 ms | 3.83 (3.96) ms | 0.06 ms | 1.07 ms | 16.0 ms |
| 20 | 10.75 ms | 23.53 ms | 8.59 ms | 0.77 ms | 12.30 (12.54) ms | 0.12 ms | 1.55 ms | 29.9 ms |

**Exploration grows faster than the corpus.**
- From size 5 to 20 the corpus grows 3.9× (189 → 732 lines), while
  exploration grows 8.8× (1.40 → 12.30 ms) and `graph-h2`'s query time
  9.2×.
- The graph and lexicon are **rebuilt from per-document parse caches at
  every query**. They are not materialized incremental indexes.
- At size 20, a hop-ordered graph query (10.8 ms) already costs more than a
  MiniLM query (8.6 ms).

**Selection does not grow with the corpus.**
- The pool stays near 35–38 lines (38.4, 35.3, 34.5).
- Selection time rises only from 0.90 ms to 1.55 ms.
- The 256-path cap binds on 9 of 580 questions at size 5 and 0 at sizes 10
  and 20.

### Ingestion and storage

Means per world:

| Size | MiniLM ingest | MiniLM storage | bm25 ingest | bm25 storage | Graph ingest | Graph storage |
|---|---|---|---|---|---|---|
| 5 | 1.84 s | 0.58 MB | 26 ms | 53 KB | 2.3 ms | 0 (in memory) |
| 10 | 1.96 s | 1.14 MB | 28 ms | 78 KB | 4.3 ms | 0 |
| 20 | 2.41 s | 2.25 MB | 32 ms | 120 KB | 8.5 ms | 0 |

**Peak memory per candidate** (`resources-size5.json`,
`resources-size20.json`). Each candidate ran in a fresh child on one world
of the size, answering all questions in-process. The values are peak RSS
from `os.wait4`; the baseline child, which only builds the world, peaks at
22.6 / 23.4 MiB.

| Candidate | Size 5 | Size 20 |
|---|---|---|
| `sqlite-bm25` | 24.2 MiB | 25.5 MiB |
| `graph-h2` | 24.0 MiB | 25.4 MiB |
| `adjacency-h2` | 25.6 MiB | 32.0 MiB |
| `graph-h2+hop+path` | 24.6 MiB | 25.9 MiB |
| `graph-h2+hash+path` | 26.3 MiB | 30.2 MiB |
| `dense-minilm` | 500.3 MiB | 514.1 MiB |

- **Memory does not limit the pathfinders at these sizes.**
- The MiniLM runtime dominates every neural candidate's footprint,
  whatever the corpus size.

**Quality and computation scale differently.** On V3, quality favours
connected selection more as size grows. Computation favours similarity
retrieval: its per-query cost grows slowly, while the rebuilt graph's grows
superlinearly.

A materialized incremental graph index would remove the rebuild. It does
not exist and was not evaluated.

## Stress conditions (50 and 100 systems, 5 worlds each)

These conditions are reported separately and are not part of H5. They use
the same six representatives, depths and token budgets, with 5 fresh worlds
each (145 questions, of which 120 are answerable and 25 multi-hop).

| Size | Run | Lines | Documents | Relationships | Mean neighbourhood | Wall time | Max RSS |
|---|---|---|---|---|---|---|---|
| 50 | `rt-0006` | 1,812 | 479 | 829 | 3.34 | 1:21 | 577 MB |
| 100 | `rt-0007` | 3,612 | 954 | 1,654 | 3.35 | 3:55 | 593 MB |

**Completion.** Both runs completed with no failures, skips, worker
timeouts or oversized worker messages. The slowest p95 request (adjacency at
size 100, 521 ms) is about 1/60 of the 30 s call timeout.

**Quality.** With only 25 multi-hop questions per condition, these
are descriptive figures, not inference.

| Candidate | mh@8 (50 / 100) | mh@16 (50 / 100) | all@8 (50 / 100) |
|---|---|---|---|
| `sqlite-bm25` | .00 / .00 | .00 / .00 | .767 / .783 |
| `dense-minilm` | .04 / .00 | .12 / .08 | .792 / .792 |
| `graph-h2` | .48 / .56 | .52 / .56 | .892 / .908 |
| `adjacency-h2` | .48 / .56 | .52 / .56 | .892 / .908 |
| `graph-h2+hop+path` | 1.00 / 1.00 | 1.00 / 1.00 | 1.000 / 1.000 |
| `graph-h2+hash+path` | 1.00 / 1.00 | 1.00 / 1.00 | 1.000 / 1.000 |

The trend in the primary sizes continues. MiniLM's multi-hop recall falls
towards zero (@16: .49, .33, .23 at sizes 5–20, then .12 and .08), while
path selection stays at its ceiling from depth 5. The line and token oracles
show no discovery or traversal failure at either stress size. The only
failures at k = 3 are selection failures (hop order: 13 and 14; hash order:
2 and 1).

**Cost (p50 per query, through the worker).**

| Size | bm25 warm | MiniLM warm | `graph-h2` warm | `adjacency-h2` warm | Rule 1 warm | Rule 1 explore | Select (d8) | Pool |
|---|---|---|---|---|---|---|---|---|
| 5 | 0.26 ms | 3.99 ms | 1.17 ms | 2.12 ms | 11.7 ms | 1.40 ms | 0.90 ms | 38.4 |
| 20 | 0.77 ms | 8.59 ms | 10.75 ms | 23.53 ms | 29.9 ms | 12.30 ms | 1.55 ms | 34.5 |
| 50 | 1.90 ms | 17.78 ms | 58.5 ms | 134.0 ms | 98.8 ms | 65.7 ms | 2.95 ms | 34.7 |
| 100 | 3.69 ms | 33.84 ms | 219.2 ms | 512.0 ms | 306.9 ms | 248.1 ms | 5.20 ms | 35.2 |

The "Rule 1 warm" column is the full worker request, which makes 11
selections from one exploration.

- **Exploration grows roughly quadratically.** From size 5 to size 100 the
  corpus grows 19× (189 → 3,612 lines), while exploration grows 177×
  (1.40 → 248 ms).
- **Selection stays nearly flat.** The pool is about 35 lines and the d8
  selection takes 0.9 → 5.2 ms.
- **MiniLM and bm25 grow about linearly** (8.5× and 14×).
- At size 100, one hop-ordered graph query costs 6.5× a MiniLM query, and
  one pathfinder request costs 9×.
- The cause is the per-query graph and lexicon rebuild noted above. The
  oversized messages that 005A saw at large sizes did not recur, because the
  pathfinder returns at most 32 refs per selection.
- MiniLM ingest is 3.3 s (size 50) and 5.1 s (size 100). Storage is 27.8 MB
  and 55.5 MB per world, against 1.2 MB and 2.2 MB for bm25.
