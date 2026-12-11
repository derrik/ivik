"""006.6 cost benchmark: what each delivery arm costs as knowledge grows.

    costbench.py MODEL_DIR OUT_JSON [--sizes 6,24,96,384] [--repeats 5]
        [--split dev|heldout]
        [--decode 32] [--interface NAME=KIND:PATH ...]
        [--stream-library 400 --stream-queries 1000 --stream-bundle 24]

This measures cost, not accuracy. For each bundle size *b* (documents
per question), from rendered dev-split documents, it measures each arm:

- **miss cost:** the time to build the arm's artifacts for the bundle.
  - text: none (it prefills every time);
  - prefix: one pass over header + bundle;
  - modular and learned interfaces: *b* independent document compiles.
- **hit TTFT:** from artifacts already built to the first answer token.
  This includes cloning the cache, assembly (re-rotation and
  concatenation) and the question prefill. For text, the full prefill.
- **decode:** ms per generated token over ``--decode`` forced greedy
  steps, at the arm's KV length.
- **artifact bytes:** what the arm stores for the bundle, and the KV
  length each question attends to.

Medians are taken over ``--repeats`` runs, after one warm-up.

The **stream** section turns unit costs into amortised totals for one
stated workload: a library of L documents, Q questions, and *b*
documents per question, drawn uniformly with a fixed seed. Prefix
caching compiles each distinct bundle; modular delivery compiles each
distinct document. The totals are arithmetic on the measured unit
costs, not a separate measurement.
"""

import argparse
import json
import os
import random
import statistics
import sys
import time

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import suite  # noqa: E402
from engine import Engine  # noqa: E402
import interfaces as ifaces  # noqa: E402

QUESTION = "What is the value asked about? Reply with the integer."


def library(n, split="dev", first_seed=1):
    """``n`` distinct rendered documents of ``split`` (seeds in order)."""
    out, seen, seed = [], set(), first_seed
    while len(out) < n:
        w = suite.build_world(seed, split)
        for name in sorted(w["documents"]):
            d = w["documents"][name]
            if d not in seen:
                seen.add(d)
                out.append(d)
        seed += 1
    return out[:n]


def sync():
    torch.cuda.synchronize()


@torch.no_grad()
def answer_cost(e, ids, past, decode):
    """``(ttft_s, decode_ms_per_token)`` for ``ids`` given cached ``past``."""
    sync()
    t0 = time.perf_counter()
    cache = e.cache(past)
    P = cache.get_seq_length()
    x = torch.tensor([ids[P:]], device=e.device)
    pos = torch.arange(P, len(ids), device=e.device)[None]
    out = e.model(input_ids=x, position_ids=pos, past_key_values=cache,
                  use_cache=True, logits_to_keep=1)
    token = int(out.logits[0, -1].argmax())
    sync()
    ttft = time.perf_counter() - t0
    p = len(ids)
    t1 = time.perf_counter()
    for _ in range(decode):
        out = e.model(input_ids=torch.tensor([[token]], device=e.device),
                      position_ids=torch.tensor([[p]], device=e.device),
                      past_key_values=cache, use_cache=True,
                      logits_to_keep=1)
        token = int(out.logits[0, -1].argmax())
        p += 1
    sync()
    return ttft, (time.perf_counter() - t1) * 1000 / max(decode, 1)


def timed(fn):
    sync()
    t = time.perf_counter()
    out = fn()
    sync()
    return out, time.perf_counter() - t


def measure(e, arm, docs, iface, repeats, decode):
    header = list(e.layout.header_ids)
    full_ids, _ = e.bundle_ids(docs)
    q_ids = e.layout.question_ids(QUESTION)
    miss, ttft, dec, stored, kv_len = [], [], [], 0, 0
    for r in range(repeats + 1):
        if arm == "text":
            build_s, past, stored = 0.0, None, 0
            ids = full_ids + q_ids
            t, d = answer_cost(e, ids, None, decode)
            kv_len = len(full_ids)
        elif arm == "prefix":
            past, build_s = timed(lambda: e.compile_prefix(docs))
            stored = e.nbytes(past)
            t, d = answer_cost(e, full_ids + q_ids, past, decode)
            kv_len = past[0][0].shape[2]
        else:
            if arm == "modular":
                compile_one, assemble = e.compile_doc, e.assemble
            else:
                compile_one, assemble = iface.compile_doc, iface.assemble
            arts, build_s = timed(lambda: [compile_one(d) for d in docs])
            stored = sum(e.nbytes(a if arm == "modular" else a[0])
                         for a in arts)
            past, assemble_s = timed(lambda: assemble(arts))
            n = past[0][0].shape[2]
            ids = header + [0] * (n - len(header)) + q_ids
            t_q, d = answer_cost(e, ids, past, decode)
            t = assemble_s + t_q
            kv_len = n
        arts = None
        del past
        torch.cuda.empty_cache()
        if r == 0:
            continue                                   # warm-up
        miss.append(build_s)
        ttft.append(t)
        dec.append(d)
    torch.cuda.empty_cache()
    return {"miss_s": statistics.median(miss),
            "hit_ttft_s": statistics.median(ttft),
            "decode_ms_per_token": statistics.median(dec),
            "artifact_bytes": stored, "kv_len": kv_len,
            "header_bytes": e.nbytes(e.header_kv())}


