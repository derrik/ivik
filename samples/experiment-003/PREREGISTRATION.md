# Experiment 003 — Active Recall: preregistration

Written and committed **before any live evaluation call**. Only the preflight
call (`preflight.json`, one request, $0.000285) preceded it.

## Question

Does letting a frontier model direct its own SQLite FTS searches (up to three
per question) improve factual accuracy, evidence recall and complete-path recall
over one automatic SQLite FTS retrieval, and what does that cost in calls,
tokens, dollars and latency?

## Arms

| | Arm A — Passive Recall | Arm B — Active Recall |
|---|---|---|
| Config | `config-arm-a-passive.json` | `config-arm-b-active.json` |
| `retrieval_mode` | `one-shot` | `iterative` |
| Retrieval | the `sqlite-fts` worker's own `compose_answer` query (≤ 8 lines) | model-written queries, ≤ 3 executed searches, each an FTS5 exact-phrase match |
| Model calls per question | 1 | 1 + searches (≤ 4) |

All other settings are identical (the two frozen files differ only in
`retrieval_mode`): candidate `llm-sqlite-fts`, provider `anthropic-messages`,
model `claude-sonnet-4-6`, temperature 0, max output tokens 256 per call,
timeout 60 s, max context chars 200,000, `max_tool_calls` 3 (inert in Arm A),
size 5, mutations 4, per-category 5, trials 1, benchmark V3 (measurement
version 2), prices $3 / $15 per MTok, `max_cost_usd` 0.95 per run, no call cap.
Both configs carry the same system prompt (byte-identical to Experiment 002's)
and the same source hashes.

## Worlds and pairing

Five seeds were drawn from `random.SystemRandom` once (`seeds.json`) and each
world was built and independently validated offline, recording world, corpus
and benchmark hashes before any model saw it. Every world is run once per arm
with `run-frontier --config <arm> --seed <seed> --live`, so both arms receive
byte-identical worlds, corpora, questions and answer keys. Order alternates:
worlds 1, 3, 5 run A then B; worlds 2, 4 run B then A. 29 unique questions per
world → 145 records per arm, 290 in total.

**Dataset role.** `run-frontier` labels every explicit-seed run
`role=development`. `--fresh-worlds` cannot be used because it draws seeds
independently per invocation, which would give the two arms different worlds.
This study is therefore a **preregistered paired pilot on development-role
data**, not an `evaluation`-role study. No dataset protection was changed to
make it otherwise.

## Hypotheses (not acceptance criteria)

- **H1** Arm B has higher factual answer accuracy than Arm A.
- **H2** Arm B has higher evidence recall and complete-path recall, especially
  on `multihop` and `paraphrase` questions.
- **H3** Abstention accuracy stays high in Arm B (Experiment 002 Arm-A analogue: 100%).
- **H4** Arm B uses more inference calls, input tokens, latency and dollars.

## Analysis plan

- **Unit of pairing:** (world, question_id); trial 1 only.
- **Primary endpoint:** factual answer accuracy on answerable questions.
  Paired exact McNemar test on discordant pairs (two-sided), plus the
  laboratory's world-cluster percentile bootstrap
  (`ivik.evaluation.uncertainty.interval`, 5,000 replicates, seed 20261202) on
  per-world paired differences. With five worlds these intervals are coarse;
  results are reported as pilot evidence.
- **Secondary:** abstention accuracy, overall correct outcomes, evidence recall,
  evidence precision, complete-path recall (all via the existing strict
  scorer); by category and by world; latency mean/p50/p90/p95/max (retrieval,
  model, end-to-end); input/output tokens; calls; searches; cost; search-depth
  distribution 0/1/2/3; outcome categories; rescued and lost questions;
  path-completeness × correctness cross-tab; marginal accuracy per extra call,
  dollar and second.
- **Attribution:** the strict scorer's `failure_class` (retrieval = path
  incomplete, extraction = path complete but wrong) plus outcome categories
  (malformed, tool_limit, …); for Arm B also searches that matched no lines.
- All failures count as incorrect; nothing is excluded or retried.

## Budget and stopping rules

- Total ceiling $10.00: preflight $0.000285 + 10 runs × $0.95 cap = $9.500285
  worst case. (The prompt suggested $1 per arm per world; $0.95 keeps the
  preflight inside the $10 ceiling.) The driver additionally refuses to start a
  run if realized spend + that run's cap would exceed $10.
- No retries of any run or call. If a run fails for infrastructure reasons it
  is logged, kept, diagnosed and reported; its pair is not mixed with results
  from a different configuration.
- A run ending with `budget_exceeded` records is reported as such and the
  comparison is flagged unbalanced for that world.

## Changes made before freezing

1. **Search-budget prompt (commit `1139f44`).** `ivik/llm/prompt.py` told the
   model "You may request one text search" while the runner executes up to
   `max_tool_calls` (3). The offer now says "You may request up to 3 text
   searches before answering, one search per reply", and every search result
   ends with "Searches remaining: N." or "No searches remain; reply with the
   answer object." Regression tests added. One-shot/closed-book/full-corpus
   prompts are unchanged, so Arm A is prompt-identical to Experiment 002's
   `llm-sqlite-fts`.
2. **Known, deliberately unchanged:** a `sqlite-fts` search is an exact-phrase
   FTS5 match of the whole query, and lines already shown in a record are not
   re-sent (a repeated search reports "matched no lines"). The model is not
   told either. This is part of what Arm B measures; it is a likely confound
   for "active recall" in general and is recorded here before execution.

## Prior observations from Experiment 002 (`fr-0002`, informing expectations only)

- For both retrieval candidates, correctness on answerable questions coincided
  exactly with complete-path retrieval: 30/30 complete-path records correct,
  18/18 incomplete-path records incorrect. Failures were dominated by retrieval
  (e.g. `compose_answer` returns no evidence when a question word such as
  "occupation" is absent from the corpus vocabulary; multihop paths truncated
  by the 8-line cap).
- All malformed responses (2 for `llm-sqlite-fts`, 15 for `llm-corpus`, 6 for
  `llm-none`) were prose followed by an otherwise valid JSON object, i.e.
  answer-contract violations, concentrated on multihop and unanswerable
  questions.
- No prompt or scoring change was made because of these observations.
