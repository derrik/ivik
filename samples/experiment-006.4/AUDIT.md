# 006.4 worker audit (2026-12-09)

This audits the worker accepted at 8f03dfcc
(`samples/experiment-006.4/weaver_worker.py`, protocol
`ivik.neural-worker/v1`). It had never run against the model, so the
defects below were not visible in acceptance: the acceptance tests used a
mock. Each defect is classed as follows:

- **fatal**: no real run could complete;
- **invalid**: a run would complete but measure the wrong mechanism;
- **accounting**: the numbers reported about the run would be wrong.

| # | Area | Defect | Class |
|---|---|---|---|
| A1 | Generation | `greedy` reads `new.shape[1]` from a 1-D tensor, so every `none` and `text` call raises. | fatal |
| A2 | Attention dimensions | The neural hook multiplies 3-D hidden states `(b, t, 896)` with 4-D grouped-query keys `(b, 2, L, 64)` under a 3-index `einsum`, which raises. It also uses the layer's *input hidden states* as queries, not the query projection, and adds a value-space result (`head_dim` 64) to the `o_proj` output (896). | fatal / invalid |
| A3 | Normalization | Knowledge attention had its own softmax, scaled by an arbitrary constant (0.5) and *added* to the layer output, instead of joining the layer's softmax. That is not KBLaM-style rectangular attention: KBLaM uses one joint softmax over knowledge and context tokens. | invalid |
| A4 | Multi-document injection | `states[position]` indexes the *document list* by *layer position*: document *i* was injected at the *i*-th injection layer, and only that document. A 3-document delivery injected one document per layer at three layers. | invalid |
| A5 | Positional encoding | Each document's keys carry RoPE positions 0..L-1. Concatenating documents gives overlapping positions, and the question also started at position 0, overlapping the knowledge. Positions were never re-assigned. | invalid |
| A6 | Full-layer KV caching | The "exact prefix cache" captured only the injection layers (8 of 24). The capture test `hasattr(past, "index")` is false for a `DynamicCache` (true only for legacy tuples), so with current transformers nothing was captured at all. A partial-layer cache passed as `past_key_values` is not a prefix cache. | fatal / invalid |
| A7 | Prefix-cache equivalence | Even with all layers, per-document caches built independently and then concatenated are not an exact prefix cache. The documents never attended to each other, their positions overlap (A5), and no attention mask covered the prefix. That arm measured a third mechanism, mislabelled as the conventional control. | invalid |
| A8 | Model identity | The identity hashed *every file* in the model directory on every POST (about 1 GB read per call). The model name was the directory basename. Nothing tied the digest to the archived checkpoint, and nothing verified the weights after the run. | accounting |
| A9 | Backbone integrity | `requires_grad_(False)` was set, but nothing measured the weights before and after the run. The "unchanged backbone" claim was unverifiable. | accounting |
| A10 | Device | The model was always on CPU in float32, which is correct for Weaver while the GPU is held by `coder.service`. Device and dtype were not reported. | accounting |

## Defects outside the worker (suite and client)

| # | Area | Defect | Class |
|---|---|---|---|
| S1 | Scoring | A reply was scored by exact match of its *entire* normalized text with the expected number. A model reply such as `"118\n\nQuestion: …"` or `"23 * 5 = 115; …"` scored wrong even when it gave the right number. | invalid |
| S2 | Workload calibration | With the questions as specified, text delivery to the pinned 0.5B model answered **1 of 66** development questions (none: 0 of 66). Every model arm was at floor, so no comparison could detect anything. Measured in a probe on development seeds 3 and 7. | invalid (uninformative) |
| S3 | Question inputs | Inputs were `20 + k·i + seed`. Frozen runs draw seeds up to 2³¹, so held-out questions would ask the model to multiply ten-digit numbers. That turns a delivery test into an arithmetic test. | invalid for frozen runs |
| S4 | Artifact keying | Per-document keying cannot express an exact prefix cache: see A7. | invalid |

## Corrections (protocol `ivik.neural-worker/v2`)

- **One attention path for all methods.** A registered attention
  implementation (`ivik_kv`) does eager attention with a causal mask over
  live tokens. Knowledge K/V, when installed for a layer, is prepended and
  fully visible, and joins **one softmax**. Grouped-query heads are expanded
  as in the stock model. Fixes A2 and A3.
- **Exact prefix cache.**
  - One artifact per ordered delivery bundle: the KV of every layer, from
    one pass over exactly the token ids text delivery processes.
  - The prompt continues at position = prefix length.
  - Verified: first-step logits are **bit-identical** to text delivery.
  - Fixes A6, A7 and S4.
- **Neural states.**
  - One artifact per document, encoded on its own.
  - At query time the documents are concatenated in delivery order, and
    each document's keys are re-rotated by its offset (RoPE composes:
    R(p+o) = R(o)R(p)).
  - The states are installed only at the injection layers; the prompt
    starts after the knowledge.
  - Verified: with injection at all layers and one document, logits are
    bit-identical to the prefix cache. A re-rotated key matches the key of
    the same document encoded at its true offset to 1.5e-5.
  - Fixes A4 and A5.
- **Identity.**
  - The model name is pinned (`qwen2.5-0.5b@060db6499f32`).
  - The model, config and tokenizer files are checked against the
    archived 006 continuation digests at start-up; the worker refuses to
    start on a mismatch.
  - A digest over all parameter tensors is taken at start-up.
    `GET /v1/audit` recomputes it, and the CLI fails closed (`neural
    worker identity changed`) if it changed during the run.
  - Fixes A8 and A9.
- **Scoring.** All model arms are scored by the integer on the reply's
  `Answer:` line; no such line counts as an abstention. Fixes S1.
- **Calibration.** A fixed worked example of an unrelated rule
  (`pack=demo`) precedes every question in every arm, including `none`.
  It carries no world knowledge. Fixes S2: with it, text delivery answers
  rule-application and revision questions, and `none` still answers none.
- **Inputs.** The seed shift is `seed % 50`. Seeds below 50, including
  every development seed, are unchanged. Fixes S3.

The v1 mock numbers in `docs/experiment-006.4.md` §8 remain what they
were: infrastructure checks of protocol v1.