def stream(units, lib_n, queries, b, seed=20261210):
    rng = random.Random(seed)
    bundles, used = set(), set()
    for _ in range(queries):
        pick = tuple(rng.sample(range(lib_n), b))
        bundles.add(pick)
        used.update(pick)
    out = {"library": lib_n, "queries": queries, "bundle": b,
           "distinct_bundles": len(bundles), "distinct_documents": len(used),
           "arms": {}}
    for arm, u in units.items():
        per_doc_bytes = u["artifact_bytes"] / b if b else 0
        per_doc_s = u["miss_s"] / b if b else 0
        if arm == "text":
            compiles, compile_s, stored = 0, 0.0, 0
        elif arm == "prefix":
            compiles = len(bundles)
            compile_s = compiles * u["miss_s"]
            stored = compiles * u["artifact_bytes"]
        else:
            compiles = len(used)
            compile_s = compiles * per_doc_s
            stored = compiles * per_doc_bytes
        out["arms"][arm] = {
            "compiles": compiles, "compile_s": compile_s,
            "stored_bytes": stored,
            "answer_ttft_s": queries * u["hit_ttft_s"],
            "total_to_first_tokens_s": compile_s + queries * u["hit_ttft_s"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("out")
    ap.add_argument("--sizes", default="6,24,96,384")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--decode", type=int, default=32)
    ap.add_argument("--interface", action="append", default=[])
    ap.add_argument("--stream-library", type=int, default=400)
    ap.add_argument("--stream-queries", type=int, default=1000)
    ap.add_argument("--stream-bundle", type=int, default=24)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--first-seed", type=int, default=1)
    args = ap.parse_args()

    e = Engine(args.model_dir)
    digest = e.parameter_digest()
    loaded = {}
    for spec in args.interface:
        name, rest = spec.split("=", 1)
        kind, path = rest.split(":", 1)
        loaded[name] = ifaces.load(e, kind, path)
    sizes = [int(s) for s in args.sizes.split(",")]
    lib = library(max(max(sizes), args.stream_library), args.split,
                  args.first_seed)
    arms = ["text", "prefix", "modular"] + list(loaded)
    result = {"model_dir": args.model_dir, "parameter_sha256": digest,
              "repeats": args.repeats, "decode_steps": args.decode,
              "question": QUESTION, "split": args.split,
              "first_seed": args.first_seed,
              "interfaces": {n: i.identity() for n, i in loaded.items()},
              "sizes": {}}
    for b in sizes:
        docs = lib[:b]
        tokens = len(e.bundle_ids(docs)[0])
        row = {"bundle_tokens": tokens, "arms": {}}
        for arm in arms:
            try:
                row["arms"][arm] = measure(e, arm, docs, loaded.get(arm),
                                           args.repeats, args.decode)
            except torch.OutOfMemoryError:
                torch.cuda.empty_cache()
                row["arms"][arm] = {"error": "out of memory"}
            a = row["arms"][arm]
            print("b=%d tokens=%d %s %s" % (b, tokens, arm, json.dumps(a)),
                  flush=True)
        result["sizes"][str(b)] = row
        with open(args.out, "w") as handle:
            json.dump(result, handle, indent=1)
    sb = str(args.stream_bundle)
    if sb in result["sizes"]:
        units = {a: u for a, u in result["sizes"][sb]["arms"].items()
                 if "error" not in u}
        result["stream"] = stream(units, args.stream_library,
                                  args.stream_queries, args.stream_bundle)
        print("STREAM " + json.dumps(result["stream"]), flush=True)
    result["backbone_unchanged"] = e.parameter_digest() == digest
    print("BACKBONE unchanged=%s" % result["backbone_unchanged"])
    with open(args.out, "w") as handle:
        json.dump(result, handle, indent=1)


if __name__ == "__main__":
    main()
