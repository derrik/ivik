# Experiment 005C — frontier exploration tournament: report

The preregistration is `PREREGISTRATION.md`, committed with both frozen
configurations (`1b20e3ff`). The worlds were drawn afterwards (`seeds.json`,
`e1c64063`) and before any live evaluation call. The response-format
investigation, on development data, is in `format-investigation/`.

## Execution

- **Runs.** 7 worlds × 2 configurations = 14 runs, executed 07:23–08:00Z on
  2026-12-04 in the recorded order. No retries, no skips, no budget
  exhaustion.
- **Arms.** 9 arms × 203 records each: per world 29 questions, of which 24
  are answerable (5 multi-hop) and 5 unanswerable. In total 168 answerable
  (35 multi-hop) and 35 unanswerable records per arm.
- **Format.** 0 malformed responses in any arm.
- **Verification** (`verification.json`, all checks true):
  - offline replay of all 14 runs matches, from the working home and from
    the archived copies (`replay-archived.txt`);
  - world, corpus and answer-key hashes equal the preregistered ones and
    are identical across arms;
  - configurations and source hashes equal the frozen ones, at a single
    code revision;
  - broker isolation was established;
  - every response came from `claude-sonnet-4-6`;
  - recomputed metrics equal the recorded ones;
  - the MiniLM model manifest was unchanged;
  - the credential appears in no archived file.
- **Spend: $7.23 of the $10 ceiling.**
  - Format investigation: $0.46.
  - Execution: $6.77 (one-shot runs $0.75–0.78 per world, iterative runs
    $0.20–0.21 per world).

## Results (pooled over 7 worlds)

| Arm | Overall | Factual | Abstention | Multi-hop | Path recall | e2e p50 | e2e p95 | Retrieval p50 | Input tokens / q | $ / q |
|---|---|---|---|---|---|---|---|---|---|---|
| full corpus | **.951** | **.994** | .743 | **34/35** | — | 1.30 s | 1.75 s | — | 4,653 | .0142 |
| **graph-h2** | **.901** | .881 | **1.000** | 15/35 | .869 | 0.92 s | 1.34 s | 1.4 ms | 548 | .0019 |
| adjacency-h2 | .892 | .869 | 1.000 | 13/35 | .857 | 0.90 s | 1.38 s | 2.3 ms | 549 | .0019 |
| dense-minilm | .862 | .833 | 1.000 | 12/35 | .857 | 1.09 s | 1.46 s | 6.7 ms | 497 | .0017 |
| hybrid-graph-hash-h1 | .852 | .839 | .914 | 9/35 | .833 | 0.85 s | 1.31 s | 2.6 ms | 544 | .0019 |
| dense-hash | .833 | .821 | .886 | 6/35 | .815 | 1.00 s | 1.44 s | 1.3 ms | 517 | .0018 |
| explore-hash-h1 | .823 | .804 | .914 | 8/35 | .810 | 0.87 s | 1.29 s | 1.9 ms | 491 | .0017 |
| iterative FTS (accurate) | .818 | .827 | .771 | 19/35 | .911 | 2.45 s | 4.87 s | 0.2 ms | 2,086 | .0069 |
| gated-hash | .680 | .619 | .971 | **0/35** | .619 | 0.93 s | 1.33 s | 3.3 ms | 409 | .0014 |

How to read the table:
- **Overall** is the primary outcome: answerable questions are scored
  strictly, and unanswerable ones by correct abstention.
- **Factual** is answerable questions only.
- **Path recall** is complete-path recall of the evidence delivered,
  answerable questions only.
- **Latencies** are per question, end to end. One-shot arms make one model
  call per question. The iterative arm made 554 calls and 351 searches, and
  20 of its questions hit the 3-search limit.

**Unsupported answers** (an answer given to an unanswerable question):

| Arm | Count of 35 |
|---|---|
| full corpus | 9 |
| dense-hash | 4 |
| explore-hash-h1 | 3 |
| hybrid-graph-hash-h1 | 3 |
| gated-hash | 1 |
| graph-h2, adjacency-h2, dense-minilm, iterative FTS | 0 |

Iterative FTS's 8 abstention failures are all tool-limit stops.

Per-world values, Wilson intervals, outcomes, failure attribution and
token distributions are in `comparison.json`. One traced example per
failure pattern is in `traces.json`.

