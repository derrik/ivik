# Alpha.1 step 4: reader ablations (plan, written before results)

Written 2026-12-14. The full run was 20 of 1,760 answers in when this
was written. A 4-item smoke test had run before (56 answers, seed 7401);
its observations are listed below, so they are not hidden.

## What runs

The archived step-4 held-out suite: 110 items, seeds 7401–7405. The
world stores are copied from the step-4 run. Every arm sees the
identical evidence, selection (at most 6 memories) and question as the
archived answers.

**Reproducibility check.** In the smoke test, the `base` arm reproduced
all 8 archived answers token for token (text and c2). That shows the
live-prompt hook is inert when off. The archived answers therefore stand
in for `base`.

| arm | change | backends |
|---|---|---|
| `ledger_v` | the contract's assessment, with values, in the live prompt | text, c2, untrained |
| `ledger_r` | the same, roles and ids only, no values | text, c2, untrained |
| `ledger_only` | the value ledger and **no memories** (control) | text |
| `order` | delivery order reversed | text, c2 |
| `rules` | terse 007-L1 reader rules in the live prompt | text, c2 |
| `h0067` | C2 compiled and read under 006.7's own header, plus a format override and `max_new` 256 (diagnostic) | c2 |
| `ledger_v+rules`, `ledger_r+rules` | combinations | text, c2 |

Everything else is as in the step-4 run: greedy decoding, `max_new`
128, 4 threads.

## Scoring

**Answers are scored with scorer v2, which is a development scorer.**
The smoke test showed it misreads phrasings it was not developed on:
- "is not known" and "There are no records indicating …" as
  non-abstentions;
- a supersession explanation that names the old value;
- a reported conflict that ends "no definitive value".

Step 4 therefore does the following, in order:

1. Fix scorer v2 against these answers (v2.1). This is development, and
   it is recorded.
2. Draw a stratified random sample of 20 answers per (arm, backend),
   blind to arm, backend and scorer label. Hand-label it under
   `LABELS.md`.
3. Report scorer v2.1 agreement with the hand labels per (arm, backend).
   Arms are compared only where agreement is at least 95%. Elsewhere,
   that arm's numbers are reported as unreliable.

Verification v2 is also scored per arm, both its pass/fail outcome and
its flags on non-correct and on correct answers. Fixes to verification
made during step 4 are development and recorded, as in step 2.

## Selection rule for step 5 (fixed now)

- **Eligible.** An arm is eligible as a candidate reader configuration
  only if the reader sees the memories (`ledger_only` is a control) and
  the service's compiled artifacts are unchanged (`h0067` is a
  diagnostic).
- **Primary measure.** Correct answers out of 110 by scorer v2.1, for
  text and c2 separately.
- **Candidate.** The eligible arm with the highest c2 correct count,
  provided its text count is no more than 3 below base (95 by hand).
  Ties go to the arm with fewer preamble tokens.
- **Second candidate.** If the best arm with no values in the prompt
  (`order`, `rules`, `ledger_r`, or `ledger_r+rules`) differs from the
  candidate, it also goes forward. This separates "the reader was told
  the answer" from "the reader was helped to read".
- **Not a claim of improvement.** Step 4 is development on 110 items,
  and differences there are not claims. Step 5 tests the candidates on
  fresh worlds.
