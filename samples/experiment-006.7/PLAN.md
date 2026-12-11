# 006.7 plan: composable knowledge compilation (2026-12-11)

This is the working plan, written before any 006.7 model run. It starts
from commit `2065309a` (006.6 complete).

`PREREGISTRATION.md` will be committed before any held-out world is
evaluated. It will freeze the arms, criteria and digests.

## Starting point (006.6)

**Setup.**
- **Backbone:** Qwen3-4B-Instruct-2507, bf16, frozen. Text delivery
  scores 0.969 held-out.
- **Compiler:** each document is compiled on its own by rank-16 LoRA,
  active only during encoding. The documents are re-rotated and
  concatenated, then read by the unmodified backbone.

**Held-out results (8 worlds), against text:**

| Width | Accuracy | Edit-following | Outcome |
|---|---|---|---|
| 6 documents | +0.008 | −0.013 | non-inferior |
| 24 documents | −0.035 [−0.081, +0.002] | −0.056 [−0.094, −0.023] | inconclusive |

**Efficiency.**
- **Against prefix caching:** 0.074× storage, 0.357× compile time, equal
  TTFT.
- **On a uniform no-repeat stream:** 63× less storage and 3.4× faster
  to first tokens.
- **Per hit, prefix caching is faster** at large bundles.
- **Memory:** modular assembly ran out of memory at 384 documents.

**Open confounds.**
1. **The mixed-width compiler (`modular-wide`) was trained against a
   LoRA-contaminated header** (006.6 deviation 1). Its result says
   nothing about mixed-width training as designed.
2. **All dev 24-document numbers were measured with a contaminated
   header.**
3. **The efficiency comparison used a uniform no-repeat stream** and
   unbounded caches. Its only conventional control was exact-bundle
   prefix caching.

## Questions

**Q1 (reliability).** Do learned modular delivery's accuracy and
counterfactual faithfulness hold across 6, 24 and 48 independently
compiled documents?
- 48 is beyond any training width.
- Bundles of 48 documents need donor worlds; see below.

**Q2 (confounds).** Does clean-header mixed-width training help, and at
what cost at 6 documents?

**Q3 (efficiency).** Does the efficiency advantage survive realistic
reuse, bounded caches, artifact transfer and compile costs? It is
compared against strong conventional controls, including
partial-prefix (radix) reuse.

**Q4 (decision).** Is it reliable and efficient enough to justify an
IVIK integration?

## Invariants (preserved from 006.4-006.6)

- **The reader is the frozen backbone.** Its parameter digest is checked
  at the start and end of every run.
- **Knowledge artifacts are independently mutable.** Each is keyed by
  document sha256 and compiler sha256. A revision recompiles only the
  changed document.
- **Conventional storage stays authoritative.** Document text is the
  source of truth, and artifacts are disposable caches.
- **Splits stay apart.**
  - Train: names, templates and worlds for training.
  - Dev: worlds 1-6, for development and selection.
  - Held-out: worlds never evaluated before the preregistration.
  - The name inventories are disjoint across splits, and leakage is
    audited.
- **Analysis method.** Preregistration, an independent replay path,
  world-cluster bootstrap and non-inferiority with a −0.05 margin.
  Inconclusive is never read as equivalence.
- **History.** 006.6 files and results are not modified.

## Phase 1: development (dev worlds only)

### Widths

**`suite.widen` now supports widths beyond a world's 32 documents** by
drawing *donor* documents from same-split worlds.
- **Donor seeds:** `50000 + 10·seed + j`, used for nothing else.
- **Admission:** a donor document is admitted only if it shares no
  inventory identifier with the base world's documents, revisions and
  questions, or with already admitted donors.
- **Checks passed:**
  - widths ≤ 24 are byte-identical to 006.6, including counterfactuals;
  - at 48 every bundle has 48 documents, and the symbolic control
    equals the answer key on original and counterfactual bundles.
- **Disclosure.** This mechanical check used dev worlds 1-6, train
  worlds 1 and 61, and held-out world 1009 (only counts were printed).

### Candidates

Every candidate is trained with the fixed (clean) header and evaluated
with it.

| Id | Compiler | Training |
|---|---|---|
| C0 | `modular.pt` from 006.6, unchanged | 1,500 steps, pool seeds 1-60, width 6 (header was clean: LoRA `up` = 0 at step 0) |
| C1 | `wide-clean.pt` | init C0 + 1,000 steps on `pool-wide.pt` (seeds 61-120, widths 6/12/24), `--grad-docs 6`. This is the 006.6 `modular-wide` recipe without the header bug |
| C2 | `joint.pt` | from scratch, 2,500 steps on `pool.pt` + `pool-wide.pt` (seeds 1-120, widths 6, and 6/12/24), `--grad-docs 6` |

