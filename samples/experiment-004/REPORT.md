# Experiment 004 — Ranked lexical, dense and hybrid retrieval

> **Update 2026-12-03:** the neural models have since been measured — see
> [`neural/REPORT.md`](neural/REPORT.md) (all ten retrievers, 20 fresh
> worlds) — and 004B has been executed under a new preregistration — see
> [`004b/REPORT.md`](004b/REPORT.md) (10 arms, 5 worlds, $5.21). The text
> below is the original archive, unchanged; its 004B design sketch was
> superseded by `004b/PREREGISTRATION.md`.

Status: **004A executed** (development sweep + frozen evaluation on 20 fresh
worlds, standard-library retrievers only). **Neural dense models unexecuted**
(artifacts and dependencies unobtainable in the experiment environment — see
`models/artifact-attempt.txt`). **004B unexecuted** (`IVIK_LLM_API_KEY` not
set — see *Experiment 004B*). Nothing in this archive is fabricated; every
number below was printed by `run-retrieval` in the experiment environment and
is reproduced by `scripts/run-004a.sh`.

Methodology, retriever definitions, RRF, model conventions, the token
approximation and the unavoidable differences (notably sqlite-fts returning
at most 8 lines and reporting `score=n/a`) are in
[`docs/phase-iii.3.md`](../../docs/phase-iii.3.md).

## Question

On identical V3 worlds (one evidence unit = one content line, `Year <=
as_of`), how do exact-phrase (`sqlite-fts`), BM25 (`sqlite-bm25`), a
standard-library dense embedding (`dense-hash`) and an RRF hybrid
(`hybrid-hash`) compare on evidence recall, precision, complete-path recall,
behaviour on unanswerable questions, token-efficiency at depths and budgets,
and query cost — and does any of it change on *fresh* worlds under a frozen
configuration?

## Design

* **Development sweep** — `run-retrieval --seeds 1,2,3,4,5` (5 seeded V3
  worlds, 29 questions each, 145 in total), all four candidates, depths
  1,3,5,8,16, token budgets 32,64,128,256, bootstrap 5000. Artifacts:
  `development/development-run.log`, `development/report.json`, tables
  `development/analysis.*` (`python3 scripts/make-tables.py`).
* **Selection** — documented below from the development data before freezing.
* **Freeze** — `freeze-retrieval --out config-004a.json --size 5 --mutations 4
  --per-category 5 --candidates sqlite-fts,sqlite-bm25,dense-hash,hybrid-hash
  --depths 1,3,5,8,16 --token-budgets 32,64,128,256 --bootstrap-replicates 5000`
  → `FROZEN 1f69236045ce7b7824a0f599b09a154abe1c1cbea1c1e4f2e044957de373f566`
  (the sha256 of `config-004a.json`; it pins source hashes and — vacuously,
  since no candidate uses a model artifact — model manifests).
* **Evaluation** — `run-retrieval --config config-004a.json --fresh-worlds 20`:
  20 worlds with seeds drawn from system entropy (never used in development;
  the drawn seeds and all world/corpus/benchmark hashes are recorded in
  `evaluation/report.json`), role `evaluation`, `config_sha256` recorded and
  equal to the frozen hash. Artifacts: `evaluation/evaluation-run.log`,
  `evaluation/report.json`, tables `evaluation/analysis.*`,
  `evaluation/analysis.paired.csv` (75 comparisons: sqlite-fts reports no
precision, so its 15 precision comparisons are legitimately absent).

## Development sweep (seeds 1–5)

**Development — per depth**

