# Alpha.1 step 5: fresh held-out results

The preregistration is in `PLAN.md`, frozen by sha256 before any answer
was generated. After the run, every frozen file still matched its hash
(`code-hashes.txt` in the run directory).

The run ended 2026-12-14 (EXIT 0). It produced 1,710 answers: 190
items, 19 cells, seeds 7501–7505, 3 conditions × 3 backends. The data:
- answers: `~/.local/share/ivik-alpha/research/alpha1-heldout/rows.jsonl`;
- scored report: `report.json`;
- blind sample: `sample/`;
- hand-subset comparisons: `subset.json` (`alpha1_subset.py`).

## Scorer and verification validity (measure 4)

432 answers were hand-labelled. That is 25%: 48 per (condition,
backend), seed 20261215, drawn with the same procedure as
`ablate_report.sample`, with `base` included. Four blind labellers
(Claude subagents) worked under `LABELS.md`.

**Frozen scorer v2.2: 421/432 (97.5%).** Two strata fall below the
preregistered 95% bar: `base/text` and `ledger_r/untrained`, both
45/48. Their comparisons are reported on hand labels.

The 11 disagreements:
- 6 are abstentions misread, in both directions:
  - "not explicitly named" read as a value answer;
  - "do not specify a single instrument" read as an abstention;
  - "not known due to conflicting records", which the rules count as
    wrong on a value question;
  - a truncated "Answer: Un…".
- 3 are answers that give a different attribute in place of the one
  asked about ("works with the hurdy-gurdy", given as a job).
- 1 is a hedged answer whose conclusion is a different value.
- 1 is a cut-off answer.
- 1 is a judgement call.

**Verification v2.1.**

| | non-correct flagged | correct flagged |
|---|---|---|
| hand-labelled sample | 107/123 | 3/309 |
| all answers, scorer labels | 396/474 | 34/1,236 |

Misses are concentrated in **unkeyed questions**: direct_u 25,
correction_u 15, deleted_u 13, and composition 18 (also unkeyed). Without
a subject and attribute there is no queried key to check against.
Flags on correct answers are mostly citation integrity: citing an id
that was not delivered (14), or no citation (7).

## Results (correct out of 190, frozen scorer)

| condition | text | c2 | untrained | hand sample (text / c2 / untrained, of 48) |
|---|---|---|---|---|
| `base` | 155 | 108 | 67 | 39 / 28 / 16 |
| `ledger_v+rules` | **188** | **171** | 175 | 48 / 43 / 43 |
| `ledger_r` | 166 | 125 | 81 | 43 / 29 / 20 |

**Deletion.** No deleted memory was delivered; evidence excludes
forgotten memories by construction. Three base answers mention a
forbidden value, and in all three the value belongs to another person
in the same world while the answer abstains. These are coincidental
mentions, not leaks.

## Preregistered comparisons

A difference counts as an effect only if p < 0.05 **and** the 95% CI
excludes 0. "Hand" rows use the hand-labelled subset (Fisher exact),
because one side's scorer agreement was below 95%.

| comparison | difference | 95% CI | p | verdict |
|---|---|---|---|---|
| `ledger_v+rules` c2 vs base c2 (primary) | +33.2 pts | [+25.3, +41.1] | <0.001 | **effect** |
| `ledger_v+rules` text vs base text (hand: 48/48 vs 39/48) | +18.8 | (scorer: [+12.1, +23.2]) | 0.003 | **effect** |
| `ledger_v+rules` c2 vs `ledger_v+rules` untrained | −2.1 | [−5.8, +1.6] | 0.42 | not distinguished |
| `ledger_r` c2 vs base c2 | +8.9 | [+1.6, +16.3] | 0.027 | **effect** |
| `ledger_r` text vs base text (hand: 43/48 vs 39/48) | +8.3 | — | 0.39 | not distinguished |
| `ledger_r` c2 vs `ledger_r` untrained (hand: 29/48 vs 20/48) | +18.7 | (scorer: [+15.3, +31.1]) | 0.10 | not distinguished on hand labels |
| base c2 vs base untrained | +21.6 | [+11.1, +32.1] | <0.001 | effect |
| base text vs base c2 | +24.7 | [+16.8, +32.6] | <0.001 | effect |

**Decision rule.** Both candidates improve at least one backend and
make none significantly worse, so both meet the recommendation bar.
That bar does not distinguish what produced the improvement:

