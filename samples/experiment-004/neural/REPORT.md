# Experiment 004A — neural extension: report

Status: **executed.** Retrieval-only (no frontier calls, $0). Development
sweep on seeds 1–5, an exact repeat of it, and a frozen evaluation on 20
fresh worlds (`role=evaluation`, 580 questions, 480 answerable), all ten
retrievers on identical worlds. Plan and deviations: `PLAN.md`.

## Validity checks

| Check | Result |
|---|---|
| Config frozen and committed before any run (`70fcd23`) | `0669d9b8…`, equals `config_sha256` in `evaluation/report.json` |
| Differs from the original `../config-004a.json` | candidate list only |
| Determinism (`determinism.json`) | 1,450 / 1,450 ranked lists identical across two fresh `IVIK_HOME`s, all ten retrievers incl. neural |
| Replication (`replication.json`) | stdlib retrievers on seeds 1–5: all 41 WORLD/DEPTH/BUDGET lines identical to the original 004A development archive |
| Skipped candidates | none |
| Aborted attempt | attempt 1 died before any output (qwen worker CPU cap); fixed, refrozen, logged (`attempt-1-aborted.log`) |

Environment (`environment.json`): CPU only (Ryzen 7 9800X3D, fp32),
torch 2.15.0+cpu, transformers 5.25.1, Python 3.12.3, pinned model revisions
and their manifest hashes. Latencies are CPU latencies on an otherwise idle
machine.

On the new worlds the stdlib retrievers land within about ±0.03 of their
original 004A evaluation numbers (e.g. bm25 recall@8 0.866 vs 0.880,
dense-hash path_recall@16 0.890 vs 0.900), so the two evaluation world sets
behave alike.

## Results (20 fresh worlds, answerable questions)

| Retriever | recall@1 | prec@1 | recall@8 | path@8 | path@16 | ingest/world | warm p50 query |
|---|---|---|---|---|---|---|---|
| sqlite-fts | 0.000 | n/a | 0.000 | 0.000 | 0.000 | 27 ms | 0.02 ms |
| sqlite-bm25 | 0.666 | 0.723 | 0.866 | 0.746 | 0.800 | 27 ms | 0.24 ms |
| dense-hash | 0.584 | 0.602 | 0.915 | 0.819 | 0.890 | 9 ms | 1.2 ms |
| **dense-minilm** | 0.728 | 0.783 | 0.940 | 0.844 | 0.894 | 1.7 s | 4.0 ms |
| **dense-bge-small** | 0.612 | 0.652 | **0.943** | **0.854** | **0.906** | 1.9 s | 6.6 ms |
| **dense-qwen3-0.6b** | **0.801** | 0.877 | 0.928 | 0.825 | 0.892 | 9.3 s | 84 ms |
| hybrid-hash | 0.697 | 0.754 | 0.918 | 0.800 | 0.808 | 33 ms | 1.4 ms |
| hybrid-minilm | 0.769 | 0.833 | 0.914 | 0.792 | 0.796 | 1.7 s | 4.3 ms |
| hybrid-bge-small | 0.730 | 0.796 | 0.916 | 0.796 | 0.812 | 1.9 s | 7.0 ms |
| hybrid-qwen3-0.6b | 0.799 | **0.883** | 0.915 | 0.794 | 0.812 | 9.3 s | 87 ms |

Full grids: `evaluation/analysis.{depths,budgets,cost,paired,pareto,categories}.csv`.

Paired differences (world-cluster bootstrap, 95% intervals, 20 worlds):

| Comparison | recall@1 | path_recall@8 | path_recall@16 |
|---|---|---|---|
| minilm − dense-hash | +0.144 [+0.087, +0.196] | +0.025 [+0.004, +0.046] | +0.004 [−0.025, +0.033] |
| bge-small − dense-hash | +0.027 [−0.055, +0.109] | +0.035 [+0.010, +0.060] | +0.017 [−0.017, +0.048] |
| qwen3 − dense-hash | +0.217 [+0.153, +0.280] | +0.006 [−0.019, +0.031] | +0.002 [−0.029, +0.033] |
| minilm − bm25 | +0.063 [−0.002, +0.128] | +0.098 [+0.073, +0.123] | +0.094 [+0.073, +0.117] |
| qwen3 − bm25 | +0.135 [+0.074, +0.196] | +0.079 [+0.056, +0.104] | +0.092 [+0.067, +0.117] |
| hybrid-qwen3 − dense-qwen3 | −0.002 [−0.052, +0.048] | −0.031 [−0.050, −0.015] | −0.079 [−0.102, −0.056] |
| hybrid-minilm − dense-minilm | +0.041 [−0.031, +0.109] | −0.052 [−0.065, −0.040] | −0.098 [−0.119, −0.077] |

