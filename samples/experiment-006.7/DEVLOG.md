# 006.7 development log

## 2026-12-11

### Setup

Code was copied from 006.6 at `2065309a`, which includes the clean-header
fix in `interfaces.py`. State lives in `~/.local/share/ivik/exp0067/`.
The venv, model and pools are those of `exp0066`, used read-only.

### Changes to the copied code

- **`train.py`:** `pool` may list several pools, comma-separated.
- **`suite.py`:** donor widening, as described in PLAN.md. Checks passed:
  - widths ≤ 24 are byte-identical to 006.6, including counterfactuals;
  - at 48, all bundles have 48 documents, and the symbolic control
    equals the key on original and counterfactual bundles.
  - The check used dev 1-6, train 1 and 61, and held-out 1009. For
    held-out, only counts were printed.

### Selection rule

Written before any candidate is trained. It is copied from PLAN.md.

1. For each of C0, C1 and C2: dev worlds 1-4, widths 6, 24 and 48. Take
   the paired point contrasts with text for accuracy and CF follow: six
   numbers.
2. **Eligible:** accuracy contrast at 6 ≥ −0.02.
3. **Select** the eligible candidate with the highest minimum of its six
   contrasts.
   - Within 0.01, prefer C0, then C1, then C2.
   - If none is eligible, take the highest minimum, and disclose it.

### Code used by the dev evaluation

`runs/dev/code.sha256` was recorded when `scripts/dev.sh` started, at
09:26, and the training processes loaded that code.

The evaluation processes start after training, and load the code as it
stands then. These files changed after launch:
- **`interfaces.py`:** `Compiler.compile_docs`, batched compilation. It
  is new and unused unless requested.
- **`evaluate.py`:** `--order canonical` and `--batched NAME`. Both are
  off by default, so the default behaviour is unchanged.

`runs/dev/code-at-eval.sha256` records the evaluation code, written at
09:38. None of these files is edited until the dev evaluation finishes.

**CPU check of the new paths** (dev world 1, one question widened to 12
documents):
- Batched and sequential compiles agree in shape, compile counts, bytes
  and counterfactual handling.
- On the CPU they are bit-identical for 2 of 12 documents, with a
  maximum difference of 1.0 (one bf16 ulp at that magnitude).
- Answer agreement on the GPU is measured after the dev evaluation.

### Descoped

Preallocated assembly, from PLAN.md's engineering list, is dropped. Its
only purpose was the 384-document out-of-memory, and 006.7's bundles go
up to 48 documents. Instead, the transient assembled copy is reported as
memory in the reuse study.

### Phase-2 tools: smoke tests and fixes (CPU, while training runs)

**realrun.py**, run on the CPU (4 IVIK queries, every arm, sequential
and batched modular compile):
- For every arm, the real run and the simulator compute the same number
  of tokens. Their caching decisions match.
- Token counts in the trace equal the engine's tokenization.
- One fix in `reuse.ivik_stream`: a stream `limit` now counts repeated
  queries too.

**costmodel.py** gets `--quick` and `--device` for smoke tests. Its CPU
quick run completes every section and fit, including the NVMe probe.

**Leakage audit, two changes, made before any 006.7 held-out world is
generated:**
1. **Donor worlds.** Rendered donor-document identifiers count as
   rendered identifiers of the split.
2. **Inputs versus replies.**
   - The hard check on rendered identifiers now applies to pool
     *inputs* (documents and questions).
   - A rendered identifier found only in teacher replies is reported,
     and its questions are excluded from the primary analysis.
   - **Why.** The pools' replies contain 9 held-out-inventory words,
     mostly English (`final`, `later`, `minus`) plus mis-copied names.
     12 worlds plus donors use about half the held-out inventory, so
     the 006.6 rule would very likely fail with no leak.
   - Dev 1-4 with donors: PASS (1,195 rendered identifiers, 0 in
     inputs, 0 in replies).

**Phase-2 GPU job.** `scripts/phase2.sh` runs as tmux `exp0067-p2`. It
waits for `DEV_DONE`, then runs:
1. the cost model;
2. batched-compile agreement (dev 1-2, widths 24 and 48);
3. canonical-order text accuracy (dev 1-4, widths 6, 24 and 48);
4. real-run validation: 200 IVIK queries, GPU budget 1 GB, host 4 GB.

