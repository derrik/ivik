# 006.6 results: learned modular knowledge delivery at 4B (2026-12-11)

**Question.** On a frozen backbone that reasons well from text, can a
learned compiler make *modular* knowledge delivery work? Modular
delivery encodes each document once, on its own, and assembles any
subset at query time. If it works, does it beat exact prefix caching?

**The backbone and compiler.**
- Backbone: Qwen3-4B-Instruct-2507 in bf16. Text delivery scores 0.969
  held-out on this suite. 006.4's 0.5B model scored 0.342 on its older
  suite.
- Compiler: rank-16 LoRA (11.8M parameters, 47 MB) that is active only
  while a document is encoded. The reader is always the unmodified
  backbone.

**Answer, by the preregistered criteria.**
- **At the training width (6 documents) it matches text, as far as the
  test can tell.**
  - Accuracy: +0.008 [−0.015, +0.029].
  - Following edited documents: −0.013 [−0.035, +0.008].
  - Both are non-inferior at the −0.05 margin, on unseen names,
    templates and worlds.
  - Non-inferiority is not equivalence.
- **Composition beyond the training width is not established.**
  - At 24 documents, accuracy is −0.035 [−0.081, +0.002]: inconclusive.
  - Edit-following is −0.056 [−0.094, −0.023]: inconclusive. This
    interval excludes zero, so the learned arm **does follow edited
    documents measurably less often than text** at 24 documents. How
    much less, relative to the margin, is not determined.
- **Training is the whole effect.** +0.698 [+0.660, +0.727] over the same
  modular assembly without a compiler.
- **Each efficiency criterion passes on its own**, against exact prefix
  caching:
  - stored bytes 0.074×;
  - compile seconds 0.357×;
  - median TTFT 1.00×;
  - TTFT at 24 documents 1.10×.

  The preregistered *verdict* "efficiency advantage over prefix
  caching" also requires the 24-document composition result, so it is
  **not claimed**.
- **Compression failed.** Eight learned slots per document (3-3.8× less KV)
  score 0.396 at 6 documents and 0.102 at 24.

**The practical result.**
- Learned modular delivery at 6 documents is a working capability.
- On workloads that draw bundles from a shared library without
  repeating them, it is an efficiency gain over prefix caching. On the
  held-out stream (400 documents, 1,000 questions of 24 documents):
  - **63× less storage** (1.87 GB vs 118 GB);
  - **3.4× less total time to first tokens** (33 s vs 114 s).
- Whether that holds at 24 documents is exactly what the
  inconclusive H3/H4 leave open.

Everything below is measured on Weaver with the real model. Nothing is
mocked.

## Deviation 1: a bug found and corrected after the as-run pipeline

The as-run pipeline (`scripts/heldout.sh` → `runs/heldout/`) completed
and is committed unchanged. Its replay check passed at exactly the
threshold. The replay agreed with **54/60** recorded `modular-learned`
answers on the standard condition, against 60/60 for every other arm.

**Cause.**
- `Engine.header_kv()` caches the shared 36-token header KV on first
  use.
- `Compiler._encode` first used it while the compiler's LoRA was on.
- So in a process whose first header use was a learned compile, every
  later assembly read a header carrying that LoRA.

**Which runs it affected.**
- **The held-out wide evaluation and both replays** were affected.
- **The held-out standard evaluation** was not: the untrained `modular`
  arm touched the header first, so the header was clean.
- **The cost benchmark** was not: its numbers are timings only.

**Confirmation.**
- With the clean header restored, the replay reproduced all six
  disagreeing replies byte for byte.
- After the one-line fix in `interfaces.py`, a learned compile run
  first leaves a bit-identical clean header.

**How it was handled.** Before rerunning, the deviation, its affected
runs and a reporting rule were committed to `PREREGISTRATION.md`
(commit `3a040da1`).

**The corrected run** (`scripts/heldout-corrected.sh` →
`runs/heldout-corrected/`):
- reuses the unaffected standard evaluation, leakage audit and cost
  benchmark, checked by digest;
- reruns the wide evaluation and both replays;
- runs the same `analyze.py`.

**Unchanged in the rerun:**
- compilers, worlds, seeds, arms, margins and criteria;
- the text arm: its 480 wide replies and 480 counterfactual replies are
  byte-identical across the two runs.

**The corrected run is not blind.** The as-run wide numbers had been
seen.

By the committed reporting rule, the corrected values are the headline
for V3, H3, H4 and H6-wide. The as-run values are shown beside them.