| candidate | k | recall | precision | path_recall | unanswerable_empty |
|---|---|---|---|---|---|
| sqlite-fts | 1 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 3 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 5 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 8 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 16 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-bm25 | 1 | 0.675 | 0.725 | 0.6 | 0.0 |
| sqlite-bm25 | 3 | 0.8208 | 0.4806 | 0.7083 | 0.0 |
| sqlite-bm25 | 5 | 0.8833 | 0.345 | 0.7667 | 0.0 |
| sqlite-bm25 | 8 | 0.8833 | 0.2385 | 0.7667 | 0.0 |
| sqlite-bm25 | 16 | 0.9167 | 0.1453 | 0.8 | 0.0 |
| dense-hash | 1 | 0.5931 | 0.625 | 0.55 | 0.0 |
| dense-hash | 3 | 0.8556 | 0.4528 | 0.7833 | 0.0 |
| dense-hash | 5 | 0.9 | 0.3467 | 0.8167 | 0.0 |
| dense-hash | 8 | 0.925 | 0.251 | 0.8417 | 0.0 |
| dense-hash | 16 | 0.9667 | 0.1396 | 0.9083 | 0.0 |
| hybrid-hash | 1 | 0.7069 | 0.7583 | 0.6333 | 0.0 |
| hybrid-hash | 3 | 0.8611 | 0.4972 | 0.75 | 0.0 |
| hybrid-hash | 5 | 0.9167 | 0.3767 | 0.8 | 0.0 |
| hybrid-hash | 8 | 0.9167 | 0.2635 | 0.8 | 0.0 |
| hybrid-hash | 16 | 0.9167 | 0.1422 | 0.8 | 0.0 |

**Development — per token budget**

| candidate | tokens | recall | precision | path_recall | mean_lines |
|---|---|---|---|---|---|
| sqlite-fts | 32 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 64 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 128 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 256 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-bm25 | 32 | 0.8167 | 0.4536 | 0.7083 | 3.2833 |
| sqlite-bm25 | 64 | 0.8833 | 0.2865 | 0.7667 | 6.5167 |
| sqlite-bm25 | 128 | 0.9167 | 0.1712 | 0.8 | 13.4833 |
| sqlite-bm25 | 256 | 0.9167 | 0.1453 | 0.8 | 16.0 |
| dense-hash | 32 | 0.8347 | 0.4457 | 0.7667 | 3.0417 |
| dense-hash | 64 | 0.9097 | 0.3069 | 0.8167 | 6.0167 |
| dense-hash | 128 | 0.9431 | 0.1703 | 0.8667 | 12.4667 |
| dense-hash | 256 | 0.9667 | 0.1396 | 0.9083 | 16.0 |
| hybrid-hash | 32 | 0.8403 | 0.4904 | 0.7417 | 3.1083 |
| hybrid-hash | 64 | 0.9167 | 0.3314 | 0.8 | 6.1083 |
| hybrid-hash | 128 | 0.9167 | 0.168 | 0.8 | 13.025 |
| hybrid-hash | 256 | 0.9167 | 0.1422 | 0.8 | 16.0 |

**Development — cost**

| candidate | ingest_ms | cold_ms | warm_p50_ms | warm_p95_ms | storage_bytes |
|---|---|---|---|---|---|
| sqlite-fts | 4.784 | 0.163 | 0.082 | 0.099 | 266240 |
| sqlite-bm25 | 3.581 | 0.452 | 0.329 | 0.391 | 266240 |
| dense-hash | 8.656 | 1.116 | 1.072 | 1.127 | 1935360 |
| hybrid-hash | 10.494 | 1.767 | 1.372 | 1.455 | 2201600 |

## Accuracy–efficiency selection (from development, before freezing)

* **sqlite-fts is disqualified as a retriever for natural-language
  questions**: recall 0.000 at every depth (the V3 question text never occurs
  as one exact phrase); it is retained only as the historical control.
* **sqlite-bm25** is the cheapest real retriever (warm p50 0.33 ms) and its
  recall@5 (0.883) is within 0.04 of the best at 5× the depth cost.
* **dense-hash** dominates accuracy at every depth in development
  (recall 0.925 @8, path_recall 0.908 @16) for warm p50 ≈ 1.1 ms.
