# Experiment 005A — local knowledge exploration: preregistration

Committed, with the four frozen configurations, before any evaluation world
was drawn. Retrieval only: no frontier calls.

## What was done on development data first

- **Pre-freeze audit** (`../audit/AUDIT.md`). It fixed the graph's
  reactivation defect, future-dated provenance, alias collisions and nested
  names (commit `d332bbe4`), and measured the hop-ordered budget effect.
- **Development sweep.** All 27 retrievers on seeds 1–5 (role development),
  repeated in a fresh `IVIK_HOME`: 3,915 / 3,915 ranked lists and all 249
  grid lines identical (`development/determinism.json`). Report, tables and
  diagnostics are in `development/`.
- **Gate calibration.** `scripts/calibrate_gate.py` fits one rank-1 score
  threshold per score-bearing retriever on the development report only
  (`development/gate-thresholds.json`).
- **Format control.** The 005C format control (commit `3a843ebc`) touches
  only the frontier runner and LLM modules; retrieval code is unchanged.

The development results influenced no candidate: all 27 are kept, and no
explorer parameter was changed after the audit.

## Frozen configurations

All four use every available retriever (27), V3 benchmark, per-category 5,
depths 1, 3, 5, 8, 16, token budgets 32, 64, 128, 256, and 5,000 bootstrap
replicates. Model artifacts are locked by sha256. Neural inference runs on
CPU in fp32.

| Config | Size | Mutations | Fresh evaluation worlds | Purpose |
|---|---|---|---|---|
| `config-005a.json` | 5 | 4 | **20** | primary tournament |
| `config-005a-size10.json` | 10 | 4 | 5 | world size scaling |
| `config-005a-size20.json` | 20 | 4 | 5 | world size scaling |
| `config-005a-mutations12.json` | 5 | 12 | 5 | connectivity and temporal density |

World size multiplies entities and documents. Each entity's degree stays
roughly constant: about 8 members per faction and 2 residents per settlement.
More mutations add relocation, control and leadership events. That means
more relationship lines per entity, more supersession and more reactivation.
Seeds come from system entropy (`--fresh-worlds`, role evaluation).

## Measurements

- **From `run-retrieval`:** evidence recall, precision and complete-path
  recall per depth and token budget, overall and per category. It also
  records unanswerable behavior (`unanswerable_empty`), cost (ingest, cold
  and warm query latency, storage bytes), exploration steps and entities,
  gate verdicts, and all pairwise world-cluster bootstrap comparisons.
- **From `scripts/diagnostics.py`** on each evaluation report:
  reproducibility of every standard-library retriever's ranked lists
  in-process. It also measures unlimited-depth path recall and output size
  for the hop explorers, redundancy at K = 8 and 16, unsupported (false)
  edge traversal for the graph explorers, and graph extraction accuracy.
- **Threshold gates:** the frozen development thresholds, applied unchanged
  to each evaluation report (`calibrate_gate.py apply`).
- **Resources:** `scripts/resources.py`, with peak RSS per retriever on one
  world at size 5 and size 20. VRAM is 0 (CPU), and model storage is the
  bytes on disk.

Storage bytes are 0 for the explorers that keep their index in memory. RAM
is the comparable figure.

## Planned comparisons (primary config, 20 worlds)

All differences are first minus second, with world-cluster percentile
bootstrap 95% intervals (5,000 replicates, seed 20261202, the laboratory's
`interval`) over per-world means. A non-significant difference is not
declared an equivalence.

1. **H1, connectivity vs similarity.** graph-h2, adjacency-h2,
   explore-hash-h2 and hybrid-graph-hash-h2, each minus dense-minilm, minus
   dense-hash and minus sqlite-bm25. Metrics: **multi-hop complete-path
   recall at K = 8 and K = 16**, and overall complete-path recall at K = 8.
2. **H5, typed graph vs adjacency.** graph-hN minus adjacency-hN, N = 1–4.
   Metrics: multi-hop and overall path recall at K = 8 and 16, plus
   unlimited-depth path recall and output size (diagnostic).
3. **H4, semantic entry points.** hybrid-graph-hash-h2 minus graph-h2, and
   minus dense-hash, on the same metrics.
4. **Hop depth.** For each explorer family, hN minus h(N−1). The
   development data and the hop-ordered design predict no difference at
   K ≤ 16 for N ≥ 2. This is tested, not assumed.
5. **H3, sufficiency and abstention.**
   - gated-hash verdicts (answerable "supported", unanswerable "absent") and
     its answerable path recall vs dense-hash;
   - the frozen threshold gates' balanced accuracy;
   - `unanswerable_empty` for every retriever.
6. **Cost and resources.** Ingest, warm p50/p95 query latency and peak RSS,
   with accuracy–latency and accuracy–resource fronts at K = 8.
7. **Scaling.** The same path-recall and latency metrics for each retriever
   on the size-10, size-20 and mutations-12 evaluation worlds, reported per
   configuration. With 5 worlds each these are descriptive.

Everything else in the grid is reported descriptively; the complete grid is
archived.

## Selection rule for 005C (fixed now)

005C needs one representative of each explorer family. It takes, per family
(exploration, adjacency, graph, hybrid-graph), the variant with the
**highest overall complete-path recall at K = 8 on the primary 20-world
evaluation**, ties going to the fewest hops. gated-hash is the only gated
variant. 005C's one-shot retrieval arms all use retrieval depth 8, as in
004B.

## Failure handling

A retriever that fails or is unavailable is reported as skipped, never
dropped silently. A failed run is logged and rerun in full only after
diagnosis, with the deviation documented, as in 004A.
