# 006.5 results: a learned interface for intermediate-layer injection (2026-12-09)

**Question.** 006.4 found that training-free injection of the backbone's
own document KV states at layers 8-15 does nothing on held-out data: 0.006
against text's 0.342. Can a small learned interface fix that, with the
backbone frozen? The adapter has 65,544 parameters, about 0.013% of the
494M backbone.

**Answer, by the preregistered criteria.**
- **The adapter adds large capability.** D: +0.275 over the untrained
  adapter.
- **It does not answer from priors.** B passes.
- **It does not reach text delivery.** A (accuracy) is inconclusive and
  C (following edited documents) fails.
- **Verdict.** "Learned intermediate-layer injection matches text
  delivery" is **not** supported.
- **Layer restriction is the remaining cost.** The same adapter trained
  at all 24 layers shows no detectable difference from text:
  - accuracy −0.003 [−0.019, +0.014];
  - edit-following −0.017 [−0.050, +0.021].

  The edit-following interval touches the −0.05 margin, so this is not a
  demonstration of equivalence.

Everything below is a measured result from the real model on Weaver.
Nothing is mocked.

## Validity

| # | Check | Result |
|---|---|---|
| V1 | Prefix-cache answers equal text answers (H-CLI) | 360/360, pass |
| V2 | Backbone unchanged (H-CLI `AUDIT`, H-EVAL) | parameter digest `1bdc849c…` unchanged in both, pass |
| V3 | H-EVAL adapted-8-15 answers equal H-CLI neural answers | 360/360, pass |
| – | (not preregistered) H-EVAL text answers equal H-CLI text answers | 360/360 |

- **The code was unchanged since preregistration.** `adapter.py`,
  `train.py`, `evaluate.py` and `adapted_worker.py` have the digests
  recorded in `PREREGISTRATION.md`, and the 006.4 worker is unchanged.
- **The run is pinned to the 006.4 protocol.** The CLI run used frozen
  config `e99718b8…`, unchanged from 006.4, with 10 fresh held-out
  worlds.
- **The worker identity matched the preregistration.**
  - worker `9f0041e6…`;
  - adapter parameter digest `741464eb…`;
  - adapted worker `efdf9dec…`;
  - adapter module `64cea60c…`;
  - layers 8-15.

## Primary and secondary criteria

All intervals are paired world-cluster bootstraps over the 10 held-out
worlds, with 2000 replicates and seed 20261208.

| # | Criterion | Estimate [95% CI] | Rule | Outcome |
|---|---|---|---|---|
| **A** | adapted-8-15 − text, accuracy (H-CLI `COMPARE`) | −0.053 [−0.083, −0.025] | lower bound > −0.05 | **inconclusive**: the interval includes −0.05, so non-inferiority is not shown |
| **B** | Counterfactual questions answered with the *unedited* value | adapted-8-15 0.000, none 0.008 (n=240) | ≤ none + 0.05 | **pass** |
| **C** | Counterfactual follow rate, adapted-8-15 − text | −0.121 [−0.158, −0.087] | lower bound > −0.05 | **fail**: the whole interval is below −0.05 |
| D | adapted-8-15 − untrained-8-15, accuracy | +0.275 [+0.244, +0.311] | lower bound > 0 | **pass** |
| E | adapted-8-15 − adapted-all, accuracy | −0.050 [−0.069, −0.033] | descriptive | – |
| E | adapted-8-15 − adapted-all, counterfactual follow | −0.104 [−0.154, −0.058] | descriptive | – |

- **The CLI's own verdict was `VERDICT capability=no efficiency=no`.**
  As preregistered, it is reported as printed but is not the 006.5
  criterion, because it requires neural to *exceed* text.
- **A is inconclusive, not a failure.** Under the preregistered rule, an
  interval that contains the threshold is reported as inconclusive. That
  is neither equivalence nor demonstrated inferiority.
- **The point estimate sits on the margin.** The upper bound (−0.025) is
  also below zero, so the adapter is measurably below text, but by an
  amount that may or may not exceed 0.05.

## Descriptive results (H-EVAL, same 10 worlds, 360 questions)

| Arm | Accuracy | Counterfactual follow (n=240) | Counterfactual: unedited answer | Cloze recall (n=70) |
|---|---|---|---|---|
| none | 0.014 | – | 0.008 | 0.000 |
| text | 0.342 | 0.558 | 0.000 | 0.571 |
| untrained-8-15 (= 006.4 neural) | 0.014 | 0.000 | 0.008 | 0.014 |
| **adapted-8-15** | **0.289** | **0.438** | 0.000 | 0.086 |
| adapted-all | 0.339 | 0.542 | 0.000 | 0.686 |

