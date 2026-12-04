# Experiment 005A — local knowledge exploration: report

Retrieval only, offline, no frontier calls. The preregistration is
`PLAN.md`, committed with the frozen configurations (`123e3d3f`) before any
evaluation world was drawn. The pre-freeze audit is `../audit/AUDIT.md`.
Deviations are in `deviations/`.

All numbers are measurements from the archived reports. Pooled means equal
the reports' own figures, and `analyze.py` cross-checks every one of them.
Intervals are world-cluster percentile bootstraps (5,000 replicates, seed
20261202) over per-world means.

## What was run

| Run | Size | Mutations | Fresh worlds | Questions | Retrievers |
|---|---|---|---|---|---|
| `evaluation/` (primary) | 5 | 4 | 20 | 580 | 27 |
| `scaling-size10/` | 10 | 4 | 5 | 145 | 27 |
| `scaling-size20/` | 20 | 4 | 5 | 145 | **25** (Qwen3 pair skipped, see deviations) |
| `scaling-mutations12/` | 5 | 12 | 5 | 145 | 27 |
| `development/` | 5 | 4 | seeds 1–5 | 145 | 27 (run twice, identical) |

**Common settings:**
- V3 benchmark, 29 questions per world: 25 answerable, 5 of them multi-hop,
  plus 4 unanswerable;
- depths 1/3/5/8/16, and token budgets 32/64/128/256;
- models locked by sha256; CPU fp32 inference.

**Explorer hop depths.** Each explorer family ran at h1–h4. At every K ≤ 16,
h2, h3 and h4 return **byte-identical** ranked lists in all 20 worlds (all
"hops" contrasts are exactly 0). The hop-0 and hop-1 neighbourhoods already
fill 16 lines before any deeper hop is reached. This is the budget effect
predicted by the audit, now confirmed on evaluation data. The tables
therefore show one variant per family: the variant 005C uses.

## 1. Primary result: complete-path recall (20 worlds)

Per-world means; "MH" is the 5 multi-hop questions per world.

| Retriever | All @8 | All @16 | MH @8 | MH @16 | MH, unlimited depth |
|---|---|---|---|---|---|
| dense-minilm | **.867** | .910 | **.36** | .57 | — |
| dense-bge-small | .858 | **.935** | .32 | **.69** | — |
| dense-qwen3-0.6b | .829 | .898 | .18 | .51 | — |
| dense-hash | .846 | .885 | .28 | .45 | — |
| sqlite-bm25 | .752 | .796 | .00 | .02 | — |
| hybrid-minilm (bm25+dense) | .792 | .800 | .00 | .04 | — |
| graph-h2 | .844 | .887 | .27 | .46 | **1.00** (median 39 lines) |
| adjacency-h2 | .835 | .887 | .23 | .46 | **1.00** (median 58 lines) |
| explore-hash-h1 | .819 | .840 | .20 | .30 | .54 (h4: .70) |
| hybrid-graph-hash-h1 | .810 | .875 | .13 | .41 | .89 (h2: .97) |
| gated-hash | .671 | .671 | .00 | .00 | — |
| sqlite-fts (exact phrase) | 0 | 0 | 0 | 0 | — |

The full grid, with precision, evidence recall, every depth and budget, and
per-category values, is in `evaluation/report.json` and
`evaluation/analysis.*.csv`. The four single-hop categories (direct,
paraphrase, reverse, correction) are near ceiling at K = 8 for every dense
and every graph retriever (.97–1.00). The differences are almost entirely in
multi-hop questions, plus bm25 and gated-hash on direct and paraphrase
questions.

### H1 — connectivity vs similarity (planned contrasts, first minus second)

| Contrast | MH @8 | MH @16 | All @8 |
|---|---|---|---|
| graph-h2 − dense-minilm | −.09 [−.23, +.04] | −.11 [−.30, +.05] | −.023 [−.052, +.004] |
| adjacency-h2 − dense-minilm | **−.13 [−.26, −.00]** | −.11 [−.30, +.05] | **−.031 [−.060, −.004]** |
| explore-hash-h2 − dense-minilm | **−.16 [−.29, −.04]** | **−.27 [−.41, −.13]** | **−.048 [−.071, −.025]** |
| hybrid-graph-hash-h2 − dense-minilm | **−.23 [−.35, −.11]** | −.16 [−.35, +.01] | **−.056 [−.079, −.033]** |
| graph-h2 − dense-hash | −.01 [−.13, +.11] | +.01 [−.13, +.15] | −.002 [−.029, +.023] |
| graph-h2 − sqlite-bm25 | **+.27 [+.19, +.35]** | **+.44 [+.34, +.53]** | **+.092 [+.058, +.127]** |

