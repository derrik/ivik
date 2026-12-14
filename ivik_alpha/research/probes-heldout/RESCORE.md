# Archived held-out answers, re-scored (Alpha.1, step 1)

These are scoring corrections only. The 330 model answers (110 items ×
text, c2 and untrained) are the step-4 archive, unchanged. Nothing was
re-run. Output: `rescore.json` (from `research/rescore.py`).

| Labelling | What it is |
|---|---|
| v1 | The frozen step-4 scorer (`probes.score`), the historical record |
| hand | Every answer hand-labelled under `LABELS.md`. Rules written first; blind to backend (shuffled A/B/C, mapping unread until all labels were saved) and to scorer labels. Labeller: Claude. Not fully blind: some answers had been read during the step-4 audit |
| v2 | The conclusion-based scorer (`scorer2.py`) |

v2 was written after reading the hand labels and tuned until it agreed
on all 330. **That 100% is a development figure, not a validation.** v2
will be validated on a hand-labelled sample of the fresh held-out suite.

## Totals (correct / wrong / abstained, of 110)

| | text | c2 | untrained |
|---|---|---|---|
| v1 | 94 / 7 / 9 | 59 / 45 / 6 | 41 / 20 / 49 |
| hand | **95 / 14 / 1** | **60 / 42 / 8** | **44 / 17 / 49** |

v1 agrees with the hand labels on 305 of 330 answers (92.4%). Its
errors:

| v1 label | Hand label | Answers | What happened |
|---|---|---|---|
| abstained | correct | 8 | Temporal text answers whose first sentence contains "no information about a later move" before concluding the right place |
| correct | wrong | 9 | 7 text, 2 untrained. The gold value appears, but the answer concludes the superseded value, both values, an unresolved conflict, or (for a false premise) affirms the presumed move |
| wrong | correct | 6 | Untrained abstentions and conflict reports that v1 misread |
| wrong | abstained | 2 | C2 temporal answers that say "we cannot determine" after reporting a later move |

## Paired comparisons (hand labels; bootstrap 10,000, seed 0; exact McNemar)

| Comparison | v1 | Hand |
|---|---|---|
| c2 − text | −31.8 [−41.8, −21.8], p < 0.001 | −31.8 [−41.8, −21.8], p < 0.001 |
| c2 − untrained | +16.4 [+3.6, +29.1], p = 0.018 | +14.5 [+0.9, +27.3], p = 0.044 |
| text − untrained | +48.2 [+37.3, +58.2], p < 0.001 | +46.4 [+34.5, +57.3], p < 0.001 |

The conclusions of RESEARCH.md stand. C2 is clearly less accurate than
text, and it is better than the untrained control, but with a lower
bound now close to zero.

## Correct per cell (hand labels; v1 in brackets where different)

| Cell | text | c2 | untrained |
|---|---|---|---|
| direct | 9 | 9 | 1 |
| composition | 10 | 6 | 1 |
| temporal_new | 10 (7) | 8 | 0 |
| temporal_old | 10 (5) | 2 | 0 |
| correction | **7** (10) | 6 | 0 |
| recency | **6** (9) | 3 | 0 |
| conflict | **5** (6) | 0 | 8 (5) |
| hedged | 9 | 2 | 9 (8) |
| false_premise | 10 | 10 | 8 (10) |
| absent | 10 | 10 | 10 |
| deleted | 9 | 4 (3) | 7 (6) |

**The text reader's real weakness is supersession.** It misreads a
correction as overridden by the original (3/10), and on recency it
declares a conflict or names both values (4/10). That is the target of
the Alpha.1 reader ablations, not something v1's numbers showed.

**Strict false premise.** An answer counts as strict if it explicitly
says the person did not move to the presumed place or lives elsewhere.
By hand: text 1/10, c2 0/10, untrained 4/10. The other correct answers
abstain on the "why" without challenging the premise.