**Contrasts against text:**

| Arm | Accuracy | Counterfactual follow |
|---|---|---|
| untrained-8-15 | −0.328 [−0.361, −0.297] | −0.558 [−0.637, −0.496] |
| adapted-8-15 | −0.053 [−0.083, −0.025] | −0.121 [−0.158, −0.087] |
| adapted-all | −0.003 [−0.019, +0.014] | −0.017 [−0.050, +0.021] |

**How the figures relate.**
- **The two runs agree.** The H-CLI run gives the same figures: text
  0.342, the adapted neural arm 0.289, none 0.014. H-EVAL reproduces its
  text, adapted and none answers exactly (360/360 each).
- **none's 5 correct answers are prior guesses.** Each is a guess of the
  form `x * 4 + 9` that happens to match the world's rule (2
  rule-application, 3 induction).
- **The 006.4 figures differ because the worlds do.** 006.4 reported
  0.000 for none and 0.006 for neural on different held-out worlds.

**Correct answers out of 60, by workload:**

| Workload | text | adapted-8-15 | adapted-all | untrained-8-15 / none |
|---|---|---|---|---|
| rule-application | 52 | **35** | 50 | 2 |
| revision | 55 | 55 | 55 | 0 |
| conflict | 12 | 10 | 14 | 0 |
| composition | 1 | 1 | 0 | 0 |
| induction | 3 | 3 | 3 | 3 |
| procedural-execution | 0 | 0 | 0 | 0 |

- **Revision is at parity.** The adapter reads a revised document's new
  constant as reliably as text (55/60). On counterfactual edits it
  follows 53/60, against text's 54/60.
- **The shortfall is concentrated in single-rule application**: 35
  against 52 correct, and 38 against 55 on counterfactual follow.
- **Conflict follow is the other gap**: 14 against text's 24.

**Error pattern in rule application** (`scripts/error_patterns.py`,
`runs/heldout/error-patterns.txt`; descriptive, not preregistered). Of
the 17 questions text gets right and the adapter gets wrong:
- **11 are procedure errors.** The reply uses *both* correct constants
  but runs the arithmetic wrongly, typically adding the offset twice:
  `70 * 6 + 8 = 428; 428 + 8 = 436`.
- **5 are constant errors**, mostly an offset misread by 2.
- **1 is unclassified.** The teacher used a one-line form in that case.

**What the procedure errors suggest.** The teacher writes both
`x * m = y; y + a = z` and `x * m + a = z`. The student blends the two
forms. So the adapter usually *retrieves* the right content, and much of
the loss comes from how its states steer the computation.

**Cloze.**
- adapted-8-15 recalls a rule's constants in a free-form prompt on only
  0.086 of rules, against text's 0.571.
- adapted-all recalls 0.686, more than text.
- The 8-15 adapter learned question-format behaviour, not general
  readable content. This matches the development pilot and is why cloze
  was dropped as a stop rule.

## Development vs held-out

| Arm | Dev accuracy (worlds 3, 7, 11; dev templates; n=108) | Held-out accuracy (held-out templates; n=360) |
|---|---|---|
| text | 0.315 | 0.342 |
| adapted-8-15 | 0.315 (Δ +0.000 [−0.056, +0.056]) | 0.289 (Δ −0.053 [−0.083, −0.025]) |
| adapted-all | 0.333 (Δ +0.019) | 0.339 (Δ −0.003) |

- **The 8-15 adapter tied text on development but not on held-out.**
  Training used development templates only.
- **One hypothesis is weaker template generalization.** The 8-15 adapter
  may transfer less well than the all-layer adapter to held-out question
  wording.
- **This is not established.** The development interval is wide (±0.056).

## Efficiency (H-CLI)

| Arm | Prompt tokens | Latency vs text | Peak artifact bytes |
|---|---|---|---|
| neural (adapted-8-15) | 0.554× text | 0.990× | 2.7 MB |
| prefix-cache | – | – | 13.1 MB |

- **No latency gain at this length.** The knowledge in this protocol is
  short, so the gain is negligible here, as in 006.4.
- **The 8-15 artifacts are about 5× smaller** than the all-layer prefix
  cache: they hold 8 of 24 layers.
