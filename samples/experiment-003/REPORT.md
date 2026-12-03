# IVIK Experiment 003 — Active Recall: research report

**Design:** preregistered paired pilot, 5 development-role worlds × 2 arms × 29
questions (290 records), `claude-sonnet-4-6`, temperature 0, one trial.
**Executed:** 2026-12-03 15:48–15:57 UTC, code revision `333bbd3`.
**Spend:** $0.7676 of a $10.00 ceiling (preflight $0.000285, runs $0.767319).
**Status:** all ten runs completed; every verification check passed.

## 1. Question and arms

Does letting the model direct its own SQLite FTS searches beat one automatic
SQLite FTS retrieval?

- **Arm A — Passive Recall** (`one-shot`): the `sqlite-fts` worker runs its
  built-in query (`compose_answer`: entity phrase searches, a second hop for
  "where" questions, top 8 lines), and the model answers from those lines in
  one call.
- **Arm B — Active Recall** (`iterative`): the model sees the question with no
  documents and may request up to 3 searches, one per reply, before it answers.
  Each search is passed verbatim to the same `sqlite-fts` worker.

The two frozen configurations differ only in `retrieval_mode` (verified). Both
use the Experiment 002 system prompt byte for byte, 256 max output tokens per
call, 200,000 max context chars, prices $3/$15 per MTok and a $0.95 per-run
cap. See `PREREGISTRATION.md` for hypotheses and the analysis plan, which was
committed (`333bbd3`) before any live evaluation call.

## 2. Pre-execution correction

`ivik/llm/prompt.py` told the iterative model "You may request one text
search" while the runner allowed `max_tool_calls` (3). This was fixed in commit
`1139f44`, with regression tests that fail on the old text: the offer now says
"up to 3 text searches … one search per reply", and every result message ends
"Searches remaining: N." or "No searches remain; reply with the answer object."
Arm A's prompts did not change. Arm B is therefore **not** comparable to any
earlier iterative run.

## 3. Integrity and verification (`verification.json`, `replay-archived.txt`)

| Check | Result |
|---|---|
| Offline replay of all 10 runs (originals and archived copies) | `MATCH yes` ×10, exit 0 |
| World / corpus / benchmark hashes equal between arms and equal to preregistered `seeds.json` | yes, all 5 worlds |
| Archived questions, answer key, supporting facts, world and corpus byte-identical between arms | yes |
| Question IDs, trial IDs and counts identical (29/29 per world) | yes |
| Single code revision across runs (`333bbd34…`) | yes |
| `config_sha256` equals the frozen file for its arm; source hashes equal frozen hashes | yes |
| Frozen settings differ only in `retrieval_mode` | yes |
| `budget_exceeded` records | 0 in every run (the largest run cost $0.130 against a $0.95 cap) |
| Inference broker | `landlock`, established, fail-closed in all 10 runs |
| Response model id | `claude-sonnet-4-6` on every call |
| Metrics recomputed with the strict scorer equal the recorded metrics | yes |
| Credential in any log or artifact | none found |

Arms alternated A→B (worlds 1, 3, 5) and B→A (worlds 2, 4). No run was
retried, and no record was excluded.

## 4. Results

### 4.1 Headline (pooled, 145 paired records per arm)

| Metric | Arm A passive | Arm B active | B − A |
|---|---|---|---|
| Factual answer accuracy (120 answerable) | **64.2%** (77) | **71.7%** (86) | **+7.5 pts** |
| Abstention accuracy (25 unanswerable) | 100% | 100% | 0 |
| Overall correct outcomes | 70.3% (102) | 76.6% (111) | +6.2 pts |
| Evidence recall | 72.4% | 91.8% | +19.4 pts |
| Evidence precision | 31.8% (97 eligible)¹ | 32.3% (120) | +0.5 pts |
| Complete-path recall | 64.2% | 80.8% | +16.7 pts |
| Answerability accuracy | 70.3% | 84.1% | +13.8 pts |

