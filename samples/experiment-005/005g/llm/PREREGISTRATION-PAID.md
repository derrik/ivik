# 005G.2 paid arms: preregistration addendum

Written and committed **before** any paid call on a held-out world. The
owner authorized the paid plan in `COSTS-LLM.md` (P0, P1, P2; $15
ceiling) on 2026-12-07.

## P0 preflight (done; dev world 4, run ga-0005; development evidence only)

Frontier extraction of one dev world with the frozen v4 prompt, read by the
local reader:
- precision 0.993, recall 0.976;
- no uncertain statement stored as fact, no false merges;
- 290/290 claims with provenance; 0 malformed, 0 truncated;
- 55 calls, 114k input and 19.9k output tokens, **$0.641** (estimate
  $0.73).

Nothing was tuned on it.

## Design

Both stages reuse the 10 held-out worlds of the frozen local run ga-0003
(`--worlds-of ga-0003`), so every row pairs with the local run's row for
the same question. Model: `claude-sonnet-4-6`, temperature 0, structured
output. The extraction prompt is the frozen v4 prompt, written and revised
against the **local** model only. It was not adapted to the frontier model.

| Stage | Frozen config | Arms | Reader | Stage cap |
|---|---|---|---|---|
| P1 | `frozen-heldout-paid-extract.json` (sha256 `0e42e51a…`) | normalized-frontier, connected-frontier | local | $9.00 |
| P2 | `frozen-heldout-paid-read.json` (sha256 `8a33213e…`) | raw-bm25, raw-bge, connected-local-llm | frontier | $5.50 |

The cumulative ledger refuses any call that would take total spend past
$15. P2's connected-local-llm arm reads the local stores of ga-0003, which
are rebuilt from the reply cache with no model calls.

Code changes since the local freeze (hence new `sources_sha256`):
- **A failed or refused reader call now stops the world** instead of
  being scored as a wrong answer. A resume retries it.
- **Paid calls retry** transport and provider errors up to three times,
  waiting 10, 30 and 90 s.
- **Billing of failed calls.** A call rejected before generation is
  billed $0; a timeout counts its worst-case reservation.
- **Stop reasons recorded.** Paid replies now record their stop reason.

None of these changes affects a successful call or the local run's rows.

## Contrasts (`paid-contrasts.json`; computed by `scripts/paired_runs.py`)

Same bootstrap as H1–H8: world clusters, 5,000 replicates, seed 20261207.
A directional contrast is supported only when its whole interval lies above
zero. A two-sided contrast is only described. An inconclusive interval is
not evidence of equivalence.

| # | Metric | Contrast | Prediction |
|---|---|---|---|
| F1 | recall | frontier − local-llm extraction | two-sided |
| F2 | precision | frontier − local-llm extraction | two-sided |
| F3 | accuracy (local reader) | connected-frontier − connected-local-llm | two-sided |
| F4 | accuracy (local reader) | connected-frontier − connected-oracle | two-sided |
| F5 | accuracy (local reader) | connected-frontier − raw-bge | > 0 |
| R1 | accuracy (frontier reader) | connected-local-llm − raw-bm25 | > 0 |
| R2 | accuracy (frontier reader) | connected-local-llm − raw-bge | two-sided |

Frontier UNCERTAIN_AS_FACT, false merges and provenance are reported as
safety conditions, without thresholds.

**Exploratory:**
- reader effect (frontier − local) for each P2 arm, on matched rows;
- accuracy given interpretable evidence under the frontier reader;
- per-category accuracy;
- lenient accuracy;
- canonical-name drift in frontier stores;
- actual against estimated cost.

If the ledger stops a stage early, contrasts are computed on the worlds
both runs completed, and the shortfall is reported.