## 2026-12-11 16:55 — dev results and selection

**Training.** Both candidates left the backbone unchanged (digest 88ca120f…).

| | pools | init | steps | final smooth loss | OOM-skipped steps | time |
|---|---|---|---|---|---|---|
| C1 `wide-clean.pt` | pool-wide (60 worlds, widths 6/12/24) | C0 | 1000 | 0.114 | 14 | 40 min |
| C2 `joint.pt` | pool + pool-wide (120 worlds) | none | 2500 | 0.112 | 31 | 83 min |

**Dev evaluation** (worlds 1-4, 240 questions and 239 counterfactuals
per width; `runs/dev/w{6,24,48}`). Symbolic = 1.000 and backbone
unchanged at every width.

| width | text acc | C0 | C1 | C2 | text follow | C0 | C1 | C2 |
|---|---|---|---|---|---|---|---|---|
| 6 | 0.988 | 0.975 | 0.967 | 0.975 | 0.987 | 0.967 | 0.971 | 0.975 |
| 24 | 0.954 | 0.850 | 0.900 | 0.896 | 0.933 | 0.820 | 0.904 | 0.925 |
| 48 | 0.958 | 0.679 | 0.829 | 0.829 | 0.941 | 0.661 | 0.833 | 0.828 |

**Selection** (`scripts/select.py`, `runs/dev/selection.json`). Exact
point contrasts with text:

| | acc6 | cf6 | acc24 | cf24 | acc48 | cf48 | min | eligible |
|---|---|---|---|---|---|---|---|---|
| C0 | −0.0125 | −0.0210 | −0.1042 | −0.1129 | −0.2792 | −0.2804 | −0.2804 | yes |
| C1 | −0.0208 | −0.0167 | −0.0542 | −0.0292 | −0.1292 | −0.1086 | −0.1292 | **no** (acc6 < −0.02) |
| C2 | −0.0125 | −0.0127 | −0.0583 | −0.0083 | −0.1292 | −0.1130 | −0.1292 | yes |

**Selected: C2** (`joint.pt`). C0 remains the reference.

- C1 ties C2 on the minimum, but misses eligibility by one question at
  width 6 (−0.0208).
- **Reading, not a verdict.** Clean wide training roughly halves the
  width-24/48 gap left by C0. A gap of about 0.13 remains at 48 and
  about 0.06 at 24 for accuracy. On dev, therefore, only width 6 looks
  likely to pass the −0.05 margin.
- The held-out widths stay 6, 24 and 48 as planned. The decision rule
  reports the largest width that is both reliable and efficient.

## 2026-12-11 16:54 — cost model: interpolation replaces parametric fits

The phase-2 cost model (`runs/phase2/costmodel.json`) shows that two of
the parametric fits are inadequate:

| fit | median rel. error | max rel. error | failure |
|---|---|---|---|
| prefill `a + b·n + c·n·p + e·n²` | 8.8% | 52% | small `n` after a long prefix under-predicted by ~50% (favours radix hits); long cold prefill over-predicted by 28% (penalises text) |
| assembly `a + b·k + c·N` | 21% | 172% | negative at `k = 6` |

**Change, made before any held-out trace or cost model exists:**
`reuse.Cost.prefill` and `reuse.Cost.assemble` now interpolate the
measured grid. They are piecewise-linear in `n` (or `N`) within each
measured `p` (or `k`) row, then linear across rows, with linear
extrapolation and a floor of 1% of the nearest measurement. On the grid
they reproduce the measurements exactly.
- Compile (4% max error), batched compile (9%), copy (4%) and
  host-to-device (1%) keep their fits.
- `realrun.py` uses the same `Cost`, so the real-run validation (V4)
  tests the interpolated model.
- The parametric fits stay in `costmodel.json` and are reported only.
- `phase2/code.sha256` was taken before this change. Its `reuse.py`
  digest is superseded by `phase2/code-at-realrun.sha256`.

## 2026-12-11 16:59 — simulator: single-pass misses for the paged controls

The first dev simulation showed that **in `paged` mode the exact
control was slower than text**. A miss was charged as two forward calls:
prefill of the bundle, then prefill of the question. A serving engine
(vLLM APC, SGLang) fills its prefix cache during the single forward pass
over the whole prompt.