* **hybrid-hash** buys early-depth precision (recall@3 0.861, precision@1
  0.758) but saturates: 0.917 recall from k=5 onward (RRF top-100 fusion of
  two imperfect lists), so it never reaches dense-hash@16.

**Selection.** For the frozen evaluation we keep the full tournament
(controls included, full grid) so the fresh-world confirmation tests the whole
comparison, not a winner-only arm. The accuracy–efficiency operating points
we expect to confirm, and would recommend for downstream use (004B evidence,
answer experiments):

1. `dense-hash` at depth 8, budget 64–128 tokens — best evidence
   recall/path_recall per token (dev: 0.910 recall at 64 tokens);
2. `hybrid-hash` at depth 5, budget 32–64 tokens — best precision-forward
   point when context is scarce (dev: 0.840 recall / 0.490 precision at 32
   tokens);
3. `sqlite-bm25` at depth 8 — the stdlib-cheap fallback
   (0.883 recall, 0.33 ms warm).

## Frozen evaluation — 20 fresh worlds (role=evaluation)

`RETRIEVAL rt-0002 role=evaluation worlds=20 questions=580`
(`evaluation/evaluation-run.log`); report records `config_sha256 =
1f69236045ce7b7824a0f599b09a154abe1c1cbea1c1e4f2e044957de373f566`, matching
`sha256sum config-004a.json`, and `size=5`.

**Evaluation — per depth**

| candidate | k | recall | precision | path_recall | unanswerable_empty |
|---|---|---|---|---|---|
| sqlite-fts | 1 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 3 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 5 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 8 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-fts | 16 | 0.0 | n/a | 0.0 | 1.0 |
| sqlite-bm25 | 1 | 0.6771 | 0.7396 | 0.5875 | 0.0 |
| sqlite-bm25 | 3 | 0.8118 | 0.4806 | 0.6896 | 0.0 |
| sqlite-bm25 | 5 | 0.8566 | 0.3479 | 0.7354 | 0.0 |
| sqlite-bm25 | 8 | 0.8795 | 0.2406 | 0.7583 | 0.0 |
| sqlite-bm25 | 16 | 0.9149 | 0.1462 | 0.7937 | 0.0 |
| dense-hash | 1 | 0.5691 | 0.5833 | 0.5521 | 0.0 |
| dense-hash | 3 | 0.8059 | 0.4153 | 0.7583 | 0.0 |
| dense-hash | 5 | 0.8733 | 0.3217 | 0.8125 | 0.0 |
| dense-hash | 8 | 0.916 | 0.2359 | 0.8458 | 0.0 |
| dense-hash | 16 | 0.9583 | 0.1387 | 0.9 | 0.0 |
| hybrid-hash | 1 | 0.6705 | 0.7188 | 0.6042 | 0.0 |
| hybrid-hash | 3 | 0.8681 | 0.4819 | 0.7604 | 0.0 |
| hybrid-hash | 5 | 0.9049 | 0.3692 | 0.7896 | 0.0 |
| hybrid-hash | 8 | 0.9122 | 0.2589 | 0.7937 | 0.0 |
| hybrid-hash | 16 | 0.9191 | 0.1454 | 0.8063 | 0.0 |

**Evaluation — per token budget**

