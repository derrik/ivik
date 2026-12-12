# Experiment 006.7: composable knowledge compilation

006.7 follows up 006.6. It asks two questions:
- Does learned modular knowledge delivery stay accurate and faithful as
  the number of independently compiled documents grows (6, 24 and 48)?
- Does its efficiency advantage survive realistic reuse, bounded
  caches, transfers and compile costs, against strong conventional
  caching, including partial-prefix (radix) reuse?

The backbone is frozen: Qwen3-4B-Instruct-2507, bf16. Compilers are
rank-16 LoRA, active only during encoding. Text remains the
authoritative storage.

**Result** (held-out worlds 1009-1020 and IVIK traces 201-210; see
`RESULTS.md`).

**Reliability.** The selected compiler is C2, trained on both pools
with the header bug fixed. Against text:

| | 6 docs | 24 docs | 48 docs |
|---|---|---|---|
| accuracy | +0.001 [−0.015, +0.018] **non-inferior** | −0.019 [−0.039, +0.003] **non-inferior** | −0.075 [−0.107, −0.041] **inconclusive** |
| edit-following | +0.001 [−0.008, +0.011] **non-inferior** | −0.013 [−0.025, −0.001] **non-inferior** | −0.075 [−0.103, −0.043] **inconclusive** |

No arm gave a stale answer to an edited document at any width.

**Clean-header wide training.** Against the 006.6 compiler, C2 gains
+0.083 at 24 documents and +0.172 at 48.

**Efficiency** is judged against the best of text, exact, radix and
sorted radix caching (including a popularity oracle). The criterion is
modular ≤ 0.8× the best control.

| | Result |
|---|---|
| GPU 4 GB | 4/12 scenarios |
| GPU 4 GB + host 32 GB | 8/12 |
| p95 latency | 1/12 |

All three need 9/12 and fail. Modular wins in single-world sessions at
24 and 48 documents (0.31-0.72×). It loses at 6 documents (1.5-2.3×)
and in interleaved multi-world streams at bounded GPU memory (about
2×): per-document KV is 147 KB/token, and every miss pays a separate
compile per document.

**Decision** by the preregistered rule: **integration not justified.**
Modular delivery is reliable where it is not efficient, and efficient
mainly where it is not established as reliable.

| File | Contents |
| --- | --- |
| `PLAN.md` | Working plan: questions, invariants, phases |
| `PREREGISTRATION.md` | Selection outcome, held-out design, criteria V1-V5, R1-R9, E1-E3, decision rule, disclosures |
| `DEVLOG.md` | Chronological record of every change, failure and fix |
| `RESULTS.md` | Held-out results and what they mean for IVIK |
| `suite.py` | 006.6 suite plus donor widening to 48 documents (same-split donor worlds, collision-filtered) |
| `engine.py`, `screen.py` | Backbone wrapper (unchanged from 006.6 at 2065309a) |
| `interfaces.py` | Learned compilers, plus `compile_docs` (batched) |
| `train.py` | 006.6 trainer; `--pool` accepts several pools |
| `evaluate.py` | 006.6 evaluator plus `--order canonical` and `--batched` |
| `replay.py` | Independent replay (unchanged) |
| `reuse.py` | Reuse simulator: tiered LRU (GPU, host, store), text/exact/radix/sorted-radix/modular arms, IVIK/Zipf/uniform streams |
| `costmodel.py` | Measures prefill, compile, assembly, copy, per-item promote/demote, NVMe |
| `realrun.py` | Runs a stream on the GPU with real caches and compares with the simulator |
| `analyze.py` | Preregistered criteria and decision |
| `scripts/ivik_traces.py` | IVIK worlds → corpora → benchmark → retrieval bundles with token counts |
| `scripts/leakage.py` | Leakage audit including donor worlds |
| `scripts/select.py` | Applies the dev selection rule |
| `scripts/dev.sh`, `phase2*.sh`, `heldout.sh` | The detached pipelines, as run |
| `scripts/heldout.env`, `heldout.sha256` | Held-out configuration and frozen digests |
| `scripts/profile_realrun.py`, `micro_moves.py` | Diagnosis of the failed dev validation |
| `scripts/describe_reuse.py` | Descriptive summary of simulator output |
| `runs/` | `dev/`, `phase2/`, `heldout/` |

**Not committed.** The compilers (C1 `wide-clean.pt`, C2 `joint.pt`)
and IVIK traces live in `~/.local/share/ivik/exp0067/`. C0 and the
pools are in `~/.local/share/ivik/exp0066/`. Their digests are in
`scripts/heldout.sha256` and `runs/heldout/traces.sha256`.
