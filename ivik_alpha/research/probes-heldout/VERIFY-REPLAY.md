# Verification v1 vs v2 on the archived answers (Alpha.1, step 2)

- **No inference.** `research/replay_verify.py` rebuilds each item's
  evidence and reader selection from the archived world stores (copies,
  with the same memories and ids the readers saw). It then runs frozen
  verification v1 (`research/verify_v1.py`) and the new
  `query.verify` (v2) on the archived raw answers.
- **Fidelity.** v1 reproduces the archived outcome for **330 of 330**
  answers.
- **Output.** `replay_verify.json`.
- **Reference.** Quality is judged against the hand labels
  (`hand_labels.json`). "Flagged" means `fail` or `disagrees`.
- **Development figures only.** v2 was developed on these same answers,
  so none of this is a validation. That comes from the fresh held-out
  suite.

| Backend | Non-correct flagged, v1 | Non-correct flagged, v2 | Correct flagged, v1 | Correct flagged, v2 |
|---|---|---|---|---|
| text | 7 / 15 | **15 / 15** | 13 / 95 | **0 / 95** |
| c2 | 39 / 50 | **49 / 50** | 4 / 60 | **0 / 60** |
| untrained | 49 / 66 | **58 / 66** | 5 / 44 | **4 / 44** |
| all | 95 / 131 | **122 / 131** | 22 / 199 | **4 / 199** |

Here "non-correct" means wrong or abstained, by hand label.

**What v2 caught that v1 missed:**
- the 7 C2 post-deletion confabulations (`no_evidence_for_queried_key`,
  `values_bound_to_subject`);
- the text answers that concluded a superseded value
  (`uses_only_established_values`, `where: conclusion`);
- answers naming both recency values;
- an untrained answer that affirmed a false premise while abstaining;
- 4 composition answers naming the wrong sister (`link_consistent`).

**What v1 flagged that v2 does not:**
- 8 correct temporal text answers read as abstentions;
- 9 correct answers failed because another person's superseded or
  conflicting value appeared;
- 1 correctly hedged restatement ("Perhaps … sailmaker").

## What still passes

| Answers | Why |
|---|---|
| 8 abstentions on composition questions (7 untrained, 1 c2) | The question is unkeyed, so there is no queried key whose known status an abstention would contradict. An abstention there is unhelpful, not unsupported |
| 1 untrained false-premise answer ("he lived **there** starting in 2012") | The presumed place is named only by "there" |

The 4 correct untrained answers still flagged all cite memory ids that
were never delivered (`citations_delivered`). Inventing a citation is a
real failure even when the answer is right, so this stays.

## Citations: a measured property of C2

`cites_queried_evidence` is a *note*, so it does not change the outcome.
It fires on 40 answers, including **20 of C2's 60 correct answers**:
C2 states the right value but cites a different delivered memory. C2
rarely invents ids (2 undelivered citations, against 5 for untrained).
Its citations point at the wrong delivered memory. Because the reader
can see those ids, ledger and other reader changes should be judged on
this note too.