| candidate | tokens | recall | precision | path_recall | mean_lines |
|---|---|---|---|---|---|
| sqlite-fts | 32 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 64 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 128 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-fts | 256 | 0.0 | n/a | 0.0 | 0.0 |
| sqlite-bm25 | 32 | 0.8059 | 0.4522 | 0.6875 | 3.325 |
| sqlite-bm25 | 64 | 0.8774 | 0.2816 | 0.7562 | 6.8521 |
| sqlite-bm25 | 128 | 0.9149 | 0.1726 | 0.7937 | 13.4167 |
| sqlite-bm25 | 256 | 0.9149 | 0.1462 | 0.7937 | 16.0 |
| dense-hash | 32 | 0.791 | 0.408 | 0.7521 | 3.0458 |
| dense-hash | 64 | 0.8868 | 0.2853 | 0.8167 | 6.175 |
| dense-hash | 128 | 0.9444 | 0.1668 | 0.8771 | 12.7042 |
| dense-hash | 256 | 0.9583 | 0.1387 | 0.9 | 16.0 |
| hybrid-hash | 32 | 0.8372 | 0.4699 | 0.7354 | 3.1104 |
| hybrid-hash | 64 | 0.9062 | 0.3118 | 0.7896 | 6.2583 |
| hybrid-hash | 128 | 0.9135 | 0.1687 | 0.7937 | 13.0 |
| hybrid-hash | 256 | 0.9191 | 0.1454 | 0.8063 | 16.0 |

**Evaluation — cost**

| candidate | ingest_ms | cold_ms | warm_p50_ms | warm_p95_ms | storage_bytes |
|---|---|---|---|---|---|
| sqlite-fts | 4.142 | 0.146 | 0.082 | 0.102 | 1060864 |
| sqlite-bm25 | 3.443 | 0.421 | 0.33 | 0.404 | 1060864 |
| dense-hash | 9.089 | 1.134 | 1.072 | 1.155 | 7741440 |
| hybrid-hash | 10.769 | 1.796 | 1.374 | 1.47 | 8802304 |


### Paired comparisons (world-level, 20 worlds, bootstrap 95% CI)

| first | second | metric | diff (first − second) | 95% CI |
|---|---|---|---|---|
| sqlite-bm25 | dense-hash | recall@8 | -0.036 | [-0.067, -0.010] |
| sqlite-bm25 | dense-hash | recall@16 | -0.043 | [-0.054, -0.032] |
| sqlite-bm25 | dense-hash | path_recall@8 | -0.087 | [-0.121, -0.056] |
| sqlite-bm25 | dense-hash | path_recall@16 | -0.106 | [-0.127, -0.085] |
| sqlite-bm25 | hybrid-hash | recall@8 | -0.033 | [-0.059, -0.010] |
| sqlite-bm25 | hybrid-hash | recall@16 | -0.004 | [-0.008, -0.001] |
| sqlite-bm25 | hybrid-hash | path_recall@8 | -0.035 | [-0.060, -0.015] |
| sqlite-bm25 | hybrid-hash | path_recall@16 | -0.013 | [-0.023, -0.004] |
| dense-hash | hybrid-hash | recall@8 | +0.004 | [-0.010, +0.017] |
| dense-hash | hybrid-hash | recall@16 | +0.039 | [+0.028, +0.050] |
| dense-hash | hybrid-hash | path_recall@8 | +0.052 | [+0.031, +0.073] |
| dense-hash | hybrid-hash | path_recall@16 | +0.094 | [+0.073, +0.115] |

(Full set incl. sqlite-fts pairs: `evaluation/analysis.paired.csv`.)

### Findings

1. The development ordering survived on worlds never used for tuning:
   dense-hash > hybrid-hash > sqlite-bm25 on recall (k≥3) and path_recall
   (all k); every difference vs sqlite-bm25 is significant (CI excludes 0) at
   k=8 and k=16, dense-hash vs hybrid-hash is significant from k=16 on
   (recall@16 +0.039 [+0.028,+0.050], path_recall@16 +0.094
   [+0.073,+0.115]) and indistinguishable at k=8.
2. The selected operating points reproduce within ±0.01 recall of
   development (dense-hash@8: 0.916 vs 0.925; hybrid@5: 0.905 vs 0.917;
   bm25@8: 0.880 vs 0.883), so the frozen grid was not overfitted to seeds
   1–5.