## Validity

| # | Check | As-run | Corrected |
|---|---|---|---|
| V1 | Backbone parameter digest `88ca120f…` unchanged at start and end of every run | pass | pass |
| V2 | Symbolic control equals the answer key, standard + wide | 960/960, pass | 960/960, pass |
| V3 | Replay (HF `generate()`, independent state rebuild): keys agree; answers agree with record ≥ 0.90 | keys 60/60; min 0.900 (modular-learned, standard), pass **at the threshold** | keys 60/60; every arm 60/60 in both conditions, pass |
| V4 | Prefix-cache answers agree with text, standard | 0.975 (468/480), pass | same file |

**Leakage audit: PASS, 0 exclusions** (`runs/heldout/leakage.txt`).
- The train, dev and held-out name inventories are disjoint.
- No held-out or dev name or template fragment appears in any
  training-pool document or question.
- None of the 609 rendered held-out identifiers appears anywhere in
  either pool, replies included.
- One held-out *precedence key* that is never rendered (`pegan`) occurs
  in a teacher reply. It is reported, and it is not a rendered
  identifier.

**Frozen inputs.** All code and artifact digests matched the
preregistration (`digests-check.txt`). The corrected run's
digests also cover the reused as-run outputs.

## Primary criteria

Each contrast is a paired world-cluster bootstrap over 8 held-out worlds
(1001-1008), 2000 replicates, seed 20261210, 95% CI, margin −0.05.

The decision rule:
- **PASS** if the lower bound is > −0.05;
- **FAIL** if the upper bound is < −0.05;
- **INCONCLUSIVE** otherwise. An inconclusive result is never read as
  equivalence.

| # | Criterion | Estimate [95% CI] | Outcome |
|---|---|---|---|
| **H1** | accuracy, modular-learned − text, 6 docs (0.977 vs 0.969, n=480) | +0.008 [−0.015, +0.029] | **PASS** |
| **H2** | CF follow, modular-learned − text, 6 docs (0.965 vs 0.977, n=479) | −0.013 [−0.035, +0.008] | **PASS** |
| **H3** | accuracy, modular-learned − text, 24 docs (corrected: 0.910 vs 0.946) | **−0.035 [−0.081, +0.002]** (as-run −0.069 [−0.110, −0.027]) | **INCONCLUSIVE** (as-run INCONCLUSIVE) |
| **H4** | CF follow, modular-learned − text, 24 docs (corrected: 0.887 vs 0.944) | **−0.056 [−0.094, −0.023]** (as-run −0.075 [−0.119, −0.038]) | **INCONCLUSIVE** (as-run INCONCLUSIVE) |
| **H5** | accuracy, modular-learned − untrained modular, 6 docs (0.977 vs 0.279) | +0.698 [+0.660, +0.727] | **PASS** (rule: lower bound > +0.30) |
| **H6** | CF answered with the *unedited* value: modular-learned ≤ text + 0.05 | 0.000 vs 0.000 at 6 docs; 0.000 vs 0.000 at 24 docs (both runs) | **PASS** |

### Verdicts (`analysis.json`, identical in both runs)

| Verdict | Requires | Result |
|---|---|---|
| valid | V1-V4 | **yes** |
| matches text at the training width | H1, H2, H6 | **yes** |
| composes beyond the training width | + H3, H4 | **no**: not established |
| efficiency advantage over exact prefix caching | + E1-E4 | **no**: not claimed, because composition is not established. E1-E4 each pass. |
| training effect | H5 | **yes** |

## Efficiency criteria (standard condition and cost benchmark)

| # | Criterion | Value | Rule | Outcome |
|---|---|---|---|---|
| E1 | stored bytes per world, modular-learned / prefix | 0.074 (164.7 MB vs 2,225.9 MB) | ≤ 0.5 | PASS |
| E2 | compile seconds per world, modular-learned / prefix | 0.357 (0.72 s vs 2.01 s) | ≤ 0.5 | PASS |
| E3 | median TTFT, modular-learned / prefix hit | 1.00 (19.4 ms vs 19.5 ms) | ≤ 1.5 | PASS |
| E4 | costbench, 24 docs, hit TTFT modular-learned / prefix | 1.10 (24.8 ms vs 22.5 ms) | ≤ 1.5 | PASS |

**Where the E1/E2 saving comes from.**
- **Per bundle, a modular artifact costs about what a prefix artifact
  costs** (112 MB vs 118 MB at 24 documents).
