# Step 0: CPU feasibility spike (2026-12-13)

Question: can the Experiment 006.7 neural memory path, the C2 compiler
(`joint.pt`) with the frozen Qwen3-4B-Instruct-2507 reader, run on
Weaver's CPU with no GPU, at a usable speed?

Script `research/step0/spike.py`; raw output `research/step0/spike.jsonl`
(one JSON line per measurement). It uses the unmodified 006.7 `engine`,
`interfaces` and `screen` modules with CUDA hidden and
`torch.cuda.synchronize` patched to a no-op. 4 threads, bf16, `nice 10`,
with the coder model resident on the GPU and idle.

## Identity

| | |
|---|---|
| backbone parameter digest | matches 006.7 (`88ca120f…`) |
| C2 compiler digest | matches 006.7 (`fe19e8d3…`, 11,796,480 parameters) |
| GPU memory used by the spike | 0 MiB (checked per answer) |

## Measurements (single run, 6 memories, 4 questions × 2 headers × 3 arms)

| | |
|---|---|
| model mapped / weights paged in | 1.0 s / 8.7 s |
| resident memory, peak | 8.52 GiB |
| compile one memory (13–15 tokens), C2 | 0.16–0.18 s, 1.8–2.1 MiB KV |
| time to first token, 6 memories | 0.18 s (compiled KV) vs 0.58–0.61 s (text) |
| generation | 6.2–6.3 tokens/s |

## Answers (4 questions; an anecdote, not an evaluation)

Scoring: an answerable question is correct if the reply contains the
expected value and no abstention phrase; the unanswerable one (favourite
ice cream) is correct if the reply abstains. (An earlier by-eye count,
reported in conversation, put the trained-header text arm at 3/4; the
rule gives 4/4: its tea answer was correct.)

| Header | Text | C2 neural | Untrained modular (control) |
|---|---|---|---|
| 006.7 trained header (step-by-step, `Answer: <integer>`) | 4/4 | 2/4 | 3/4 |
| neutral memory-reader header | 4/4 | 3/4 (missed the two-hop "which island") | 2/4 |

## Conclusions

* **Feasible on CPU.** Compiling is cheap (about 0.16 s per short
  memory). Answers take 2–4 s for short replies, dominated by generation.
* **006.7's trained header is unsuitable for free-text memory answers.**
  It forces long reasoning and an integer final line. The alpha uses a
  memory-reader header. That is a deviation from 006.7 conditions and is
  recorded in each neural result's identity.
* **Transfer of C2 to natural-language personal memories is unknown.**
  C2 was trained on synthetic procedural documents (arithmetic rules,
  registries). Four questions cannot measure it. The step-4 probes will.