All explorer-vs-bm25 contrasts are positive. The rest are in
`evaluation/analysis.txt`.

**At the primary world size (5), no explorer beats neural dense retrieval
on multi-hop complete-path recall within K ≤ 16.** Graph and adjacency
traversal are statistically indistinguishable from the stdlib hashing dense
retriever, and clearly better than bm25 and the bm25-weighted hybrids.

The connectivity advantage is real but sits outside the budget:
- **Unlimited depth.** graph-h2 and adjacency-h2 reach the complete path for
  **100%** of multi-hop questions (and 100% of all answerable questions).
  graph-h2 does so in a median of 39 lines.
- **Within the budget.** At K = 8 and 16 they deliver it for 27% / 46%. The
  hop-ordered output puts the whole hop-0 and hop-1 neighbourhood before
  hop-2 lines. Within a hop, lines are ordered by query-token overlap, and
  the settlement's "is controlled by" line overlaps poorly with the
  question's "controls". This is the audit's budget finding, now measured
  on 20 fresh worlds.

### H5 — typed graph vs untyped adjacency

| Contrast | MH @8 | MH @16 | All @8 | All @16 |
|---|---|---|---|---|
| graph-h2 − adjacency-h2 (identical for h3, h4) | **+.04 [+.01, +.08]** | 0 [0, 0] | **+.008 [+.002, +.017]** | 0 [0, 0] |
| graph-h1 − adjacency-h1 | 0 | 0 | 0 | 0 |

- **A small advantage at K = 8.** Across 100 multi-hop questions, typed
  traversal reaches the complete path for 4 more than adjacency does.
- **None at K = 16 or unlimited.** Both are at 1.00 when unlimited.
- **The typed graph is more selective.** Its unlimited output is a median 39
  lines vs 58 for adjacency-h2, and 108 vs 133 at h4.
- **Precision@8 is equal** (.297 vs .295).
- **Redundancy at K = 8 is identical:** .165 of lines repeat an already
  supported edge, vs .11 for dense retrievers.

### H4 — semantic entry points

hybrid-graph-hash-h2 − graph-h2:
- multi-hop @8 **−.14 [−.22, −.06]**;
- multi-hop @16 −.05 [−.12, +.02];
- all @8 **−.033 [−.050, −.017]**.

Adding dense-hash entry points to graph traversal **lowers** recall within
the budget. The extra hop-0 dense lines displace hop-1 graph lines. Unlimited,
the hybrid reaches .89 (h1) to .99 (h4) of multi-hop paths: below the pure
graph at h1, about equal from h2. hybrid-graph-hash-h2 − dense-hash is also
negative at K = 8 (MH −.15 [−.25, −.05]).

### H3 — sufficiency and abstention

- **No retriever returns an empty list for unanswerable questions**
  (`unanswerable_empty` = 0 for all 26 retrievers that return anything).
  sqlite-fts is 1.0 only because exact-phrase search returns nothing for
  any question.
- **Explorers return many lines for unanswerable questions.** graph-h2
  returns a median of 36 at unlimited depth.
- **gated-hash's gate** judged 87.9% of answerable questions "supported"
  and **0%** of unanswerable questions "absent". It never abstains. Its
  answerable path recall is far below dense-hash: −.175 [−.219, −.138] at
  K = 8, and multi-hop −.28 [−.36, −.20]. It returns 3.5 lines on
  average, with high precision (.70). Its gate passes a line that mentions
  a query entity and shares a relation token with the question (exact, or
  the same first four characters). Every V3 unanswerable question names a
  real entity whose own lines contain such a token, for example
  "settlement", "system" or "controls"/"controlled", so the verdict is
  always "supported".
- **Score-threshold gates** (a post-hoc diagnostic, not a retriever):
  thresholds fitted on development, frozen, then applied to evaluation.

  | Retriever | Answerable supported | Unanswerable absent | Balanced accuracy |
  |---|---|---|---|
  | dense-qwen3-0.6b | .885 | .960 | **.923** |
  | dense-minilm | .865 | .740 | .802 |
  | dense-bge-small | .756 | .810 | .783 |
  | sqlite-bm25 | .840 | .480 | .660 |
  | dense-hash | .194 | .990 | .592 |

  Neural similarity scores carry real answerability signal. The structural
  gate does not.

