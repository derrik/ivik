# Experiment 008: Reality. Preregistration (in force)

**Status.** Approved in principle by the user on 2026-12-18, subject to five
corrections, all applied in this text and in `r8/confirm.py` and
`r8/freeze.py`:
- the verdict sign;
- the cluster bootstrap denominator;
- a stronger freeze;
- how the official baseline touched the test questions;
- the wording of H3.

In force from the commit that adds this file as `PREREGISTRATION.md`
together with `freeze.json` (written by `python -m r8.freeze write` after
the held-out ingestion, 2026-12-19). That commit comes before unlocking.

**Held-out ingestion record** (question-independent, completed before the
freeze): thomasmustier-pi-sessions, 5,137 exchanges, 6,874 extraction
windows, 40,113 claims, 21.6 GPU-hours on the shared coder; claim index
built with 0 windows missing.

The test questions unlock only with `R8_UNLOCK_TEST` = sha256 of the
committed `PREREGISTRATION.md` (enforced in `r8/common.py`).

**Basis.** The dev phase is summarised in `DEV-FINDINGS.md`:
- 288 dev questions;
- about 40 arms explored;
- the analysis code `r8/confirm.py`, already run on dev.

**What the test questions have and have not been through.**
- **Processed by the official baseline.** Reproducing the official
  baseline (`runs/official-baseline/`, 2026-12-15) ran recall-eval's own
  `baseline.py` and `score.py` over the full benchmark, test questions
  included. Only the aggregate tables were compared with the published
  numbers. Its per-question hits file is archived unread.
- **Never inspected or used for development.** No test question text,
  gold answer or per-question outcome was inspected or used for
  development. The harness's checks against the official hits
  (`r8/check_official.py`) compared dev ids only.
- **The held-out corpus** was sized, timed (20 extraction windows, whose
  claims were not read) and ingested structurally (exchanges, BM25), all
  without questions.

## 1. Questions

On an independent, real-world retrieval benchmark (`huggingface/recall-eval`,
revision `1ac8e08b`), do IVIK's research findings beat strong
conventional retrieval when the context budget is held fixed?

- **H1. Knowledge acquisition.** Claims extracted at ingestion are used to
  expand what the reranker reads. Does this improve retrieval over the
  strongest conventional pipeline at matched context budgets?
