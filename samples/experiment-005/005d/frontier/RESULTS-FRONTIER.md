# 005D.F — Chronicle frontier reader tournament: results

**Status: COMPLETE.**

| Run | Stage | Calls | Outcome | Billed |
|---|---|---|---|---|
| `cf-0003` | live preflight | 174/174 | all `ok` | $0.377916 |
| `cf-0004` | live main | 2,328/2,328 | all `ok` | $7.780761 |
| **Total** | | | | **$8.158677 of $10.00** |

$1.841323 of the ceiling remains. No call needed a retry, and no call was
refused, malformed, timed out or stopped by a budget guard.

## Setup

- **Reader.** `claude-sonnet-4-6` via `anthropic-messages`.
  - temperature 0, at most 256 output tokens;
  - JSON-schema answers, one shot, no tools;
  - the shared V3 system prompt.
- **Protocol.** `frozen-frontier.json`, sha256 `e17e3a15…b721a`, unmodified.
- **Data.** Condition C: narrative documents with natural questions.
  - 10 held-out evaluation worlds, the first 10 of `evaluation/seeds.txt`;
  - 29 questions per world: 24 answerable and 5 unanswerable;
  - question categories: direct, paraphrase, reverse, multihop and
    correction, plus unanswerable.
- **Arms.**
  - `none`: closed book.
  - `oracle@T256`: a minimum-cost complete annotated evidence path.
    Diagnostic; answerable questions only.
  - Frozen packages delivered at T256, the archived selections of the
    primary evaluation:
    - `graph-h2+hash+path`, the frozen Pathfinder;
    - `hybrid-graph-hash-h2+bm25+top`, the adapted configuration;
    - `dense-bge-small`;
    - `sqlite-bm25`.
  - At T1024: `dense-bge-small` and `graph-h2+hash+path`.
  - `corpus`: every permitted document. **First 2 worlds only.**
- **Scoring.** Strict exact canonical name (`ivik.evaluation.strict`).
  - An answerable question counts as correct only with the expected name.
  - An unanswerable question counts as correct only if the reader abstains.
- **Intervals.** 95% world-paired percentile bootstrap, 5,000 replicates,
  seed 20261202. An interval that includes 0 is reported as "no
  difference detected", which is **not** evidence of equivalence.

## Verification (all passed)

**Harness checks.**
- `validate-benchmark --chronicle`: all 9 checks pass. They cover the
  protocol, candidate sources, worlds, archives, budgets, isolation,
  accounting, tokenizer and credentials.
- `replay-frontier` on both live runs: 0 mismatches, `VERIFIED`.

**Independent checks** (`scripts/verify_live.py`). This script uses the
pre-harness 005D prompt builder and its own scoring path, not Anvil's
harness.

| Check | Result |
|---|---|
| Prompts rebuilt from committed raw selections and regenerated studies; sha256 equal to the planned prompt | 2,502/2,502 |
| Evidence-token cost (evaluator additive measure) | 2,154/2,154 packages and oracle paths. Every package is within its budget. |
| Independent re-parse and rescore against private answer keys | 2,502/2,502 agree with the recorded correctness |
| Answer keys | 2,502/2,502 agree |
| Evidence completeness, recomputed from proof hops | 2,112/2,112 agree |
| Model identity (API-reported) | 2,502/2,502 `claude-sonnet-4-6` |
| Cost recomputed from API-reported tokens × frozen prices | equals the ledger exactly ($8.158677) |
| Determinism: the 174 preflight prompts reissued in the main run | 174/174 identical answers |
| Credentials | The key, and its 20-character prefix, appear in no file under `005d/` or in the run state. The pattern scan's only hit is the verifier's own regex literal. |

Matched worlds and questions: every arm uses the same 290 questions
(240 + 50); the oracle uses the 240 answerable ones and the corpus arm 58.

## Results by arm (10 worlds)

