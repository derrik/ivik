# Experiment 004A — neural extension: plan (committed before execution)

Experiment 004A's archive (`../REPORT.md`) measured only the standard-library
retrievers: the three neural embedding models could not be fetched or run in
the environment it was executed in. This extension measures them, with the
same method, worlds settings, grid and selection rule. It is retrieval-only:
no frontier model is called and nothing is spent.

## What changed to make this possible (commit `68b13a1`)

- Model revisions pinned to hub commits: minilm `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`,
  bge-small `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, qwen3-0.6b
  `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` (each checked to contain every
  registered file); minilm max sequence length corrected to its documented 256.
- Model-backed workers may read `/dev/urandom` and have a 16 GiB address-space
  cap; without these torch could not import, and qwen3-0.6b could not load,
  inside the sandbox. Ordinary workers are unchanged.
- `requirements-embeddings.txt` pins torch 2.15.0, transformers 5.25.1,
  tokenizers 0.23.3, safetensors 0.8.0 (the old transformers pin predates the
  qwen3 architecture).

The stdlib retrievers' code is byte-identical to the original 004A freeze;
the only source files that differ are `retrieval/models.py` and
`runner/process.py`.

## Design

- **Retrievers:** all ten — sqlite-fts, sqlite-bm25, dense-hash, dense-minilm,
  dense-bge-small, dense-qwen3-0.6b, hybrid-hash, hybrid-minilm,
  hybrid-bge-small, hybrid-qwen3-0.6b.
- **Grid:** identical to `../config-004a.json` — size 5, mutations 4,
  per-category 5, depths 1/3/5/8/16, token budgets 32/64/128/256, 5,000
  bootstrap replicates. `config-004a-neural.json` differs from it only in the
  candidate list (it also locks every model file's sha256). Current frozen
  hash: `0669d9b8157e3521675dbcdfa05be89fcaa29c7f3a65b1977d975886f9fb2888`
  (see the deviation below).
- **Selection rule (fixed in advance):** as in the original 004A, the frozen
  evaluation keeps the full tournament. Nothing is selected or tuned from
  development data, so the freeze precedes every run.
- **Runs:** (1) development sweep on seeds 1–5 (the original 004A development
  seeds; worlds therefore identical to `../development/`); (2) the same sweep
  in a fresh `IVIK_HOME`, to check neural rankings reproduce exactly;
  (3) frozen evaluation on 20 fresh entropy-drawn worlds, role=evaluation.
- **Inference:** CPU only (`IVIK_EMBED_DEVICE=cpu`, fp32). The GPU is held
  by another service on this machine; CPU fp32 is also the configuration
  with the fewest determinism caveats. Latency figures are therefore CPU
  figures. `environment.json` records versions, packages, CPU and model
  manifests.
- **Comparability:** the new evaluation worlds are not the original 004A
  evaluation worlds (fresh worlds are drawn per run, by design). All ten
  retrievers are compared on the same 20 new worlds; the four stdlib
  retrievers also give a replication check against the original 004A numbers.

## Questions this answers (from the Experiment 004 brief)

Does semantic retrieval rescue paraphrased questions? Is lexical retrieval
better at exact fictional names? Does hybrid fusion combine their strengths?
Do neural embeddings beat the hashing embedding (`dense-hash`) that led the
original 004A? What do they cost in ingestion, query latency and memory?

## Deviation: attempt 1 aborted, configuration refrozen

The first execution (frozen hash `4ea82712…`) aborted during its first
ingest, before any result was written: `dense-qwen3-0.6b`'s worker exceeded
the sandbox's 120 s CPU-time cap, which counts every inference thread
(about 150 CPU-seconds per world). The log is kept as
`attempt-1-aborted.log`. Commit `e81d161` gives model-backed workers an
1800 s CPU-time cap (ordinary workers keep 120 s), with a regression test.
Because the worker source changed, the configuration was refrozen with
identical settings and candidates (hash `0669d9b8…`). No result from
attempt 1 exists, so nothing was seen before refreezing.