- **H2. Evidence completeness.** Does showing each hit with its exchange
  (the ask, the agent's report and the next user turn) improve
  retrieval over a bare hit at matched budgets?
- **H3. Exchange framing vs conventional neighbour framing.** At matched
  character budgets, does framing each hit with its exchange beat
  framing it with a conventional neighbour window (the nearest prose
  messages around it)?
  - The two frames need not show the same number of messages per hit.
  - The comparison is fair because it is made at equal character
    budgets, not equal message counts.

**Predicted direction.** On dev, every one of these was positive (§5).
The tests are two-sided.

## 2. Data

The test split is in `split/split.json` (sha256 `5e0b3fa5…bbf`), frozen
2026-12-15 before any question text was read.

| set | test questions | note |
|---|---:|---|
| funes-memory | 120 | other half of the set |
| sharegpt-en | 50 | |
| sharegpt-zh | 50 | the same 50 questions, machine-translated |
| swe-chat-zh | 50 | |
| swe-chat-pt | 18 | |
| thomasmustier-pi-sessions | 100 | **held out whole:** unseen corpus, unseen author |
| **total** | **388** | 338 clusters (sharegpt en+zh pairs) |

**Ingestion.** Every arm uses one index per corpus, built from the
session lists alone.
- No question has been used to build an index, choose a prompt, or set a
  threshold.
- The held-out corpus's claims are extracted by the frozen prompt
  (`r8-acquire-v1`, sha `8a73be6a85672727`) before unlock, with no
  question in view, and are not read before the analysis.
- **The extraction model.** Qwen4-35B-A3B Q4_K_M (GGUF sha256
  `064e8f1c…`), served by llama.cpp b13016 on the shared coder, at
  temperature 0 with seed 0. The dev corpora were extracted by the same
  model file, binary and settings, in the same service, before a reboot
  on 2026-12-18. Their file hashes were first recorded at that reboot,
  not during the dev extraction.

## 3. Arms (frozen; code in `r8/arms.py`, hashes in `freeze.json`)

**Primary arms:**

| arm | definition |
|---|---|
| C5 | BM25 (official tokenization) and dense (`intfloat/multilingual-e5-small`, rev `614241f6`) each give 200 candidates. They are fused by RRF (k=60) and filtered to prose (user or assistant text, and AskUserQuestion answers). The top 30 are reranked by `BAAI/bge-reranker-v2-m3` (rev `953dc6f6`, 512 tokens) and the top 8 returned as single-message hits. |
| C5+Wp | C5, with each hit showing the nearest prose message before it and the two prose messages after it in its session. This is a conventional sentence window. |
| C5+E | C5, with each hit showing its exchange: the user turn, the exchange's report (its last prose assistant message) and the next user turn. |
| C5+K2Wp | The C5 pool fused (RRF) with candidates from the claim index. The reranker reads each message prefixed with the statements of the claims citing it (at most 1,500 chars). The top 8 are shown as in C5+Wp. |

**Secondary arms**, for estimates only: C0, C1 (the official baselines),
A0 (the alpha's lexical scoring), C4, C5+K2, C5+K3, C5+K2E, C5+L1,
C5+L1E, C5+T2, and X-funes (funes 1.14.0's published hits, rescored).

**Fixed parameters:**
- the 8-hit limit;
- pools of 30 and 200;
- RRF k=60;
- the prose rule;
- the window and frame rules;
- the claim cap of 1,500 chars;
- the extraction prompt and schema;
- the models and their revisions;
- CPU inference (`CUDA_VISIBLE_DEVICES=`).

## 4. Measures

**Primary: the budget curve.** For each question:

> curve(q) = mean over B ∈ {2k, 4k, 8k, 16k, 32k} characters of found@B(q)

- found@B(q) = 1 when, reading the reply's messages in order (each
  message once, its full text counted), a gold message is reached before
  the running total of characters exceeds B.
- **Why this measure.**
  - found@8 rewards showing more text, so arms that frame their hits
    must be compared at matched budgets.
  - The curve uses every budget level, so it is more sensitive than any
    single budget.
- **It was chosen after seeing dev.** On dev it ranks the 15 analysed
  arms almost exactly as found@8k does (Spearman 0.99). It is fixed now,
  before any test result exists.

**Secondary, reported for every arm:**
- the official found@8, hit@1, hit@5 and MRR, from recall-eval's
  `score.py`;
- found@2k, 4k, 8k, 16k and 32k;
- reply chars at p50 and p90;
- latency at p50 and p95, warm and cold;
- ingestion cost: CPU seconds, GPU seconds, tokens, index bytes.

**Per-set results** are reported for every contrast. The held-out corpus
(thomasmustier) is also reported alone as the out-of-corpus check.

## 5. Analysis (frozen in `r8/confirm.py`)

**Unit.** The question. A sharegpt question and its translation form one
cluster, and their differences are summed.

**Test.** For each primary contrast, a two-sided cluster sign-flip
permutation test on the mean per-question difference in curve: 100,000
draws, seed 8008.

**Multiplicity.** Holm over H1, H2 and H3, familywise α = 0.05.

**Interval.** Cluster bootstrap 95% CI: 10,000 draws, seed 8008.
- Clusters are resampled with replacement.
- Cluster sizes vary (1 question, or 2 for a sharegpt pair), so each
  resample's mean is its summed difference divided by the number of
  questions in the clusters drawn, not by a fixed n.

**Contrasts:**

| id | arm | vs | dev estimate (curve) | dev p |
|---|---|---|---:|---:|
| H1 | C5+K2Wp | C5+Wp | +0.034 [+0.005, +0.064] | 0.027 |
| H2 | C5+E | C5 | +0.065 [+0.039, +0.095] | <0.001 |
| H3 | C5+E | C5+Wp | +0.022 [+0.006, +0.038] | 0.007 |

**Secondary contrasts** (estimates and uncorrected p, confirming nothing).
Each also gets exact McNemar on found@8k and on the official found@8.

| id | contrast | dev estimate | dev p |
|---|---|---:|---:|
| S1 | C5 vs C4: prose-only pool | +0.046 | 0.0006 |
| S2 | C5+Wp vs C5: neighbour window | +0.044 | 0.001 |
| S3 | C5+K2 vs C5: claim expansion without a frame | +0.033 | 0.11 |
| S4 | C5+K3 vs C5: the claim store alone (replicating "stores lose") | −0.072 | 0.007 |
| S5 | C5+K2E vs C5+E | +0.019 | 0.24 |
| S6 | C5+L1 vs C5 | +0.017 | 0.15 |
| S7 | C5+L1E vs C5+E | +0.001 | 0.94 |
| S8 | C5+T2 vs C5 | −0.018 | 0.14 |
| S9 | C5+Wp vs C1 | +0.112 | <0.001 |
| S10 | A0 vs C0 | −0.065 | 0.002 |
| S11 | C5+Wp vs funes 1.14.0 | +0.026 | 0.19 |
| S12 | C5+K2Wp vs funes 1.14.0 | +0.060 | 0.004 |

**Power.** Simulated from the dev distribution of per-question
differences, n = 388:

| hypothesis | power at the dev effect, first Holm step (α 0.0167) | at α 0.05 | at half the dev effect |
|---|---|---|---|
| H1 | about 0.6 | 0.76 | about 0.15 |
| H2 | ≥0.99 | ≥0.99 | about 0.67 |
| H3 | about 0.75 | 0.89 | about 0.2 |

The dev effects are inflated by selection, so H1 and H3 are
underpowered. A miss on either is not evidence of no effect.

**Decision rules:**
- **Verdict.** A primary hypothesis whose Holm-adjusted p ≤ 0.05 is:
  - **supported** when its difference is positive;
  - **contrary evidence** when its difference is negative. It is never
    "supported".
- **Not significant** is reported as "not distinguished" with its CI,
  never as "equivalent" or "no effect".
- **Per-set results.** A per-set reversal is described, but does not
  override the pooled test.
- **The held-out corpus** is reported alone. A reversal there is reported
  prominently as a generalization failure, whatever the pooled result.

## 6. Procedure (`run-test.sh`, frozen)

1. **Ingest the held-out corpus (before the freeze).**
   - Extract claims with the frozen prompt on the shared coder. This is
     about 19.5 GPU-hours. It is resumable, and it yields to anvil and
     other clients with a 2-minute idle cool-down.
   - Build its dense indexes for messages and claims on CPU.
   - Nothing reads a question.
2. **Freeze and commit.** `python -m r8.freeze write` records the
   following, then this file (as `PREREGISTRATION.md`) and `freeze.json`
   are committed:
   - **code:** sha256 of `r8/`, `tests/`, `pyproject.toml`, `uv.lock` and
     `run-test.sh`;
   - **models:** every file of the dense and reranker snapshots, with their
     revisions;
   - **extraction:** the extraction GGUF and llama-server binary, and the
     server's reported build, context and chat template;
   - **extraction cache:** a content digest and window count per set;
   - **caches:** the corpus, structure, BM25 and dense files;
   - **sources:** every benchmark and published-run file against
     `provenance/src-sha256.txt`, recall-eval's `score.py` and
     `baseline.py`, and the Hub parquet files of the held-out corpus;
   - **everything else:** the split, package versions, arms and contrasts.
3. **Check the freeze** (`run-test.sh` step 0). `python -m r8.freeze check`
   must pass. The run is offline (`HF_HUB_OFFLINE=1`), so the hashed
   model files are the ones loaded.
4. **Unlock and run.**
   - Set `R8_UNLOCK_TEST` and run every frozen arm once on the 388 test
     questions.
   - Each hits file is scored by the official `score.py`.
   - funes's published hits are rescored on the same questions.
5. **Analyse.** Run `python -m r8.confirm --split test`.
6. **Report.** `RESULTS.md` reports every primary and secondary result,
   whatever it shows, plus costs, latency and a test-set failure
   analysis, with the same categories as dev.

## 7. Deviations

- **No arm, parameter, prompt, model, measure or test is changed after
  unlock.**
- **A crash or infrastructure fault** (a lost process, a disk error, an
  unreachable coder) may be fixed only in code that does not change any
  ranking.
  - The fix is committed separately and `freeze.json` is not rewritten.
  - The run resumes past the freeze check, with that check's output
    recorded.
  - Any such fix is recorded in `RESULTS.md` with its diff.
- **A ranking bug found after unlock is not fixed in the confirmatory
  run.** It is reported, and a corrected rerun may be shown only as
  exploratory, labelled as such.
- **Nothing is excluded.** Every test question is scored. A question the
  scorer rejects stops the run, as `score.py` already does.

## 8. Known limitations (stated in advance)

- **The benchmark is not blind for funes.** funes was tuned on all of
  these questions, so S11 and S12 are reference points, not fair
  contests.
- **The gold lists may be incomplete.** This understates every arm, and
  especially arms that surface restatements.
- **Retrieval only.** Nothing here tests IVIK's epistemic contract:
  status, conflicts, supersession of beliefs, verification.
- **sharegpt is near ceiling** (≥ 48/50 for the framed arms on dev), so it
  contributes little to any contrast.
- **Chosen on dev.** The arms carried forward (K2 over K1 and K3, Wp over
  W1, C5 over C4) were chosen on dev. The test estimates them without
  bias; the dev estimates in §5 are biased upward.
- **Single extraction model and prompt.** The K result speaks for this
  extractor (Qwen4-35B-A3B, Q4) and prompt only.
