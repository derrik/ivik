# Experiment 003 — Active Recall: executive summary

**Question.** Does letting a frontier model (`claude-sonnet-4-6`, temperature
0) direct its own SQLite FTS searches (up to 3 per question) beat one automatic
SQLite FTS retrieval?

**Design.** Preregistered paired pilot on 5 entropy-seeded V3 worlds × 29
questions. Both arms saw byte-identical worlds, questions and answer keys, and
their frozen configurations differ only in `retrieval_mode`. Arm order
alternated across worlds. 290 records, no retries, no exclusions. All runs
replay offline with `MATCH yes`. Spend was $0.77 of the $10 ceiling, with no
budget exhaustion. Because explicit seeds were needed to pair the arms, the
runs are labelled development data.

**Fix made first.** The iterative prompt told the model it could make *one*
search while the runner allowed three. It now states the budget and the
searches remaining (commit `1139f44`, with regression tests).

| | Passive (A) | Active (B) | B − A |
|---|---|---|---|
| Factual accuracy (120 answerable) | 64.2% | 71.7% | +7.5 pts (14 rescued / 5 lost, McNemar p = 0.064; 4/5 worlds) |
| Abstention accuracy (25) | 100% | 100% | 0 |
| Evidence recall | 72.4% | 91.8% | +19.4 pts (5/5 worlds) |
| Complete-path recall | 64.2% | 80.8% | +16.7 pts (5/5 worlds) |
| Evidence precision | 31.8% | 32.3% | ≈ 0 |
| Calls / question | 1.0 | 2.9 | 2.9× |
| Cost / question | $0.0011 | $0.0042 | 3.8× |
| Mean latency | 0.80 s | 2.54 s | 3.2× |

**Findings.**

1. **Active recall retrieves much more of the evidence.** On direct and
   paraphrase questions it reaches 100% complete-path recall (Arm A: 72% and
   36%), and direct accuracy rises from 72% to 100%.
2. **Multihop got worse (20% → 8%), contrary to the hypothesis.** The cause is
   the tool, not reasoning. `sqlite-fts` search is an exact-phrase match the
   model is not told about. Every query of 3+ words matched nothing (118/118),
   and no 1-word query did (0/59). The model spent its budget on keyword
   phrases such as "Shotri controlling faction". In 8 records it then asked
   for a fourth search, which made the reply malformed.
3. **There is a format cost.** 11 paraphrase answers were the right
   settlement plus a qualifier ("Lekreith on the planet Ropoux"). The strict
   atomic contract correctly scores these wrong. Crediting them (a sensitivity
   check only, not the contract) would put Arm B at 80.8%.
4. **No answer in either arm was correct without the complete evidence path,
   and there were no hallucinations.** Accuracy is bounded by retrieval, as in
   Experiment 002, and Arm A reproduces Experiment 002's numbers closely on
   new worlds.
5. **Marginal value:** about +3.3 accuracy points per extra call, or about $0.05
   and 28 s per extra correct answer.

**Verdict.** Directionally positive but not conclusive at this sample size.
The gain is real for single-hop lookups that the fixed retriever's heuristics
miss. On multihop questions the result reflects the exact-phrase search
interface, not active recall as such.

**Next.** (1) Repeat Arm B with only the search semantics documented or made
bag-of-terms. (2) Test a hybrid that seeds the conversation with passive
retrieval and then allows active searches. (3) Sweep the search budget.
(4) Scale to 20 worlds × 3 trials.

Full report: `REPORT.md`. Data: `paired-comparison.json`, `runs/`.
