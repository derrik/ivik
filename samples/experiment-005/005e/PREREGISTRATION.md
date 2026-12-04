# Experiment 005E — Pathfinder: preregistration

**Registration.** This file was committed before any evaluation world of
005E.1, 005E.2, 005E.3 or 005E.4 was drawn, and is not edited afterwards.
Deviations go in the reports. It completes the draft in
`docs/experiment-005e.md`, whose protocols apply unless this file says
otherwise.

**Code.**
- The implementation is `dcb5f527` (Anvil) plus the pre-freeze audit fixes
  (`audit/AUDIT.md`, commit `5885942b`).
- It also includes one change made after the paid preflight:
  `ivik/llm/http_provider.py` now records the provider's error type and
  message.
- Every configuration below was frozen after that change, and its
  `source_hashes` cover it.

**Hypotheses.** H1–H7 are those of the mission. No outcome is required.

## Frozen configurations

| Study | File | sha256 |
|---|---|---|
| 005E.1 | `005e1/config.json` | `0d4aa457709172a059921aefd0ecece5d5e6bcaa27b6ce9b9525ad4446490a47` |
| 005E.2 size 5 | `005e2/config-size5.json` | `bce229f8e85e3c4673f55cf08421604af63a060d8ffea9355f285359bd61fd32` |
| 005E.2 size 10 | `005e2/config-size10.json` | `73b235a5e5a2538e707422e14004f4ea420b961ec3f2f09d9e772a2de56cc6a3` |
| 005E.2 size 20 | `005e2/config-size20.json` | `32815dad888ee75772411e041981cfc5e43a25046fa54a5831a79fa66ad58b3e` |
| 005E.2 stress 50 | `005e2/stress-size50.json` | `739a767cac298e5efcea4419275565cb470ddcac01c2844d476bb6e6f523a94d` |
| 005E.2 stress 100 | `005e2/stress-size100.json` | `5053f1482e524b4bad2e0c3524a6580fe34933e0718296f6c87984afe23f8d39` |
| 005E.4 one-shot | `005e4/config-one-shot.json` | `e74a8d6cd58f1a20595cb5191f2185d583680e17dea862f5d3b9b00f035254b8` |
| 005E.4 iterative | `005e4/config-iterative.json` | `c35c0c57e55f6d95971c7637961cb121cf54000c720772078f0814191a83d629` |

**Common settings.**
- All retrieval configurations use depths 1, 3, 5, 8, 16, 32, token budgets
  32, 64, 128, 256, 512, mutations 4, 5 questions per category and 5,000
  bootstrap replicates.
- Model artifacts (MiniLM, bge-small) are locked by manifest hash.

## Candidates

They were selected on development seeds 1–5 by the documented rule
(`005e1/selection.md`):
- **Rule 1:** `graph-h2+hop+path`.
- **Rule 2:** `graph-h2+hash+path`.
- **Rule 3:** `hybrid-graph-hash-h1+hop-bm25+adaptive`, which is *not
  admitted* to 005E.4.

The 22 candidates of 005E.1 are listed in `005e1/selection.md`, with the
reason for each addition. The 005E.2 representatives are `sqlite-bm25`,
`dense-minilm`, `graph-h2`, `adjacency-h2`, `graph-h2+hop+path` and
`graph-h2+hash+path`.

## Worlds

| Study | Worlds | How they are drawn |
|---|---|---|
| 005E.1 | 20 fresh, size 5 | `run-retrieval --config … --fresh-worlds 20` |
| 005E.2 | 20 fresh at each of sizes 5, 10 and 20 | separate draws per size, so the sizes are not paired |
| 005E.2 stress | 5 fresh at sizes 50 and 100 | reported separately, only if feasible |
| 005E.3 | 10 fresh | drawn by `secrets` after this commit |
| 005E.4 | 7 matched | drawn by `random.SystemRandom` after this commit |

## 005E.1: outcomes and comparisons

**Primary outcome.** Multi-hop complete-path recall at depth 8.

**Primary comparisons.** Each is paired by world, with a 95% world-cluster
percentile bootstrap (`scripts/analyze_retrieval.py` with
`005e1/contrasts.json`, entries with `kind=primary`):

1. **H1:** `graph-h2+bm25+top` − `graph-h2+hop+top`.
2. **H2:** `graph-h2+bm25+path` − `graph-h2+bm25+top`.
3. **H3:** `graph-h2+bm25+mmr` − `graph-h2+bm25+top`.
4. **H7:** `graph-h2+hop+path` (rule 1) − `dense-minilm`.

**Secondary analyses.** These are the `kind=secondary` entries of
`005e1/contrasts.json`:
- the four primary pairs at multi-hop @3, @5 and @16, and overall @3 and @8;
- rule 2 − MiniLM;
- MiniLM-ranked vs hop-ranked path selection;
- rule 1 vs bge-small and vs bm25;
- rule 1 vs `graph-h2+hop+top` and vs `graph-h2`;
- adjacency vs graph under identical ranking and selection (Q4);
- `graph-id-h2+hop+path` − rule 1 (identity on V3);
- `graph-h2+hop+top` − `graph-h2` (the control-identity check);
- **H4:** the adaptive candidate − `hybrid-graph-hash-h1+hop-bm25+top`;
- MMR and bm25 within the hybrid pool;
- token-budget contrasts between pathfinders (b = 64, 128, 256).

