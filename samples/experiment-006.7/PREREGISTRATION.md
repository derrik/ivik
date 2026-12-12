# IVIK experiment 006.7: preregistration

Fixed before any held-out world, held-out IVIK trace or held-out cost
model is evaluated. The digests in `scripts/heldout.sha256` freeze the
code, compilers and pools. `scripts/heldout.sh` runs the pipeline and
`analyze.py` computes every criterion and verdict below. Nothing in this
file is changed after the held-out run starts. Deviations are reported
in RESULTS.md as deviations.

## What was selected on dev

| | |
|---|---|
| Selected compiler | **C2**, `joint.pt`. Trained from scratch on `pool.pt` + `pool-wide.pt` (120 train worlds, widths 6/12/24), 2500 steps, clean header. sha256 in `scripts/heldout.sha256` |
| Reference | C0, the 006.6 primary `modular.pt`. Descriptive only, no verdict weight |
| Rule | DEVLOG "Selection rule", written before training; applied in `scripts/select.py` → `runs/dev/selection.json` |
| Batched compile in the cost model | **No.** C2's batched/sequential answer agreement on dev was 0.971 at width 24 (C0: 0.950), below the 0.98 required by PLAN.md. Modular is charged sequential per-document compiles |

## Held-out evaluation

| | |
|---|---|
| Worlds | held-out seeds **1009-1020** (12 worlds). Seed 1009 was generated before this file for the donor-widening check (document counts only; no model ran on it) |
| Widths | 6, 24 and 48 documents. Widening above 32 uses donor documents from same-split worlds 50000+10·seed+j (DEVLOG) |
| Arms | text, symbolic, selected (C2), C0. CF on text, C2 and C0 |
| Document order | retrieval order (as 006.6) |
| Compilation | sequential (one document per call), as in all dev reliability runs |
| Replays | 60 questions per width, seed 7, arms text and C2 |
| Leakage audit | `pool.pt` and `pool-wide.pt` against held-out and donor identifiers. Hard check on pool inputs; questions containing an identifier seen only in pool replies are excluded from primary contrasts and included in a sensitivity analysis |

## Efficiency evaluation

| | |
|---|---|
| Traces | fresh IVIK worlds **201-210** (size 50, 20 mutations, 20 questions per category, benchmark version 3), retrievers `sqlite-bm25` and `hybrid-hash`, depth 200 |
| Cost model | measured afresh on Weaver in the held-out run (`costmodel.py`, the selected compiler). Prefill (rows p = 0, header, 256 … 8192) and assembly interpolated on the measured grid; compile and copy from linear fits; per-item promote and demote fits (demotion into preallocated pinned memory in `paged` mode, with `pin_memory()` allocation in `hf` mode, as the validator executes); NVMe measured; 1 and 10 Gbit/s computed |
| Simulator | `reuse.py`, default grid, `--copy paged` (single-pass misses for the controls, no copy charges for exact/radix) |
| Arms | text; exact-bundle LRU; radix (document-granular partial-prefix LRU, optimal reuse length); radix with canonical (name-sorted) order; radix with popularity-sorted order (an oracle, the strongest control); modular |
| Validation | `realrun.py`: 200 queries of the sqlite-bm25 width-24 session stream (repeat 0.3, revise 0.05) on the GPU with real caches (GPU 1 GB, host 4 GB), compared with `reuse.simulate(copy="hf")` |

## Criteria

The non-inferiority margin is −0.05. Intervals are paired world-cluster
bootstraps, 2000 replicates, seed 20261210, 95%. PASS if the lower bound
is above −0.05; FAIL if the upper bound is below −0.05; otherwise
INCONCLUSIVE, which is never read as equivalence.

### Validity (all must PASS, or there is no verdict)

| | Criterion |
|---|---|
| V1 | backbone parameter digest unchanged in every evaluation, replay and real run; one digest |
| V2 | symbolic control equals the answer key on every question at every width |
| V3 | replays: answer key reproduces on every sampled question; each arm's replayed answers agree with the record on ≥ 0.95 |
| V4 | real run: for each validated arm (text, exact, radix, radix-canon-pop, modular), simulated / measured total within ±15% |
| V5 | leakage audit PASS |

