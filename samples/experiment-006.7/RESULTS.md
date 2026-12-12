# 006.7 results: composable knowledge compilation (2026-12-12)

**Question.** Can learned modular knowledge delivery stay accurate and
faithful as the number of independently compiled documents grows? Does
its efficiency advantage survive realistic reuse, bounded caches,
artifact transfer and compilation cost, against strong conventional
caching? Together: is it reliable and efficient enough to justify a
practical IVIK integration?

**Setup.**
- The backbone is unchanged from 006.6: Qwen3-4B-Instruct-2507, bf16,
  frozen. Its digest is identical in every run.
- Compilers are rank-16 LoRA, active only while a document is encoded.
- The selected compiler is **C2**. It was trained from scratch with the
  header bug fixed, on both 006.6 pools: 120 train worlds, widths
  6/12/24.
- **C0** is the 006.6 compiler, reported as the reference.

**Answer, by the preregistered criteria** (`PREREGISTRATION.md`,
committed before any held-out world, trace or cost model was evaluated):

- **The run is valid.** Every validity check passes:
  - the backbone is unchanged;
  - the symbolic control matches the answer key on 2160/2160;
  - the replays agree 1.000 with the recorded answers;
  - the simulator matches the real GPU run within 13.2% for every arm;
  - the leakage audit passes.
- **Reliable up to 24 documents; inconclusive at 48.** Non-inferior to
  text at 6 and 24 documents, in accuracy and in following edited
  documents. At 48 documents it is 0.075 below text on both, with
  intervals that exclude zero: it measurably loses accuracy, and it is
  not established whether the loss is within the −0.05 margin.
- **Not efficient against strong conventional caching.**
  - E1: 4/12 scenarios at a 4 GB GPU, against 9 needed.
  - E2: 8/12 with a 32 GB host tier.
  - E3, p95 latency: 1/12.
  - No width meets the per-width efficiency rule.
- **Decision: integration not justified.**

The two halves do not overlap. Modular delivery is reliable where it is
not efficient (6 documents). It is efficient only in some regimes at 24
and 48 documents, and is not reliable at 48.

Everything below is measured on Weaver with the real model. The
efficiency figures come from a simulator whose cost model was measured
on Weaver and validated against real GPU runs (§3). Nothing is mocked.

## 1. Reliability (held-out worlds 1009-1020, 720 questions per width)

C2 against text. Intervals are paired world-cluster bootstraps (12
worlds, 2000 replicates, 95%). The non-inferiority margin is −0.05.

| | 6 docs | 24 docs | 48 docs (697; 23 excluded) |
|---|---|---|---|
| text accuracy | 0.976 | 0.956 | 0.945 |
| C2 accuracy | 0.978 | 0.936 | 0.871 |
| **C2 − text, accuracy** | +0.001 [−0.015, +0.018] **PASS** | −0.019 [−0.039, +0.003] **PASS** | −0.075 [−0.107, −0.041] **INCONCLUSIVE** |
| text CF follow | 0.982 | 0.953 | 0.944 |
| C2 CF follow | 0.983 | 0.940 | 0.871 |
| **C2 − text, CF follow** | +0.001 [−0.008, +0.011] **PASS** | −0.013 [−0.025, −0.001] **PASS** | −0.075 [−0.103, −0.043] **INCONCLUSIVE** |
| CF answered with the unedited value (C2 / text) | 0.000 / 0.000 PASS | 0.000 / 0.000 PASS | 0.000 / 0.000 PASS |

**How to read these.**
- Non-inferiority is not equivalence.
- At 24 documents the CF-follow interval excludes zero. C2 follows
  edited documents measurably less often than text, but within the
  margin.
- At 48 documents both intervals exclude zero, and both contain the
  margin.
- **The 48-document exclusions.** 23 questions (worlds 1015 and 1016)
  were excluded because they contain a held-out identifier seen only in
  teacher replies in the pools. Including them gives −0.078
  [−0.110, −0.043], the same reading.
- **Stale answers.** No arm ever answered a counterfactual with the
  unedited value, at any width.

**Where the 48-document loss is** (correct answers of 72 per workload):

