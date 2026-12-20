# Experiment 008: Reality. Held-out results (2026-12-19)

**What this is.** The single preregistered test run of
`PREREGISTRATION.md`. That file was committed with `freeze.json` in
`d4dce465` before the test questions were unlocked.

**The test questions:** 388 questions in 338 clusters, never used in development.

| set | test questions | notes |
|---|---:|---|
| funes-memory | 120 | |
| sharegpt-en | 50 | |
| sharegpt-zh | 50 | translations of the en questions; each pair is one cluster |
| swe-chat-zh | 50 | |
| swe-chat-pt | 18 | |
| **thomasmustier-pi-sessions** | **100** | **the unseen corpus**: held out whole, never seen in dev |

**Integrity.**
- `r8.freeze check` passed at the start of the run ("unchanged"). The
  check covered:
  - code;
  - every model file;
  - the extraction model, server and cache;
  - the index caches;
  - the benchmark sources;
  - the official scorer.
- **Deviations: none.** The run took one pass, from 14:12 to 18:30 PST,
  and exited 0. No arm, parameter, measure or test changed after unlock.
  No infrastructure fix was needed, and no question was excluded.
- Every hits file was scored by recall-eval's own `score.py`.
- The analysis is `r8/confirm.py` as frozen; its output is
  `runs/test/confirm-test.json`.
- **Descriptive tables beyond the preregistered tests** come from
  `report/test_report.py`: all-arm tables, held-out-only contrasts and the
  failure counts.
  - It lives outside `r8/`, so the frozen hashes are untouched, and it
    changes no ranking.
  - Everything it adds is exploratory, and is labelled so below.

**How to read the numbers.**
- **The curve** is the per-question mean of found@B over B = 2k, 4k, 8k,
  16k and 32k characters, averaged over questions. It is the
  preregistered primary measure.
- **found@8** is the official measure: gold among the first 8 hits,
  whatever their length.
- **Tests:**
  - p comes from a two-sided cluster sign-flip test (100,000 draws).
  - The CI is a cluster bootstrap 95% interval (10,000 draws).
  - Holm is applied over H1–H3 only.
- **Secondary p-values** are uncorrected and confirm nothing.

## 1. Headline

**All three primary hypotheses are supported on the held-out questions.**
None reverses on the unseen corpus.

| | contrast | curve diff | 95% CI | p | Holm p | verdict |
|---|---|---:|---|---:|---:|---|
| **H1** | knowledge acquisition (K2) at a matched budget: C5+K2Wp vs C5+Wp | **+0.042** | [+0.012, +0.072] | 0.0068 | 0.0136 | **supported** |
| **H2** | evidence completeness (exchange framing): C5+E vs C5 | **+0.055** | [+0.034, +0.078] | <0.0001 | <0.0001 | **supported** |
| **H3** | exchange framing vs conventional neighbour framing, at matched character budgets: C5+E vs C5+Wp | **+0.020** | [+0.003, +0.037] | 0.0218 | 0.0218 | **supported** |

**The same contrasts on the unseen corpus alone** (thomasmustier, n = 100,
no clusters). These are exploratory: uncorrected, and not a preregistered
test.

| | held-out curve diff | 95% CI | p | found@8k | found@8 |
|---|---:|---|---:|---|---|
| H1 | +0.030 | [−0.030, +0.094] | 0.38 | 71 → 75 | 88 → 95 |
| H2 | **+0.088** | [+0.038, +0.142] | 0.0008 | 68 → 78 | 76 → 90 |
| H3 | **+0.048** | [+0.012, +0.088] | 0.013 | 71 → 78 | 88 → 90 |

**Generalization, in short:**
- **Exchange framing (E) generalizes best.** On the corpus no development
  decision ever saw, its gain is larger than on the shared corpora: +0.088
  vs C5, against +0.044 on the other five sets. Its edge over a
  conventional sentence window is +0.048, against +0.010.