## Findings

1. **Neural embeddings win at the top of the ranking, not in depth.**
   Qwen3-0.6B lifts recall@1 from 0.584 (dense-hash) to 0.801, +0.22 with an
   interval well clear of zero; MiniLM gets +0.14. By depth 8 the gap to
   dense-hash is 0–3.5 points and by depth 16 it is indistinguishable from
   zero for all three models. The hashing embedding that led the original
   004A remains competitive whenever 8–16 lines of context are affordable.
2. **Semantic retrieval rescues paraphrases — at shallow depth.** Paraphrase
   path_recall@1: bm25 0.56, dense-hash 0.75, minilm 0.79, qwen3 0.84. At
   depth 8 every dense retriever is at 0.98–1.00 while bm25 stays at 0.88.
3. **Lexical retrieval is better at exact fictional names.** On `reverse`
   questions (name lookups) at rank 1: bm25 0.96, all hybrids 0.99–1.00,
   while dense models score 0.53 (bge-small) to 0.91 (minilm).
4. **Hybrid fusion combines the rank-1 strengths but costs depth.** Hybrids
   have the best precision@1 (up to 0.883) and the best name and correction
   lookups, but they saturate: path recall stops near 0.81 at every depth.
   A likely cause (not tested here) is that RRF rewards lines both lists
   rank highly, which are rarely the second and third hops. Against their
   own dense model, hybrids lose 3–10 points of path recall at depths 8–16;
   the intervals computed for the minilm and qwen3 pairs exclude zero.
5. **Multihop remains unsolved by any single-shot retriever.** Multihop
   path_recall@8: bge-small 0.30, minilm 0.25, qwen3 0.16, dense-hash 0.16,
   bm25 0.02, hybrids ≤ 0.04; at depth 16 the best is 0.55 (bge-small). A
   question names only the first entity; the later hops share no words with
   it. This is a retrieval-architecture limit, not a model-size limit — the
   largest model is not the best here.
6. **Unanswerable questions are not detected by any ranked retriever**
   (`unanswerable_empty` = 0 everywhere except sqlite-fts, which returns
   nothing for anything). Abstention has to come from the reader.
7. **Cost.** MiniLM and bge-small cost ~2 s of CPU ingest per world and
   4–7 ms per query; Qwen3-0.6B costs ~9 s per world (≈150 CPU-seconds
   across threads) and ~85 ms per query, 20× MiniLM, for a rank-1 gain of
   +0.07 over it and no gain at depth.

## Accuracy–efficiency recommendation (input to 004B)

- **Best one-shot evidence for a reader with 8 lines of context:**
  `dense-bge-small@8` (path 0.854) or `dense-minilm@8` (0.844, cheaper
  queries); both clearly beat bm25 and edge out dense-hash.
- **Best when context is scarce (1–3 lines):** `dense-qwen3-0.6b` or
  `hybrid-qwen3-0.6b`, at 20× the query cost of MiniLM; `hybrid-minilm` is
  the cheap alternative (recall@1 0.769).
- **Stdlib fallback:** `dense-hash@8–16` remains within noise of the neural
  models at depth.
- For 004B, a bounded set that keeps one representative per architecture:
  `sqlite-bm25`, `dense-hash`, `dense-minilm` (or `dense-bge-small`),
  `hybrid-minilm`, plus the required exact-phrase and full-corpus controls.

## Limitations

- CPU fp32 only; GPU precision (fp16/bf16) was not exercised, so GPU latency
  and GPU determinism are unmeasured.
- Token budgets use whitespace words, as in the original 004A.
- Five-system worlds are small (≈190 lines); ingest costs scale with corpus
  size and these figures should not be extrapolated far.
- Incremental update/deletion and stale-fact behaviour of the neural
  retrievers were not measured in this extension (`run-lifecycle` was not run
  for them).
- One development seed set and one 20-world evaluation; model choice was not
  tuned (all ten kept), so there is no selection bias to correct for.
