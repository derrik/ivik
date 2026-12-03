# Experiment 004B — frontier tournament: report

Status: **executed, 2026-12-03.** All 15 preregistered runs (5 worlds × 3
frozen configurations) completed with no skips, retries or budget stops.
Spend **$5.2136** of the $10 ceiling (preflight $0.000285 + runs $5.213364).
Design and hypotheses: `PREREGISTRATION.md` (committed `4307192` before any
live evaluation call).

## Validity checks (`verification.json`, `replay-archived.txt`)

| Check | Result |
|---|---|
| Offline replay of every run, from the archived copy in `runs/` | 15 / 15 `MATCH yes` |
| Worlds match the preregistered seeds and hashes; archived world files identical across configurations | yes, all 5 worlds |
| Identical (world, question) sets across all arms | yes, 145 per arm |
| Every run's config sha256 equals the frozen file; source hashes equal the freeze | yes |
| Single code revision; Landlock broker established, fail-closed | yes |
| Only model that answered | `claude-sonnet-4-6` |
| Metrics recomputed from the archived worlds equal those recorded | yes |
| Budget exhaustion, timeouts, provider errors, retrieval errors | none |
| MiniLM model manifest unchanged across execution | yes |
| Credential in any log | none (driver check) |

### Deviations and disclosures

1. **Arm count misstated.** The preregistration says "Arms (9)" and "1,305
   in total"; its own table and the frozen configurations define **10** arms
   (6 one-shot + 1 iterative-literal + 3 iterative-accurate), so 1,450
   records. The frozen configurations ran unchanged; only the count was wrong.
2. **Analysis script timing.** `scripts/analyze.py` implements the
   preregistered contrasts but was written during execution. I tested it
   against the first finished run (world 1, `iter-accurate`) and saw that
   run's per-arm accuracy before the other runs ended. Nothing about the
   design, configurations or contrasts changed afterwards. Two robustness
   fixes (tolerating missing worlds and arms) came from that test. The planned
   contrast 5 (best one-shot retrieval vs full corpus) was added to the script
   after all runs had finished. Dense-minilm, the best one-shot retrieval arm
   by factual accuracy, was the arm compared.
3. **Five worlds.** World-cluster bootstrap intervals over 5 worlds are
   coarse and optimistic. Where all five per-world differences are identical,
   the interval collapses to a point. Exact McNemar tests on paired questions
   are the primary inferential tool.

## Results (145 records per arm; 120 answerable, 25 unanswerable)

Strict scoring contract: an answer must be a single JSON object. Any prose
around it makes the response `malformed` and counts as wrong.

| Arm | Factual (120) | Abstention (25) | Overall (145) | Path recall | Malformed | $/question | Mean latency |
|---|---|---|---|---|---|---|---|
| one-shot fts (exact phrase) | 67.5% | 100% | 73.1% | 68.3% | 4 | $0.0011 | 0.83 s |
| one-shot full corpus | 83.3% | **0%** | 69.0% | n/a | **45** | $0.0138 | 1.32 s |
| one-shot bm25 | 74.2% | 88% | 76.6% | 70.8% | 7 | $0.0012 | 0.83 s |
| one-shot dense-hash | 82.5% | 80% | 82.1% | 82.5% | 15 | $0.0012 | 0.93 s |
| one-shot **dense-minilm** | 85.8% | 100% | **88.3%** | 84.2% | 10 | $0.0012 | 0.88 s |
| one-shot hybrid-minilm | 81.7% | 88% | 82.8% | 79.2% | 4 | $0.0011 | 0.84 s |
| iterative fts, literal | 78.3% | 96% | 81.4% | 81.7% | 5 | $0.0042 | 2.50 s |
| iterative fts, **accurate** | **93.3%** | 96% | **93.8%** | 95.0% | 1 | $0.0044 | 2.18 s |
| iterative bm25, accurate | 85.0% | **36%** | 76.6% | 100% | 13 | $0.0038 | 2.04 s |
| iterative dense-minilm, accurate | 92.5% | **24%** | 80.7% | 96.7% | 10 | $0.0039 | 2.13 s |