Also secondary, all from the frozen run's report:
- line and token oracle ceilings and gaps, with failure classes;
- precision and depth-8 redundancy (from the in-process replay);
- minimum recovering depth;
- unanswerable behaviour (`unanswerable_empty`, d8 stop reasons);
- per-category recall;
- stage latencies (explore / rank / the d8 selection);
- ingest, query and storage cost;
- peak memory (`scripts/resources.py`, one world, outside the
  tournament).

## 005E.2: outcomes and comparisons

**Outcomes.** Per size: the 005E.1 metrics for the six representatives,
with the `005e2/contrasts.json` contrasts within each size. Retrieval
quality and computational cost (`COST`, stage latencies, peak RSS,
`corpus_stats`) are reported as separate questions.

**H5 is secondary.** It is the change in the connected-minus-dense
difference from size 5 to size 20:
- **pairs:** `graph-h2` − `dense-minilm` and rule 1 − `dense-minilm`;
- **metrics:** multi-hop @8 and @16;
- **estimate:** the size-20 mean paired difference minus the size-5 mean
  paired difference;
- **interval:** 95%, from independent world bootstraps at each size (5,000
  replicates; the sizes are unpaired);
- **analysis script:** `scripts/analyze_scaling.py`.

**Relationship density** independent of size is not covered. The generator
has no density control. This is recorded as an incomplete study.

## 005E.3: lifecycle

**Retrievers.** The unchanged 005B harness runs over 10 fresh worlds with
these 11 retrievers:
- `graph-h2`;
- `adjacency-h2`;
- `graph-h2+hop+top`;
- `graph-h2+bm25+path`;
- `graph-h2+hop+path`;
- `graph-h2+hash+path`;
- `graph-id-h2+hop+top`;
- `graph-id-h2+bm25+path`;
- `graph-id-h2+hop+path`;
- `adjacency-h2+bm25+path`;
- `hybrid-graph-hash-h1+hop-bm25+adaptive`.

**Single-event checks.** `run-lifecycle` is run on seeds 1–5, events 1–4,
with the four documented candidates plus rules 1 and 2.

**Fixture checks.** The following are checked with `search-corpus --trace`
for each lifecycle candidate:
- alias ambiguity;
- additive relationships;
- a dated statement inside a permitted document.

**H6 is secondary and descriptive.** It asks whether `graph-id-h2+R+S` keeps
still-supported paths after `hub-delete` where `graph-h2+R+S` loses them,
under the same ranker and selector. It is measured as hub system and
faction path@16 before and after `hub-delete`, plus the hub probes at
unlimited depth for the `top` and `path` selectors.

**Other measures.**
- Stale conclusions introduced by ranking: stale@16 on changed probes,
  compared with `graph-h2`.
- Rebuild equality.
- Absence of ghost and future-dated lines.

## 005E.4: frontier (paid)

**Model and arms.**
- `claude-sonnet-4-6` at $3 / $15 per million tokens, temperature 0,
  `json-schema` responses, depth 8 and at most 256 output tokens.
- One-shot arms: `llm-corpus`, `llm-dense-minilm`, `llm-graph-h2`,
  `llm-adjacency-h2`, `llm-graph-h2+hop+path` and `llm-graph-h2+hash+path`,
  with a cap of $0.90 per world.
- Iterative arm: `llm-sqlite-fts`, accurate description, 3 tool calls, with
  a cap of $0.30 per world.
- Rule 3 is not admitted.
- Scoring is strict atomic. Non-atomic answers are reported separately and
  not rescored.

**Primary outcome.** Overall correctness including abstention.

**Comparisons.**
- Each new arm (`llm-graph-h2+hop+path`, `llm-graph-h2+hash+path`) is
  compared with `llm-graph-h2` and with `llm-corpus`.
- Tests are exact McNemar tests on discordant questions, plus a world
  bootstrap, as in 005C.

**Budget.**
- The ceiling is $10, including preflight.
- The preflight on development seed 1 spent $0.431412 (`005e4/budget.json`).
  It was cut short by a provider-side condition: HTTP 400 "credit balance is
  too low".
- Execution requires that credit be restored. Until then 005E.4 is
  **blocked**. Its configurations and this plan stand, and the seven worlds
  will be drawn only when execution can start.

## Decision language and exclusions

- **Decision language.** An interval that excludes zero is reported as a
  difference. Otherwise the report says "no difference detected", never
  "equivalent". No multiplicity correction is applied, and the reports say
  so.
- **Exclusions.** None. Worker failures count as missing for that
  candidate and world and are reported. Frontier failures count as
  incorrect. Reruns and deviations are documented together with the
  original output.
- **Exploratory analyses** are labelled as such and kept apart from the
  analyses above.