### Reliability (per width W ∈ {6, 24, 48})

| | Criterion |
|---|---|
| R1, R3, R5 | accuracy, C2 − text: non-inferior (PASS) at 6, 24, 48 |
| R2, R4, R6 | CF follow, C2 − text: non-inferior (PASS) at 6, 24, 48 |
| R7, R8, R9 | CF answered with the unedited value: C2 rate ≤ text rate + 0.05 at 6, 24, 48 |

Width W is **reliable** if its three criteria pass.

### Efficiency

Primary scenarios: IVIK streams with repeat 0.3 and revise 0.05, for 2
retrievers × 3 widths × 2 modes (sessions, interleaved) = 12. The best
control in a scenario is the lowest total time to first token among
text, exact, radix, radix-canon-name and radix-canon-pop. At
`gpu4+host32` every arm, modular included, is charged the better of its
`gpu4+host32` and `gpu4` totals.

| | Criterion |
|---|---|
| E1 | modular total ≤ 0.8 × best control in ≥ 9 of 12 scenarios, GPU 4 GB |
| E2 | the same at GPU 4 GB + host 32 GB |
| E3 | modular p95 ≤ the best control's p95 in ≥ 9 of 12 scenarios, GPU 4 GB |

Width W is **efficient** if modular meets the 0.8× ratio in ≥ 3 of its 4
scenarios at both capacities and the p95 condition in ≥ 3 of 4 at GPU
4 GB.

### Decision

- No verdict if any validity criterion fails.
- **Integrate: general** if every width is reliable and E1-E3 pass.
- Otherwise **integrate, bounded to ≤ W documents** for the largest W ∈
  {6, 24} such that every width ≤ W is both reliable and efficient.
- Otherwise **integration not justified**.

## Descriptive (no verdict weight)

- C0 − text and C2 − C0 contrasts per width (does clean wide training
  help on held-out?).
- Sensitivity including excluded questions.
- All capacities (gpu1, gpu8, cold replica with NVMe / 10 / 1 Gbit
  store), all repeat/revise settings, Zipf and uniform streams, and
  `--copy hf`.
- Bytes stored, transferred and recompiled.

## Known limitations and disclosures (fixed now)

1. **Dev evidence predicts this outcome.** The dev dry run of
   `analyze.py` (DEVLOG 17:05) gave "integration not justified": width
   6 was reliable but not efficient, widths 24 and 48 efficient in many
   scenarios but not reliable. The criteria were drafted before the dev
   efficiency results. They were not tuned to them. Two analysis
   changes made after those results favour neither side, or the
   controls: single-pass misses for paged controls, and the optional
   host tier for every arm.
2. **Leakage rule.** Changed before any 006.7 held-out world was
   generated: hard check on pool inputs, reply-only hits excluded
   (DEVLOG).
3. **Preallocated assembly** (PLAN.md engineering) was descoped. Width
   48 does not need it.
4. **Decode is not simulated.** All arms decode from KV of the same
   length. Zipf s = 0.8, revise 1%, and 25 Gbit/s transfers from PLAN.md
   are not in the grid.
5. **`paged` mode is not validated by a real run.** V4 validates `hf`
   mode, which differs only in copy charges and two-pass misses.
6. **Batched-compile agreement.** C0 reached 0.950 and C2 0.971 on dev
   at width 24, below 0.98. So batched compilation, which is 3.7× faster
   per world, is excluded. Widths 6 and 48 were not measured for it.
7. **The simulator was revised after failing validation on dev.** The
   first real run gave sim/real of 0.69-0.97. The diagnosis was an
   unmeasured prefill step at p = header and per-item move costs. After
   re-measuring, the dev validation gave 0.886-0.967 for all five arms
   (DEVLOG 19:15). It is re-validated on the held-out trace (V4).
   Residual bias: the simulator under-predicts the caching arms by
   6-11% and modular by 11%.
8. **Dev efficiency under the revised model** (`phase2/sim-dev`,
   sequential compile): E1 4/12, E2 8/12, E3 1/12, all FAIL. Width 6
   ratios were 1.6-2.3 against the best control. Width 24/48 session
   streams were 0.32-0.65, and interleaved streams at a 4 GB GPU were
   about 2× text.