| workload | text | C2 | C0 |
|---|---|---|---|
| conflict | 70 | 41 | 36 |
| induction | 65 | 56 | 51 |
| chain | 72 | 66 | 46 |
| aggregate | 70 | 64 | 58 |
| reference | 71 | 67 | 10 |
| procedure | 48 | 48 | 47 |

C2 matches text on lookup, rule, join and revision at 48 documents.
The loss concentrates in conflict resolution, the workload that needs
to compare documents against each other.

### Clean-header wide training (the 006.6 confound)

| C2 − C0 | 6 docs | 24 docs | 48 docs |
|---|---|---|---|
| accuracy | −0.003 [−0.014, +0.008] | **+0.083 [+0.061, +0.107]** | **+0.172 [+0.136, +0.208]** |

| C0 − text | 6 docs | 24 docs | 48 docs |
|---|---|---|---|
| accuracy | +0.004 [−0.006, +0.014] | −0.103 [−0.121, −0.086] | −0.248 [−0.295, −0.209] |
| CF follow | −0.004 [−0.015, +0.007] | −0.118 [−0.146, −0.090] | −0.266 [−0.297, −0.234] |

**Clean-header training on wider bundles is the whole width gain.** C2
equals C0 at 6 documents. It recovers 8 points at 24 and 17 at 48.
Neither was trained beyond 24.

**C0 at 24 documents on these worlds is −0.103**, against −0.035 on
006.6's held-out worlds 1001-1008. That 006.6 result now looks like a
favourable draw. 006.6's own dev worlds gave −0.133. 006.6's as-run
held-out gave −0.069, with the header bug present in the wide-trained
arm only. 006.7's dev worlds give −0.104. No code difference explains
it: widths ≤ 24 are byte-identical to 006.6, and the header fix is in
both.

### Model selection (dev worlds 1-4, before held-out)

The rule was written before training (DEVLOG). C2 was selected over
C0, which had the lowest minimum contrast (−0.28 at 48). C1, which
fine-tuned C0 on the clean wide pool, tied C2's minimum but missed
eligibility by one question at 6 documents. Dev predicted a larger
24-document gap (−0.058) than held-out showed (−0.019).

## 2. Efficiency (held-out IVIK traces, worlds 201-210)

**Workload.**
- Ten fresh IVIK worlds of 495 documents each (median 69 tokens).
- 1,200 benchmark questions, retrieved by `sqlite-bm25` and
  `hybrid-hash`.
- Bundles are the top 6, 24 or 48 documents in retrieval order.
- Streams run as single-world sessions or interleaved across worlds,
  with 30% repeats of recent questions and 5% document revisions per
  100 queries.

**Arms.** The best control in a scenario is the fastest of:
- text (no cache);
- an exact-bundle prefix cache;
- radix partial-prefix reuse at document granularity (as vLLM APC or
  SGLang RadixAttention), with the optimal reuse length;
- radix with canonically sorted documents;
- radix sorted by stream popularity. This is an oracle, and the
  strongest control.

**Simulator conditions.**
- Caches use the same byte budgets and LRU eviction.
- Charges are total time to first token, including compile, transfer
  and assembly.
- The simulator runs in "paged" mode: a cache miss is one forward pass,
  and demotion copies into preallocated pinned memory.
- Modular is charged sequential per-document compiles. Batched
  compilation failed answer agreement.

**Text accuracy does not depend on order.** Sorted ("canonical")
document order keeps text accuracy on dev: 0.992, 0.971 and 0.967,
against 0.988, 0.954 and 0.958 in retrieval order. So the sorted
controls are accuracy-neutral.

### Primary scenarios

Modular total time ÷ best control's total. The criterion is ≤ 0.8.

| width | mode | GPU 4 GB (bm25 / hybrid) | GPU 4 GB + host 32 GB (bm25 / hybrid) |
|---|---|---|---|
| 6 | sessions | 1.85 / 1.57 | 1.85 / 1.57 |
| 6 | interleaved | 2.33 / 2.11 | 1.76 / 1.53 |
| 24 | sessions | **0.60 / 0.60** | **0.64 / 0.61** |
| 24 | interleaved | 1.85 / 1.92 | **0.71 / 0.72** |
| 48 | sessions | **0.32 / 0.38** | **0.34 / 0.31** |
| 48 | interleaved | 2.08 / 2.06 | **0.46 / 0.54** |

