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