Factual accuracy by category, correct / n (pooled over 5 worlds):

| Arm | direct | paraphrase | reverse | correction | multihop | unanswerable |
|---|---|---|---|---|---|---|
| one-shot fts | 18/25 | 13/25 | 24/25 | 20/20 | 6/25 | 25/25 |
| one-shot full corpus | 25/25 | 25/25 | 25/25 | 20/20 | 5/25 | 0/25 |
| one-shot bm25 | 20/25 | 20/25 | 25/25 | 20/20 | 4/25 | 22/25 |
| one-shot dense-hash | 25/25 | 24/25 | 25/25 | 19/20 | 6/25 | 20/25 |
| one-shot dense-minilm | 25/25 | 25/25 | 25/25 | 20/20 | 8/25 | 25/25 |
| one-shot hybrid-minilm | 25/25 | 25/25 | 25/25 | 20/20 | 3/25 | 22/25 |
| iterative fts, literal | 25/25 | 18/25 | 25/25 | 20/20 | 6/25 | 24/25 |
| iterative fts, accurate | 25/25 | 20/25 | 25/25 | 20/20 | **22/25** | 24/25 |
| iterative bm25, accurate | 22/25 | 21/25 | 25/25 | 16/20 | 18/25 | 9/25 |
| iterative dense-minilm, accurate | 25/25 | 22/25 | 25/25 | 15/20 | **24/25** | 6/25 |

Malformed-format diagnostic (does **not** change any score above): crediting
the trailing JSON object of a malformed response would give the full corpus
120/120 factual and 16/25 abstention (overall 93.8%). The same credit gives
iterative dense-minilm 112/120 and 10/25, and iterative bm25 103/120 and
14/25. Every other arm moves by at most two questions.

## Planned paired contrasts

McNemar is exact and two-sided on answerable questions. "+a/−b" means the
first arm alone was right on a questions and the second alone on b. CI is
the world-bootstrap 95% interval of the factual difference.

| # | Contrast (first − second) | Factual Δ | +a/−b | p | CI | Overall Δ (p) |
|---|---|---|---|---|---|---|
| 1 | fts iterative: accurate − literal | **+15.0** | 20/2 | 0.0001 | [+10.8, +18.3] | +12.4 (0.0003) |
| 2 | fts: iterative literal − one-shot | +10.8 | 21/8 | 0.024 | [+5.0, +16.7] | +8.3 (0.043) |
| 3 | bm25 − fts, one-shot | +6.7 | 18/10 | 0.18 | [+0.8, +12.5] | +3.4 (0.47) |
| 3 | dense-hash − fts, one-shot | +15.0 | 23/5 | 0.0009 | [+10.8, +20.0] | +9.0 (0.035) |
| 3 | dense-minilm − fts, one-shot | **+18.3** | 23/1 | <0.0001 | [+13.3, +25.8] | +15.2 (<0.0001) |
| 3 | hybrid-minilm − fts, one-shot | +14.2 | 22/5 | 0.0015 | [+8.3, +20.0] | +9.7 (0.016) |
| 4 | dense-minilm − bm25, one-shot | +11.7 | 15/1 | 0.0005 | [+8.3, +15.0] | +11.7 (0.0001) |
| 4 | dense-minilm − dense-hash, one-shot | +3.3 | 7/3 | 0.34 | [+0.8, +5.8] | +6.2 (0.035) |
| 4 | hybrid-minilm − dense-minilm, one-shot | −4.2 | 0/5 | 0.063 | [−7.5, −0.8] | −5.5 (0.008) |
| 5 | dense-minilm − full corpus, one-shot | +2.5 | 7/4 | 0.55 | [−3.3, +8.3] | +19.3 (<0.0001) |
| 6 | bm25: iterative − one-shot | +10.8 | 22/9 | 0.029 | [+2.5, +19.2] | 0.0 (1.0) |
| 6 | dense-minilm: iterative − one-shot | +6.7 | 17/9 | 0.17 | [+2.5, +10.8] | −7.6 (0.14) |
| 6 | bm25 − fts, iterative accurate | −8.3 | 6/16 | 0.053 | [−17.5, +0.8] | −17.2 (<0.0001) |
| 6 | dense-minilm − fts, iterative accurate | −0.8 | 5/6 | 1.0 | [−5.0, +4.2] | −13.1 (0.0005) |