| | Result | Outcome |
|---|---|---|
| E1, GPU 4 GB | 4/12 | FAIL |
| E2, GPU 4 GB + host 32 GB | 8/12 | FAIL |
| E3, modular p95 ≤ best control's p95 at GPU 4 GB | 1/12 | FAIL |

Modular's p95 loses even where its total wins. A miss compiles every
missing document in turn (24 × ≈ 23 ms), which makes a heavy tail.

**Why modular loses where it loses.**
1. **Compilation pays a call overhead per document.** Each document is
   compiled in its own forward pass with LoRA active: ≈ 18.9 ms +
   0.060 ms/token. Prefilling a whole bundle is one call (2048 tokens
   in 217 ms, or 267 ms after a cached header). So a 24-document miss
   costs ≈ 450 ms of call overheads alone. Every modular query also
   pays a separate question pass after assembly, so modular cannot
   beat a prefix-cache hit.
2. **Per-document KV is large, and IVIK corpora are larger than the
   caches.**
   - KV is 147 KB per token, so one 495-document world is ≈ 5.3 GB of
     artifacts, and the ten interleaved worlds ≈ 53 GB.
   - At a 4 or 8 GB GPU budget, modular thrashes in interleaved
     streams and takes about 2× as long as *text*.
   - The prefix caches thrash too, but a miss costs them one prefill;
     for modular, a miss costs one compile per document.
3. **Retrieval bundles in a session overlap heavily.** Radix reuse with
   sorted documents captures much of that overlap.

### Descriptive scenarios (no verdict weight)

Modular ÷ best control, median over retrievers and settings, paged
mode. All rows are in `runs/heldout/reuse.txt`, and
`scripts/describe_reuse.py` gives these summaries.

| stream | 6 docs | 24 docs | 48 docs |
|---|---|---|---|
| IVIK sessions, GPU 8 GB | 1.85 | 0.64 | 0.30 |
| IVIK interleaved, GPU 8 GB | 2.11 | 1.67 | 2.00 |
| IVIK sessions, precompiled NVMe store (cold replica) | 0.89 | 0.47 | 0.33 |
| IVIK interleaved, precompiled NVMe store | 1.00 | 0.92 | 0.95 |
| Zipf library (400 docs), GPU 4 GB | 0.80 | 0.27 | 0.19 |
| Uniform library (400 docs), GPU 4 GB | 0.76 | 0.42 | 0.36 |
| any stream, GPU 1 GB | 1.6-2.7 | 1.3-2.6 | 1.4-2.6 |

- **Where modular is a large win:** a modest shared library of
  documents recombined into varied bundles (Zipf/uniform, as in 006.6's
  stream), at wide bundles, with the library resident: 2.4-5× less
  time than the best control at a 4 GB GPU, and up to 8× at 8 GB.
- **How the IVIK corpora differ:** they are larger and more diverse per
  query than that library, so they stay out of the regime above.
- **The NVMe-store rows** assume the store was filled ahead of time.
  That compile cost is not charged.
- **The `hf` copy mode** (`runs/heldout/reuse-hf.txt`) gives the same
  pattern. Its width-6 sessions ratio is 1.31 instead of 1.85, because
  two-pass misses penalise the controls there.

**Warm-artifact latency from the reliability runs.**
- Median time to first token with every artifact already compiled and
  resident: C2 19.4 / 22.4 / 25.8 ms, against text 44.5 / 100.9 /
  207.2 ms at 6 / 24 / 48 documents.
- Artifact storage is 164 MB per world (510 MB at 48 documents, with
  donors).
- These are the 006.6-style per-hit numbers. They do not include
  compilation, eviction or transfer, which is what §2 adds.

## 3. Validity

| | Criterion | Value | Outcome |
|---|---|---|---|
| V1 | backbone unchanged, one digest (3 evaluations, 3 replays, real run) | True, 1 digest | PASS |
| V2 | symbolic control equals answer key | 2160/2160 | PASS |
| V3 | replays reproduce key and recorded answers (60 per width, text and C2) | key 180/180; agreement 1.000 | PASS |
| V4 | simulator / real GPU run within ±15% for each arm | text 0.969, exact 0.932, radix 0.868, radix-canon-pop 0.893, modular 0.900 | PASS (max 13.2%) |
| V5 | leakage audit, pools vs held-out and donor identifiers | 0 of 3,108 rendered identifiers in pool inputs | PASS |

