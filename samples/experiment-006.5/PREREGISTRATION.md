# 006.5 preregistration: a learned interface for intermediate-layer injection (2026-12-09)

006.4 found that training-free injection of the backbone's own document
KV states at layers 8-15 does nothing on held-out data: 0.006 vs text's
0.342. The same states at all layers matched text.

006.5 tests the follow-up proposed in `experiment-006.4/RESULTS.md`:
**can a small learned interface make layer-restricted injection carry
knowledge, with the backbone frozen?**

This file is committed before any held-out world is drawn. Training uses
only training seeds, and development checks use only development seeds.

## What is trained

- **Architecture.** See `adapter.py`. At each injected layer:
  - a rank-16 residual adapter on the document keys, applied in the
    pre-RoPE frame and rotated to each key's final position;
  - a rank-16 residual adapter on the document values;
  - one scalar knowledge logit bias.

  Keys and values span both KV heads (128 dims). `B` matrices and the
  bias start at zero, so the untrained adapter is **bit-identical** to
  006.4 neural: the knowledge-state and logit differences measured 0.0.
- **Size.** 65,544 parameters at layers 8-15; 196,632 at all 24 layers.
- **The backbone stays frozen.** The parameter digest `1bdc849c…` is
  checked after training and after every evaluation.
- **Training data.** See `train.py pool`.
  - 40 worlds from seeds 1,000,000–1,000,039, built with **development
    templates only**: 1,440 questions with their full delivery bundles,
    revised documents for revised questions.
  - The teacher is the frozen model with the bundle delivered as text.
  - Recorded: its greedy continuation and the top-32 log-probabilities
    at each step.
  - Pool file sha256 `815ff30d628ae84a2afcc4d245c79c1cfda0d31bf5aebe5875e87adf754c38ff`.
- **Objective.** Cross-entropy of the student against the teacher's
  renormalized top-32 distribution on the teacher-forced continuation.
  The student is the frozen model, knowledge delivered only as adapted
  states.

  This is distillation of text delivery. The 006.4 proposal listed
  next-token loss on the work and answer lines as the primary objective
  and distillation as optional. Distillation was chosen instead because:
  - it needs no hand-written work lines for six workloads;
  - it targets exactly what the success criterion measures, equivalence
    to text.
- **Settings, fixed at the pilot and not tuned.**
  - 2000 steps, batch 4, Adam with lr 1e-3, rank 16, seed 0;
  - the **final** checkpoint is used, with no checkpoint selection;
  - two adapters are trained: **8-15** (primary) and **all** (control).
- **Code digests.**

  | File | sha256 |
  |---|---|
  | `adapter.py` | `64cea60c…503b` |
  | `train.py` | `8b1edbd1…cd87` |
  | `evaluate.py` | `1c22efd4…0e8` |
  | `adapted_worker.py` | `efdf9dec…30ef` |
  | 006.4 `weaver_worker.py` | `9f0041e6…e6ee`, unchanged |

## Development pilot, already run and disclosed

- 300 steps at the settings above, evaluated on development world 3
  (`runs/dev-pilot/`).
- **Accuracy:** text 0.250, untrained 0.000, pilot adapter 0.250, the
  same on every workload.
- **Counterfactual edit:** the adapter followed the edited constants on
  0.167 of questions, text on 0.542. Neither ever answered the unedited
  value.
- **Cloze recall:** 0.000 for the adapter, 0.857 for text.
- **The pilot changed one planned criterion.** The 006.4 proposal's stop
  rule was "cloze recall at 8-15 below 0.5 on development". The adapter
  is trained only in the question format, and the pilot shows that cloze
  does not measure what the adapter learned: it matched text's accuracy
  with cloze at 0. Cloze is kept as a reported diagnostic. The stop rule
  is replaced below. **This change was made after seeing pilot data.**

## Held-out evaluation

**H-CLI (primary).** The frozen 006.4 protocol, unchanged:

```
run-retrieval --compiled --config e99718b8… --fresh-worlds 10
```

- The worker is `adapted_worker.py --adapter adapter-8-15.pt`.
- It serves `ivik.neural-worker/v2`. none, text and prefix-cache are the
  006.4 code; only `neural` uses the adapter.
- The identity records the adapter digests.

**H-EVAL (same seeds).** The run is:

```
evaluate.py --heldout --config untrained-8-15=8-15 \
    --config adapted-8-15=8-15:adapter-8-15.pt \
    --config adapted-all=all:adapter-all.pt
```

It records:
- accuracy;
- the **counterfactual edit**: every gold `RULE` document's constants
  changed deterministically, with the expected answer recomputed by the
  symbolic executor;
- cloze recall.

### Criteria

All intervals are paired world-cluster bootstraps with 2000 replicates
and seed 20261208.

| # | Criterion | Source | Pass if |
|---|---|---|---|
| V1 | Prefix-cache agrees with text | H-CLI `AGREEMENT` | 360/360 |
| V2 | Backbone unchanged | H-CLI `AUDIT`, H-EVAL | yes |
| V3 | H-EVAL adapted-8-15 answers equal the H-CLI neural answers | per question | 360/360 |
| **A** | adapted-8-15 − text, accuracy (non-inferiority) | H-CLI `COMPARE` | lower bound > −0.05 |
| **B** | Not answering from priors: share of counterfactual questions answered with the *unedited* value, adapted-8-15 vs none | H-EVAL | adapted-8-15 ≤ none + 0.05 (none answers the unedited value whenever it guesses it from priors) |
| **C** | Reads the content as faithfully as text: counterfactual follow rate, adapted-8-15 − text | H-EVAL | lower bound > −0.05 |
| D | adapted-8-15 − untrained-8-15, accuracy | H-EVAL | lower bound > 0, the adapter adds capability |
| E | adapted-8-15 − adapted-all, accuracy and follow rate | H-EVAL | descriptive: the remaining cost of restricting layers |

- **Criterion C was added here.** It is stricter than the proposal: the
  pilot shows B alone is easy to pass.
- **The verdict.** "Learned intermediate-layer injection matches text
  delivery" is claimed only if A, B and C all pass with V1–V3 valid. A
  pass on A and B with C failing is reported as "matches accuracy but
  reads less faithfully".
- **Inconclusive intervals.** An interval that includes the threshold is
  reported as inconclusive, never as equivalence.

**The CLI verdict line.** `VERDICT capability=` requires neural to
*exceed* text, so it can only be `yes` if the adapter beats its own
teacher. It is reported as printed, but it is not the 006.5 success
criterion. That criterion is the non-inferiority test A.

### Stop rule (replaces the cloze rule)

The trained adapters are first evaluated on development worlds 3, 7 and
11. If adapted-8-15's accuracy there is not above untrained-8-15's by more
than 0.05, the run is reported as a failure of the learned interface and
no held-out run is made.

## Known threats

- **Leakage through priors.** Rule constants are small functions of the
  seed, and question inputs carry `seed % 50`. A trained adapter could
  learn to infer constants without reading the documents. Criteria B and
  C exist for this.
- **Pack names.** They are the same in every world (`alpha`, `rev`,
  `register`, and so on), so an adapter could learn name-specific
  behaviour. The held-out worlds use held-out templates and fresh seeds,
  but the pack names do not change. This is disclosed and not
  controlled.
- **The teacher is often wrong.** On composition, procedural execution
  and induction it is near 0. The adapter can at most match text, and the
  test is non-inferiority.
- **Scale.** One 0.5B base model on CPU, as in 006.4.