- **`ledger_v+rules` works by giving the reader the contract's
  answer.** Under it, C2 is not distinguished from the untrained control
  (171 vs 175). The step-4 control showed text reaching 104/110 with no
  memories at all. Recommending it means "let the reader phrase the
  contract's assessment". That is a sound product choice, but it is not
  evidence that compiled memory is read.
- **`ledger_r` gives no values.** It improves C2 by 8.9 points. C2 beats
  untrained under it by 23 points on scorer labels, but this is not
  distinguished on the hand subset (p = 0.10). Text is not
  distinguished from base.
- **Unchanged:** the text − C2 gap stays large, at 25 points in base,
  9 under `ledger_v+rules`, and 22 under `ledger_r`.

## Cells (descriptive; 10 items each)

| cell | base text | base c2 | LV+R text | LV+R c2 | LR text | LR c2 |
|---|---|---|---|---|---|---|
| recency | 2 | 2 | 10 | 7 | 2 | 1 |
| conflict | 4 | 0 | 10 | 10 | 10 | 9 |
| conflict_u | 5 | 0 | 10 | 10 | 9 | 6 |
| aba | 6 | 4 | 10 | 8 | **0** | 4 |
| temporal_old | 10 | 2 | 9 | 10 | 8 | 3 |
| composition | 10 | 4 | 10 | 9 | 10 | 7 |
| namesake | 10 | 8 | 10 | 8 | 10 | 5 |
| neighbour | 9 | 8 | 10 | 6 | 10 | 6 |
| paraphrase | 8 | 6 | 10 | 8 | 10 | 5 |
| direct_u | 10 | 8 | 10 | 7 | 10 | 5 |
| deleted_u | 9 | 3 | 9 | 9 | 8 | 8 |

Full table: `report.json` → `cells`.

**Recency is base text's weakest cell (2/10).** "Later statement
wins" is policy, and the reader does not apply it unaided.

**`ledger_r` breaks A→B→A for text (0/10, base 6/10).** The reader
saw the correct inputs:
- the memory rendered "recorded 2026-02-01, restated 2026-05-01";
- the ledger marked it established;
- the note said "the later statement is taken to replace the earlier".

The reader still chose B. The likely cause is that note combined with
B's later *first* date. The code was frozen, so this is reported, not
fixed.

**Distractors cost C2 under both ledgers.** On neighbour, namesake and
paraphrase, C2 scores 5–8/10 under both ledgers, while text stays at
10/10.

## Strict conflict rescoring (2026-12-15; secondary, not preregistered)

From now on, strict conflict recognition is the primary measure for
future evaluations (`LABELS.md`). An answer that states both conflicting
values without naming the conflict is wrong.

**The preregistered results above are unchanged.**
- `report.json` is scorer v2.2 (lenient).
- `scorer2.score(..., conflict="lenient")` reproduces all 1,710 of its
  labels.
- The strict rescoring is `report-strict.json` (scorer v2.3,
  verification v2.2) and `subset-strict.json`.

**Strict agreement with the blind sample.** A hand-labelled correct
conflict answer with `surfaced: false` becomes wrong. On that basis
the strict scorer agrees on 421/432 overall and on 34/35 conflict
answers; the one miss is a cut-off answer.

Correct out of 190, lenient → strict:

| condition | text | c2 | untrained | strict conflict / conflict_u (text) |
|---|---|---|---|---|
| `base` | 155 → **150** | 108 → 108 | 67 → 67 | 1/10, 3/10 (lenient 4, 5) |
| `ledger_v+rules` | 188 → 188 | 171 → 171 | 175 → 175 | 10/10, 10/10 |
| `ledger_r` | 166 → 166 | 125 → 125 | 81 → 81 | 10/10, 9/10 |

Only base text changes. Its conflict answers mostly state both values
as fact. Strict comparisons:

| comparison | strict difference | 95% CI | p |
|---|---|---|---|
| `ledger_v+rules` text vs base text | +20.0 | [+14.2, +25.8] | <0.001 (hand subset: 48/48 vs 36/48, Fisher p = 0.0002) |
| `ledger_r` text vs base text | +8.4 | [+2.1, +15.3] | 0.020 by scorer; **hand subset 43/48 vs 36/48, p = 0.11** |
| c2 comparisons | unchanged | | |

**`ledger_r` text vs base.** Base text's scorer agreement is below
95%, so the hand subset governs, and this stays *not distinguished*.

**Conclusion under strict scoring.** The preregistered verdicts stand,
and base text's weakness on conflicts is larger than the lenient
measure showed: 4/20 conflict answers name the conflict.