**The real-run validation.**
- It covers 200 queries of the bm25 / 24-document session stream, on
  the GPU with real caches, demotion and promotion (GPU 1 GB, host
  4 GB).
- The simulator under-predicts every arm by 3-13%: the caching
  controls by 7-13%, modular by 10%. So the ratios in §2 carry no
  visible bias toward either side.
- The validated `hf` mode differs from the reported `paged` mode only
  in copy charges and two-pass misses. `paged` itself is not
  separately validated; this is disclosed in the preregistration.

## 4. Changes before the held-out run (all in DEVLOG)

**Reliability side.**
- Donor widening to 48 documents. Widths ≤ 24 are byte-identical to
  006.6.
- Clean-header training of C1 and C2.
- The selection rule was written before training.
- The leakage rule changed before any held-out world existed: the hard
  check now applies to pool inputs, and questions with reply-only
  identifiers are excluded.

**Efficiency side.**
- **New tools:** a reuse simulator with radix and canonical controls;
  a measured cost model; IVIK trace generation; a real-run validator.
- **Batched compile excluded.** Batched compilation is 3.7× faster,
  but its answer agreement was 0.950 for C0 and 0.971 for C2, against
  0.98 required. The difference is not bit-identity: padding changes
  bf16 reduction order.
- **The cost model was revised three times on dev:**
  1. Interpolation replaced parametric fits that missed by up to 172%.
  2. Paged controls got single-pass misses, which made them stronger.
  3. After the dev real-run validation **failed** (sim/real 0.69 for
     radix), a prefill row at p = header and per-item move costs were
     added. Dev re-validation then gave 0.886-0.967.
- **Optional host tier.** In the analysis, every arm may decline the
  host tier.

The analysis of the dev data predicted "integration not justified",
and the preregistration says so. The criteria were not tuned to it.

## 5. Deviations

None in the held-out pipeline. It ran from frozen digests (24/24 OK)
to completion.

Two analyses were added after it, both descriptive:
- `reuse-hf.json` (`--copy hf`), listed as descriptive in the
  preregistration but not in `heldout.sh`;
- `scripts/describe_reuse.py`, a summary of the existing simulator
  output.

## 6. What this means for IVIK

**Integration is not justified** by the preregistered criteria.

**What is established.**
- A learned per-document compiler on a frozen 4B reader gives
  composable, independently mutable knowledge artifacts.
- They are non-inferior to text up to 24 documents, with clean-header
  training on 6-24-document bundles.
- They follow edits without stale answers at every width.
- Authoritative storage stays conventional text: artifacts are
  derived, and recompiled when a document changes.

**What is not.**
- **No efficiency advantage on realistic IVIK retrieval workloads**
  against strong prefix caching. It holds at none of the widths where
  it is reliable.
- **Reliability at 48 documents.**

**What would have to change** for a future attempt. This is not
tested here:
- **Compilation as cheap as prefill.** A merged-weight compile path,
  or a batched compile that preserves answers (0.97 is close to the
  0.98 bar).
- **Smaller artifacts, or a persistent precompiled store.** Per-document
  KV at 147 KB/token is too large to keep a multi-world IVIK corpus
  resident. With a prefilled NVMe store, session streams gain 0.47×
  at 24 documents.
- **A workload shaped like a shared library.** Documents must recur
  across many different bundles, as in the Zipf rows, rather than
  arriving in retrieval-overlapping session bundles.

## Files

| Path | Contents |
|---|---|
| `runs/dev/` | dev evaluations (C0, C1, C2 at 6/24/48), selection |
| `runs/phase2/` | cost models, batched agreement, canonical order, real-run validations (failed v1, passed v2), dev simulations |
| `runs/heldout/` | held-out evaluations, replays, leakage, traces digest, cost model, simulation, real run, `analysis.txt` / `analysis.json` |
| `PREREGISTRATION.md` | criteria and decision rule, frozen by `scripts/heldout.sha256` |
| `DEVLOG.md` | every change and its reason, in order |