Contrast 7 (path completeness × correctness, answerable questions): across
the nine retrieval arms, answers with a complete evidence path were correct
in 879 of 910 cases (96.6%). Answers with an incomplete path were correct in
10 of 170 cases (5.9%). The 31 wrong answers despite a complete path come
mostly from the iterative ranked arms: bm25 18, dense-minilm 5. Those
failures are malformed output or reading errors, not missing evidence.

## Hypotheses

| | Verdict |
|---|---|
| **H1** ranked one-shot > exact-phrase one-shot, via direct and paraphrase | **Supported** for dense-hash, dense-minilm and hybrid-minilm (p ≤ 0.0015). For bm25 only directional (+6.7, p = 0.18). The gains are where predicted: paraphrase 13→25/25 and direct 18→25/25 for dense-minilm. |
| **H2** dense-minilm ≥ bm25 one-shot | **Supported:** +11.7 factual (p = 0.0005), +13.3 path recall. Over the stdlib dense-hash it gains only +3.3 factual (n.s.) but +6.2 overall (p = 0.035), mostly through abstention (25/25 vs 20/25). |
| **H3** full corpus most accurate; retrieval narrows the gap | **Not supported as stated.** Under the strict contract the full corpus scores below dense-minilm (83.3% vs 85.8% factual, n.s.) and is the *worst* arm overall (69.0%). It wraps its answers in prose: 45 of 145 responses. The format diagnostic credits it with 120/120 factual, so the full corpus is the best *reader* but the least compliant *responder*. |
| **H4** accurate exact-phrase semantics help iterative fts, especially multihop | **Strongly supported.** +15.0 factual (20 rescued, 2 lost, p = 0.0001); multihop 6→22/25. This one sentence of prompt made exact-phrase iterative the best arm of the tournament. |
| **H5** iterative ranked search improves multihop | **Supported** for multihop: bm25 4→18/25, dense-minilm 8→24/25. But overall accuracy did not rise, because abstention collapsed (see finding 3). |
| **H6** complete paths predict correctness | **Supported:** 96.6% vs 5.9% (contrast 7). |

## Findings

1. **What iterative search offered in Experiment 003 was hidden by a
   misdescribed tool.** Experiment 003's iterative effect reproduces at
   +10.8 factual points (78.3% vs 67.5%, p = 0.024; Experiment 003: +7.5,
   p = 0.064). Adding one sentence that says how exact-phrase search matches
   lines adds another +15.0: 93.3% factual, 93.8% overall, the best of all
   ten arms. Its multihop accuracy rises from 6/25 to 22/25. The mechanism
   is not established. Queries were already short in literal mode (mean 2.4
   words vs 1.95 with the description). With the description, queries of
   four or more words fell from 55 to 14, and records containing a search
   that matched nothing fell from 84 to 62.
2. **The best cheap option is one-shot dense retrieval.** One-shot
   dense-minilm reaches 85.8% factual and 88.3% overall for $0.0012 and
   0.9 s per question. That is a quarter of the iterative cost and a twelfth
   of the full-corpus cost. It is on both the accuracy–cost and the
   accuracy–latency Pareto fronts. Most of its advantage over exact phrase
   comes from paraphrase and direct questions, which exact-phrase search
   misses unless the wording matches the corpus.
