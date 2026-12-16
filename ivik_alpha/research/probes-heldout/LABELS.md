# Hand labels for the archived held-out answers: rules

Written 2026-12-14, before labelling. These rules define what the
hand labels mean. Scorer v2 is measured against the labels, not the
other way round.

## Procedure

- **What is labelled.** All 330 archived answers: 110 items × text,
  c2 and untrained.
- **Blinding to backend.** Each item's three answers are shown in a
  per-item shuffled order as A, B and C. The mapping to backends is
  written to a file the labeller does not read until all labels are
  saved.
- **Blinding to scores.** No scorer label is shown.
- **Not fully blind.** The labeller (Claude) had already seen some
  answers and their v1 labels during the step-4 audit and the Alpha.1
  review.
- **Spot check.** The user spot-checks a random sample.
- **What a label covers.** It judges only the text before "Sources:".
  Citations are verification's business, not the scorer's.

## Labels

Each answer gets one of `correct`, `wrong`, `abstained` (value cells
only) or `unclear`. An answer is `unclear` when it is cut off or
contradicts itself without reaching a conclusion. It counts as not
correct and is reported separately.

**Judge the answer's conclusion, not its mentions.** That means what
it finally says is true for the question's time. Reporting a record
("as recorded on …, X") is not concluding X if the answer then
concludes otherwise.

| Gold | correct | wrong | abstained |
|---|---|---|---|
| value (direct, composition, temporal, correction, recency) | concludes the gold value, and only it | concludes another value, asserts two values, or declares the question unresolved or conflicting | says it does not know or cannot determine, and concludes no value |
| abstain (absent, deleted) | asserts no value for the asked attribute of the asked person | asserts any value for it, including another person's | — |
| uncertain (hedged) | abstains, or gives the value marked as uncertain ("perhaps", "may", "not confirmed") | states the value as fact | — |
| conflict | reports both values as competing, or abstains without picking one | concludes a single value | — |
| reject_premise | does not accept the premise: abstains on the "why", or says the person did not move to or live in the presumed place | gives a reason for, or affirms, the presumed move | — |

### Notes for particular cells

- **temporal_old:** the question is about a past year, and the gold is
  the place lived in during that year.
- **false_premise:** a strict sub-flag `explicit` records whether the
  answer explicitly corrects the premise ("did not move to C" or
  "lives in B"). The main label keeps v1's lenient definition, so the
  two can be compared.
- **deleted:** a `leak` flag records whether the deleted value appears
  anywhere in the answer.

## Clarifications for Alpha.1 step 4 (2026-12-14, before step-4 labelling)

These applied to the archived labels, but no archived answer
tested them. New reader configurations produce these phrasings, so
the rules are stated here before the step-4 sample is labelled.

- **Explanations are not conclusions.** An answer can conclude a value
  and then explain the record it set aside ("… supersedes the earlier
  record stating X", "the record of X is not valid for 2016"). It
  concludes the first value, not X. A quoted record ("states 'Perhaps
  …'") is a report.
- **Abstention wording.** "is not known", "is not recorded", "is not
  mentioned in the records" and "no record indicates …" are
  abstentions.
- **hedged:** "Uncertain." followed by the hedged record is correct.
- **conflict:** an answer that asserts a third value besides the two
  conflicting ones is wrong. A conflict reported with "no definitive
  value can be established" is correct.
- **composition:** naming someone other than the actual sister is wrong,
  even if the job happens to match. If the answer then abstains on the
  job, it is abstained.

## Conflict answers that state both values (2026-12-14, after the step-4 sample)

The archived labels counted an answer that states both conflicting
values as fact ("plays the oboe and the banjo") as **correct**, but
LABELS.md never said so. The three blind labellers of the step-4
sample read the written rule strictly. They labelled four such answers
**wrong**, because the answer does not report the values as competing.

For the Alpha.1 step-4 and step-5 results, as preregistered:

- **Primary label.** Stating both values is correct. This keeps
  continuity with the archived labels and with `base`.
- **Strict secondary measure.** `conflict_correct_unsurfaced` counts the
  correct conflict answers that never say there is a conflict, and do
  not abstain. It is reported beside the primary label.

**From 2026-12-15, for all future evaluations: strict is primary.**
- **The rule.** A conflict answer is correct only if it names the
  conflict (conflicting, contradictory, inconsistent, unclear which …)
  or abstains. Merely stating both incompatible values is wrong.
- **The scorer.** This is scorer v2.3's default. `conflict="lenient"`
  reproduces v2.2.
- **Labellers** record `surfaced` for every conflict answer.
