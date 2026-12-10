# 006.4 real-model results (Weaver, 2026-12-09)

All numbers here come from runs of the pinned frozen Qwen2.5-0.5B. Each
row says whether it is development, preregistered held-out, or
exploratory. The plan was fixed before the held-out run, in
[PREREGISTRATION.md](PREREGISTRATION.md) (commit `50150201`). The worker
defects found and corrected before any run are in [AUDIT.md](AUDIT.md).
None of these numbers comes from a mock.

## Setup

| | |
|---|---|
| Backbone | Qwen2.5-0.5B base @ `060db6499f32`, frozen. Parameter digest `1bdc849c…` before and after every run. |
| Runtime | CPU, float32, 8 threads, greedy, at most 48 new tokens. The GPU is held by `coder.service`. |
| Worker | `weaver_worker.py` sha256 `9f0041e6…`, protocol `ivik.neural-worker/v2` |
| Knowledge | 2–4 documents per question, about 68 tokens per bundle. Each bundle has the gold documents plus a confusable twin, which is the same rule with shifted constants. |
| Methods | **text** (documents in the prompt); **prefix-cache** (the exact 24-layer KV of the ordered bundle); **neural** (each document's KV encoded on its own, RoPE re-rotated, installed only at layers 8-15, one joint softmax); **none**; **symbolic** |
| Held-out | frozen config `e99718b8…`, 10 entropy-drawn worlds with held-out templates, 360 questions |

## Primary result (preregistered, held-out, `runs/heldout/`)

| Arm | rule-app. | proc.-exec. | composition | revision | conflict | induction | overall |
|---|---|---|---|---|---|---|---|
| none | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | **0.000** |
| text | 0.917 | 0.000 | 0.050 | 0.883 | 0.200 | 0.000 | **0.342** |
| prefix-cache | 0.917 | 0.000 | 0.050 | 0.883 | 0.200 | 0.000 | **0.342** |
| neural (8-15) | 0.000 | 0.000 | 0.000 | 0.033 | 0.000 | 0.000 | **0.006** |
| symbolic | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | **1.000** |

Paired world-cluster bootstrap, 2000 replicates, seed 20261208:

| Contrast | Delta | 95% interval |
|---|---|---|
| K1 text − none (the suite detects knowledge use) | +0.342 | [+0.314, +0.369] |
| K2 prefix-cache − text (control validity) | 0.000 | [0.000, 0.000]; same answer on **360/360** |
| **P1 neural − text** | **−0.336** | **[−0.367, −0.308]** |
| **P2 neural − prefix-cache** | **−0.336** | **[−0.367, −0.308]** |

`VERDICT capability=no efficiency=no`. The validity checks all passed:
- `AUDIT unchanged=yes`;
- the worker identity matches the preregistration;
- prefix-cache agreed with text 360/360.

Neural(8-15) gave the same answer as `none` on 273 of 360 questions. It
behaves as if no knowledge were delivered. On revision, text and
prefix-cache gave 53/60 correct with 0 stale answers, after 10
invalidations and rebuilds per arm. Neural got 2/60.

## Decomposition (preregistered secondary, same held-out seeds)

Each contrast was measured with the full delivered bundle and with the
gold documents only.

| Contrast | Delivered | Gold-only |
|---|---|---|
| text | 0.342 | 0.400 |
| all-layer modular states | 0.172 | 0.461 |
| 8-15 (primary range) | 0.006 | 0.006 |
| 8-23 (selected on development) | 0.092 | 0.214 |
| **S1** all-layer − text | −0.169 [−0.206, −0.136] | **+0.061 [+0.019, +0.094]** |
| **S2** 8-15 − all-layer | −0.167 [−0.200, −0.131] | **−0.456 [−0.472, −0.439]** |
| **S3** 8-23 − text | −0.250 [−0.281, −0.219] | −0.186 [−0.244, −0.136] |
| **S4** diagnostic 8-15 vs CLI neural | same answer 360/360 (text 360/360) | |

Cloze: each `RULE pack=P` document was delivered in its bundle, and the
model had to complete the rule's two constants. There were 70 documents.

| none | text | all-layer | 8-15 | 8-23 |
|---|---|---|---|---|
| 0.000 | 0.571 | 0.543 | **0.014** | 0.557 |

By workload, on held-out:

- **Gold-only, single-document workloads.** All-layer matches text exactly:
  - rule-application 56/56;
  - revision 57/57.

  This is expected: one document at all layers is bit-identical to the
  prefix cache, and so to text.
- **Gold-only conflict.** The whole S1 gain comes from conflict: 52/60
  versus text's 29/60. Conflict questions deliver two contradicting
  documents. Encoded separately, the model resolves them more often. This
  is observed, not explained, and it is one workload.
- **Delivered rule-application.** All-layer modular falls from text's
  55/60 to 20/60. Ten of its answers are the confusable twin's value; text
  gives no twin answer.

## Classifying the failure

- **Not an implementation failure.** Every implementation check passed:
  - prefix-cache reproduced text bit-for-bit, both in its logits and in
    360/360 answers;
  - one document injected at all layers is bit-identical to the prefix
    cache;
  - re-rotated keys match jointly encoded keys to 1.5e-5;
  - the diagnostics reproduced the CLI's answers 360/360;
  - the weights were unchanged.

  Gold-only all-layer injection performs as well as text, so the code
  that builds, positions, installs and attends to knowledge states is
  correct.
- **An architectural failure of training-free restricted injection.** The
  same states that work at all 24 layers do nothing at layers 8-15:
  - S2 gold-only is −0.456;
  - cloze recall is 1/70.

  The frozen model reads in-context content through attention at layers
  outside 8-15. Its downstream layers expect that the content was also
  visible at those layers, and nothing in the frozen weights
  compensates. Extending the range upward (8-23) recovers cloze recall
  (0.557, at the level of text) but not application (0.214 gold-only):
  - the model can copy the constants;
  - it does not use them when it computes the answer.

  Development showed the same pattern: 0-7 scored 0.000 and 16-23 scored
  0.019.
- **A separate, smaller architectural cost of modular encoding.**
  Independently encoded documents never attend to each other, so the
  confusable twin interferes: S1 delivered is −0.169. With no distractor
  this cost disappears. The documents carry no shared prefix, and each
  starts its own attention-sink token; whether that contributes is
  **untested**.

## Efficiency (exploratory, `runs/latency.json`)

This benchmark is not preregistered and is not part of the verdict. It
used repeated world text as knowledge, with no other CPU load; each cell
is the median of 5 runs.

| Knowledge tokens | text TTFT | prefix-cache TTFT | neural 8-15 TTFT | neural all TTFT | prefix bytes | neural 8-15 bytes |
|---|---|---|---|---|---|---|
| 64 | 189 ms | 124 ms | 123 ms | 124 ms | 1.6 MB | 0.5 MB |
| 256 | 382 ms | 127 ms | 125 ms | 126 ms | 6.3 MB | 2.1 MB |
| 1024 | 1760 ms | 142 ms | 128 ms | 138 ms | 25 MB | 8.4 MB |
| 4096 | 13968 ms | 338 ms | 198 ms | 355 ms | 101 MB | 34 MB |

Notes:
- **Decode cost.** Per-token decode cost at 4096 knowledge tokens was
  81 ms for text, 73 ms for prefix-cache and 67 ms for neural 8-15.
- **Neural assembly.** The neural method spends a small per-question cost
  re-rotating and concatenating states: 23 ms at 4096 tokens with 8
  layers.
- **The suite's own bundles are short** (about 68 tokens), so per-question
  latency there is decode-bound and equal across arms: 2.17–2.26 s.
- **The cheapest delivery is the conventional prefix cache.** Its first
  token comes 1.5× (64 tokens) to 41× (4096 tokens) faster than text's, with identical answers. Neural
  8-15 is faster again by 140 ms at 4096 tokens and uses a third of the
  memory, but it delivers no knowledge.
- **The CLI's latency ratio cannot show this.** The held-out
  `latency_ratio` compares end-to-end question latency including compile,
  and was 0.984 against text. On the suite's short bundles that is near
  parity by construction.

Memory: the whole worker process peaked at 3.5 GB RSS. Live artifacts per
world peaked at 13.1 MB (prefix-cache bundles) and 2.7 MB (neural,
per-document). Artifacts compiled on held-out:

| Method | Artifacts | Mean compile time | Mean size | Invalidated by revision |
|---|---|---|---|---|
| prefix-cache bundles | 90 | 111 ms | 1.6 MB | 10 |
| neural per-document | 160 | 68 ms | 179 KB | 10 |

## Limitations

- **Backbone.** One 0.5B *base* model, on CPU. Three of six workloads are
  at floor for **every** model arm, text included: procedural execution,
  induction and composition (text 0.050). On this backbone the suite only
  discriminates on rule-application, revision and conflict. Nothing here
  says how a larger model would behave.
- **Prompt and scoring changes.** A fixed worked example and
  `Answer:`-line scoring were added (AUDIT.md S1, S2). Without them every
  model arm, text included, is at floor, so they were necessary. They are
  still a deviation from the accepted design.
- **Layer ranges.** One primary range (8-15) was pre-specified. Other
  ranges were swept only on development worlds. 8-23 was tested on
  held-out as a dev-selected hypothesis; it was not tuned on held-out.
- **Sample size.** Ten held-out worlds. The intervals are world-cluster
  bootstraps over 10 clusters.
- **Unexplained conflict gain.** The modular conflict gain (gold-only) is
  one workload's observation and has no tested explanation.
- **Worker fingerprint.** The worker is not part of the frozen config's
  code fingerprint. Its identity is recorded in each run's `config.json`
  and checked against the preregistration after the run.
- **Latency.** The latency figures come from one machine and are
  exploratory. Time to first token on GPU would differ in absolute terms.
- **Mock runs.** The v1 mock numbers in `docs/experiment-006.4.md` remain
  infrastructure checks.

## Is further neural-interface research justified?

**Training-free injection restricted to intermediate layers: no.** It was
implemented correctly, verified against exact controls, and failed on
held-out data. A mechanism explains the failure: knowledge is read
outside the injected layers. Further layer-range search or training-free
variants of the same idea are not justified.

**All-layer modular states (per-document KV reuse): only as a known
technique, not as IVIK's neural interface.** They equal the prefix cache
for one document and suffer distractor interference across documents.
That is the parallel-encoding problem the KV-reuse literature already
studies. The exact prefix cache is the efficiency baseline to beat: it
gives text's answers and an order-of-magnitude faster first token on long
knowledge.

**A bounded learned-interface follow-up: yes, as one decisive
experiment.** The question it settles is whether layer restriction is
fundamentally incompatible with a frozen backbone, or only incompatible
when *training-free*. KBLaM itself does not use the backbone's own frozen
KV. It *learns* linear adapters that map knowledge encodings into
key/value space, and a separate knowledge query projection. The
006.4 design's training-free restriction was therefore stricter than the
method it cites.

## Proposed follow-up 006.5 (not run, requires approval)

*Later note: this follow-up was run as 006.5 with a revised
preregistration. See `../experiment-006.5/RESULTS.md`. The proposal below
is kept as written.*

- **Trainable part.** A low-rank adapter per injected layer on the
  document key/value states, at layers 8-15:
  - rank 16 on the 128-dimensional KV (2 KV heads × 64);
  - separate adapters for keys and values;
  - a scalar gate per layer.

  That is about 66k parameters. The backbone stays frozen and
  digest-audited.
- **Training data.**
  - Generated worlds from a seed range disjoint from all evaluation seeds
    (for example 10⁶ + i);
  - **development templates only**, so held-out templates are never seen;
  - the loss is next-token loss on the `Work`/`Answer` lines with
    knowledge delivered only as neural states. Distilling text delivery's
    logits is an optional second objective.
- **Budget.**
  - At most 2,000 optimizer steps, batch 4, on CPU: about 1–2 hours,
    measured before the run.
  - No paid API calls. No GPU unless `coder.service` is stopped with the
    user's approval.
- **Controls, on the 006.4 frozen protocol and fresh held-out worlds.**
  - text and prefix-cache, as upper references;
  - the untrained (identity) adapter, which equals 006.4 neural;
  - the same adapter trained at all layers;
  - a **counterfactual swap**: knowledge from a different world with the
    same rule family. Accuracy must fall to `none`, which shows the
    adapter reads document content rather than memorizing rule families
    from training.
- **Preregistered criteria.**
  - **Success:** the trained 8-15 adapter's lower bound against text is
    > −0.05 on held-out, and the counterfactual swap is ≤ `none` + 0.05.
  - **Stop:** cloze recall at 8-15 stays below 0.5 on development after
    the full budget. That would mean restricted injection fails even
    with a learned interface at this scale.
- **Optional training-free check before any training** (dev only, about
  1 hour): encode documents behind a shared prefix, to test the
  attention-sink explanation of modular interference (S1 delivered).
  This bears only on the modular cost, not on the primary failure.
