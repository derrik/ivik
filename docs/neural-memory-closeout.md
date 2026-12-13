# Neural memory and learned knowledge compilation: close-out (006 – 006.7)

**Decision (2026-12-13).** The neural-memory line of investigation is
closed. **Learned neural compilation is not integrated into IVIK.**

What IVIK keeps:
- Authoritative knowledge stays in conventional storage: text, with
  claims carrying provenance, as in 005G.
- Delivery stays retrieve-then-read, with conventional prefix caching
  as the efficiency mechanism.

All historical results, protocols and artifacts below are preserved
unchanged. This document only summarises them and records the
decision.

## What was asked

Can knowledge be stored or delivered in a neural form that beats
conventional text and retrieval? Neural forms include associative
memories, inference-time edit layers, injected or compiled KV, and
learned per-document compilers. They had to beat it on accuracy,
mutability, faithfulness to edits, or cost, without giving up
abstention, forgetting or reproducibility.

## Findings, by experiment

| Exp | Mechanism (reader) | Key measured result | Status |
|---|---|---|---|
| 006 / continuation | Associative matrix memory; inference-integrated logit/edit layer (local Qwen4-35B-A3B and Qwen2.5-0.5B) | **Matrix:** loses abstention to sparse/connected stores, 70.6% vs 92.9% (−22.35 points [−27.08, −17.51]), forgets 8/10 vs 10/10, and costs more. **Edit layer:** its hidden-state gate fired on 15/16 wrong-relation probes; a sparse trigger matched its recall without the misfires | Retrospective over 005G.2 worlds; exploratory (`docs/experiment-006-continuation.md`) |
| 006.2 | Workload baselines for where text leaves headroom | Measured failures were retrieval of explicitly structured relations; no workload where a delivery-side neural interface could be compared fairly | Development (`docs/experiment-006.2.md`) |
| 006.3 | Application workloads (rules, procedures, induction) | Deterministic readers 1.000 on stated-rule workloads, 0 on induction; selected a KBLaM-style comparison workload | Development (`docs/experiment-006.3.md`) |
| 006.4 | Training-free KV injection (Qwen2.5-0.5B) | Injection at layers 8-15: 0.006 vs text 0.342; exact prefix cache = text on 360/360 | Held-out (`samples/experiment-006.4/RESULTS.md`) |
| 006.5 | 65k-parameter adapter for the injection | 0.289 vs text 0.342; non-inferiority inconclusive; follows edited documents less faithfully | Held-out (`samples/experiment-006.5/RESULTS.md`) |
| 006.6 | Learned per-document compiler (rank-16 LoRA, active only while encoding; Qwen3-4B, text 0.969) | 6 documents: non-inferior to text (+0.008 [−0.015, +0.029]); 24 documents: inconclusive; 0.074× the bytes of exact prefix caching at equal TTFT | Preregistered held-out (`samples/experiment-006.6/RESULTS.md`) |
| 006.7 | Clean-header retrained compiler at 6/24/48 documents; reuse simulator against radix prefix caching | Non-inferior to text at 6 and 24 documents, inconclusive at 48 (−0.075 [−0.107, −0.041]); no stale answers. **Not efficient** on realistic IVIK retrieval streams with bounded memory (E1 4/12, E2 8/12, E3 1/12). Decision: **integration not justified** | Preregistered held-out (`samples/experiment-006.7/RESULTS.md`) |

## What is established

1. **A frozen reader can consume independently compiled knowledge.** At
   4B parameters, with a learned compiler, independently mutable
   per-document artifacts are non-inferior to text up to 24 documents.
   They follow edits, never giving stale answers in 006.7.
2. **Training-free neural delivery does not work** at the scales tested.
   006.4 scored 0.006; the 006.5 adapter recovered part of the gap.
3. **Neural memories are weaker than sparse/connected stores on the
   epistemic behaviours IVIK needs:** abstention, behavioural
   forgetting, and relation precision (006 continuation).
4. **Efficiency gains are workload-specific.** Modular compilation wins
   where a modest shared document library recurs across varied
   bundles. It loses against radix prefix caching on realistic
   retrieval streams:
   - per-document KV is about 147 KB/token, so multi-world corpora
     thrash bounded caches;
   - each document is compiled in its own call.

## Limitations carried forward

- **Model scale.** Results are for Qwen2.5-0.5B and Qwen3-4B with one
  compiler architecture (rank-16 LoRA). Larger readers, merged-weight
  compile paths, and compressed artifacts were not tested; eight-slot
  compression failed in 006.6.
- **Simulated efficiency.** 006.7's comparison is simulated from a
  measured cost model, validated within 13.2% against real GPU runs in
  HF `hf` mode. The `paged` mode it reports is not separately
  validated.
- **Benchmark.** The 006.6/006.7 suite is a synthetic templated
  benchmark of 10 workloads. Its widening above 32 documents uses donor
  worlds.
- **Generalisation.** 006.6's held-out 24-document result for its
  compiler (−0.035) did not replicate on 006.7's fresh worlds
  (−0.103).

## What would reopen the line

All three of the following would be needed. None is planned.
- A compile path as cheap as prefill, or a batched compile that
  preserves answers (006.7 reached 0.971 against a 0.98 requirement).
- Artifacts small enough to keep a multi-world corpus resident.
- A product workload shaped like a shared, recurring document library.