| Arm | Factual (240) [95% CI] | Wrong answer | Abstained when answerable | Abstention (50) | Unsupported answer (50) | Overall (290) | Evidence complete | Input tokens per call | Median latency | $ per call |
|---|---|---|---|---|---|---|---|---|---|---|
| `none` (closed book) | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 0.172 | 0.000 | 330 | 903 ms | 0.0012 |
| `pkg:graph-h2+hash+path@T256` | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 0.172 | 0.000 | 330 | 902 ms | 0.0012 |
| `pkg:graph-h2+hash+path@T1024` | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 0.172 | 0.000 | 330 | 904 ms | 0.0012 |
| `pkg:hybrid-graph-hash-h2+bm25+top@T256` | 0.412 [0.362, 0.463] | 0.133 | 0.454 | 0.860 | 0.140 | 0.490 | 0.433 | 558 | 1,012 ms | 0.0019 |
| `pkg:sqlite-bm25@T256` | 0.662 [0.625, 0.700] | 0.167 | 0.171 | 0.700 | 0.300 | 0.669 | 0.696 | 592 | 905 ms | 0.0020 |
| `pkg:dense-bge-small@T256` | 0.692 [0.658, 0.721] | 0.163 | 0.146 | 0.700 | 0.300 | 0.693 | 0.742 | 590 | 905 ms | 0.0020 |
| `pkg:dense-bge-small@T1024` | 0.808 [0.767, 0.850] | 0.167 | 0.025 | 0.520 | 0.480 | 0.759 | 0.846 | 1,478 | 1,006 ms | 0.0047 |
| `oracle@T256` (diagnostic) | 0.821 [0.787, 0.850] | 0.096 | 0.083 | n/a | n/a | n/a | 1.000 | 409 | 904 ms | 0.0015 |
| `corpus` (**2 worlds**: 48 + 10) | 0.896 [0.833, 0.958] | 0.104 | 0.000 | 0.500 | 0.500 | 0.828 | 1.000 | 19,095 | 1,683 ms | 0.0575 |

