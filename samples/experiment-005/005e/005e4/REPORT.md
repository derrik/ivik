# 005E.4 — frontier tournament: report

**Setup.**
- Reader: `claude-sonnet-4-6` via `anthropic-messages`.
- Generation: temperature 0, at most 256 output tokens.
- Output: `json-schema` structured output (the 005C protocol), scored with
  the laboratory's strict scorer.
- 7 matched V3 worlds (size 5, mutations 4), 29 questions each: 168
  answerable and 35 unanswerable per arm.
- Retrieval depth 8 for every one-shot arm.

## What was run

**Configurations.** Frozen in `62948c1a` and unchanged; the source hashes
were re-checked before execution:
- `config-one-shot.json`: six arms;
- `config-iterative.json`: `llm-sqlite-fts`, accurate tool description,
  at most 3 tool calls.

**Preflight.**
- The first paid preflight (2026-12-04) found the account's credit
  exhausted.
- After credit was restored, a second preflight on development seed 1 ran:
  - `fr-0005`: the five non-corpus one-shot arms. These used flags equal to
    the frozen one-shot settings, with a $0.50 cap, because the corpus arm
    had already run live.
  - `fr-0006`: the iterative configuration as frozen.
- All 229 calls succeeded, except 4 iterative `tool_limit` outcomes.
- The preflight was committed (`a2a3663f`) before the evaluation worlds
  were drawn.

**Worlds.** `draw_seeds.py` drew the seven worlds from
`random.SystemRandom` after that commit (`seeds.json`), with the
configuration order shuffled per world.

**Execution.** `execute.py` ran 14 runs, `fr-0007` … `fr-0020`, from
2026-12-05 00:24 to 00:55 UTC:
- every exit code was 0;
- no retries and no skips;
- model manifests unchanged;
- no credential in any log.

**Spend.**

| Item | Cost |
|---|---|
| Preflight | $0.907557 |
| Execution | $6.182301 |
| **Total** | **$7.089858** of the $10 ceiling |

**Verification** (`verification.json`). All 13 checks are true:
- offline `replay-frontier` matches every run;
- all worlds complete, with hashes identical to `seeds.json`;
- no budget exhaustion;
- identical question sets across arms;
- one code revision, matching frozen configurations and source hashes;
- broker isolation (landlock, fail-closed) established in every run;
- only `claude-sonnet-4-6` responded;
- the recomputed metrics and correctness match the recorded ones.

**Archive.**
- `runs/` (via `archive.py`), `execution.log` / `.jsonl`;
- `comparison.json`, `traces.json`;
- `summary.txt`, from `scripts/summary.py`;
- `dataset-manifest.json`, `integrity-manifest.json`.

## Results by arm (7 worlds, 203 questions per arm)

| Arm | Overall (incl. abstention) [Wilson 95%] | Factual (168) | Abstention (35) | Multi-hop (35) | Path recall | Input tokens / q | $ / q | p50 latency |
|---|---|---|---|---|---|---|---|---|
| `llm-corpus` | **.946** [.906, .969] | 1.000 | .686 | 35/35 | — | 4,681 | .0143 | 1,228 ms |
| `llm-graph-h2+hash+path` | .921 [.876, .951] | **1.000** | .543 | **35/35** | 1.000 | **545** | **.0019** | 921 ms |
| `llm-graph-h2+hop+path` (rule 1) | .916 [.870, .947] | .958 | .714 | **35/35** | 1.000 | 544 | .0019 | 921 ms |
| `llm-graph-h2` | .887 [.836, .923] | .881 | .914 | 16/35 | .863 | 545 | .0019 | 921 ms |
| `llm-adjacency-h2` | .887 [.836, .923] | .875 | .943 | 15/35 | .851 | 547 | .0019 | 922 ms |
| `llm-dense-minilm` | .857 [.802, .899] | .839 | .943 | 12/35 | .857 | 497 | .0017 | 1,004 ms |
| `llm-sqlite-fts` (iterative) | .887 [.836, .923] | .893 | .857 | 26/35 | .946 | 2,108 | .0070 | 2,160 ms |

Outcomes other than `ok`: 11 `tool_limit` in the iterative arm, none
elsewhere. There were no malformed responses, refusals, timeouts or
provider errors.

## Preregistered comparisons (primary outcome: overall correctness including abstention)

The intervals are world-cluster bootstraps over the 7 worlds, paired. The
pooled paired difference uses an exact McNemar test. There is no
multiplicity correction. An interval that touches zero (several bounds are
0 up to floating-point error, |bound| < 1e-16) does not exclude zero and is
reported as no difference detected.