¹ Precision is undefined when no evidence is retrieved; Arm A retrieved nothing for 23 answerable questions.

**Paired tests (exact McNemar, two-sided).** On answerable questions Arm B
rescued 14 and lost 5 (net +9; p = 0.064). There were no discordant pairs on
unanswerable questions.

**World-cluster bootstrap** (`ivik.evaluation.uncertainty.interval`, 5,000
replicates, seed 20261202; with five worlds the percentile interval is
optimistic, so treat it as indicative):

| B − A | Estimate | 95% interval | Worlds B better / tied / A better |
|---|---|---|---|
| Factual accuracy | +7.5 pts | [+0.8, +15.0] | 4 / 0 / 1 |
| Overall correct | +6.2 pts | [+0.7, +12.4] | 4 / 0 / 1 |
| Complete-path recall | +16.7 pts | [+9.2, +22.5] | 5 / 0 / 0 |
| Evidence recall | +19.4 pts | [+14.7, +24.2] | 5 / 0 / 0 |
| Evidence precision | +0.5 pts | [−2.2, +3.2] | 3 / 0 / 2 |

### 4.2 By category (correct / n)

| Category | A | B | Rescued | Lost | McNemar p | B complete-path recall |
|---|---|---|---|---|---|---|
| direct | 18/25 | **25/25** | 7 | 0 | 0.016 | 100% (A 72%) |
| paraphrase | 9/25 | 14/25 | 5 | 0 | 0.063 | 100% (A 36%) |
| reverse | 25/25 | 25/25 | 0 | 0 | 1 | 100% (A 100%) |
| multihop | **5/25** | **2/25** | 2 | 5 | 0.45 | **8%** (A 20%) |
| correction | 20/20 | 20/20 | 0 | 0 | 1 | 100% (A 100%) |
| unanswerable | 25/25 | 25/25 | 0 | 0 | 1 | — |

The overall gain comes entirely from direct and paraphrase questions. On
multihop questions, Arm B did worse than Arm A.

### 4.3 By world (factual accuracy)

| World (seed) | A | B | B − A |
|---|---|---|---|
| 1 (718995720732584428) | 58.3% | 66.7% | +8.3 |
| 2 (185452330338792314) | 58.3% | 79.2% | +20.8 |
| 3 (527792895305520978) | 66.7% | 75.0% | +8.3 |
| 4 (964736573991077020) | 75.0% | 70.8% | −4.2 |
| 5 (2254682420318988986) | 62.5% | 66.7% | +4.2 |
| mean ± population SD | 64.2 ± 6.2 | 71.7 ± 4.9 | +7.5 |

### 4.4 Cost, calls and latency

| | Arm A | Arm B | Ratio B/A |
|---|---|---|---|
| Inference calls | 145 (1.00/q) | 420 (2.90/q) | 2.90× |
| Search calls | 0 | 275 | — |
| Input tokens | 42,732 (295/q) | 163,421 (1,127/q) | 3.82× |
| Output tokens | 2,171 (15.0/q) | 7,753 (53.5/q) | 3.57× |
| Cost | $0.1608 ($0.00111/q) | $0.6066 ($0.00418/q) | 3.77× |
| End-to-end latency mean / p50 / p90 / p95 / max (ms) | 803 / 765 / 1003 / 1196 / 2739 | 2535 / 2333 / 4217 / 4934 / 8197 | 3.16× (mean) |
| Model latency mean (ms) | 803 | 2534 | |
| Retrieval latency mean (ms) | 0.3 | 0.4 (summed over searches) | |

Latency is almost all model time. Retrieval stays under 1 ms in both arms.

**Search-depth distribution (Arm B):** 0 searches: 0. 1 search: 65 (87.7%
correct). 2 searches: 30 (90.0%). 3 searches: 50 (54.0%). The model never
answered without searching. **All 25 multihop and all 25 unanswerable records
used the full three searches**; no other record did.

