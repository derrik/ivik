# 006.6 plan: scaling the learned knowledge interface (2026-12-09)

This is the working plan, written before any model was run. The
preregistration (`PREREGISTRATION.md`) will be committed before any
held-out world is drawn. It will freeze the arms, criteria and code
digests.

## Starting point: 006.4 and 006.5 (commit `ca3ac8b8`)

All results are on Qwen2.5-0.5B base, CPU.

**Text delivery is weak.** It reaches 0.342 held-out. Composition,
procedural execution and induction are near 0, so most workloads carry
no information about delivery.

**Exact prefix caching:**
- gives text-identical answers, 360/360;
- has a first token up to 41× faster at 4,096 knowledge tokens.

**Training-free injection at layers 8-15 fails**, at 0.006.

**A 65k learned adapter:**
- At layers 8-15 it reaches 0.289. Non-inferiority to text is
  inconclusive, and it follows edits less faithfully than text.
- At all layers there is no detectable difference from text.

**Modular per-document encoding costs accuracy under distractors**,
training-free, by −0.169.

**No neural arm has shown an advantage over the prefix cache.**

## Question

At a scale where text delivery actually reasons, does learned neural
knowledge consumption give a practical advantage over exact prefix
caching? The advantage can be:
- **capability:** what it can answer;
- **efficiency:** compute, memory and bytes per query, amortized over
  reuse.

## Where an advantage over the prefix cache could come from

An exact prefix cache is only reusable for an identical token prefix.
Three mechanisms could beat it:

1. **Modular reuse.**
   - Encode each document once, independently of the others.
   - Combine any subset in any order at query time, with no re-encoding.
   - When bundles vary per question, the prefix cache re-encodes almost
     everything.
   - The known cost is missing cross-document attention, measured at
     −0.169 training-free in 006.4.
   - A learned interface on the frozen backbone may close it:
     - a KV adapter, as in 006.5;
     - a shared attention-sink header;
     - optionally learned link tokens.
2. **Compression.**
   - Each document's KV is reduced to *k* learned memory slots, from
     soft memory tokens appended while encoding it.
   - This shrinks artifact bytes and per-query attention by
     len(doc)/*k*.
3. **Layer restriction.** States are stored for a subset of layers.
   006.5 showed this is less faithful at 0.5B, so it is secondary here.

## Phases and gates

### Phase 1: backbone selection (dev only)

**Candidates.** Dense full-attention models that fit 16 GB with
training headroom:
- **Qwen3-4B-Instruct-2507**, the primary candidate;
- Qwen3.5-4B and Gemma-4-E4B, as capability references.

**Why the references are not primary.** Qwen3.5 has 24 of 32 layers
with linear attention, and Gemma-4 uses 512-token sliding windows. Both
make per-document KV injection and compression inapplicable in most
layers.

**The screen.** Text and none on:
- the 006.4 dev worlds (legacy suite);
- the 006.6 suite dev split.

**Larger dense references.** Added at the user's suggestion: Qwen3-8B
and Qwen3-14B, the same architecture as the 4B. They are screened with
the model split between GPU and CPU (`--gpu-mem`), which is slower but
exact.

**The selection rule.** The smallest candidate that clears the gate is
selected, unless a larger one is clearly better on the hard workloads.
Training cost grows with offload.

**The gate.** On the 006.6 dev suite, the selected backbone's text
delivery must be at least 0.60 overall and at least 0.50 on each of
chain, reference, procedure and induction. If no candidate passes, the study stops before anything is trained and
reports why.

### Phase 2: worker and exact controls

**Port the 006.4 v2 worker to the selected backbone on CUDA.** Methods:
- none, text, prefix-cache;
- modular raw (per-document KV, all layers, RoPE re-rotated, shared
  header);
- modular adapted;
- compressed.

**Exact controls:**
- the prefix cache agrees with text;
- single-document modular encoding equals the prefix cache;
- re-rotation error is bounded.

On CUDA bf16, bit-identity may not hold across different kernel shapes,
so agreement is *measured* and reported, not assumed.

**The backbone parameter digest** is checked at start and end.

### Phase 3: development baselines, training-free

On the dev split:
- text, prefix-cache, modular raw and symbolic;
- the counterfactual edit;
- measured artifact bytes, TTFT, and amortized cost per query under the
  suite's reuse pattern.

### Phase 4: learned interfaces

Training uses the **train** split only:
- the train name inventory;
- the train template family.

The objective is distillation from text delivery, as in 006.5, with
the backbone frozen. Two interfaces are trained:
- modular adapted;
- compressed, with a fixed *k*.

They are checked on dev, which has unseen names and unseen templates.

### Phase 5: preregistration, then held-out

The held-out split has its own name inventory and template family, and
seeds are drawn fresh. Two evaluation paths must agree on every answer:
- the worker over HTTP;
- in-process.

Answer keys come from structured specs. The symbolic control parses
text only.

## Measures

- **accuracy**, overall and by workload;
- **counterfactual faithfulness:** gold constants are edited and the
  answer recomputed;
- **revision:** one document is replaced, and only its artifact is
  recompiled;
- **generalization:** unseen identifiers and unseen templates;
- **artifact size**, in bytes per knowledge token and per document;
- **amortized inference cost:** encode work plus query work per
  question, under:
  - the suite's bundle reuse pattern;
  - a long-knowledge stress pattern.

## Constraints

- Local only. No paid API calls.
- The GPU is freed by stopping `coder.service`, with the user's
  authorization (2026-12-09). Anvil had no active attempts. To restore
  it: `~/Code/workbench/scripts/serve-coder.sh`.
- Long stages run as detached tmux jobs with done markers.