## Planned contrasts (first minus second, overall correctness)

Two measures per contrast: discordant pairs with an exact McNemar test,
and a world-cluster bootstrap 95% interval (7 worlds, coarse).

| Contrast | Overall | Discordant | p | Bootstrap 95% | Multi-hop discordant | Unanswerable discordant |
|---|---|---|---|---|---|---|
| graph-h2 − dense-minilm | +.039 | 19 / 11 | .20 | [−.005, +.089] | 14 / 11 | 0 / 0 |
| adjacency-h2 − dense-minilm | +.030 | 17 / 11 | .35 | [−.010, +.074] | 12 / 11 | 0 / 0 |
| hybrid-graph-hash-h1 − dense-minilm | −.010 | 11 / 13 | .84 | [−.054, +.049] | 7 / 10 | 0 / 3 |
| explore-hash-h1 − dense-minilm | −.039 | 9 / 17 | .17 | [−.069, −.005] | 6 / 10 | 0 / 3 |
| gated-hash − dense-minilm | **−.182** | 3 / 40 | <.001 | [−.251, −.103] | 0 / 12 | 0 / 1 |
| graph-h2 − dense-hash | **+.069** | 18 / 4 | **.004** | [+.034, +.103] | 13 / 4 (p .049) | 4 / 0 |
| adjacency-h2 − dense-hash | **+.059** | 16 / 4 | **.012** | [+.030, +.084] | 11 / 4 | 4 / 0 |
| hybrid-graph-hash-h1 − dense-hash | +.020 | 7 / 3 | .34 | [+.005, +.030] | 4 / 1 | 2 / 1 |
| explore-hash-h1 − dense-hash | −.010 | 6 / 8 | .79 | [−.034, +.015] | 4 / 2 | 2 / 1 |
| gated-hash − dense-hash | **−.153** | 4 / 35 | <.001 | [−.192, −.113] | 0 / 6 | 3 / 0 |
| graph-h2 − adjacency-h2 | +.010 | 2 / 0 | .50 | [.000, +.020] | 2 / 0 | 0 / 0 |
| hybrid-graph-hash-h1 − graph-h2 | **−.049** | 3 / 13 | **.021** | [−.084, −.020] | 3 / 9 | 0 / 3 |
| corpus − dense-minilm | **+.089** | 28 / 10 | **.005** | [+.034, +.143] | 23 / 1 | **0 / 9** |
| corpus − graph-h2 | +.049 | 19 / 9 | .087 | [+.039, +.059] | **19 / 0** | **0 / 9** |
| iterative FTS − graph-h2 | **−.084** | 13 / 30 | **.014** | [−.143, −.034] | 13 / 9 | 0 / 8 |
| iterative FTS − dense-minilm | −.044 | 9 / 18 | .12 | [−.069, −.025] | 9 / 2 (p .065) | **0 / 8** |
| dense-minilm − dense-hash | +.030 | 15 / 9 | .31 | [−.025, +.079] | 10 / 4 | 4 / 0 |

No multiplicity correction was applied, as preregistered. The intervals
and p-values describe; they do not crown winners.

## Hypotheses

- **H1 — no explorer arm beats one-shot MiniLM on overall correctness:
  not contradicted, but the direction is reversed for graph and
  adjacency.**
  - graph-h2 is +.039 (p = .20; bootstrap [−.005, +.089]) and adjacency-h2
    is +.030. Neither is significant.
  - **Part of graph-h2's lead is answer atomicity, not evidence.** Five
    MiniLM paraphrase answers were "Settlement on the planet Planet", which
    is correct but non-atomic, so the unchanged strict scorer fails them.
    graph-h2 had none.
  - Under the post-hoc lenient diagnostic (*not* the scoring contract),
    factual correctness is 145/168 for MiniLM vs 148/168 for graph-h2.
  - The structured-output schema constrains the JSON envelope, not the
    value's atomicity.
- **H2 — graph and adjacency indistinguishable end to end: consistent.**
  +.010, from 2 multi-hop questions in graph's favour and 0 against.
- **H3 — gated-hash trades factual accuracy for no abstention gain:
  half right.**
  - Factual accuracy collapses: .619, and 0/35 multi-hop. Its 3.5-line
    packages rarely hold a whole path, and the reader abstains on 61
    answerable questions.
  - Its abstention (.971, 34/35) is higher than dense-hash's (.886,
    31/35; 3/0 discordant, p = .25). The gate itself never judges a
    question absent (005A), but its sparse packages make the reader
    abstain more often.