## 2. Scaling (5 worlds each; descriptive, no intervals)

Multi-hop complete-path recall @16. Size 5 is the primary 20 worlds.

| Retriever | Size 5 | Size 10 | Size 20 | Mutations 12 (size 5) |
|---|---|---|---|---|
| dense-minilm | .57 | .32 | .16 | .52 |
| dense-bge-small | .69 | .40 | .28 | .52 |
| dense-qwen3-0.6b | .51 | .48 | skipped | .40 |
| dense-hash | .45 | .44 | .12 | .20 |
| graph-h2 | .46 | **.64** | **.56** | **.60** |
| adjacency-h2 | .46 | .60 | **.56** | **.60** |
| hybrid-graph-hash-h1 | .41 | .40 | .28 | .48 |
| explore-hash-h1 | .30 | .24 | .12 | .08 |
| sqlite-bm25 | .02 | .08 | 0 | 0 |

Overall path recall @8 at size 20:
- graph-h2 and adjacency-h2: .883;
- bge-small: .808;
- MiniLM: .800;
- dense-hash: .783.

The direction is consistent across the three scaling configurations:
- **Similarity retrieval degrades as the world grows.** More entities share
  vocabulary and embedding space with the question.
- **Typed and untyped traversal stays flat.** An entity's neighbourhood does
  not grow with world size: about 8 members per faction and 2 residents per
  settlement.

With 12 mutations (denser temporal history), graph and adjacency keep
multi-hop @16 at .60. dense-hash falls to .20, and the neural models drop
slightly. **This is the strongest evidence for connectivity in 005A, but it
comes from 5 worlds per configuration and is not a planned inferential
test.** Size 20 excludes the Qwen3 pair (worker timeout).

## 3. Graph construction and cost: reconstruction at query time

The graph and adjacency explorers do **not** keep a materialized,
incrementally maintained graph index:
- **Ingest** and `add_document` / `remove_document` update only per-document
  parse caches (and, for the hash explorers, the hashing vectors).
- **Every query** rebuilds the lexicon and the typed graph (or adjacency)
  from those caches, as of the question's date, and then traverses.

So "ingest" for graph-h2 takes 2.3 ms, and the cost appears at query time,
growing with corpus size. In-process, development seed 1
(`resources/size{5,20}.json`):

| Retriever | Query, size 5 | Query, size 20 | Ingest, size 20 | Peak RSS, size 20 (baseline interpreter 23.4 MiB) |
|---|---|---|---|---|
| graph-h2 | 1.1 ms | 10.7 ms | 0.004 s | 25.3 MiB |
| adjacency-h2 | 2.3 ms | 24.7 ms | 0.001 s | 31.8 MiB |
| gated-hash | 3.3 ms | 28.5 ms | 0.001 s | 31.9 MiB |
| explore-hash-h1 | 1.8 ms | 7.0 ms | 0.025 s | 32.7 MiB |
| dense-hash | 1.2 ms | 4.4 ms | 0.029 s | 30.5 MiB |
| sqlite-bm25 | 0.2 ms | 0.7 ms | 0.025 s | 25.4 MiB |
| dense-minilm | 3.3 ms | 8.2 ms | 2.0 s | 513 MiB |
| dense-bge-small | 5.3 ms | 10.8 ms | 2.6 s | 548 MiB |
| dense-qwen3-0.6b | 73 ms | 87 ms | 21.2 s | 4,111 MiB |

**From the primary run's worker measurements** (warm p50 per query, size 5):
- graph-h2: 1.17 ms; adjacency-h2: 2.11 ms;
- MiniLM: 4.08 ms; Qwen3: 101 ms;
- on-disk storage per world: 0 bytes for the explorers (in memory),
  ≈ 387 KB for dense-hash, ≈ 581 KB for MiniLM.

**Model artifacts on disk:** MiniLM 92 MB, bge-small 134 MB, Qwen3-0.6B
1.21 GB. All inference ran on CPU, so VRAM use is 0. The GPU was occupied by
an unrelated server throughout.

Query-time rebuilding is cheap at these sizes. It scales with corpus size,
not neighbourhood size: graph-h2 query time grows 10× from size 5 to 20 (4×
the documents). A materialized incremental index would remove that term.
005A does not test one.

## 4. Diagnostics