- **Knowledge acquisition (K2) points the same way on the unseen corpus,
  but is not distinguished there.** Gold among the first 8 rose from 88
  to 95 of 100. At matched budgets, though, +0.030 has an interval that
  includes zero, at n = 100. It is the smallest of the three held-out
  effects, and it costs 21.6 GPU-hours of extraction on that corpus. The
  pooled H1 result is carried by funes-memory (+0.097) and the unseen
  corpus (+0.030), with small negative per-set differences on swe-chat.
- **Dev and test agree.** The pooled effects barely moved from the
  optimistic dev estimates:

  | | dev | test |
  |---|---:|---:|
  | H1 | +0.034 | +0.042 |
  | H2 | +0.065 | +0.055 |
  | H3 | +0.022 | +0.020 |

  So the winner's curse that the preregistration warned about did not
  materially appear.

## 2. Every arm on the test questions

Cold latency is the median over sets of each set's per-question median,
with every reranker score computed fresh, on 12 CPU threads. Warm
latencies are not comparable across arms: later arms reuse earlier
arms' cached reranker scores. They are in `report-test.json`.

### Pooled (388 questions)

| arm | curve | found@8 | hit@1 | hit@5 | MRR | found@2k | 4k | 8k | 16k | 32k | chars p50 | chars p90 | cold p50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C5+K2E | **.773** | 361 | **281** | **360** | **.809** | **186** | **278** | **325** | **351** | 360 | 16.0k | 37.6k | 11.4 s |
| C5+K2Wp | .760 | **362** | 278 | 358 | .803 | 180 | 269 | 316 | 348 | **361** | 18.9k | 44.7k | 11.4 s |
| C5+E | .738 | 345 | 245 | 339 | .731 | 173 | 272 | 313 | 331 | 342 | 15.7k | 33.1k | 9.8 s |
| C5+L1E | .730 | 338 | 241 | 333 | .721 | 172 | 271 | 307 | 329 | 338 | 13.8k | 28.3k | 9.7 s |
| C5+Wp | .718 | 343 | 251 | 335 | .736 | 161 | 262 | 303 | 325 | 341 | 19.7k | 43.2k | 9.8 s |
| C5+K2 | .715 | 331 | 181 | 322 | .620 | 176 | 256 | 303 | 323 | 329 | 11.9k | 27.2k | 11.3 s |
| X-funes | .695 | 347 | 176 | 325 | .616 | 155 | 250 | 295 | 318 | 331 | 16.5k | 62.3k | — |
| C5+L1 | .687 | 316 | 151 | 302 | .552 | 154 | 256 | 293 | 313 | 316 | 10.6k | 20.2k | 9.7 s |
| C5 | .682 | 316 | 156 | 300 | .557 | 154 | 259 | 290 | 306 | 315 | 11.1k | 24.0k | 9.8 s |
| C5+T2 | .655 | 303 | 151 | 287 | .537 | 150 | 247 | 278 | 293 | 302 | 10.9k | 23.9k | 9.8 s |
| C4 | .626 | 294 | 136 | 278 | .506 | 148 | 232 | 258 | 284 | 292 | 12.1k | 33.4k | 9.9 s |
| C1 (official reranker baseline) | .623 | 294 | 137 | 277 | .504 | 143 | 228 | 261 | 284 | 292 | 13.5k | 34.8k | 10.4 s |
| C5+K3 | .578 | 274 | 159 | 262 | .522 | 135 | 212 | 239 | 264 | 272 | 11.5k | 25.9k | 5.8 s |
| C0 (official BM25) | .514 | 258 | 85 | 228 | .375 | 107 | 185 | 217 | 237 | 251 | 11.9k | 34.0k | 9 ms |
| A0 (the alpha's retrieval) | .456 | 230 | 85 | 203 | .345 | 89 | 158 | 192 | 217 | 229 | 11.0k | 30.7k | 6 ms |

### The unseen corpus alone (thomasmustier, 100 questions)

| arm | curve | found@8 | hit@1 | MRR | found@2k | 4k | 8k | 16k | 32k | chars p50 | chars p90 | cold p50 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C5+K2E | **.730** | 94 | 68 | .792 | 36 | 64 | **81** | **90** | 94 | 20.3k | 44.7k | 11.9 s |
| C5+E | .710 | 90 | 64 | .748 | **37** | **65** | 78 | 85 | 90 | 20.6k | 38.8k | 11.2 s |
| C5+K2Wp | .692 | **95** | **70** | **.796** | 32 | 58 | 75 | 86 | **95** | 30.8k | 53.8k | 11.9 s |
| C5+L1E | .664 | 84 | 61 | .702 | 35 | 61 | 72 | 80 | 84 | 18.0k | 33.9k | 10.9 s |
| C5+Wp | .662 | 88 | 64 | .731 | 34 | 58 | 71 | 80 | 88 | 32.2k | 60.1k | 11.2 s |
| C5+K2 | .638 | 82 | 43 | .580 | 32 | 54 | 72 | 80 | 81 | 15.4k | 32.8k | 11.9 s |
| C5+T2 | .624 | 76 | 44 | .564 | 32 | 59 | 70 | 75 | 76 | 13.0k | 23.9k | 11.2 s |
| C5 | .622 | 76 | 44 | .563 | 32 | 60 | 68 | 75 | 76 | 13.3k | 24.7k | 11.2 s |
| C5+L1 | .608 | 75 | 42 | .543 | 31 | 57 | 66 | 75 | 75 | 12.7k | 22.7k | 10.8 s |
| X-funes | .586 | 87 | 38 | .545 | 23 | 48 | 65 | 77 | 80 | 22.0k | 74.1k | — |
| C1 | .566 | 74 | 37 | .491 | 29 | 49 | 62 | 70 | 73 | 18.7k | 50.5k | 11.4 s |
| C5+K3 | .530 | 71 | 36 | .484 | 26 | 46 | 56 | 66 | 71 | 13.6k | 33.1k | 6.0 s |
| C4 | .526 | 66 | 35 | .465 | 29 | 48 | 57 | 63 | 66 | 15.0k | 48.1k | 11.2 s |
| A0 | .408 | 58 | 25 | .347 | 19 | 32 | 43 | 53 | 57 | 15.2k | 48.6k | 53 ms |
| C0 | .394 | 58 | 27 | .369 | 18 | 33 | 44 | 50 | 52 | 17.4k | 55.8k | 80 ms |

**What the unseen corpus shows:**
- **The strong conventional stack generalizes.** These are C5's
  ingredients: a hybrid pool, a prose-only filter and a cross-encoder
  rerank.
  - The official reranker baseline C1 finds 74 of 100.
  - C5 finds 76 and C5+Wp 88, against funes 1.14.0's 87.
  - Lexical retrieval (C0, A0) finds 58 of 100.
- **Wp is expensive on this corpus.** The sentence window costs much more
  text here (median 32k characters per reply, against 13k for C5),
  because the pi sessions have long prose turns.
- **Exchange framing (E) uses the budget better.** It reaches more gold at
  every budget up to 8k, with a third less text than Wp. That is why E
  beats both Wp and K2Wp on the held-out curve, even though K2Wp shows
  gold among its first 8 more often (95).
- **The best arm on the unseen corpus is C5+K2E**: claims plus exchange
  framing, curve .730. It was not a primary arm. It is a secondary arm
  (S5), and the K2E vs E difference there is not distinguished (+0.020,
  CI [−0.038, +0.080]).

## 3. Per-set results for the primary contrasts (curve, base → arm)

| set | n | H1 K2Wp vs Wp | H2 E vs C5 | H3 E vs Wp |
|---|---:|---|---|---|
| funes-memory | 120 | .535 → .632 | .478 → .540 | .535 → .540 |
| sharegpt-en | 50 | .852 → .888 | .860 → .852 | .852 → .852 |
| sharegpt-zh | 50 | .944 → .972 | .932 → .940 | .944 → .940 |
| swe-chat-zh | 50 | .872 → .868 | .828 → .920 | .872 → .920 |
| swe-chat-pt | 18 | .811 → **.744** | .789 → .822 | .811 → .822 |
| **thomasmustier (unseen)** | 100 | .662 → .692 | .622 → .710 | .662 → .710 |

**Per-set reversals.** Under the preregistered rules these are described
here; they do not override the pooled test.
- **H1 is negative on swe-chat-pt** (−0.067, n = 18) and flat on
  swe-chat-zh (−0.004). K's gain comes from funes-memory and, to a lesser
  degree, the unseen corpus. That matches dev, where K bought nothing
  measurable on sharegpt or swe-chat-pt.
- **H2 is slightly negative on sharegpt-en** (−0.008). sharegpt is near
  ceiling.
- **H3 is slightly negative on sharegpt-zh** (−0.004).
- **On the unseen corpus all three primary differences are positive.**
  There is no generalization failure on any primary hypothesis.

**McNemar counts** (questions gained and lost; descriptive):

| | found@8k gained / lost | found@8 gained / lost |
|---|---|---|
| H1 | 41 / 28 (p 0.15) | 25 / 6 (p 0.0009) |
| H2 | 29 / 6 | 29 / 0 |
| H3 | 15 / 5 (p 0.04) | 7 / 5 (p 0.77) |

K2Wp trades some questions for others at an 8k budget. At an unlimited
budget (found@8) it almost only gains.

## 4. Secondary contrasts

These are estimates with uncorrected p; they confirm nothing. The
held-out columns are exploratory.

| | contrast | pooled curve diff | 95% CI | p | dev diff | held-out diff | held-out CI |
|---|---|---:|---|---:|---:|---:|---|
| S1 | C5 vs C4 (prose-only pool) | +0.057 | [+0.030, +0.083] | <0.0001 | +0.046 | +0.096 | [+0.036, +0.160] |
| S2 | C5+Wp vs C5 (sentence window) | +0.035 | [+0.014, +0.058] | 0.002 | +0.044 | +0.040 | [−0.004, +0.088] |
| S3 | C5+K2 vs C5 (claim-expanded rerank) | +0.033 | [−0.002, +0.067] | 0.074 | +0.033 | +0.016 | [−0.050, +0.082] |
| S4 | C5+K3 vs C5 (claim store alone) | **−0.104** | [−0.149, −0.059] | <0.0001 | −0.072 | −0.092 | [−0.176, −0.010] |
| S5 | C5+K2E vs C5+E | +0.036 | [+0.005, +0.067] | 0.031 | +0.019 | +0.020 | [−0.038, +0.080] |
| S6 | C5+L1 vs C5 (exchange links) | +0.004 | [−0.017, +0.025] | 0.73 | +0.017 | −0.014 | [−0.068, +0.040] |
| S7 | C5+L1E vs C5+E | −0.007 | [−0.024, +0.009] | 0.43 | +0.001 | **−0.046** | [−0.088, −0.010] |
| S8 | C5+T2 vs C5 (supersession) | **−0.028** | [−0.056, −0.002] | 0.045 | −0.018 | +0.002 | [−0.012, +0.018] |
| S9 | C5+Wp vs C1 (strong stack vs official reranker) | +0.095 | [+0.064, +0.127] | <0.0001 | +0.112 | +0.096 | [+0.030, +0.162] |
| S10 | A0 vs C0 (the alpha vs official BM25) | **−0.058** | [−0.093, −0.022] | 0.0015 | −0.065 | +0.014 | [−0.034, +0.064] |
| S11 | C5+Wp vs X-funes | +0.022 | [−0.013, +0.057] | 0.23 | +0.026 | +0.076 | [−0.004, +0.154] |
| S12 | C5+K2Wp vs X-funes | +0.064 | [+0.027, +0.103] | 0.001 | +0.060 | +0.106 | [+0.030, +0.184] |

**Negative and null results, stated plainly:**
- **The claim store alone (K3) is clearly worse than retrieving messages
  (S4).** This holds pooled and on every set, including the unseen
  corpus. Claims help only as an index into the evidence, never as a
  replacement for it.
- **Supersession (T2) hurts (S8).** −0.028, with an interval just below
  zero. The loss is on sharegpt (en .860 → .776, zh .932 → .832), where
  replacing a "draft" with its last near-duplicate restatement removes
  the gold. It is neutral on the unseen corpus. As implemented, it
  should not be used.
- **Exchange links (L1) do nothing measurable (S6), and on the unseen
  corpus L1 hurts once E is present (S7).** S7 is −0.046 there
  (exploratory, uncorrected p 0.027), against −0.007 pooled.
  - This is the one held-out result that runs against the dev
    direction, which was +0.001, i.e. nothing.
  - Pulling linked asks, reports and rulings into the pool displaces
    better candidates on that corpus.
- **The alpha's own retrieval (A0) is worse than plain BM25 pooled
  (S10).**
  - The loss is concentrated on swe-chat-zh (.620 → .132), the CJK
    tokenization gap that dev already identified.
  - It is no different on the unseen (English) corpus: +0.014, not
    distinguished.
- **Claim-expanded reranking alone (K2) is not distinguished from C5
  (S3).** The interval only just includes zero. K2's value shows up when
  combined with framing (H1, S5), not by itself.
- **Not distinguished from funes 1.14.0 (S11).** The conventional stack
  with a sentence window, C5+Wp, is level with funes pooled. That is not
  evidence of equivalence. funes was tuned on these questions (§8), so
  S11 and S12 are reference points, not fair contests.
- **Better than funes (S12).** C5+K2Wp is ahead pooled (+0.064) and on
  the unseen corpus (+0.106, exploratory).

## 5. Test failures vs dev failures

These come from `r8/failures.py`'s diagnostics, applied to the test half
by `report/test_report.py`. A "miss" is gold not among the first 8 hits.

| | funes C5 misses (test) | funes C5 misses (dev) | unseen corpus C5 misses (test) |
|---|---:|---:|---:|
| misses | 37 / 120 | 38 / 120 | 24 / 100 |
| a hit lands in the gold's session | 25 | 30 | 19 |
| a hit lands in the gold's exchange | 10 | — | 12 |
| the gold is a terse user ruling (< 200 chars) | 14 | 11 | 6 |
| the gold is long (> 2,000 chars) | 10 | 11 | 6 |
| gold is in BM25's top 30 | 10 | — | 6 |
| the question carries a time phrase | 9 (of 15 such questions) | — (7 of 120 questions carry one) | 2 (of 9) |

**What remediates the misses** (C5 misses → C5+E misses → C5+K2Wp misses):
- funes 37 → 28 → 16;
- swe-chat-zh 6 → 1 → 2;
- the unseen corpus 24 → 10 → 5.

**The real-failure taxonomy from dev holds on the test half and on the
unseen corpus.**
- **The dominant failure is still "right conversation, wrong message".**
  Most misses retrieve the gold's session: 25 of 37 on funes, 19 of 24 on
  the unseen corpus.
- **Many misses even hit the gold's own exchange**: 12 of 24 on the
  unseen corpus. Exchange framing recovers exactly these. On the unseen
  corpus, only 1 of C5+E's 10 misses still has a hit in the gold's
  exchange.
- **Terse rulings and very long gold messages** remain the next
  categories, as on dev.
- **Cross-lingual misses** (script mismatch) remain rare: 2 of 6
  swe-chat-zh misses.
- **Time phrases** are more common on the test funes half (15/120) than
  on dev (7/120), but still far rarer than in IVIK's synthetic worlds.
- **Never seen:** namesake, conflict and false-premise questions do not
  occur in recall-eval, as on dev.
- **Not recomputed on test:** near-duplicate drafts in the hits, the
  tool-output share of the candidates, and incomplete gold lists (dev §4).

## 6. Cost and latency

**Held-out ingestion** (question-independent, before the freeze):

| | thomasmustier |
|---|---|
| messages | 161,048 |
| exchanges / extraction windows | 5,137 / 6,874 |
| tokens in / out | 23.8M / 4.5M |
| GPU (extraction) | **21.6 h** (projected 19.5 h: +11%) |
| GPU per exchange | 15.1 s (funes dev: 13 s) |
| claims | 40,113 (22 dropped for invalid citations; 5 parse errors, 5 truncated) |
| yielded to other coder clients | 220 s |
| message dense index (CPU, 12 threads) | 48 min wall, 124 MB |
| claim dense index | 4.8 min wall, 31 MB |

**Extraction over all six corpora** used 55.2 GPU-hours and produced
102,438 claims.

**Query latency** (cold, 12 CPU threads, median of set medians):
- **The cross-encoder rerank dominates.** About 9.8 s for C5 and its
  framings, about 10.4 s for C1, about 11.4 s with claim-prefixed
  reranking (K2: +1.5 s), and 5.8 s for K3.
- **Lexical arms** (C0, A0) take under 0.1 s.
- **Framing (E, Wp) adds nothing measurable at query time.** It is a
  lookup on precomputed structure.

**Context.** For the arms that reach most gold, the median reply is
11–20k characters:
- E costs about 4.6k more characters than C5 (median), Wp about 8.6k
  more.
- On the unseen corpus Wp's median is 32k, against E's 21k.

**Amortization on the unseen corpus.**
- **K.** 21.6 GPU-hours bought +7 questions of gold among the first 8
  (88 → 95, Wp framing), but only +4 at 8k (71 → 75). At matched budgets
  that difference is not distinguished.
- **E.** Exchange framing bought +14 questions at found@8 (76 → 90) and
  +10 at 8k, with no GPU and no query-time cost.

## 7. Conclusions for the technical report and IVIK V0

**Supported by the held-out test, and holding on the unseen corpus:**
1. **Show the evidence's exchange, not just the hit (E).** It is the
   largest, cheapest and most general improvement:
   - over the strong conventional stack (H2);
   - over the standard sentence-window remedy at matched budgets (H3);
   - and it is larger on the unseen corpus than on the shared corpora.

   IVIK's evidence unit should be the exchange: the ask, the agent's
   report and the user's next turn.
2. **A strong conventional retriever is the floor:**
   - a hybrid BM25 and dense pool;
   - a prose-only candidate filter (S1: +0.057, +0.096 on the unseen
     corpus);
   - cross-encoder reranking (S9 against the official reranker baseline).

   The alpha's lexical retrieval (A0) is far below it, and is broken on
   CJK (S10).
3. **Knowledge acquisition (K2) adds a real but smaller and costlier
   gain** (H1).
   - It is corpus-dependent: large on funes-memory, not distinguished on
     the unseen corpus alone at n = 100, and slightly negative on
     swe-chat.
   - Use claims as an index into messages (K2), never as the answer store
     (S4: K3 is clearly worse everywhere).
   - It costs about 13–15 GPU-seconds per exchange at ingestion and about
     1.5 s per query.

**Not supported, or contrary:**
- Supersession by near-duplicate replacement (T2): negative.
- Exchange links (L1): no gain, and on the unseen corpus a loss when
  combined with E (exploratory).

**What this experiment cannot say:**
- **IVIK's epistemic contract.** Status, conflicts, supersession of
  beliefs and verification were not tested; recall-eval has no such
  questions.
- **Other extractors.** The K result is for one extractor and prompt
  only: Qwen4-35B-A3B Q4 with `r8-acquire-v1`.
- **funes.** The funes comparisons are not blind; funes was tuned on
  these questions.
- **Recall is understated.** Gold lists may be incomplete, which
  understates every arm, and especially arms that surface restatements.
- **Equivalence.** Non-significant differences above (S3, S6, S7 pooled,
  S11, and H1 on the unseen corpus alone) are "not distinguished", not
  "no effect".

## Files

**In this repository:**
- `runs/test/confirm-test.json`: the preregistered analysis output.
- `runs/test/report-test.json` and `runs/test/report-test.txt`: the
  descriptive tables, held-out contrasts and failure diagnostics.
- `runs/test/test-run.log`: the run log, including the freeze check.
- `runs/test/hits.tar.gz`: per-arm hits, summaries and official score
  files.

**Under `~/.local/share/ivik-research/008/`:**
- `runs/test/`: the full test-run outputs.
- `analysis/`: the analysis outputs.