- **The saving is reuse.** Each world's 60 questions draw on 33
  documents. Prefix caching compiled 60 distinct bundles per world, one
  per question; modular compiled the 33 documents once each.
- **A modular miss costs more than a prefix miss.** At 24 documents it
  takes 0.51 s against 0.09 s, because each document is a separate
  forward pass. That cost is paid once per document, not once per
  bundle.

## Descriptive results (no verdict weight)

### Per-workload accuracy (correct out of 48)

| Workload | 6 docs: text | prefix | untrained modular | **modular-learned** | modular-wide | compressed | 24 docs: text | **modular-learned** | modular-wide | compressed |
|---|---|---|---|---|---|---|---|---|---|---|
| lookup | 48 | 48 | 30 | **48** | 48 | 4 | 48 | **48** | 48 | 2 |
| rule | 48 | 48 | 5 | **48** | 42 | 38 | 46 | **44** | 40 | 12 |
| chain | 46 | 45 | 0 | **47** | 30 | 14 | 46 | **41** | 32 | 2 |
| join | 48 | 48 | 13 | **48** | 42 | 1 | 48 | **48** | 39 | 0 |
| reference | 47 | 47 | 0 | **47** | 36 | 11 | 47 | **41** | 36 | 1 |
| procedure | 47 | 47 | 0 | **47** | 48 | 46 | 35 | **43** | 46 | 14 |
| conflict | 48 | 48 | 8 | **47** | 45 | 31 | 47 | **40** | 44 | 4 |
| induction | 38 | 43 | 29 | **44** | 42 | 3 | 41 | **44** | 43 | 1 |
| aggregate | 48 | 48 | 44 | **46** | 48 | 0 | 48 | **41** | 47 | 1 |
| revision | 47 | 48 | 5 | **47** | 45 | 42 | 48 | **47** | 46 | 13 |
| **all (n=480)** | 0.969 | 0.979 | 0.279 | **0.977** | 0.887 | 0.396 | 0.946 | **0.910** | 0.877 | 0.102 |

The 24-document columns are from the corrected run. The `none` arm
scored 0.000. The symbolic control scored 1.000 in both conditions.

**Paired outcomes.**
- **At 24 documents:**
  - modular-learned is right where text is wrong on 19 questions;
  - it is wrong where text is right on 36.
- **At 6 documents:** 10 against 6.

**Where each arm fails at 24 documents.**
- **Text** fails mostly on procedure (35/48).
- **modular-learned** loses on conflict, aggregate, reference and chain.
- **Unanswered replies:** text 6, modular-learned 4, mostly induction
  replies that run out of the 768-token budget.

**Counterfactuals.** No arm answered an edited question with the
unedited value, except compressed on 2 of 479 at 24 documents. So the learned
arm's lower edit-following is ordinary error. It is not stale-knowledge
reliance.

### Secondary arms

**modular-wide** is `modular.pt` plus 1,000 steps on mixed 6/12/24
document bundles.

| Contrast | Estimate [95% CI] |
|---|---|
| accuracy − text, 6 docs | −0.081 [−0.138, −0.035] |
| follow − text, 6 docs | −0.081 [−0.100, −0.065] |
| accuracy − text, 24 docs | −0.069 [−0.119, −0.031] |
| follow − text, 24 docs | −0.058 [−0.106, −0.006] |
| − modular-learned, 6 docs | −0.090 [−0.140, −0.054] |
| − modular-learned, 24 docs | −0.033 [−0.081, +0.013] |

- It was trained against a header carrying modular.pt's LoRA (deviation
  1), and evaluated with the clean one.
- Its dev advantage at 24 documents was also measured with an affected
  header.
- With the header corrected, it shows no advantage over the primary at
  24 documents and is worse at 6.

**compressed-learned** (8 slots per document):
- KV length 84 vs 252 at 6 documents, and 228 vs 862 at 24;
- 38.9 MB stored per world;
- accuracy 0.396 and 0.102;
- −0.573 and −0.844 against text.

It works only on procedure, revision and rule, where one short
instruction carries the answer. It fails registries, joins and
aggregates, which need many exact values.

### Cost benchmark (held-out documents, `runs/heldout/costbench.txt`)

Medians of 5 repeats after warm-up. Hit TTFT includes assembly.

