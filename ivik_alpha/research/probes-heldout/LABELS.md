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