The frozen Pathfinder delivers an **empty** package for every question, at
both budgets (the primary study's retrieval failure). Its prompts are
therefore byte-identical in content to closed book. Its rows equal `none` by
construction.

**Factual accuracy by category** (correct/n):

| Arm | direct | paraphrase | reverse | multihop | correction |
|---|---|---|---|---|---|
| oracle@T256 | 43/50 | 44/50 | 44/50 | 34/50 | 32/40 |
| bge@T256 | 43/50 | 44/50 | 46/50 | **5/50** | 28/40 |
| bm25@T256 | 43/50 | 43/50 | 45/50 | **5/50** | 23/40 |
| adapted@T256 | 24/50 | 29/50 | 29/50 | 5/50 | 12/40 |
| bge@T1024 | 45/50 | 46/50 | 47/50 | 25/50 | 31/40 |
| corpus (2 worlds) | 9/10 | 10/10 | 10/10 | 6/10 | 8/8 |

## Preregistered contrasts (10 worlds, world-paired)

| Contrast | Factual | Overall (incl. abstention) |
|---|---|---|
| BGE@T256 − Pathfinder@T256 | **+0.692 [+0.658, +0.721]** | **+0.521 [+0.490, +0.555]** |
| BGE@T256 − oracle@T256 | **−0.129 [−0.163, −0.104]** | not interpreted¹ |
| Pathfinder@T256 − none | +0.000 [0, 0], no difference detected² | +0.000 [0, 0] |
| BGE@T1024 − BGE@T256 | **+0.117 [+0.079, +0.154]**³ | **+0.066 [+0.038, +0.093]** |
| Pathfinder@T1024 − Pathfinder@T256 | +0.000 [0, 0]² | +0.000 [0, 0] |

¹ The oracle arm has no unanswerable questions, so an "overall" contrast
against it mixes different question sets. The harness export prints
−0.128 [−0.153, −0.105].

² The difference is identically zero because the prompts are identical (empty
packages). It is not an estimate of the effect of a working Pathfinder.

³ The harness export gives [+0.079, +0.158]. The two bootstrap
implementations differ in how they resample; the point estimates are
identical.

## Exploratory contrasts (not preregistered except where marked; hypothesis-generating)

| Contrast | Estimate |
|---|---|
| BGE@T256 − BM25@T256, factual (exploratory in the protocol) | +0.029 [−0.017, +0.071], no difference detected |
| BGE@T256 − BM25@T256, overall | +0.024 [−0.014, +0.055], no difference detected |
| BGE@T256 − BM25@T256, abstention | 0.000 [−0.100, +0.100], no difference detected |
| BM25@T256 − oracle, factual | −0.158 [−0.192, −0.129] |
| BGE@T1024 − oracle, factual | −0.013 [−0.038, +0.012], no difference detected |
| BGE@T1024 − BM25@T256, factual | +0.146 [+0.117, +0.175] |
| adapted@T256 − Pathfinder@T256, factual | +0.412 [+0.362, +0.463] |
| BGE@T256 − none, abstention | −0.300 [−0.380, −0.220] |
| corpus − oracle, factual (**2 worlds**) | +0.083 [+0.042, +0.125] |
| corpus − BGE@T1024, factual (**2 worlds**) | +0.083 [0.000, +0.167], no difference detected |
| corpus − BGE@T256, factual (**2 worlds**) | +0.208 [+0.125, +0.292] |

With only 2 worlds, the corpus intervals are close to meaningless as
population inference; they describe these two worlds.

## Answers to the study questions

### 1. How closely does complete-path recall predict factual accuracy?

Very closely (exploratory).
- **Arm-level:** across the 60 world × package-arm cells, factual accuracy
  against complete-path recall has Pearson r = 0.985, slope 0.94 and
  intercept 0.006. Accuracy is roughly 0.94 × recall.
- **Question-level, pooled over package arms:**

  | Evidence | Factual | n |
  |---|---|---|
  | complete | 0.906 [0.851, 0.963] | 652 |
  | partial | 0.149 [0.060, 0.225] | 148 |
  | absent | 0.008 [0.002, 0.015] | 640 |

- **The ordering of the retrieval study carries over to answering:**
  Pathfinder 0.000 < adapted 0.412 < BM25 0.662 < BGE 0.692 <
  BGE@T1024 0.808.
- **The ceiling is not 1.0.** Even with complete annotated evidence the
  reader reaches about 0.82–0.92, for reasons given under question 5.

### 2. How well does frontier intelligence compensate for incomplete evidence?

Poorly.
- **Closed book:** the reader answers 0/240, because the worlds are
  fictional, and it correctly abstains on everything. It does not guess.
- **Partial chains** are completed about 15% of the time, or 34% at T1024
  (11/32).
- **Correct answers from incomplete evidence** are rare: 5 to 11 per arm.
  The harness's H2 classification puts every one of them where the answer
  name is present in the evidence and none where it comes from the question.
- **Multi-hop at T256** shows the gap most clearly. Packages almost never
  contain a complete multi-hop path (BGE 1/50, BM25 4/50), and the reader
  answers only 5/50 correctly, against 34/50 for the oracle.
- **No evidence of compensation:** no reconstruction beyond the delivered
  evidence was observed.

### 3. Does BGE-small's retrieval advantage over BM25 become an answering advantage?

Not detectably.
- **Retrieval:** in the primary study (20 worlds) BGE's complete-path recall
  exceeded BM25's by +0.056 [+0.023, +0.094]. On these 10 worlds the
  complete-evidence rates are 0.742 and 0.696.
- **Answering:** factual +0.029 [−0.017, +0.071] and abstention identical
  (both 0.700).
- **This is not evidence of equivalence.** The interval allows anything from
  a small BM25 advantage to a BGE advantage of about 0.07.

### 4. How much does raising the evidence budget from 256 to 1,024 tokens help?

For BGE (preregistered):
- **Factual:** **+0.117 [+0.079, +0.154]**, from 0.692 to 0.808. Most of the
  gain is multi-hop (5/50 → 25/50) and correction (28/40 → 31/40).
- **Abstention:** worse, 0.700 → 0.520. Unsupported answers rise from 15 to
  24 of 50.
- **Overall** (including abstention): **+0.066 [+0.038, +0.093]**.
- **Cost:** input tokens grow 2.5× (590 → 1,478 per call) and cost 2.3×
  ($0.0020 → $0.0047 per call). Median latency rises about 100 ms.
- **Pathfinder** gains nothing (+0.000): its package stays empty at any
  budget.

### 5. How close do practical retrieval architectures come to the perfect-evidence oracle?

- **At T256:**
  - BGE is **−0.129 [−0.163, −0.104]** below the oracle (preregistered);
  - BM25 is −0.158 [−0.192, −0.129] below (exploratory).
- **At T1024**, BGE comes within −0.013 [−0.038, +0.012] of the T256 oracle.
  No difference is detected, but equivalence is not shown.
- **The oracle is a weak ceiling (diagnostic).** It reaches only 0.821: 23
  wrong answers and 20 abstentions out of 240. The minimal annotated path
  omits the alias and coreference links a reader needs.
  - *Example 1:* the question names "Pudei Kogam", but the evidence says
    "Snoceegle is entered in the rolls by the calling of diplomat".
  - *Example 2:* the question asks about "the Viafigir Compact", but the
    evidence names "the Phoasli".
  - *Heuristic test:* when every capitalized name in the question appears in
    the oracle evidence, accuracy is 189/222 (0.851); when one is missing,
    it is 8/18, with 10 abstentions.
  - *Cross-check:* the full corpus, which contains the alias definitions,
    beats the oracle on its 2 worlds by +0.083 [+0.042, +0.125]. "Complete
    annotated evidence" is therefore not "reader-sufficient evidence".
- **Strict scoring** costs a few answers, for example "Brogodrian system"
  against "Brogodrian", or "the Thokrath Concord" against "Thokrath Concord".
  That is at most 5 oracle answers and 1–2 per package arm. The strict
  contract result is the one reported.

### 6. Differences in accuracy, abstention, unsupported answers, latency and cost

See the table by arm above.
- **The main trade-off is evidence volume against abstention.** More
  evidence raises factual accuracy and lowers abstention accuracy:

  | Arm | Factual | Unsupported answers (of 50) |
  |---|---|---|
  | none | 0.000 | 0 |
  | adapted@T256 | 0.412 | 7 |
  | BM25 / BGE @T256 | 0.66 / 0.69 | 15 |
  | BGE@T1024 | 0.808 | 24 |
  | corpus (2 worlds) | 0.896 | 5 of 10 |

- **Unsupported answers are not fabrications.** In every case the answered
  name appears in the delivered evidence.
- **Most unsupported answers are the V3 false-premise template.** The
  `missing_local_leader` kind accounts for 13/15 (BGE@T256), 12/15
  (BM25@T256), 7/7 (adapted) and 17/24 (BGE@T1024). Example: the evidence
  says "These days the Weeski runs Meistim"; the reader names Weeski as head
  of the settlement, while the key says the settlement has no leader.
  Narrative wording makes this harder: "runs" reads naturally as "heads".
- **Latency:** median about 0.9–1.0 s for every package arm; 1.7 s for the
  full corpus.
- **Cost per correct answer:**

  | Arm | Cost per correct answer |
  |---|---|
  | oracle | $0.0018 |
  | BGE@T256 | $0.0029 |
  | BM25@T256 | $0.0030 |
  | adapted | $0.0038 |
  | BGE@T1024 | $0.0062 |
  | corpus | $0.0695 |

  The full corpus costs about 13× more input tokens than BGE@T1024 for
  +0.083 factual on 2 worlds (no difference detected).

### 7. Which V3 findings (005E.4) survive the move to V4?

| V3 finding (005E.4, template worlds) | V4 narrative (this study) |
|---|---|
| Retrieval recall carries through to the reader | **Survives**, and strongly (r = 0.985). |
| The Pathfinder's path packages match full-corpus factual accuracy (1.000) at 8.6× fewer tokens | **Does not survive for the Pathfinder.** Its packages are empty, so it scores factual 0.000. **The principle survives for other retrievers:** BGE@T1024 is within −0.013 of the oracle and has no difference detected from the corpus (2 worlds), at about 13× fewer tokens. |
| More complete packages cost abstention, through the false-premise "Who leads the settlement X?" template | **Survives.** Abstention falls from 1.0 (closed book) to 0.70 (T256), 0.52 (T1024) and 0.50 (corpus), driven by the same template. |
| Scorer strictness explains part of the factual deficit | **Survives, minor.** At most 5 near-miss answers per arm. |
| The Pathfinder dominates the cost/latency Pareto front | **Does not survive.** It is "efficient" only because it costs as little as closed book and answers nothing. |

### 8. What should Experiment 005G (Comprehension) prioritize?

1. **Make "complete evidence" reader-sufficient.** Annotate alias,
   coreference and identity links as proof hops, and include them in oracle
   paths and in retrieval scoring. As it stands, the oracle tops out at 0.82
   and complete-path recall overstates readability.
2. **Narrative multi-hop.** It is unsolved at T256 for both retrieval (≤ 0.13
   complete) and answering (5/50). It is also the main source of the T1024
   gain. Priorities: evidence packaging that assembles chains (a
   lexicon-free entity layer for graph methods, since the Pathfinder's loss
   is heading-based entity recognition) and budget-adaptive packaging.
3. **Abstention under rich evidence.** Measure and control the
   evidence/abstention trade-off. Separate false-premise from
   genuinely-unanswerable questions. Audit the renderer's control verbs
   ("runs", "governs") for readings that collide with leadership questions,
   because they make some answer keys debatable in natural language.
4. **Measurement hygiene.**
   - Preregister a lenient normalization (articles, "system" suffixes) as a
     secondary metric.
   - Run the corpus arm on more than 2 worlds.
   - Use more than one model or trial.
   - Use more than 10 worlds for contrasts at the scale of ±0.03, such as
     BGE vs BM25.

## Limitations

- **One reader** (Sonnet 4.6), one trial, temperature 0, 10 worlds; the
  corpus arm covers 2 worlds.
- **Generated narrative.** Template-generated, not human or LLM prose.
  Question wording is shared across families.
- **Strict scoring** as specified by the contract.
- **Oracle weakness.** The oracle's weakness (alias links) limits the
  interpretation of every "gap to oracle".
- **Exploratory analyses** were chosen after the preregistration and are
  labelled as such.

## Archive

| Path | Contents |
|---|---|
| `runs/cf-0003/`, `runs/cf-0004/` | Every call record (answer text, tokens, latency, cost), plan (prompt hashes, evidence tokens), protocol, state, study manifests |
| `runs/cf-0001-mock/`, `runs/cf-0002-mock/` | State of the implementation-test runs |
| `runs/ledger.json` | Cumulative live expenditure |
| `results/REPORT.md`, `results/analysis.json` | Harness export (`export-results --chronicle cf-0004`) |
| `results/preflight/` | Preflight export |
| `results/independent/` | `verification-independent.json`, `analysis-independent.json`, `rescored-calls.jsonl` |
| `results/replay-*.txt`, `validate-benchmark.txt`, `estimate-*.txt`, `list-runs.txt` | Outputs of the verification and estimate commands |
| `logs/main-live.log` | Main run log |
| `scripts/verify_live.py` | Independent verifier and analysis |
| `DEVIATIONS-FRONTIER.md` | F1–F4 and the execution record |