| Docs (tokens) | Text TTFT | Prefix hit | Modular-learned hit | Compressed hit | Prefix miss | Modular-learned miss | Decode ms/token (prefix / compressed) |
|---|---|---|---|---|---|---|---|
| 6 (180) | 28.8 ms | 19.6 ms | 21.6 ms | 20.8 ms | 0.02 s | 0.13 s | 14.9 / 14.9 |
| 24 (798) | 92.6 ms | 22.5 ms | 24.8 ms | 22.4 ms | 0.09 s | 0.51 s | 15.2 / 14.9 |
| 96 (3,330) | 378 ms | 33.1 ms | 42.8 ms | 25.8 ms | 0.38 s | 2.09 s | 16.5 / 15.2 |
| 192 (6,623) | 790 ms | 47.5 ms | 72.8 ms | 31.7 ms | 0.79 s | 4.20 s | 18.5 / 15.7 |
| 384 (13,204) | 1,892 ms | 76.9 ms | out of memory | 44.7 ms | 1.90 s | out of memory | 23.2 / 16.5 |

**Modular assembly is a VRAM cost.** Modular-learned assembly copies all
per-document artifacts into one cache, so at 384 documents it runs out
of memory where the prefix cache fits (1.9 GB).

**Compressed slots are the only arm that reduces attention and decode
cost**: about 4.2× shorter KV, and 16.5 vs 23.2 ms/token at 384
documents. That arm does not answer correctly.

**Stream.** A library of 400 documents and 1,000 questions of 24
documents each, drawn uniformly, so no bundle repeats. That is the
prefix cache's worst case.

| Arm | Compiles | Stored | Total to first tokens |
|---|---|---|---|
| text | 0 | 0 | 92.6 s |
| prefix | 1,000 | 117.7 GB | 114.3 s |
| modular-learned | 400 | 1.87 GB | 33.4 s |
| compressed-learned | 400 | 0.47 GB | 31.1 s |

With repeated bundles prefix caching compiles less, and its advantage
per hit returns.

## What this means

1. **The 006.4/006.5 negative results came largely from the backbone.**
   With a backbone that reasons from text (0.969), a modest compiler
   puts modular delivery at the level of text at the width it was
   trained on.
   - The reader stays the frozen backbone, and documents stay
     independently replaceable.
   - Revision accuracy is 47/48, with one recompile per changed
     document.
   - The untrained modular control shows what the compiler adds: 0.279
     → 0.977.
2. **The advantage over prefix caching is reuse, not speed per query.**
   - On hits the two are equal at small bundles.
   - Prefix caching is faster on hits as bundles grow (47.5 vs 72.8 ms
     at 192 documents), and faster on misses throughout.
   - The modular gain is storage and compile amortisation when bundles
     vary over a shared library. That is a real deployment pattern
     (retrieval-augmented contexts, agent tool or skill libraries),
     where exact prefix caching hits rarely.
3. **Composition beyond the training width is the open question.**
   - At 24 documents the learned arm is not shown non-inferior.
   - It follows edits measurably less often than text.
   - Training on wider bundles (modular-wide) did not fix this once the
     header bug was removed.
4. **Compression to a few slots per document did not work at this
   scale.** The only mechanism here that reduces attention and memory
   cost failed on exactly the workloads that need exact values.

## Limitations

- One backbone, one GPU, and a synthetic suite whose answers are exact
  integers.
- The text teacher is the ceiling, because the compilers are distilled
  from it.
- 8 held-out worlds. Intervals are world-cluster bootstraps, so the
  effective sample is small.
- **The corrected 24-document run was not blind** (deviation 1).
- The dev 24-document results and the dev input to the compiler
  selection rule were measured with an affected header. They were not
  rerun, and the selection outcome stands as recorded.
- **Timings** are from one machine, and are medians over 5 repeats. The
  workbench API held 472 MB of VRAM throughout.
- **The efficiency criteria depend on the workload.** The suite's reuse
  pattern and a no-repeat stream favour modular delivery. A workload
  with repeated identical bundles favours prefix caching.
- **The HTTP worker named in the plan** was replaced by `replay.py`, as
  disclosed in the preregistration.

## Possible next steps (not run; each needs approval)

- **Width generalisation.** Train the compiler with a clean header on
  mixed widths from scratch. Pick the operating point on dev under a
  rule written in advance, then test H3/H4 on fresh held-out worlds
  (1009+).
- **Memory.** Assemble into a preallocated cache, or use paged
  attention over per-document blocks, so that modular delivery fits
  where prefix caching does.
- **Compression.** More slots, or slots with copy access to the token
  KV for exact values.