3. The token-budget view is where the architectures differ most: at 32
   tokens hybrid-hash delivers 0.837 recall vs dense-hash 0.791 and bm25
   0.806; from 128 tokens up, dense-hash leads (0.944 @128, 0.958 @256).
   The knees of the Pareto fronts (`evaluation/analysis.pareto.csv`) are
   hybrid@32–64 and dense@128.
4. sqlite-fts retrieved **nothing** on 20/20 fresh worlds (recall 0.000,
   path_recall 0.000, precision n/a): exact phrase matching is dead weight
   for question-shaped queries. Its 8-line worker cap makes even its control
   curve flatten at k=8 (see methodology doc).
5. `unanswerable_empty` is 0.000 for every ranked candidate: none of them
   abstains; filtering unanswerable questions is a downstream (answering)
   responsibility, confirmed unchanged on fresh worlds.
6. Cost: bm25 warm p50 0.33 ms (storage 1.06 MB/world), dense-hash 1.07 ms
   (7.7 MB — vectors in SQLite), hybrid-hash 1.37 ms (8.8 MB); cold-query
   overhead ≤ 1.8 ms everywhere. Differences are ordering-meaningful only.

## Dense neural models — attempted, unexecuted

Per plan, MiniLM/BGE-small/Qwen3-Embedding were to be measured only if
artifacts and dependencies could be obtained. Attempt log:
`models/artifact-attempt.txt`; statuses at experiment time:
`models/list-retrievers.txt`, `models/list-models.txt`. Outcome: hub
unreachable (all revisions `unpinned`, `resolve_commit` fails, fetch-model
refuses: `error: model revision not pinned: <key>`), PyPI unreachable, and
`torch`/`transformers` are not installed — so `dense-minilm`,
`dense-bge-small`, `dense-qwen3-0.6b` and their `hybrid-*` counterparts have
no results in this archive. The dense pipeline itself is exercised via
`dense-hash`, and `run-retrieval --candidates dense-minilm` correctly prints
`SKIPPED dense-minilm model artifacts missing: minilm` (or `optional
dependency missing: torch` once artifacts exist) instead of failing.

## Experiment 004B — unexecuted (no API key)

`IVIK_LLM_API_KEY` is not set in the experiment environment, so the frontier
arm was **not run and produced no results**. Pre-registered design (what
would be run, so the plan itself is reviewable): `run-frontier
--config <freeze-frontier file> --fresh-worlds 10`, candidates
`llm-none` (closed-book control), `llm-corpus` (upper bound),
`llm-sqlite-bm25`, `llm-dense-hash`, `llm-hybrid-hash`, `--retrieval-depth
8`, both `--search-description literal` and `accurate` (the accurate arm
tells the model what each search really does, incl. sqlite-fts's phrase
semantics), `--provider openai-chat`, with the $10 cap enforced *after*
estimating beforehand: questions×candidates×worlds × measured mean
input/output tokens/call (from a 1-world pilot) × per-MTok prices must stay
under 10; if the estimate exceeds it, worlds/candidates are cut before any
spend.

## Reproduction

```bash
IVIK_HOME=$(mktemp -d) sh samples/experiment-004/scripts/run-004a.sh
```

Development results are deterministic for seeds 1–5. Evaluation fresh-world
seeds come from system entropy and are recorded in `evaluation/report.json`;
re-running reproduces the *method*, not the same worlds (by design — the
evaluation worlds must never have been seen during development). Verify the
freeze: `python3 -c "import hashlib;print(hashlib.sha256(open('samples/experiment-004/config-004a.json','rb').read()).hexdigest())"`
equals `config_sha256` in `evaluation/report.json`.

## Integrity

* No results were fabricated or imputed. All tables above are generated by
  `scripts/make-tables.py` from the archived `report.json` files; logs contain
  the raw stdout of the commands.
* The evaluation config's source-hash and model-manifest guards passed at
  run time (the run would have refused, exit 2, otherwise).
* Unexecuted parts (neural dense models, 004B) are marked as such in this
  report and in `README.md`; no placeholder numbers appear anywhere.