**Change.** In `paged` mode:
- an exact-cache miss costs `prefill(bundle + question | header)`;
- radix computes the uncached documents and the question in one pass,
  `prefill(rest + question | cached prefix)`. The optimal reuse length
  is chosen with this cost.

`hf` mode keeps two passes, because that is what the HF real-run
validator executes. Modular is unchanged: compilation runs the LoRA, so
it cannot share the question's pass. The change favours the controls.
It is not covered by the real-run validation, which runs `hf` mode;
this is disclosed. `phase2/code-at-realrun.sha256` is re-recorded.

**Phase 2b** (`scripts/phase2b.sh`, tmux `exp0067-p2b`). After phase 2
it measures batched-compile agreement for the *selected* candidate C2
at widths 6, 24 and 48 on dev worlds 1-2. Phase 2 measures it for C0
only. Batched compilation enters the held-out cost model only if C2's
agreement with sequential compilation is ≥ 0.98 at every width (PLAN.md).

## 2026-12-11 17:05 — dev efficiency and an optional host tier

**Dry run of `analyze.py`** on the dev evaluations. The run used the
dev simulation `phase2/sim-dev/reuse-paged.json` plus mock replay,
real-run and leakage files (scratch only, not results). It completed
with:

| | w6 | w24 | w48 |
|---|---|---|---|
| reliable (R) | yes | no (accuracy INCONCLUSIVE) | no (FAIL) |
| efficient | no (0/4 at both capacities) | no (gpu4 2/4, host 4/4) | no (gpu4 2/4, host 4/4) |

E1 was 4/12, E2 8/12 and E3 4/12, giving **"integration not justified"**.

**Width 6.** Modular loses to *every* cache control at width 6, not
only to the popularity oracle:
- sqlite-bm25 sessions, gpu4: exact 52.2 s, radix 49.1, radix-canon-name
  46.1, modular 54.4; text is 69.6 s.
- Compilation costs 0.114 ms/token with LoRA (batched), against
  0.079 ms/token for prefill.
- Every query pays a separate question pass after assembly.

**Wider bundles.** Modular wins clearly in session streams (ratios of
0.23-0.50) and with a host tier. In interleaved streams at a 4 GB GPU
budget it thrashes and only ties.

**Analysis change (draft, before preregistration).** With LRU demotion,
the host tier can *raise* a control's cost (exact w6: 53.2 s at gpu4,
55.6 s at gpu4+host32). At `gpu4+host32` each arm, modular included,
is now charged the better of its gpu4+host32 and gpu4 totals. This did
not change any dev outcome.

## 2026-12-11 17:18 — phase 2 crash, batched compile for C0, resume

**Crash.** `scripts/phase2.sh` stopped after step 2's first run
(batched, width 24). `evaluate.py summarize` printed contrasts against
text, and there is no text arm in that run (`KeyError: 'text'`). The
results JSON had already been written in full. The fix is to print
contrasts only when a text arm exists; it is reporting-only.
`evaluate.py` is otherwise unchanged since the dev evaluation.

**Batched compile, C0, dev 1-2, width 24.** Answers agree on 113/120,
CF on 114/119 (0.950 overall). This is below the 0.98 threshold in
PLAN.md. Replies are identical on 74/120. Batched compilation is not
bit-identical (padding changes bf16 reduction order), and these small
numerical differences change about 5% of answers at width 24. The
reply wording differs on 46 of 120 questions. Batched compile time per
world is 0.48 s against 1.79 s sequential.

**Resume** (`scripts/phase2r.sh`, tmux `exp0067-p2r`; it replaces
phase 2b):
1. C2 batched agreement at width 24. Widths 6 and 48 run only if
   width 24 reaches 0.98.
2. Canonical-order text at widths 6, 24 and 48.
3. Real-run validation, sequential and batched.

C0 at width 48 is dropped: C0 is not selected and already fails at
width 24.

## 2026-12-11 19:15 — phase 2 results; the simulator fails validation and is revised

**Batched compile, C2, dev 1-2, width 24.** Answers agree on 118/120
and CF on 114/119, 0.971 overall. That is below 0.98, so widths 6 and
48 were not run (phase2r rule). **Batched compilation is not used in
the held-out cost model.** Modular is charged sequential per-document
compiles.