**Marginal return** (B over A, per question): +1.90 calls, +$0.00307 and
+1.73 s bought +6.2 overall accuracy points. That is 3.3 points per extra call,
3.6 points per extra second, or about 20 points per extra cent per question.
Per net additional correct answer: 30.6 extra calls, $0.050 and 27.9 s.

### 4.5 Complete paths and correctness

| | Arm A | Arm B |
|---|---|---|
| Path complete → correct | 77 / 77 | 86 / 97 |
| Path incomplete → correct | 0 / 43 | 0 / 23 |

No answer in either arm was correct without the complete evidence path, and no
unanswerable question was answered (zero hallucinations). In Arm A, as in
Experiment 002, correctness equals path completeness exactly. In Arm B, all 11
complete-path errors are the answer-format case described in §5.3.

### 4.6 Failure attribution

| Class (from outcome, scorer path completeness and answer) | Arm A | Arm B |
|---|---|---|
| Retrieval: incomplete path, model abstained (insufficient evidence) | 41 | 14 |
| Format: malformed (contract violation) | 2 | 8 |
| Format: non-atomic answer starting with the expected value | 0 | 11 |
| Execution: `tool_limit` (asked for a 4th search) | 0 | 1 |
| Reasoning: complete path, wrong value | 0 | 0 |
| Hallucination: answered an unanswerable question | 0 | 0 |
| Provider error, timeout, refusal, budget, context | 0 | 0 |

The strict scorer's own `failure_class` gives A = retrieval 41, execution 2;
B = retrieval 14, extraction 11, execution 9. Splitting format failures into
"malformed" and "non-atomic" (the second and third rows of the table) was done
after the data were seen.

## 5. Mechanisms (post hoc; not preregistered)

### 5.1 Phrase-match search defeats keyword queries

A `sqlite-fts` search is an FTS5 *exact-phrase* match of the whole query, and
the model is not told this (it was recorded as a known confound before
execution). Re-running every logged Arm-B query offline against its archived
corpus gives:

| Query length | Searches | Matched nothing |
|---|---|---|
| 1 word | 59 | 0 (0%) |
| 2 words | 98 | 10 (10%) |
| 3 words | 50 | 50 (100%) |
| 4+ words | 68 | 68 (100%) |

