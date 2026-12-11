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

## 2026-12-10: training runs

**Pool.**
- 60 train worlds gave 3,600 questions. The teacher (text delivery)
  answered 3,532 correctly; 68 were dropped.
- Batched greedy generation took 2,169 s.

**Modular compiler.**
- 1,500 steps in 2,550 s.
- Smoothed loss fell from 0.209 at step 50 to 0.106.
- The backbone was unchanged.
- Compiler sha256 `5a9459d5…`.

**Compressed compiler, attempt 1: failed.**
- It ran out of GPU memory in `loss.backward()` at step 715 of 1,500,
  when the smoothed loss was 0.217.
- The allocator log shows 674 MB reserved but unallocated against a
  396 MB request. That points to fragmentation. 472 MB is held by the
  workbench API, which stays up.
- Its logs and step-500 checkpoint are kept in
  `$H/logs/compressed-attempt1/`. None of its weights are used.

**Change after the failure.** This is a robustness change, not a
setting change.
- `train.py` now discards a whole step if it runs out of memory: no
  partial gradients are applied, and the batch draw is not repeated.
- It counts such steps in `oom_skipped_steps`.
- The pipeline sets `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
- The modular run used the earlier `train.py`. Any out-of-memory error
  would have stopped that run, so it had no discarded steps.
- Compressed training restarted from scratch with the same settings and
  seed.

**Compressed compiler, attempt 2.**
- 1,500 steps in 2,578 s, with no discarded steps.
- Smoothed loss reached 0.188, against modular's 0.106.
- The backbone was unchanged.
- Compiler sha256 `49e0af40…`.

**Artifacts.** Stored in `$H`, not in git: the compiler weights are
47 MB each. File sha256s are in `runs/dev-learned/artifacts.sha256`:
- `pool.pt`: `b1c5e909…`
- `modular.pt`: `e5a526e8…`
- `compressed.pt`: `454b1e3b…`

## 2026-12-10: learned compilers on dev (`runs/dev-learned/`)

**Setup.**
- Dev seeds 1-6, n=360: unseen names, unseen templates.
- Code is at the digests in `code.sha256`; `evaluate.py` is `808f02d4…`
  (as committed in `17a21911`).

| Arm | Accuracy | CF follow (n=358) | KV per question | Artifact bytes per world |
|---|---|---|---|---|
| text | 0.983 | 0.983 | 253 (prefill) | - |
| modular, training-free | 0.239 | - | 253 | 164 MB |
| **modular-learned** | **0.981** | **0.961** | 253 | 164 MB |
| compressed-learned (8 slots) | 0.344 | 0.288 | 84 | 38.9 MB |
| compressed, untrained | 0.003 | 0.000 | 84 | 38.9 MB |

No arm ever answered the pre-edit value, except one untrained answer.

**Contrasts against text**, world-cluster bootstrap (seed 20261210):
- modular-learned, accuracy: −0.003 [−0.019, +0.014];
- modular-learned, CF follow: −0.022 [−0.042, −0.006];
- compressed-learned, accuracy: −0.639 [−0.669, −0.600];
- compressed-learned, CF follow: −0.696 [−0.738, −0.652].

**Learned modular.** Training recovers the collapse of independent
encoding: from 0.239 to 0.981. On dev accuracy, no difference from text
is detectable; this is not a demonstration of equivalence. Answers agree
with text on 349/360.
- **The 7 misses:**
  - 2 induction replies hit the 768-token cap before the answer line;
  - 2 conflict replies misbound a source's unit name, e.g. reading
    "Source sevik states: unit lenuk" as "unit pusus";
  - 2 procedure replies; text was also wrong on one of them;
  - 1 aggregate reply.
- **Counterfactual follow** is lower than text's by a small amount, and
  the interval excludes 0. The 14 failures are spread across reference,
  procedure, induction and conflict.

**Compressed with 8 slots** holds unit rules (rule 22/36,
conflict 25/36, revision 26/36). It loses 14-row registries almost
entirely (lookup 1/36, join 1/36, aggregate 2/36): 8 slots cannot carry
14 name/value pairs at this training budget. The untrained control
at 0.003 shows that what compressed carries is learned.

**Timing.** Median TTFT:
- text 44.5 ms;
- every cached arm 19-20 ms.

At about 253 knowledge tokens, decode dominates, at 2.6-3.2 s per
question.

**Integrity.** The backbone was unchanged across the whole evaluation.

**Next, still development:**
- the 24-document widened delivery on dev seeds 1-3 (`--width 24`), to
  test composition beyond the training width;
- `costbench.py`, to measure miss and hit costs and bytes as the bundle
  grows.

## 2026-12-10: width stress and cost benchmark (dev)

### `runs/dev-wide/`: 24 documents per question

Every delivery is widened with non-gold world documents (`suite.widen`).
The run uses dev seeds 1-3, n=180.

| Arm | Accuracy | CF follow | Contrast with text, accuracy |
|---|---|---|---|
| text | 0.950 | 0.917 | - |
| modular-learned | 0.817 | 0.772 | −0.133 [−0.250, −0.067] |
| compressed-learned | 0.072 | 0.083 | −0.878 |

- The CF-follow contrast for modular-learned is −0.144 [−0.200, −0.067].
- **Induction collapses:** 7/18 against text's 18/18. The compiler was
  trained only on 6-document bundles, and composition does not
  extrapolate to 24.
- **Median TTFT:** text 107 ms, modular-learned 24.5 ms.

### `runs/costbench/` v1 (`costbench-v1.json`)

| Documents | Tokens | Text TTFT | Prefix hit | Modular hit | Prefix miss | Modular miss |
|---|---|---|---|---|---|---|
| 24 | 940 | 106 ms | 23 ms | 55 ms | 0.11 s | 0.52 s |
| 96 | 3,313 | 378 ms | 35 ms | 170 ms | 0.39 s | 2.10 s |

- **Decode** is 15-18.5 ms/token. Compressed is 15.7 against 18.5 at
  192 documents: less attention over 1,572 rather than 6,603 positions.
- **At 384 documents** every cached arm ran out of memory.
- **Stream**: 400-document library, 1,000 questions × 24 documents, no
  repeated bundle.

  | Arm | Stored | Time to first tokens |
  |---|---|---|
  | modular | 2.2 GB | 64 s |
  | prefix | 139 GB | 138 s |
  | text | 0 | 106 s |

**Diagnosis.**
- **Modular hits were slow** because assembly re-rotated each document
  separately: about 8 small GPU ops per layer per document.
- **Encoding computed full-vocabulary logits.** `Engine.encode` called
  the LM head, computing logits for every encoded token and then
  discarding them. This inflated prefix and training-free modular miss
  costs, and caused the 384-document out-of-memory error.
- **There was a redundant copy.** `Engine.cache` cloned tensors that
  `DynamicCache` copies anyway.

### Engine changes, verified bit-identical

The changes:
- `encode` runs the base model, without the LM head;
- `assemble_at` rotates all artifacts in one batched op per layer, with
  the same fp32 element math;
- the extra clone is removed.

The check ran on 20 dev questions, 2 of them widened to 24 documents.
Everything matched the previous code exactly (`torch.equal`):
- prefix KV;
- per-document KV;
- assembly for modular, modular-learned and compressed-learned (20/20
  each);
- generated replies.

### Development iteration: width-mixed training (decided before its results)

**Training.**
- The pool uses train seeds 61-120, a fresh 60 worlds. Each question's
  delivery is widened to 6, 12 or 24 documents, drawn by a seeded RNG.
- Training continues from `modular.pt` for 1,000 steps, with the same
  lr and batch.
- Gradients flow through at most 6 documents per item: gold first, then
  random others. The other documents are compiled by the same compiler
  without gradient.
- The output is `modular-wide.pt`.

**Selection rule for the held-out modular compiler, fixed now.**
- `modular-wide` is preregistered if, on dev:
  - its width-24 accuracy contrast with text (seeds 1-3) has a higher
    point estimate than modular-learned's −0.133; and
  - its standard-width accuracy contrast (seeds 1-6) is at least −0.02.
- Otherwise `modular.pt` is preregistered.
- Either way, the other compiler's dev numbers are reported.

The compressed compiler is not retrained. It stays a descriptive arm.

## 2026-12-10: width-mixed compiler on dev (`runs/dev-wide-trained/`)

**Pool and training.**
- **Pool:** train seeds 61-120, widths 6/12/24. 3,485 kept and 115
  dropped; teacher generation took 3,212 s.
- **Training:** 1,000 steps from `modular.pt` in 2,364 s. Smoothed loss
  0.113. The backbone was unchanged.
- **Discarded steps:** 17 steps ran out of memory and were discarded
  whole, as designed. The batch draws continued.
- **Artifacts:** `modular-wide.pt` sha256 `fadeeb92…`; compiler sha
  `cefb3e07…`; `pool-wide.pt` `29afe9b6…`.

| Dev | text | modular (6-doc training) | modular-wide |
|---|---|---|---|
| 24 docs, seeds 1-3: accuracy | 0.950 | 0.817 | 0.922 |
| 24 docs: contrast with text | - | −0.133 [−0.250, −0.067] | −0.028 [−0.050, +0.017] |
| 24 docs: CF follow contrast | - | −0.144 | −0.044 [−0.083, −0.017] |
| 6 docs, seeds 1-6: accuracy | 0.983 | 0.981 | 0.919 |
| 6 docs: contrast with text | - | −0.003 [−0.019, +0.014] | −0.064 [−0.100, −0.031] |
| 6 docs: CF follow contrast | - | −0.022 | −0.076 [−0.097, −0.053] |

Width-mixed training fixes most of the 24-document loss, with induction
at 15/18 against 7/18. It costs standard-width accuracy, mainly on
chain: 24/36.

**Selection, by the rule fixed above.** modular-wide's standard-width
contrast, −0.064, is below −0.02. **`modular.pt` is therefore the
preregistered primary compiler.** modular-wide is carried into held-out
as a disclosed secondary arm, which carries no verdict weight.

### Cost benchmark v2 (`runs/costbench/costbench.json`): dev library, new engine

| Documents | Prefix hit | Modular hit | Compressed hit | Text TTFT |
|---|---|---|---|---|
| 6 | 19.7 ms | 21.2 ms | 20.3 ms | 42 ms |
| 24 | 23.0 ms | 25.7 ms | 21.4 ms | 106 ms |
| 96 | 32.9 ms | 42.7 ms | 26.5 ms | 378 ms |
| 192 | 47.3 ms | 72.9 ms (learned: 127 ms) | 34.0 ms | 790 ms |

- **Compressed decode** at 192 documents is 15.7 ms/token, against 18.5
  for full KV.
- **At 384 documents** prefix now fits: 76 ms hit, 1.9 GB. The
  per-document arms still ran out of memory: the artifacts plus the
  assembled copy plus the cache copy exceed the free VRAM.
  `costbench.py` now frees artifacts between repeats.
- **Stream** (400 documents, 1,000 questions × 24, no repeated bundle):

  | Arm | Compiles | Stored | Time to first tokens |
  |---|---|---|---|
  | prefix | 1,000 | 139 GB | 128 s |
  | modular-learned | 400 | 2.2 GB | 34 s |
  | compressed | 400 | 0.47 GB | 30 s |
  | text | - | - | 106 s |

### Bug found and fixed: counterfactual edits depended on PYTHONHASHSEED

**Cause.** `suite.counterfactual` iterated `set(gold)`, and string-set
order varies between processes. The seeded draws therefore went to the
gold documents in a different order each run, and occasionally produced
no change at all.

**Effect on the dev numbers.** Within one `evaluate.py` run every arm
gets the same edited documents (computed once per question), so every
paired CF contrast reported above is valid. CF items are **not**
comparable across runs: 358, 358 and 357 edited questions in the three
standard runs, with different edits.

**Fix.** `sorted(set(gold))`. Deliveries, widenings and counterfactuals
now hash identically under PYTHONHASHSEED 1, 2 and 3. This ran on dev
seeds 1-2 and held-out seed 1001; held-out content was hashed, not
viewed.

The held-out analysis compares only arms from the same run.

### Analysis dry run

`analyze.py` was run on dev data merged into the held-out layout, plus
real `replay.py` runs on 6 and 4 dev questions.
- The replay reproduced every recorded answer, including one wrong
  answer.
- All criteria computed. The merged CF contrasts were invalid, by the
  bug above; within-run values are in the tables.
- `analyze.py` now skips CF rows that lack an arm.

### Held-out as-run results and the shared-header bug

The as-run pipeline finished in 8 h 23 min, exit 0. `runs/heldout/` is
committed unchanged.

V3 passed at exactly the threshold: the replay agreed with 54/60
recorded `modular-learned` answers on the standard condition, against
60/60 for text, prefix and wide `modular-learned`. The cause was a
LoRA-carrying shared header cached on the engine. The full account is
deviation 1 in `PREREGISTRATION.md`.

**Confirmation.** With the clean header restored, the six disagreeing
replies reproduced byte for byte.

**Fix and rerun.** After the `interfaces.py` fix, a learned compile run
first leaves a bit-identical clean header. The corrected wide condition
and both replays run as `scripts/heldout-corrected.sh`.

### Corrected run and results

`scripts/heldout-corrected.sh` finished in 3 h 47 min, exit 0, with all
20 digests OK.
- **Replay:** every arm agrees 60/60 with the recorded answers, in both
  conditions.
- **Text arm:** its 480 wide replies and 480 counterfactual replies are
  byte-identical to the as-run wide evaluation.

| Contrast (24 documents) | Corrected | As-run |
|---|---|---|
| H3 | −0.035 [−0.081, +0.002] | −0.069 [−0.110, −0.027] |
| H4 | −0.056 [−0.094, −0.023] | −0.075 [−0.119, −0.038] |

Both are inconclusive in both runs. The verdicts are unchanged. Results
are in `RESULTS.md`.
