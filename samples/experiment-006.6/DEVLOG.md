# 006.6 development log

This file records development work in time order. All of it is on
**train and dev splits only**; no held-out world has been drawn. It
does not count as evidence for any held-out claim.

## 2026-12-09/10: backbone screen

See `SELECTION.md`. The selected backbone is Qwen3-4B-Instruct-2507,
bf16 on CUDA. `coder.service` was stopped at 21:03 with the user's
authorization.

## 2026-12-10: training-free development baseline (`runs/dev-baseline/`)

**Setup.** `evaluate.py` on dev seeds 1-6, 360 questions. The arms are
none, text, prefix, modular and symbolic, with counterfactuals for text
and modular.

**Code version.** The run used the `evaluate.py` revision before the
interface wiring. The later edit changed only how interface artifacts
are sized and how compressed caches are laid out. Neither applies to
the arms in this run.

| Arm | Accuracy | Counterfactual follow (n=358) | KV per question | Artifacts per world |
|---|---|---|---|---|
| none | 0.003 | – | 0 | – |
| text | 0.983 | 0.989 | – | – |
| prefix | 0.986 | – | 253 tokens | 60 compiles, 2.23 GB |
| modular (training-free) | **0.239** | 0.221 | 253 tokens | 33 compiles, 164 MB |
| symbolic | 1.000 | – | – | – |

**Prefix cache vs text.**
- Answers agree 356/360 and replies agree 214/360. The divergence is
  bf16 numerics: chunked and one-pass prefill differ by a relative
  0.3% at layer 0, growing to 3-7% at the last layers.
- At one measured step, the next-token logits differed by at most 0.88
  on a top logit of 43.75, with the same argmax.
- The contrast is +0.003 [−0.006, +0.011].

**Modular encoding without training collapses.**
- Contrast with text: −0.744 [−0.767, −0.722].
- Follow rate: −0.768 [−0.792, −0.744].
- Even single-gold rule questions drop to 3/36. Long registry documents
  survive better: aggregate 34/36, lookup 20/36.
- The replies show **binding failures**: the reader applies a constant
  from another unit's document. In two cases it "corrected" the gold
  document with a neighbour's number.
- 006.4 measured −0.169 for the same effect at 0.5B, so the effect is
  much larger at 4B.

**Diagnostic: the rotation is not the cause.** Rule, lookup and chain
questions of dev world 1 (n=18) were run two ways:
- re-rotated modular: 4/18 correct;
- each document encoded directly at its true bundle offset, with no
  rotation: 6/18 correct.

The two agree on 11/18 answers. The collapse comes from encoding each
document independently, not from re-rotation.

**Timing on this short knowledge**, about 253 tokens: median TTFT is
text 44.5 ms against prefix and modular 20.0 ms. Decoding dominates the
total, at about 3 s per question for every arm.

**Integrity.** The backbone was unchanged.

## 2026-12-10: learned compilers (`interfaces.py`, `train.py`)

**Design.**
- **The reader** is the unmodified backbone, which answers.
- **The compiler** is the same backbone plus rank-16 LoRA on q/k/v/o,
  attached through forward hooks. It is active only while a document is
  encoded, so the backbone's `state_dict` and digest are untouched.
- **Interface kinds:**
  - `modular`: all document tokens' KV is kept;
  - `compressed`: 8 learned memory tokens are appended, and only their
    KV is kept.
- **Size.** 11.8M trainable parameters, 0.3% of the backbone.

**Checks.**
- A rank-0 modular compiler is bit-identical to the engine's modular
  arm.
- Rank 16 at zero initialisation is also bit-identical.
- Gradients reach every LoRA matrix except layer 35's q and o. Those
  receive none, as they must: the last layer's outputs feed no KV.
- A step takes 0.5-1.0 s per example at about 11 GB peak.

**Settings, fixed before any training run, with no tuning:**
- rank 16, lr 2e-4, memory lr 1e-3, AdamW;
- batch 4, 1,500 steps, seed 0;
- 8 memory slots; the final checkpoint is used;
- a pool of 60 **train** worlds (train names, train templates), with
  only teacher replies whose answer is correct.

The development evaluation is on dev seeds 1-6 (unseen names, unseen
templates), against text, modular and an untrained-compressed control.
