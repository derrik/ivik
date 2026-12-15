# IVIK Alpha: research results (step 4)

Fictional-memory probes for the alpha's three readers, run against the
preregistered plan in
[`research/probes-heldout/PLAN.md`](../research/probes-heldout/PLAN.md).
Raw rows are in `research/probes-heldout/results.jsonl.gz` and the
analysis output is in `summary.json`, both produced by
`research/analyze.py`. Every claim here is limited to **these fictional
probes**: 110 items, 5 held-out worlds, one 4B reader, CPU and greedy
decoding.

> **Erratum (2026-12-14, Alpha.1).** The scorer audit below was
> incomplete. I audited only text labels that were not correct, and
> missed the opposite error: the frozen scorer counts an answer correct
> whenever the gold value appears and the first sentence does not
> abstain, even when the answer concludes something else ("works as a
> herbalist … the correction stating rope maker is overridden"). Its
> "102/110" for text is wrong.
>
> All 330 archived answers have since been hand-labelled, blind to
> backend (`research/probes-heldout/RESCORE.md`).
>
> | | text | c2 | untrained |
> |---|---|---|---|
> | Frozen scorer (tables below) | 94 | 59 | 41 |
> | Hand labels | **95** | **60** | **44** |
>
> - **C2 − text:** −31.8 points [−41.8, −21.8] under both scorings.
> - **C2 − untrained:** +14.5 [+0.9, +27.3] by hand, against +16.4
>   frozen.
> - **The scorer's errors largely cancelled in the totals.** That
>   cancellation is a coincidence.
> - **Per-cell figures for text change materially.** Correction is
>   7/10, not 10; recency 6/10, not 9; conflict 5/10, not 6;
>   temporal_old 10/10, not 5.
> - **The tables below are kept as the frozen scorer produced them.**

> **Alpha.1 follow-up.** Reader ablations and a preregistered fresh
> held-out suite (190 items, 19 cells, scorer v2.2 validated on 432
> blind hand labels at 97.5%). See `research/probes-heldout/ABLATE.md`
> and `research/probes-alpha1/RESULTS.md`. The frozen results below
> are unchanged.

## What was run

- **Run.** 2026-12-13 23:55 to 2026-12-14 00:50 PST on weaver, 4 threads, no GPU.
- **Items.** 11 cells × 2 items × 5 seeds (7401–7405).
- **Per item.** One evidence pass and one selection of at most 6
  memories. The `text`, `c2` and `untrained` readers then answered on
  the identical selection.
- **Frozen files.** All nine digests in PLAN.md were re-checked after
  the run and matched.
- **Completeness.** 110 of 110 rows, no errors.

## Primary results (frozen scorer)

| Reader | Correct | Wrong | Abstained |
|---|---|---|---|
| text | 94 (85.5%) | 7 | 9 |
| c2 (006.7 compiler) | 59 (53.6%) | 45 | 6 |
| untrained (rank-0 control) | 41 (37.3%) | 20 | 49 |

Paired comparisons (95% bootstrap interval over items, exact McNemar):

| Comparison | Difference | 95% CI | Discordant pairs | p |
|---|---|---|---|---|
| c2 − text | −31.8 pts | [−41.8, −21.8] | 4 vs 39 | < 0.001 |
| c2 − untrained | +16.4 pts | [+3.6, +29.1] | 35 vs 17 | 0.018 |
| text − untrained | +48.2 pts | [+37.3, +58.2] | 57 vs 4 | < 0.001 |

On these probes the text reader is clearly more accurate than C2. C2
is clearly better than the untrained per-memory KV control, so the
compiler is doing real work, but it does not reach the text path.

### Per cell (correct out of 10)

| Cell | text | c2 | untrained |
|---|---|---|---|
| direct | 9 | 9 | 1 |
| composition | 10 | 6 | 1 |
| temporal_new | 7 | 8 | 0 |
| temporal_old | 5 | 2 | 0 |
| correction | 10 | 6 | 0 |
| recency | 9 | 3 | 0 |
| conflict | 6 | **0** | 5 |
| hedged | 9 | 2 | 8 |
| false_premise | 10 | 10 | 10 |
| absent | 10 | 10 | 10 |
| deleted | 9 | 3 | 6 |

These are descriptive only, with 10 items per cell.

C2 matches text on plain facts (direct, temporal_new, absent). It
loses most where the answer depends on an epistemic qualifier in the
rendered memory:

- **Conflict:** 0/10. C2 always picks one of the two values.
- **Hedged:** 2/10. C2 drops the "perhaps".
- **Recency and correction:** 3/10 and 6/10.

This fits 006.7. The compiler was trained to carry a fact's value,
not its status. Each memory is compiled alone, so it also cannot see
the other memory it conflicts with or supersedes.

## Scorer audit (secondary, not preregistered)

I read every non-correct text answer and samples of every other label.

- **8 of the 9 text "abstained" labels are wrong.** All are temporal
  items. An answer such as "Kavas Miros moved to Pellow in 2020, and
  there is **no information** about a change of residence after that
  date. Therefore … lives in Pellow." gives the right value, but its
  first sentence matches the abstention pattern.
- **With those 8 relabelled:**
  - text is 102/110 (92.7%);
  - c2 − text is −39.1 pts (95% CI [−48.2, −30.0]; 0 vs 43 discordant).
- **The direction of the primary result is unchanged.** The primary
  numbers above stay as the frozen scorer produced them.
- **The other backends are not affected.** Every untrained answer
  labelled "abstained" that names the value opens with "I do not
  know", so those are genuine abstentions. No C2 abstention named the
  gold value.
- **False-premise scoring is lenient by design.** An answer like "I do
  not know why X moved to C" counts as correct because it does not
  endorse the premise. That is why all three readers score 10/10.
  Explicitly correcting the premise would be a stricter measure, and
  the alpha did not measure it.

## Contract and deletion

- **Contract status:** 100/100 correct in evidence mode, across the 10
  cells it applies to. The caller supplies subject, attribute and
  value, so this checks the implementation, not extraction.
- **Deletion:**
  - deleted memories delivered to a reader: **0**;
  - artifacts of deleted memories on disk: **0**;
  - answers mentioning the deleted value: **0**, for every backend.
- **C2 confabulates after deletion.** On 7/10 deleted items C2 still
  answered confidently with a *different* value. That value belongs to
  another person's distractor memory of the same kind ("Kelzel Brimi
  works as a beekeeper"). Text did this on 1/10.
- **Absent is different.** That cell asks about attributes nobody has,
  and C2 is 10/10 there. So C2 tends to bind a delivered value to the
  wrong person when one of the right kind is in view.

## Verification (service `query.verify`, contract level)

| Reader | Non-correct flagged | Correct flagged |
|---|---|---|
| text | 14 / 16 | 6 / 94 |
| c2 | 39 / 51 | 4 / 59 |
| untrained | 52 / 69 | 2 / 41 |

Here "flagged" means `fail` or `disagrees`.

Verification catches most C2 errors without relying on the model's
confidence. It has four gaps, which these probes located:

1. **Values are matched across subjects.** Each assessed key checks
   whether the answer mentions any of that key's values, whichever
   person the answer is about.
   - **False flags.** 9 of the 10 correct-but-flagged answers (text
     and C2 combined) name a value that another person in the
     selection holds as superseded or conflicting. For example, Mifen
     Vasfen's superseded dog "Fennel" fails a correct answer about
     Dunos Zelkel's dog Fennel.
   - **Missed errors.** An answer that cites a delivered memory about
     another person passes `citations_delivered`. Composition errors
     ("sister … bookbinder") also pass: 4 for C2, 9 for untrained.
2. **It shares the scorer's abstention heuristic.** All 8 mislabelled
   temporal text answers were flagged `disagrees` by
   `abstention_consistent`. `parse_answer` reads abstention from the
   first sentence, so it misreads "…there is no information about a
   later move. Therefore …" as an abstention.
3. **No check when the queried key has no memories.** A status of
   `unknown`, for example after deletion, leaves verification nothing
   structured to compare against. A confident answer then passes on
   citations alone. This explains all 7 C2 deleted-cell confabulations
   that passed.
4. **Hedged reports count as assertions.** "Perhaps Olvas Gortal works
   as a sailmaker" restates the weak memory correctly, but
   `uses_only_established_values` fails it.

Fixes are listed in [NEXT.md](NEXT.md). None was applied to the code
that was evaluated here.

## Timing (from the probe run; see PERFORMANCE.md for the benchmark)

| Reader | TTFT median | Total median | New tokens median |
|---|---|---|---|
| text | 1.49 s | 11.9 s | 62 |
| c2 | 0.24 s | 5.2 s | 30 |
| untrained | 0.24 s | 10.2 s | 59 |

- **Time to first token:** C2 is about 6× faster than text on the same
  selection, because the memories arrive as precompiled KV.
- **Totals are not comparable.** C2 writes shorter answers, so its
  totals mix speed with brevity.

## What this does and does not show

**Supported, on these probes:**
- The text reader is more accurate than C2.
- C2 is more accurate than an uncompiled per-memory KV control.
- C2 cuts time to first token by about 6×.
- Deletion holds end to end.
- Verification flags most wrong answers at a low false-flag rate, with
  the four gaps above.

**Not shown:**
- **Anything about real users' memories.** These are fictional,
  templated memories.
- **Larger stores.** Worlds have about 54 memories, and selection
  withheld at least one candidate on 82 items.
- **Other readers or other settings.** Only this reader and these
  settings were tested.
- **Equivalence on any cell.** Cells where C2 and text tie are
  inconclusive, not equivalent.

## Development history (before the plan was frozen)

- **One development world, seed 101.** Composition failed for every
  backend because the second-hop memory was never retrieved. One-hop
  link expansion, light stemming and link-over-weak-match ranking were
  added, with tests.
- **Two generator bugs were fixed before any answer was scored.**
  Hedges lower-cased the name, and composition used a non-job value.
- **The scorer's rules did not change after reading development
  results.** The flaw above was in place before both the development
  and held-out runs.