- **H4 — the full corpus remains the most accurate arm: confirmed on
  factual and multi-hop accuracy, not cleanly on overall.**
  - Corpus is 34/35 multi-hop vs 15/35 for graph-h2 (19 / 0 discordant).
  - **It is the worst abstainer** (.743). All nine failures answer "Who
    leads the settlement X?" with a person, apparently the leader of the
    controlling faction. These are unsupported answers: V3 never states
    settlement leadership.
  - Overall, corpus − graph-h2 is +.049 (p = .087).
  - The corpus costs 7.6× as much per question and is 1.4× slower at p50.
- **H5 — iterative FTS vs the best one-shot explorer on multi-hop:**
  - iterative FTS 19/35 vs graph-h2 15/35 (13 / 9 discordant, p = .52);
    vs MiniLM +.20 multi-hop (9 / 2, p = .065).
  - Iterative FTS is significantly worse overall than graph-h2 (−.084,
    p = .014). The causes are:
    - 20 questions where it hit the 3-search limit, including all 8 of
      its unanswerable-question failures (6 of them "In which settlement
      does the leader of the Y system live?"). It never answered an
      unanswerable question; it ran out of searches instead of
      abstaining;
    - 13 non-atomic answers.
  - It is also 2.6× slower at p50 and 3.7× as costly as the one-shot
    explorers.
- **H6 — path completeness predicts correctness: confirmed again.** For
  graph-h2, 146 of 146 answerable questions with a complete path were
  correct, and 2 of 22 incomplete ones. Every retrieval arm shows the same
  pattern (`path_vs_correct_answerable`).
  - MiniLM: 5 complete-path errors, all non-atomic answers.
  - Iterative FTS: 14 complete-path errors (non-atomic answers and tool
    limits).

## What this adds to 005A/005B

- **The ranking of local arms end to end differs from the retrieval
  ranking at the same depth.** In 005A, MiniLM's path recall@8 was ≥ every
  explorer's. On these 7 worlds the delivered path recall is .869 for
  graph-h2 vs .857 for MiniLM, and the reader's accuracy follows the path.
  With graph and adjacency evidence, as with MiniLM's, the reader
  abstained on every unanswerable question (35/35). A plausible but
  untested explanation: their evidence for these questions is the entity's
  own neighbourhood, which visibly lacks the asked relation.
- **Hashing-based exploration** (explore-hash, hybrid-graph, gated) is
  worse than graph traversal end to end, consistent with 005A.
- **The structured-output protocol removed the 004B formatting confound**
  (0 malformed in 1,827 records). The remaining format effect is answer
  atomicity under the strict scorer: 0–13 answers per arm, reported here
  and not re-scored.

## Cross-experiment note (descriptive only)

In 004B, with the free-format contract, the full corpus scored 83.3%
factual, 0% abstention and 69.0% overall, and 45 of its 145 responses were
malformed (prose around the JSON). Here, with schema-constrained output, it
scores .994 factual, .743 abstention, .951 overall and 0 malformed. The worlds differ, so this is not a measured
effect. The format investigation's 12 development questions (3/12
malformed, free format → 0/12 with schema) are the only direct comparison.
004B's scores are unchanged.

## Deviations and limitations

- **Role label.** The worlds are entropy-drawn but passed as explicit
  seeds, so the runs are labelled `role=development`, as in 004B.
- **Preflight.** No separate preflight was made; the format
  investigation's live calls served as one.
- **Retrieval depth.** It was 8 for every one-shot retrieval arm. 005A
  shows that explorer multi-hop recall rises substantially at depth 16;
  005C did not test that.
- **Statistical power.** Seven worlds are few. The world-level intervals
  are coarse, and with 35 multi-hop questions per arm only large
  multi-hop differences are detectable.

## Files

- `config-*.json`, `seeds.json`, `budget.json`.
- `execution.log`, `execution.jsonl`.
- `runs/fr-0001…0014`: records, responses, results and worlds.
- `verification.json`, `comparison.json`, `traces.json`.
- `dataset-manifest.json`, `integrity-manifest.json`,
  `replay-archived.txt`.
- `scripts/`: draw, execute, analyze and archive, adapted from 004B.
