# IVIK Alpha: performance report (step 4)

Measured with `research/perf.py`, which uses its own process and store,
on weaver on 2026-12-14 at about 00:53–01:00 PST. The raw output is in
`research/perf/perf.json`.

**Setup:**
- Real Qwen3-4B-Instruct-2507 reader and the 006.7 C2 compiler.
- PyTorch 2.14.1+cpu, CUDA not visible.
- Ryzen 7 9800X3D (8 cores, 16 threads).

**How to read the numbers:**
- Compile and prefill figures are medians of 3 repetitions.
- Decode rate and artifact-fetch figures are single runs.
- Treat differences of about 10% as noise.
- A 14-second unit-test run overlapped one segment.

The coder (Qwen4-35B-A3B, `coder.service`) was idle before each
segment. In the last segment it was deliberately kept busy (see below).

## Budget compliance

| Spec budget | Measured |
|---|---|
| 4 threads | Service default is `threads=4`. All headline figures are at 4 threads |
| ≈ 16 GiB RAM | Process RSS: reader loaded 7.9 GiB, compiler loaded 8.0 GiB, peak during the benchmark 8.4 GiB, demo instance after a full run 8.5 GiB. The unit sets `MemoryMax=16G` |
| 1 GiB artifact cache | Enforced on disk (`artifact_cache_mib=1024`), plus a 256 MiB RAM LRU |
| ≤ 6 memories per neural query | Enforced (`max_memories_per_query=6`) |
| No GPU | CPU build of torch, `CUDA_VISIBLE_DEVICES=""`; no GPU memory was allocated |

Load takes 5.3 s with the weights in the page cache. A cold start
from disk is slower and was not measured here.

## Compile (C2, one memory, after the shared header)

| Memory | Tokens | 4 threads | 8 threads | Artifact |
|---|---|---|---|---|
| short (3 words) | 52 | 0.27 s | 0.18 s | 7.2 MiB |
| medium (25 words) | 81 | 0.37 s | 0.23 s | 11.3 MiB |
| long (90 words) | 162 | 0.67 s | 0.38 s | 22.7 MiB |

- **Artifact size.** Every compiled token costs exactly 144 KiB:
  36 layers × 8 KV heads × 128 dims × K and V × bf16.
- **Cache capacity.** The 1 GiB disk budget holds about 90 medium
  memories. The RAM LRU holds about 22.
- **Larger stores.** Most artifacts will be compiled on demand at
  query time, or recompiled after eviction. With a few hundred
  memories, the disk cache works as a warm set, not a full copy.

## Time to first token: text vs neural (medium memories)

| Memories | Prompt tokens (text) | Text, 4 thr | Neural, 4 thr | Text, 8 thr | Neural, 8 thr |
|---|---|---|---|---|---|
| 1 | 160 | 0.66 s | 0.19 s | 0.37 s | 0.16 s |
| 3 | 321 | 1.40 s | 0.20 s | 0.77 s | 0.17 s |
| 6 | 561 | 2.52 s | 0.21 s | 1.37 s | 0.18 s |

- **Text time to first token grows linearly** with the memory text
  it has to prefill.
- **Neural stays flat at about 0.2 s.** It prefills only the question
  over precompiled KV.
- **Fetching six artifacts** takes 0.012 s from RAM, 0.026 s from
  disk, or 2.31 s if they have to be compiled inline. The inline case
  is about the same as text prefill, so a cache miss loses the neural
  advantage.

## Decode

| | 4 threads | 8 threads |
|---|---|---|
| Tokens per second | 6.0 | 6.5 |

- **Decode barely scales with threads.** It is bound by memory
  bandwidth.
- **Answer length dominates total time.** A typical 30–60 token answer
  takes about 5–10 s of decode on either path. On the probes, C2's
  answers were shorter (median 30 vs 62 tokens), which is most of its
  lower total time.

## With the GPU coder busy

In this segment the benchmark sent the coder 71 back-to-back bounded
requests (200 tokens each) while it re-measured at 4 threads.

| | Idle coder | Busy coder | Change |
|---|---|---|---|
| Decode | 6.0 tok/s | 3.9 tok/s | −35% |
| Text time to first token, 6 memories | 2.52 s | 3.38 s | +34% |
| Neural time to first token, 6 memories | 0.21 s | 0.31 s | +50% |
| Compile, medium | 0.37 s | 0.51 s | +38% |

- **Running the coder slows ivik-alpha by about a third.** The coder's
  llama.cpp server also uses CPU threads and memory bandwidth, even
  though its model is on the GPU.
- **The opposite effect was not measured:** how much ivik-alpha slows
  the coder. The unit's `CPUWeight=50` and `Nice=5` favour other work
  when the CPU is contended.

## Threads: 4 vs 8

- **Eight threads help prefill and compile**, by about 1.8×.
- **Decode does not improve** (+8%).
- **Recommendation: keep 4.** That is the budget the spec sets, and the
  extra threads mainly speed up the text path's prefill, which neural
  mode avoids.

## What this means for use

- **Evidence mode** returns in milliseconds. There is no generation.
- **Text mode** takes 5–15 s per answer at 4 threads. It is fine for
  background work, but slow for chat.
- **Neural mode** starts answering in 0.2 s when the artifacts are
  cached. Decode still dominates total time, and on the probes neural
  is less accurate (see RESEARCH.md).
