# 005D.S — bounded scaling check: results (staged follow-up, descriptive)

- **Plan:** `PLAN-SCALING.md`, amended before generation (mutations 4),
  commit `8e5c254`.
- **Driver:** `../scripts/run-scaling.sh`.
- **Analysis:** `../scripts/analyze.py`, unchanged; output in
  `analysis/s10.json`, `analysis/s20.json` and `analysis/tables-s*-T256.md`.
- **Scope:** 5 held-out worlds per size. This is not part of the
  preregistered primary estimands; intervals are world-bootstrap over only 5
  worlds.
- **Run:** 140 candidate-world runs, `FINISHED`, no errors (`run.log`).

**World growth.** Example worlds, public corpus:

| Size | Files (control / C) | Bytes (control / C) |
|---|---|---|
| 5 (primary) | 52 / 56 | 15.5 k / 96 k |
| 10 | 100 / 108 | 26 k / 190 k |
| 20 | 195 / 203 | 46 k / 351 k |

## Recall@T256

| Candidate | size 5 (primary, 20 worlds): control / C | size 10: control / C | size 20: control / C |
|---|---|---|---|
| `graph-h2+hash+path` (frozen) | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.000 |
| `graph-h2+bm25+path` (frozen) | 1.000 / 0.000 | 1.000 / 0.000 | 1.000 / 0.000 |
| `graph-id-h2+hop+top` | 0.775 / 0.000 | 0.808 / 0.000 | 0.792 / 0.000 |
| `dense-bge-small` | 0.875 / 0.748 | 0.817 / 0.700 | 0.817 / 0.758 |
| `dense-minilm` | 0.869 / 0.702 | 0.833 / 0.633 | 0.808 / 0.642 |
| `sqlite-bm25` | 0.769 / 0.692 | 0.775 / 0.683 | 0.758 / 0.733 |
| `hybrid-graph-hash-h2+bm25+top` (adapted) | 0.762 / 0.438 | 0.783 / 0.458 | 0.767 / 0.417 |

## Computational scaling

These measurements describe the matched narrative corpus. Ingest time and
corpus tokens are world means. Query time is total query time divided by
query count. Peak RSS is the maximum across worlds. Size 5 uses the 20
primary evaluation worlds. Sizes 10 and 20 each use five scaling worlds.
The size-10 timing caveat below applies to this table.

`python3 ivik.py export-results --chronicle-scaling` reads the committed archives.

| Size | Candidate | Ingest (ms) | Query (ms) | Peak RSS (KiB) | Corpus tokens |
|---:|---|---:|---:|---:|---:|
| 5 | `sqlite-bm25` | 43.2 | 1.008 | 15432 | 21443 |
| 5 | `dense-minilm` | 2845.3 | 8.296 | 580796 | 21443 |
| 5 | `dense-bge-small` | 3927.5 | 9.957 | 621840 | 21443 |
| 5 | `graph-h2+hash+path` | 29.9 | 3.639 | 18576 | 21443 |
| 5 | `graph-h2+bm25+path` | 30.1 | 5.800 | 19432 | 21443 |
| 5 | `hybrid-graph-hash-h2+bm25+top` | 29.9 | 9.103 | 23740 | 21443 |
| 5 | `graph-id-h2+hop+top` | 29.6 | 3.690 | 18620 | 21443 |
| 10 | `sqlite-bm25` | 47.2 | 1.501 | 16024 | 41655 |
| 10 | `dense-minilm` | 8412.8 | 67.091 | 594512 | 41655 |
| 10 | `dense-bge-small` | 14651.6 | 150.011 | 644044 | 41655 |
| 10 | `graph-h2+hash+path` | 35.8 | 9.479 | 18916 | 41655 |
| 10 | `graph-h2+bm25+path` | 35.2 | 14.094 | 20752 | 41655 |
| 10 | `hybrid-graph-hash-h2+bm25+top` | 35.5 | 20.539 | 30120 | 41655 |
| 10 | `graph-id-h2+hop+top` | 35.3 | 9.577 | 18964 | 41655 |
| 20 | `sqlite-bm25` | 49.0 | 2.455 | 17240 | 78687 |
| 20 | `dense-minilm` | 6386.7 | 18.023 | 606396 | 78687 |
| 20 | `dense-bge-small` | 9705.7 | 19.831 | 646240 | 78687 |
| 20 | `graph-h2+hash+path` | 45.5 | 24.039 | 19492 | 78687 |
| 20 | `graph-h2+bm25+path` | 45.2 | 33.257 | 24660 | 78687 |
| 20 | `hybrid-graph-hash-h2+bm25+top` | 45.1 | 45.127 | 41220 | 78687 |
| 20 | `graph-id-h2+hop+top` | 45.4 | 24.244 | 19488 | 78687 |

## Contrasts in C (95% world-bootstrap CI)

| Contrast | size 10 | size 20 |
|---|---|---|
| BGE − frozen PF | +0.700 [+0.675, +0.725] | +0.758 [+0.700, +0.808] |
| MiniLM − frozen PF | +0.633 [+0.592, +0.675] | +0.642 [+0.525, +0.742] |
| BM25 − frozen PF | +0.683 [+0.625, +0.742] | +0.733 [+0.642, +0.817] |
| BGE − BM25 | +0.017 [−0.017, +0.058] | +0.025 [−0.100, +0.150] |
| Frozen PF, C − control | −1.000 [−1.000, −1.000] | −1.000 [−1.000, −1.000] |

**Perfect-extraction projections for the frozen PF** (C-lex / C-full):
size 10: 0.725 / 0.750; size 20: 0.683 / 0.733. Primary: 0.694 / 0.735.

## Reading

- **The primary pattern holds at 2× and 3.6× corpus size:**
  - the frozen Pathfinders are 1.000 on template worlds and 0.000 on
    narrative;
  - BGE, MiniLM and BM25 lead them by +0.63 to +0.76 on narrative;
  - the entity-heading projection restores about 0.7, as in the primary
    study.
- **BGE vs BM25.** The small BGE lead over BM25 in the primary exploratory
  contrast (+0.056) is not detected at either larger size. The intervals are
  wide with 5 worlds.
- **Multi-hop at T256 on narrative stays low for every candidate:** at most
  0.24 at size 20 and 0.08 at size 10. With about 25 multi-hop questions per
  size, these are noisy.

## Caveats

- **Few worlds.** 5 worlds per size; descriptive only.
- **Latency contaminated at size 10.** The first part of the size-10
  measurement overlapped with the primary study's exploratory bootstrap
  analysis (a single CPU-bound process), so ingest and latency figures there
  are not clean. For example, BGE ingest averaged 14.7 s per world at size 10
  against 9.7 s at size 20. Recall is unaffected, because selection is
  deterministic.
- **Studies are regenerable.** Full studies are not committed. They
  regenerate from `seeds.txt` with the driver; `study.json` manifests are
  committed.
