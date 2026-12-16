# Alpha.1 step 4: reader ablations (results; development)

The plan, written before results, is in `ABLATE-PLAN.md`. The data:
- answers: `~/.local/share/ivik-alpha/research/ablate-dev/rows.jsonl`;
- scored report: `ablate.json`;
- blind sample: `ablate-sample/`.

The run ended 2026-12-14 12:54 (EXIT 0 0): 1,760 answers plus the 330
archived `base` answers.

**These are development figures.** 110 items, many comparisons, no
multiple-testing correction. The scorer and the verification were both
fixed on these answers. Step 5 is the test.

## Scorer validity

Stratified sample: 20 answers per (arm, backend), 320 in all, seed
20261216. Four blind labellers (Claude subagents) worked under
`LABELS.md`. They saw no arm, backend or scorer label.

| scorer | agreement with blind sample | agreement with archived hand labels |
|---|---|---|
| v2.1 (fixed on the smoke test and the first 700 rows) | 305/320 (95.3%); 6 arms below 19/20 | 330/330 |
| v2.2 (then fixed on the sample's disagreements) | **314/320**; every arm ≥ 18/20 | 330/330 |

The v2.2 figure is fitted to the sample, so it is a development figure.

The 6 remaining disagreements:

- **4 are a labelling-rule gap, not a scorer error.** The answer states
  both conflict values as fact. The archived labels counted that as
  correct; the blind labellers counted it wrong. The convention is now
  written down (`LABELS.md`). The primary label keeps the archived
  convention. The stricter measure is reported as `unsurfaced`.
- **2 are cut-off answers** that the labellers called unclear. The
  scorer cannot see this.

Every arm is within 2 of 20 once the convention is applied, so every
arm is compared.

## Verification v2.1

On these answers it fixes the following:
- explanations of a set-aside record;
- quoted hedged records;
- passive abstentions ("No records indicate …", "… is not recorded");
- conclusion markers whose own clause states nothing;
- a value bound to the nearest person named before it ("P's sister is
  Q, who works as V" binds V to Q).

Replayed on the 330 archived answers, verification v2.1 gives
**identical outcomes** to v2.

## Results (correct out of 110, scorer v2.2)

| arm | text | c2 | untrained | text: correct but conflict unsurfaced |
|---|---|---|---|---|
| base (archived) | 95 | 60 | 44 | 3 |
| `ledger_v` (values) | **110** | **103** | 101 | 10 |
| `ledger_v+rules` | 109 | **104** | — | 0 |
| `ledger_only` (no memories) | 104 | — | — | 5 |
| `ledger_r` (roles only) | 100 | 74 | 53 | 0 |
| `ledger_r+rules` | 104 | 71 | — | 0 |
| `order` (reversed) | 104 | 71 | — | 4 |
| `rules` | 98 | 61 | — | 0 |
| `h0067` (006.7 header) | — | 64 | — | — |

Paired comparisons (difference, 95% bootstrap CI, exact McNemar p):

| comparison | difference | 95% CI | p |
|---|---|---|---|
| `ledger_v` c2 vs base c2 | +39.1 pts | [+29.1, +49.1] | <0.001 |
| `ledger_v` c2 vs `ledger_v` untrained | +1.8 | [−3.6, +7.3] | 0.75 |
| `ledger_only` text vs base text | +8.2 | [+1.8, +15.5] | 0.035 |
| `ledger_r` c2 vs base c2 | +12.7 | [+1.8, +22.7] | 0.029 |
| `ledger_r` c2 vs `ledger_r` untrained | +19.1 | [+10.0, +28.2] | <0.001 |
| `order` c2 vs base c2 | +10.0 | [+1.8, +18.2] | 0.035 |
| `order` text vs base text | +8.2 | [+1.8, +14.5] | 0.023 |
| `rules` c2 vs base c2 | +0.9 | [−6.4, +7.3] | 1.0 |
| `h0067` c2 vs base c2 | +3.6 | [−2.7, +10.0] | 0.42 |

## What this suggests

**The value ledger tells the reader the answer.**
- The C2 compiler adds nothing distinguishable over the untrained
  control once values are in the prompt (103 vs 101).
- Text with the ledger and no memories at all reaches 104 of 110.
- It is the contract's answer, restated by a fluent reader. That is
  useful, but it is not evidence that neural memory works. It is also
  a different claim from "the reader read the memories".

**Aids that give no values help less, but they show reading.**
- With the roles-only ledger, C2 improves (+12.7), and C2 beats the
  untrained control by 19 points.
- Reversed delivery order improves both backends by about 8–10 points.
- Rules alone, and the 006.7 header (diagnostic), are not
  distinguished from base.
- The text − C2 gap stays large in every arm without values (24–34
  points).

**Rules make conflicts explicit.** The `ledger_v` text answers state
both conflict values without saying they conflict 10 times. With
`ledger_v+rules`, that drops to 0.

## Selection for step 5 (rule in `ABLATE-PLAN.md`)

- **Candidate 1: `ledger_v+rules`.** It has the highest c2 among
  eligible arms (104), and text is 109, within 3 of base. `ledger_v`
  had 103, so this is not a tie.
- **Candidate 2: `ledger_r`.** It is the best arm without values in
  the prompt (c2 74, ahead of `order` and `ledger_r+rules` at 71).

## Strict conflict rescoring (2026-12-15; secondary)

`ablate-strict.json` (scorer v2.3, verification v2.2). Results that do
not change are omitted. Correct out of 110, lenient → strict:

| arm | text | c2 | untrained |
|---|---|---|---|
| base | 95 → 91 | | |
| `ledger_v` | 110 → **100** (conflict 0/10) | 103 → 98 | 101 → 100 |
| `ledger_only` | 104 → 98 | | |
| `order` | 104 → 97 | | |

`ledger_v+rules`, `ledger_r`, `ledger_r+rules` and `rules` are
unchanged. The rules are what make the value-ledger reader name
conflicts. Under strict scoring, the step-4 selection would still have
chosen `ledger_v+rules` (c2 104 vs `ledger_v` 98).