**Canonical order, text, dev 1-4.** Sorting the documents does not cost
text accuracy:

| width | accuracy (retrieval → canonical) | CF follow (retrieval → canonical) |
|---|---|---|
| 6 | 0.988 → 0.992 | 0.987 → 0.996 |
| 24 | 0.954 → 0.971 | 0.933 → 0.971 |
| 48 | 0.958 → 0.967 | 0.941 → 0.962 |

The canonical-order radix controls are therefore admissible as
accuracy-neutral.

**Real-run validation (dev trace, bm25 w24 sessions, 200 queries,
GPU 1 GB / host 4 GB): FAIL.**

| arm | real | sim (hf) | sim/real |
|---|---|---|---|
| text | 45.59 s | 44.01 | 0.965 |
| exact | 46.33 | 40.22 | 0.868 |
| radix | 58.71 | 40.67 | **0.693** |
| radix-canon-pop | 43.70 | 32.32 | **0.740** |
| modular | 28.24 | 22.70 | **0.804** |

Batched modular gave 21.22 vs 15.58 s (0.734); it is not used.

**Diagnosis** (component profile of the same stream,
`scratchpad/prof.py`; tokenization took ≤ 0.27 s per arm and is not
the cause):
1. **Prefill after any cached prefix is slower than the grid implied.**
   Radix encodes the missing documents after the 36-token header, and
   took 40.0 s against 33.6 s for exact's whole-bundle prefills with
   the same number of tokens. The grid measured p = 0 and then
   p = 256 (n = 2048: 218 → 271 ms). Interpolating for p = 36 assumed
   most of that step was absent, but HF changes attention path as soon
   as a cache is present.
2. **Moves have a per-item cost.** Each item is 72 tensors, and
   demotion allocates pinned memory. The real time in `Store.moved`
   against the simulator's bandwidth-only charge:

   | arm | moves | real | charged |
   |---|---|---|---|
   | radix | 12,205 | 11.4 s | 2.4 s |
   | exact | 517 | 6.9 s | 2.5 s |
   | modular | 7,176 | 6.1 s | 1.7 s |

   A microbenchmark gives demotion with `pin_memory()` at about 2× a
   copy into preallocated pinned buffers, plus about 0.5-1 ms per item.

**Revision** (PLAN.md: "the model is revised before held-out"):
- `costmodel.py` adds a prefill row at p = header length, and per-item
  `promote`, `demote_pin` and `demote_prealloc` fits.
- `reuse.Cost.h2d` uses the per-item promote fit.
- Demotion is charged per item and per byte: `demote_pin` in `hf` mode
  (as realrun.py executes), `demote_prealloc` in `paged` mode (a
  preallocated pool, as a serving engine would use). This is
  conservative for modular, which moves more, smaller items.
- The revision is re-measured (`costmodel-v2.json`) and re-validated
  (`realrun-v2.json`) by `scripts/phase2v.sh`.

## 2026-12-12 07:52 — held-out run complete

`scripts/heldout.sh` ran from 19:24 to 07:52. The run:
- verified 24/24 frozen digests;
- passed leakage (3 reply-only identifiers; 23 width-48 questions
  excluded);
- evaluated 12 worlds at widths 6, 24 and 48 (13.3 k, 14.1 k and
  15.1 k s);
- ran replays, fresh IVIK traces 201-210, the cost model, the
  simulation, the real run and `analyze.py`.

There were no failures and no interventions.

**Verdict:** valid; reliable at 6 and 24; inconclusive at 48; E1 4/12,
E2 8/12 and E3 1/12 all FAIL; **integration not justified**. See
RESULTS.md.

**Added afterwards, descriptive only:**
- `reuse-hf.json` (`--copy hf`), which the preregistration lists as
  descriptive;
- `scripts/describe_reuse.py`.

**Checked:** C0 at width 24 is −0.103 here against −0.035 on 006.6's
held-out worlds. It is consistent with 006.6 dev (−0.133) and 006.7 dev
(−0.104). The code at widths ≤ 24 is byte-identical. I read the 006.6
held-out figure as a favourable draw of worlds.