Both pools are teacher (text-delivery) outputs on train worlds, so
neither depends on the header bug. No new pool is generated.

### Dev evaluation

- **Worlds:** dev 1-4, 60 questions each.
- **Widths:** 6, 24 and 48.
- **Arms:** text, symbolic, C0, C1, C2, with counterfactual edits on
  every model arm.

### Selection rule

This rule is written before any candidate is trained.

1. For each candidate, take the paired point contrast with text on dev,
   for accuracy and CF follow, at widths 6, 24 and 48: six numbers.
2. **Eligible:** the accuracy contrast at 6 is ≥ −0.02.
3. **Select** the eligible candidate with the highest *minimum* of its
   six contrasts.
   - If two are within 0.01 of each other, prefer the simpler one, in
     the order C0, C1, C2.
   - If none is eligible, take the highest minimum, and disclose it.
4. The selected candidate is primary on held-out. C0 runs alongside it
   as the 006.6 reference, with no verdict weight.

## Phase 2: efficiency under realistic reuse

### Cost model

Measured on Weaver, as medians over repeats.

| Cost | How it is measured |
|---|---|
| Prefill | full and suffix-only given a cached prefix, over a grid of new and cached lengths |
| Per-document compile | sequential, and batched if a batched compile proves answer-equivalent on dev |
| Assembly | by document count and token count |
| Transfer | host (pinned) → GPU, and NVMe → host (page cache evicted with `posix_fadvise`), per byte |
| Decode | ms per token by KV length |

A network transfer at 1, 10 and 25 Gbit/s is computed from bytes. It is
not measured.

### Controls

| Control | What it caches and reuses |
|---|---|
| text | no cache |
| exact-prefix LRU | one KV per exact bundle |
| radix partial-prefix LRU, retrieval order | the longest cached document-aligned prefix (as vLLM APC / SGLang RadixAttention, at document granularity); prefills only the rest |
| radix partial-prefix LRU, canonical order | the same, with documents sorted by a global key so that bundles share prefixes. This is the strongest conventional control |
| modular LRU | per-document artifacts, assembled per query |

**Accuracy under canonical order is not assumed.** Text with
canonically sorted documents is measured on dev worlds.

### Capacity

The same byte budgets apply to every caching arm:
- a GPU tier of 1, 4 and 8 GB;
- a host tier of 0 and 32 GB;
- LRU eviction.

Misses are recompiled, or loaded from a store tier at a measured or
computed bandwidth. The cheaper of the two is chosen and reported.

### Traces

1. **IVIK retrieval.**
   - IVIK worlds rendered to corpora.
   - Benchmark questions, retrieved with `sqlite-bm25` (and a hybrid
     retriever if available).
   - The top-k hits map to documents, giving each bundle's order and
     length.
   - Token lengths come from the backbone tokenizer.
   - Multi-question sessions run over one world.
2. **Zipf** document popularity (s = 0.8, 1.1) with bundles of 6, 24
   and 48.
3. **Sessions with exact repeats.** This is the prefix cache's best
   case.
4. **Uniform no-repeat**, as in 006.6.
5. **Revisions**, at document update rates of 0, 1% and 5% per 100
   queries. A revision invalidates the artifacts that depend on the
   document: for prefix and radix, every prefix containing it.

**Metrics.**
- Total and per-query time to first token, at p50 and p95, including
  compile, transfer and assembly.
- Bytes stored, bytes transferred, and recompiles.

### Validation

Every arm runs a short real trace end-to-end on the GPU, with real
caches. The simulator's prediction is compared with the measured total,
and the agreement is reported. If it is off by more than 15%, that is
reported and the model is revised before held-out.

### Engineering

These changes must be verified, and must not change answers:
- **Preallocated assembly**, to remove the 384-document out-of-memory.
  It must be bit-identical to 006.6 assembly.
- **Batched per-document compile.** If it is not bit-identical, its
  answer agreement is measured on dev, and it is used for cost only if
  agreement ≥ 0.98.

## Phase 3: preregistration and held-out

- **Worlds:** fresh held-out worlds 1009 onwards. The count is fixed in
  the preregistration from the measured throughput (target 10-12).
- **Widths:** 6, 24 and 48.
- **Arms:** text, symbolic, the selected candidate and C0, with CF on
  text and the selected candidate.
- **Checks:** independent replay, and a leakage audit of every pool
  used against held-out and donor identifiers.
- **Draft criteria:**
  - reliability: non-inferiority of the selected candidate in accuracy
    and CF follow at every width;
  - no stale answers;
  - efficiency: lower simulated cost than the best conventional
    control on stated traces, at a stated memory budget.

## Phase 4: results and the integration recommendation

The integration recommendation follows the preregistered criteria. It
is not a judgement made after the results.
