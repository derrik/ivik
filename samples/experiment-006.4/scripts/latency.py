#!/usr/bin/env python3
"""006.4 efficiency microbenchmark on the real model (exploratory).

The suite's knowledge bundles are 60-70 tokens, so decoding dominates and
no delivery method can differ in latency. This benchmark grows the
knowledge to L tokens and measures, per delivery method:
- time to first token (ms): the per-question cost a cache saves;
- per-token decode time;
- one-off compile time;
- artifact bytes.

The knowledge is repeated world documents, so it is real token text, not
padding. Methods:
- ``text``: knowledge processed with every question;
- ``prefix-cache``: exact KV of all 24 layers, compiled once;
- ``neural-8-15``: modular states at 8 of 24 layers;
- ``neural-all``.

Each cell is the median of REPEATS runs, on CPU, float32, with 8 threads.

Usage: latency.py MODEL_DIR OUT_JSON
"""

import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))

import torch  # noqa: E402

import weaver_worker as ww  # noqa: E402
from ivik.compiled.generator import build_world  # noqa: E402

LENGTHS = (64, 256, 1024, 4096)
REPEATS = 5
DECODE = 16


def main(model_dir, out_path):
    engine = ww.Engine(model_dir, "all")
    worker = ww.Worker(engine)
    world = build_world(3)
    pool = []
    for name in sorted(world["documents"]):
        pool += engine.chunk_ids(world["documents"][name])
    question = world["questions"][0]["question"]
    prompt = engine.prompt_ids(question)
    rows = []

    @torch.no_grad()
    def timed(ids, knowledge, start):
        """(ms to first token, ms per later token) for DECODE tokens."""
        ww._STATE.knowledge = knowledge
        try:
            cache = ww.DynamicCache()
            t0 = time.perf_counter()
            out = engine.model(input_ids=torch.tensor([ids]),
                               position_ids=torch.arange(
                                   start, start + len(ids))[None],
                               past_key_values=cache, use_cache=True)
            first = (time.perf_counter() - t0) * 1000.0
            cache = out.past_key_values
            token = int(out.logits[0, -1].argmax())
            position = start + len(ids)
            t1 = time.perf_counter()
            for _ in range(DECODE - 1):
                out = engine.model(input_ids=torch.tensor([[token]]),
                                   position_ids=torch.tensor([[position]]),
                                   past_key_values=cache, use_cache=True)
                cache = out.past_key_values
                token = int(out.logits[0, -1].argmax())
                position += 1
            per = (time.perf_counter() - t1) * 1000.0 / (DECODE - 1)
        finally:
            ww._STATE.knowledge = None
        return first, per

    for length in LENGTHS:
        knowledge = (pool * (length // len(pool) + 1))[:length]
        # The chunks are split into "documents" of about 64 tokens for the
        # neural method (modular states).
        chunks = [knowledge[i:i + 64] for i in range(0, length, 64)]
        text_runs = [timed(knowledge + prompt, None, 0)
                     for _ in range(REPEATS)]
        t = time.perf_counter()
        bundle = engine.capture(knowledge)
        prefix_compile = (time.perf_counter() - t) * 1000.0
        prefix_kv = {i: bundle[i] for i in range(engine.n_layers)}
        prefix_bytes = sum(k.numel() * 4 + v.numel() * 4
                           for k, v in bundle)
        prefix_runs = [timed(prompt, prefix_kv, length)
                       for _ in range(REPEATS)]
        t = time.perf_counter()
        states = [engine.capture(c) for c in chunks]
        neural_compile = (time.perf_counter() - t) * 1000.0
        row = {"knowledge_tokens": length, "prompt_tokens": len(prompt),
               "text": {"ttft_ms": statistics.median(r[0] for r in text_runs),
                        "per_token_ms": statistics.median(
                            r[1] for r in text_runs)},
               "prefix-cache": {
                   "ttft_ms": statistics.median(r[0] for r in prefix_runs),
                   "per_token_ms": statistics.median(
                       r[1] for r in prefix_runs),
                   "compile_ms": prefix_compile,
                   "artifact_bytes": prefix_bytes}}
        for label, spec in (("neural-8-15", "8-15"), ("neural-all", "all")):
            layers = ww.parse_layers(spec, engine.n_layers)
            injected, offset = {}, 0
            keys = {i: [] for i in layers}
            values = {i: [] for i in layers}
            t = time.perf_counter()
            for chunk, state in zip(chunks, states):
                for i in layers:
                    keys[i].append(engine.rotate(state[i][0], offset))
                    values[i].append(state[i][1])
                offset += len(chunk)
            for i in layers:
                injected[i] = (torch.cat(keys[i], dim=2),
                               torch.cat(values[i], dim=2))
            assemble = (time.perf_counter() - t) * 1000.0
            runs = [timed(prompt, injected, length) for _ in range(REPEATS)]
            row[label] = {
                "ttft_ms": statistics.median(r[0] for r in runs),
                "per_token_ms": statistics.median(r[1] for r in runs),
                "compile_ms": neural_compile,
                "assemble_ms_per_question": assemble,
                "artifact_bytes": sum(
                    states[c][i][0].numel() * 4 + states[c][i][1].numel() * 4
                    for c in range(len(chunks)) for i in layers)}
        rows.append(row)
        print("L=%5d " % length + " ".join(
            "%s ttft=%.1f tok=%.1f" % (k, row[k]["ttft_ms"],
                                       row[k]["per_token_ms"])
            for k in ("text", "prefix-cache", "neural-8-15", "neural-all")),
            flush=True)
    with open(out_path, "w") as handle:
        json.dump({"repeats": REPEATS, "decode_tokens": DECODE,
                   "threads": engine.threads, "rows": rows}, handle, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