128 of 275 searches (47%) returned nothing. All of them had zero raw matches;
none was emptied by the "already shown" de-duplication. Most of the empty
searches were on multihop (48/75) and unanswerable (50/75) questions, where
the model writes keyword queries such as `"Viarul star system"`,
`"Shotri controlling faction"` or `"Draegaem faction controls"`. The lines that
answer them do exist (for example "The planet Karath orbits within the Taesex
system."), but they never contain those words in that order.

### 5.2 Multihop collapse

Arm A's built-in retrieval answers "Which faction controls the settlement
where X lives?" because it expands "where" questions to a second hop and finds
the line "Settlements controlled by the Hobrukroth Union: Stathus, …, Shotri
…". In Arm B the model found the first hop (person → settlement), then spent
its remaining searches on keyword phrases that matched nothing. Arm B's only
two multihop successes came when a two-word query happened to match the corpus
wording (`"planet Karath"`).

Trace (world 4, Arm B, `malformed`; Arm A answered correctly):

```
> up to 3 text searches … Question: Which faction controls the settlement where Bidruta Kote lives?
< {"tool":"search","query":"Bidruta Kote"}
> Lines: … Bidruta Kote lives in Shotri on the planet Trogith. …   Searches remaining: 2.
< {"tool":"search","query":"Shotri controlling faction"}
> The search matched no lines.   Searches remaining: 1.
< {"tool":"search","query":"Shotri faction control year 8"}
> The search matched no lines.   No searches remain; reply with the answer object.
< {"tool":"search","query":"Shotri"}
  Wait, I have no searches remaining. … {"status":"abstain","value":null}
```

### 5.3 Two format failures that only appear in Arm B

- **Budget overrun → malformed (8, all multihop).** After "No searches remain",
  the model emitted a fourth search request, wrote prose, and then a valid
  abstention. That violates the one-object contract. A ninth record sent only
  the fourth search request and was recorded as `tool_limit`. The fourth query
  was a single entity name in all 8 malformed records (e.g. `"Shotri"`,
  `"Houmin"`) and `"planet Viarul"` in the `tool_limit` record. No single-word
  query in this study matched nothing (0/59). Even under a lenient parser all 8 would still be
  abstentions, so none would become correct.
- **Non-atomic "where" answers (11, all paraphrase "Where does X currently
  reside?").** Arm B answered `"Lekreith on the planet Ropoux"` where the key
  is `"Lekreith"`, copying the corpus phrasing "lives in Lekreith on the planet
  Ropoux". The contract asks for "only the name or term asked for", and the
  strict scorer correctly gives no credit. Arm A never reached these lines
  (retrieval failure), so its answer format on this question form is
  untested. **Sensitivity check (not the scoring contract):** crediting
  answers that start with the expected value would raise Arm B's factual
  accuracy to 80.8% (97/120) and leave Arm A at 64.2%. This shows how much of
  the result depends on answer-format strictness. It is not a corrected score.

### 5.4 Representative traces

`traces.json` holds the first record, in world/question order, of each kind
(chosen mechanically, not hand-picked), with every message and reply. Two
short examples:

```
Rescued (direct, world 1). Arm A abstained: "occupation" is not in the corpus vocabulary, so compose_answer retrieves nothing.
< {"tool":"search","query":"Tunial Brigakreis"}
> Lines: chr-004.md:4 Tunial Brigakreis is a soldier. …
< {"status":"answer","value":"soldier"}

Multihop success (world 2): 3 searches.
< {"tool":"search","query":"Grudrae Shaerus"}     → lives in Thoupeil on the planet Karath
< {"tool":"search","query":"Karath star system"}  → matched no lines
< {"tool":"search","query":"planet Karath"}       → The planet Karath orbits within the Taesex system.
< {"status":"answer","value":"Taesex"}
```

## 6. Hypotheses

| Hypothesis | Verdict |
|---|---|
| H1 Arm B has higher factual accuracy | **Supported directionally, not conclusively.** +7.5 pts, 4/5 worlds, McNemar p = 0.064, optimistic world-bootstrap interval [+0.8, +15.0]. |
| H2 Arm B has higher evidence and complete-path recall, especially multihop and paraphrase | **Supported overall** (+19.4 / +16.7 pts, 5/5 worlds) and for paraphrase (36% → 100% complete path). **Contradicted for multihop**: complete path 20% → 8%, accuracy 20% → 8%. |
| H3 Abstention accuracy stays high | **Supported:** 25/25 in both arms, no hallucinations. |
| H4 More calls, tokens, latency and cost | **Supported:** 2.9× calls, 3.8× input tokens, 3.2× mean latency, 3.8× cost. |

## 7. Experiment 002 investigation (`exp002-investigation.json`)

- All 23 malformed responses in `fr-0002` (`llm-none` 6, `llm-corpus` 15,
  `llm-grep` 2, `llm-sqlite-fts` 2) were prose followed by an otherwise valid
  JSON answer. Arm A reproduced the same pattern (2 malformed multihop
  records, prose then an abstention).
- In `fr-0002`, retrieval-candidate correctness equalled complete-path recall
  exactly (30/30 and 0/18). Arm A here repeats that (77/77 and 0/43).
- Arm A also reproduces the Experiment 002 `llm-sqlite-fts` reference closely
  on new worlds: 64.2% vs 62.5% factual, 72.4% vs 71.9% evidence recall,
  295 vs 295 input tokens per question, and $0.00111 vs $0.00112 per question.
  This supports the stability of the measurement pipeline. Latency was lower
  (803 vs 893 ms mean), which is provider-side variation.
- No prompt or scoring change was made because of this investigation.

## 8. Anomalies and limitations

- **Development-role data.** Explicit seeds make every run `role=development`.
  `--fresh-worlds` cannot pair arms because it draws seeds per invocation.
  This is a preregistered paired pilot, not an evaluation-role study. The
  seeds are now published and must not be reused as held-out data.
- **Small n.** 5 worlds and 120 answerable pairs. The world bootstrap
  understates uncertainty at n = 5. One trial at temperature 0 does not
  capture provider nondeterminism.
- **Search semantics confound.** Arm B measures "active recall through an
  undocumented exact-phrase search tool". It does not measure active recall in
  general. The multihop result in particular reflects the tool interface more
  than model reasoning (§5.1–5.2).
- **The arms differ in more than who writes the query.** Arm A's retriever
  has hand-written multihop expansion and caps results at 8 lines. Arm B has a
  conversation, a budget and growing context. The comparison is of two whole
  systems, as the protocol defines them.
- **Answer-format sensitivity.** 11 of Arm B's 34 answerable failures are
  non-atomic answers to one question template. Results under a different
  contract or template could differ materially.
- **Budget messaging.** Even with explicit remaining-search counts, the model
  overran the budget on 9 of 50 three-search records.
- **Attribution limits.** "Reasoning" and "format" are separated by a simple
  rule (the answer starts with the expected value). Timeout, provider error
  and refusal would not be distinguishable offline, but none occurred.
- **Not tested:** other models, grep-backed iterative retrieval, budgets other
  than 3, and multiple trials.

## 9. Recommended next experiments

1. **Tool-semantics ablation (highest value).** Repeat Arm B with only the
   tool description changed: (a) tell the model searches are exact-phrase
   matches and that short entity names work best, or (b) run the query as an
   FTS5 bag-of-terms (`AND`/`OR`) match. Freeze before running. This tests
   whether the multihop collapse is an interface artifact.
2. **Hybrid passive + active.** Seed the conversation with Arm A's automatic
   retrieval, then allow up to 2 searches. This would keep A's multihop
   expansion and B's direct and paraphrase gains, and it tests whether the
   gains are additive.
3. **Search-budget sweep** (1, 2, 3, 5) on the same paired worlds, to fit an
   accuracy-per-call curve and measure budget-overrun rates.
4. **Answer-atomicity probe.** A separately preregistered study of "where"
   questions, comparing the current contract wording with a wording that asks
   for the settlement name explicitly. Do not change the V3 contract in place.
5. **Scale-up.** Once (1) settles the interface, run 20 worlds with ≥ 3 trials.
   The paired-world harness here (`scripts/execute.py`) generalises; an
   `evaluation`-role paired mode in `run-frontier` (one entropy draw shared by
   both configs) would remove the development-role limitation.

## 10. Artifacts

| File | Content |
|---|---|
| `PREREGISTRATION.md` | Hypotheses, design, analysis plan and budget, committed before execution |
| `config-arm-a-passive.json`, `config-arm-b-active.json` | Frozen configurations (sha256 `d9cfd525…`, `bfe038f0…`) |
| `seeds.json` | Preregistered seeds, world hashes and run order |
| `preflight.json` | The single preflight call |
| `execution.log`, `execution.jsonl` | Execution log and one line per run |
| `runs/fr-0001 … fr-0010/` | `result.json`, `records.jsonl`, `responses.jsonl`, `worlds/1/` (corpus, questions, private key and proofs) |
| `dataset-manifest.json` | Per run: seed, recorded hashes and sha256 of every dataset file |
| `verification.json`, `replay-archived.txt` | Integrity checks and offline replay |
| `paired-comparison.json` | All metrics, paired tables, bootstrap, latency, usage, marginal and post-hoc diagnostics |
| `traces.json` | Mechanically selected full traces |
| `exp002-investigation.json` | Experiment 002 malformed and path analysis |
| `integrity-manifest.json` | sha256 of every file in this directory |
| `scripts/` | `preflight.py`, `preregister.py`, `execute.py`, `analyze.py`, `archive.py`, `investigate_exp002.py` |

To reproduce the analysis offline: `python3 samples/experiment-003/scripts/analyze.py
samples/experiment-003 <IVIK_HOME whose frontier/ holds the runs>`.