- **Long-context latency was not remeasured.** 006.4 already showed that
  the prefix cache gives text-identical answers with up to 41× faster
  first token at 4,096 knowledge tokens.

## Classification

- **Not an implementation failure.**
  - V1–V3 hold.
  - The untrained adapter is bit-identical to 006.4 neural.
  - Two independent runs (H-CLI through the worker protocol, H-EVAL
    in-process) agree on all 360 answers.
  - The backbone is unchanged.
- **006.4's training-free failure was not fundamental.** 65k learned
  parameters move layer-restricted injection from 0.014 to 0.289:
  - 85% of text's accuracy;
  - 78% of text's edit-following;
  - no reliance on priors.
- **A residual architectural cost remains at layers 8-15.** It is
  measured against an identical adapter at all layers with the same
  budget, objective and data. On edit-following the cost is clearly
  larger than 0.05. On accuracy it sits at the margin.

## Limitations

- **The criteria changed after the pilot.**
  - The stop rule was changed after seeing development data, from cloze
    to a development accuracy rule.
  - Criterion C was added after the pilot.
  - Both changes were committed before any held-out world was drawn
    (`bdf0066b`).
- **Distillation replaced the planned answer-line objective.** This
  choice was disclosed in the preregistration.
- **One training budget.** It was 2000 steps, rank 16, seed 0, with the
  final checkpoint used. No tuning, no seed replication. The 8-15 result
  might move with more steps, a higher rank or another seed. That was not
  tested.
- **Leakage controls cover constants, not names.**
  - The counterfactual edit controls prior-based constant guessing:
    B passes, and the unedited value is never answered.
  - Pack names are the same in every world and are not controlled.
- **The teacher is the ceiling.** On composition, procedural execution
  and induction it is near 0, so those workloads carry no information
  about the adapter.
- **Scale.** One 0.5B base model, CPU, 10 held-out worlds. The result
  says nothing about larger models.
- **The held-out CLI watcher was interrupted** by an SSH disconnect. The
  detached processes were unaffected, and the logs and reports are
  complete.

## Is further neural-interface research justified?

**Restricted injection specifically: only with a defined reason to
restrict.**
- The all-layer adapter shows no detectable difference from text
  (−0.003 accuracy, −0.017 follow, with intervals above).
- The exact prefix cache matches text bit-for-bit with no training.
- Layers 8-15 buy only a smaller artifact (8/24 of the KV). They cost
  measurable faithfulness and accuracy, and gave no latency benefit here.
- So a follow-up on 8-15 is worth running only if artifact size or
  layer-local editability is an actual goal of IVIK.

**If it is pursued, one bounded experiment would separate the open
explanations:**
1. **Template generalization.** Train with a share of held-out-*style*
   wording from a disjoint template family, or evaluate on a third
   template family. This tests the dev/held-out gap.
2. **The procedure errors.** Use a single-format teacher, or the answer
   line loss. This tests whether the double-offset errors come from the
   objective rather than the interface.
3. **A small budget sweep.** Ranks 16 and 64, with 2 seeds, each
   evaluated on development only before one held-out run.

**The learned-adapter direction in general is justified at modest
priority.**
- It turned a null result into most of text's capability with 0.013% of
  the parameters.
- The next informative question is scale: whether the same adapter
  closes the 8-15 gap on a larger model. That needs the GPU, which
  `coder.service` currently holds.

## Files

`runs/heldout/`:
- **CLI run:**
  - `report.json`, `config.json`, `questions.json`, `answer-key.json`;
  - `cli-stdout.txt`.
- **Evaluation:**
  - `evaluate.json`, `evaluate-stdout.txt`;
  - `analysis.txt` (`analyze.py`);
  - `error-patterns.txt` (`scripts/error_patterns.py`).
- **Adapters** (parameter digests 741464eb… and 935b2dce…):
  - `adapter-8-15.pt`, with metadata in `adapter-8-15.pt.json`;
  - `adapter-all.pt`, with metadata in `adapter-all.pt.json`.

`runs/dev-pilot/`:
- the 300-step pilot;
- `evaluate-dev-full.json` / `.txt`, the stop-rule check on worlds 3, 7
  and 11.

Reproduce the analysis:

```
python3 analyze.py runs/heldout/report.json runs/heldout/evaluate.json
python3 scripts/error_patterns.py runs/heldout/report.json
```
