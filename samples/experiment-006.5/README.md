# Experiment 006.5: learned knowledge interface

006.5 is the bounded follow-up to 006.4. It asks whether a 65k-parameter
learned adapter on the 006.4 neural states makes injection at layers
8-15 work, with the backbone frozen. The 006.4 worker and results are
unchanged.

**Result (held-out, 10 worlds, 360 questions).**
- The trained 8-15 adapter scored 0.289 against text's 0.342 and the
  untrained adapter's 0.014.
- Non-inferiority to text is **inconclusive**: −0.053 [−0.083, −0.025]
  against a −0.05 margin.
- It follows counterfactually edited documents **less faithfully** than
  text: −0.121 [−0.158, −0.087], which fails criterion C.
- It never answers from priors.
- The same adapter at all 24 layers shows no detectable difference from
  text: −0.003 [−0.019, +0.014] accuracy and −0.017 [−0.050, +0.021]
  follow. That is not a demonstration of equivalence.

See `RESULTS.md`.

| File | Contents |
| --- | --- |
| `adapter.py` | The adapter (low-rank key and value maps, with keys in the pre-RoPE frame, plus a per-layer knowledge logit bias), and the 006.4 attention path plus that bias. An untrained adapter is bit-identical to 006.4 neural. |
| `train.py` | `pool` builds the training data: text-delivery teacher continuations and their top-32 log-probabilities, on training seeds 1,000,000+ with development templates. `train` trains the adapter by distillation. |
| `evaluate.py` | Accuracy, counterfactual-edit and cloze probes per configuration, with world-cluster bootstrap contrasts |
| `analyze.py` | The preregistered held-out criteria V1-V3 and A-E from the CLI report and the evaluate.py output |
| `scripts/error_patterns.py` | Descriptive classification of rule-application losses (procedure vs constant errors) |
| `RESULTS.md` | Held-out results, classification, limitations, and whether to continue |
| `adapted_worker.py` | The 006.4 worker with an adapter on the `neural` method, serving the same `ivik.neural-worker/v2` protocol so the frozen 006.4 CLI protocol runs unchanged |
| `PREREGISTRATION.md` | The plan, committed before any held-out world is drawn |
| `runs/` | The development pilot (`dev-pilot/`) and the held-out runs (`heldout/`) |

The training pool (`pool.pt`, 19 MB, sha256 `815ff30d…38ff`) is not
committed. It is rebuilt exactly by:

```
train.py pool MODEL_DIR pool.pt --worlds 40
```

Greedy decoding on CPU in float32 is deterministic on Weaver.