- **Reproducibility.**
  - On development, all 27 retrievers repeated byte-identically in a fresh
    home (3,915 / 3,915 ranked lists).
  - On evaluation, every standard-library retriever's ranked lists were
    recomputed in-process: 580 / 580 identical for each of the 21.
- **Extraction accuracy** (graph vs simulator, every event year, 20 worlds).
  - Residence, membership, settlement control, location, system and
    leadership are exact: 7,200 edge-years, 0 missing, 0 incorrect.
  - Planet control: 918 / 1,000 correct. The 82 incorrect edges and 82
    missing edges are consistent with each planet carrying a stale
    controller: one controller per planet, and the template corpus never
    re-renders planet control after a control change (audit). The graph
    faithfully extracts a stale corpus. No V3 question asks about planet
    control.
- **Unsupported traversal.** At K = 8, graph-h2 returned at least one
  provenance line for a false edge in 17 / 580 questions (mean .029 false
  edges per question). hybrid-graph-hash: 5 / 580. The graph state is
  constant between event years, and every other predicate is exact at
  every event year, so these false edges can only be stale planet-control
  edges.
- **Redundancy at K = 8** (share of returned lines on answerable questions):

  | Retriever | Novel path support | Redundant | Irrelevant |
  |---|---|---|---|
  | graph-h2 | .13 | .17 | .70 |
  | dense-minilm | .13 | .11 | .76 |
  | gated-hash | .53 | .17 | .30 |

## 5. Conclusions

1. **At V3's primary size, local exploration does not beat neural dense
   retrieval on complete-path recall within a reader-sized budget.**
   dense-minilm and bge-small are at least as good on every metric. The
   explorers' multi-hop deficit is a ranking and budget failure, not a
   reachability failure: graph and adjacency traversal reach 100% of
   complete paths, in 39–58 lines.
2. **Exploring further does not help within K ≤ 16.** h3 and h4 are
   identical to h2.
3. **Typed edges barely matter on V3.** graph − adjacency is +.04 multi-hop
   at K = 8 and 0 at K = 16. Typing mainly shrinks the unlimited output by
   about a third.
4. **Hashing entry points hurt within the budget** (hybrid-graph and
   explore-hash).
5. **The structural sufficiency gate cannot detect V3's unanswerable
   questions.** A development-calibrated score threshold on a neural
   retriever can (Qwen3 .92 balanced accuracy).
6. **Scaling suggests connectivity matters as the world grows.** graph and
   adjacency keep multi-hop @16 at .56–.64 while MiniLM drops to .16 at
   size 20 (5 worlds per configuration; descriptive). The next test should
   be a planned, adequately powered scaling experiment with a
   relevance-ordered (not hop-ordered) output.

## Selection for 005C (rule fixed in PLAN.md)

Per family, the highest overall path recall @8 on the primary evaluation,
ties going to the fewest hops:
- **graph-h2** (.844);
- **adjacency-h2** (.835);
- **explore-hash-h1** (.819, tie h1–h4);
- **hybrid-graph-hash-h1** (.810, tie h1–h4);
- **gated-hash**.

## Deviations

See `deviations/worker-timeout.md`. In short:
- The first size-10 attempt was aborted by a 30 s worker timeout, most
  likely caused by my concurrent analysis.
- Size 20 timed out again under the machine's own background load. It was
  re-frozen without dense-qwen3-0.6b and hybrid-qwen3-0.6b
  (`config-005a-size20-noqwen.json`).
- Failed attempts were not read, and their worlds were replaced by new
  fresh worlds.
- The gate-application script crashed once on the 25-retriever report; it
  was fixed and rerun with the same inputs.
- Brief stdlib-only 005B harness runs overlapped the first minutes of the
  primary evaluation and may have perturbed its latency figures slightly.

## Files

- `PLAN.md`: preregistration.
- `config-*.json`: frozen configurations.
- `environment.json`: package versions, CPU, model manifests.
- `development/`: report, logs, determinism check, diagnostics, gate
  thresholds.
- `evaluation/`, `scaling-*/`, each containing:
  - `run.log`, `report.json`;
  - `analysis.json` / `.txt` (planned contrasts and per-category tables);
  - `analysis.*.csv` (004 table script);
  - `diagnostics.json` / `.log`;
  - `gate-thresholds-applied.*`.
- `resources/`: peak RSS, ingest and query time per retriever at sizes 5
  and 20.
- `scripts/`: every script used.
