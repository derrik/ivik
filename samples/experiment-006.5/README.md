# Experiment 006.5: learned knowledge interface

006.5 is the bounded follow-up to 006.4. It asks whether a 65k-parameter
learned adapter on the 006.4 neural states makes injection at layers
8-15 work, with the backbone frozen. The 006.4 worker and results are
unchanged.

| File | Contents |
| --- | --- |
| `adapter.py` | The adapter (low-rank key and value maps, with keys in the pre-RoPE frame, plus a per-layer knowledge logit bias), and the 006.4 attention path plus that bias. An untrained adapter is bit-identical to 006.4 neural. |
| `train.py` | `pool` builds the training data: text-delivery teacher continuations and their top-32 log-probabilities, on training seeds 1,000,000+ with development templates. `train` trains the adapter by distillation. |
| `evaluate.py` | Accuracy, counterfactual-edit and cloze probes per configuration, with world-cluster bootstrap contrasts |
| `adapted_worker.py` | The 006.4 worker with an adapter on the `neural` method, serving the same `ivik.neural-worker/v2` protocol so the frozen 006.4 CLI protocol runs unchanged |
| `PREREGISTRATION.md` | The plan, committed before any held-out world is drawn |
| `runs/` | The development pilot and, later, the held-out runs |

The training pool (`pool.pt`, 19 MB, sha256 `815ff30d…38ff`) is not
committed. It is rebuilt exactly by:

```
train.py pool MODEL_DIR pool.pt --worlds 40
```

Greedy decoding on CPU in float32 is deterministic on Weaver.