| Contrast | Overall | Factual | Abstention | Multi-hop (pooled) |
|---|---|---|---|---|
| `hash+path` − `graph-h2` | **+.034 [+.010, +.054]** | **+.119 [+.083, +.155]** | **−.371 [−.486, −.257]** | +.543 (19/0, p = 4e-6) |
| `hop+path` − `graph-h2` | +.030 [−.015, +.069], no difference detected | **+.077 [+.042, +.119]** | **−.200 [−.314, −.086]** | +.543 (19/0, p = 4e-6) |
| `hash+path` − `corpus` | −.025 [−.049, .000], no difference detected | .000 [.000, .000] | −.143 [−.286, .000], no difference detected | .000 |
| `hop+path` − `corpus` | −.030 [−.064, .000], no difference detected | **−.042 [−.077, −.012]** | +.029 [−.086, +.143], no difference detected | .000 |

**Secondary comparisons:**

| Contrast | Overall | Factual | Abstention |
|---|---|---|---|
| `hash+path` − MiniLM | **+.064 [+.025, +.094]** | **+.161** | **−.400** |
| `hop+path` − MiniLM | **+.059 [+.025, +.094]** | **+.119** | **−.229** |
| `hash+path` − iterative FTS | +.034 [.000, +.069], no difference detected | **+.107** | **−.314** |
| `hop+path` − iterative FTS | +.030 [−.020, +.079], no difference detected | **+.065** | −.143, no difference detected |
| `hop+path` − `hash+path` | −.005 [−.025, +.025], no difference detected | **−.042** | **+.171** |
| `corpus` − `graph-h2` | **+.059 [+.010, +.094]** | **+.119** | **−.229** |
| `graph-h2` − `adjacency-h2` | .000 [−.030, +.025], no difference detected | — | — |

Against MiniLM and iterative FTS, multi-hop is +.657 (23/0) and +.257
(9/0) respectively.

## What the results show

**Retrieval recall carries through to the reader.**
- Both path arms answer **every multi-hop question** (35/35), like the full
  corpus. Hop-ordered `graph-h2` answers 16/35 and MiniLM 12/35.
- `hash+path` reaches **factual accuracy 1.000 (168/168), equal to the full
  corpus**, using 545 instead of 4,681 input tokens per question: **8.6×
  fewer tokens, 7.5× lower cost and 25% lower median latency**.
- This answers question 8 ("full-corpus accuracy at lower token cost") for
  factual answers on V3: **yes**.

**The cost is abstention.**
- Over the 35 unanswerable questions, `hash+path` abstains correctly 19
  times. `graph-h2` abstains 32 times and the corpus 24 times.
- All the extra false answers come from one template: **"Who leads the
  settlement X?"** It has a false premise, because settlements have no
  leaders (16 questions).

| Arm | Correct abstentions on "Who leads the settlement X?" (of 16) |
|---|---|
| `hash+path` | 0 |
| `hop+path` | 6 |
| corpus | 6 |
| `graph-h2` | 13 |
| MiniLM | 14 |
| iterative FTS | 14 |

- **Mechanism**, shown on one traced case (world 1, Foukou). The path
  package assembles exactly the plausible chain: settlement → "control of
  Foukou passed to the Shagoupeith Assembly" → "Karimi Rezostus replaced …
  as leader of the Shagoupeith Assembly". The reader then answers with the
  faction's leader.
- A package that is complete for the nearest answerable reading of the
  question invites a false-premise answer. The full corpus does the same
  in 10 of 16 cases. Hop-ordered packages abstain because they lack the
  leader line, not because they recognize the false premise.
- This answers question 9 ("abstention under adaptive packages"):
  - Path-complete packages **lower** abstention accuracy (−.20 to −.37
    against `graph-h2`).
  - On the primary outcome, overall correctness including abstention,
    neither path arm shows a difference from the full corpus.
  - The adaptive selector itself was not admitted to 005E.4 (H4).

**Scorer strictness explains rule 1's factual deficit.**
- `hop+path` misses 7 of 35 paraphrase questions ("Where does X currently
  reside?"). In every case it answered "Foukou on the planet Krosheth"
  where "Foukou" is expected. The evidence was complete.
- The strict scorer of the scoring contract counts these as wrong, and
  that is the reported result.
- The analysis's post-hoc lenient diagnostic (prefix match, explicitly not
  the contract) would credit both path arms 168/168.

**Pareto** (`comparison.json`, factual accuracy against cost per question
and mean latency):
- `graph-h2+hash+path` is the only arm on both the cost and the latency
  front.
- MiniLM, `graph-h2` and `hop+path` are on the cost front only.
- The full corpus is on neither: it is dominated by `hash+path` (equal
  factual accuracy, at lower cost and latency).
- This front ignores abstention. On overall correctness, the corpus is the
  most accurate arm (.946, no difference detected from `hash+path` .921) at
  7.5× the cost.

## Limits

- Only 7 worlds and 35 unanswerable questions per arm. The abstention
  differences rest on one 16-question template.
- The scope is V3's template corpus and questions. The path selector's
  lexical concept coverage, which the 005E.1 ablation found load-bearing,
  is favoured by templated wording.
- One model (Sonnet 4.6), one trial, temperature 0.
- The second preflight's five one-shot arms ran from flags equal to the
  frozen configuration, not from the configuration file itself (to avoid
  re-running the already-verified corpus arm). These are development
  data, not measurements.