3. **Iterative search over ranked retrievers trades abstention for
   multihop.** Ranked retrievers always return eight lines, so the model
   never sees "no match". With three searches it finds lines that look
   related and answers anyway. Correct abstention fell to 9/25 (bm25) and
   6/25 (dense-minilm), against 22/25 and 25/25 one-shot. For iterative
   dense-minilm, 11 of its 19 failures on unanswerable questions are direct
   wrong answers. The rest are malformed responses. In this tournament an
   empty result is a useful signal for questions with no answer, and
   exact-phrase search keeps it while ranked search removes it.
4. **Hybrid fusion does not help the reader.** Hybrid-minilm trails plain
   dense-minilm by 4.2 factual points (0 rescued, 5 lost) and is the worst
   one-shot ranked arm on multihop (3/25). This matches 004A's finding that
   RRF fusion loses deep and multihop recall.
5. **Long context makes the model chatty.** The full corpus prompt (about
   4,500 input tokens) produced prose before the JSON in 31% of responses.
   Short retrieval contexts (about 300 tokens) produced it in 3–10%. A
   tolerant parser would change the full-corpus conclusion, but this is a
   change to the scoring contract and must be preregistered before use, not
   adopted after seeing these results.
6. **Multihop stays hard for every one-shot arm, including the full corpus
   under strict scoring** (3–8 of 25). The full corpus's 5/25 is almost
   entirely a formatting failure, since the diagnostic credits it with all of
   them. For the retrieval arms the cause is missing hops, as in 004A.

## Cost and latency (accuracy–efficiency)

| Pareto front (factual accuracy) | vs cost | vs latency |
|---|---|---|
| one-shot fts, hybrid-minilm, dense-minilm | yes | yes |
| iterative fts accurate, iterative dense-minilm | yes | yes |
| one-shot bm25 | no | yes |
| full corpus, dense-hash, iterative fts literal, iterative bm25 | no | no |

The fronts use factual accuracy, as preregistered. On overall accuracy,
iterative dense-minilm is dominated by one-shot dense-minilm, which is more
accurate (88.3% vs 80.7%) and three times cheaper.

## Recommendation

- **Highest accuracy:** iterative exact-phrase search with accurate
  semantics. It scored 93.8% overall at $0.0044 and 2.2 s per question.
- **Cheapest strong default:** one-shot dense-minilm at depth 8. It scored
  88.3% overall at $0.0012 and 0.9 s per question.
- **Don't use iterative ranked search as tested.** It needs an abstention
  mechanism first, such as a score threshold, an explicit "nothing relevant"
  signal, or a final check of the answer against the evidence. Without one
  it answers questions that have no answer.
- **Candidates for Experiment 005, each to be preregistered:**
  - iterative ranked search with a score threshold, so a search can return
    no lines;
  - the accurate-semantics prompt for one-shot readers;
  - a separately preregistered tolerant answer parser for long contexts.

## Limitations

- Five development-role worlds with fixed-template questions; one model
  (`claude-sonnet-4-6`); temperature 0; one trial.
- The iterative ranked arms were run only with the accurate description, so
  ranked search and its description are not separated for them.
- Retrieval depth was fixed at 8. A larger depth might raise one-shot
  multihop accuracy, which 004A found reaches 0.49–0.55 path recall at
  depth 16.
- Latencies are wall-clock through the public API from one machine at one
  time of day. Dense-minilm retrieval ran on CPU (fp32).
- Bootstrap intervals over five worlds are coarse (see deviation 3).

## Files

- `PREREGISTRATION.md`, `config-{one-shot,iter-literal,iter-accurate}.json`,
  `seeds.json`, `preflight.json`: committed before execution.
- `execution.log`, `execution.jsonl`: the driver's record of every run.
- `runs/fr-0001…fr-0015`: complete run directories (worlds, responses,
  records, results). `dataset-manifest.json` lists them.
- `verification.json`, `comparison.json`, `traces.json`: analysis outputs.
  `replay-archived.txt` holds the offline replays.
- `integrity-manifest.json`: sha256 of every file in this directory.
- `scripts/`: preregister, execute, analyze, archive.
