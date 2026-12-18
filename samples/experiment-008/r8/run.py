"""Run arms on a split's questions, score them officially and save summaries.

usage: python -m r8.run --arms C0 C1 --sets funes-memory [--split dev]
"""
import argparse
import json
import time

from . import arms as arms_mod
from .common import DEV_SETS, HOME, questions
from .evaluate import hit_lines, official, save, summary


def run(name, arm_names, split="dev"):
    ctx = arms_mod.Ctx(name)
    qs = questions(name, split)
    results = {}
    for a in arm_names:
        fn = arms_mod.ARMS[a]
        ctx.timing = {}
        hits, lat, cold = {}, [], []
        ctx.rr.fresh_ms, ctx.rr.fresh_pairs = 0.0, 0
        for q in qs:
            n0 = len(ctx.timing.get("rerank", []))
            ctx.rr.cold_ms = 0.0
            t0 = time.time()
            hits[q["id"]] = fn(ctx, q)
            ms = (time.time() - t0) * 1000
            lat.append(ms)
            # cold: wall time with the measured rerank time swapped for its uncached cost
            cold.append(ms - sum(ctx.timing.get("rerank", [])[n0:]) + ctx.rr.cold_ms)
        lines = hit_lines(ctx.c, qs, hits)
        ranks, text = official(name, lines, a, split)
        s = summary(ctx.c, qs, hits, ranks)
        lat.sort()
        s["latency_ms_p50"] = round(lat[len(lat) // 2], 1)
        s["latency_ms_p95"] = round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 1)
        cold.sort()
        s["latency_cold_ms_p50"] = round(cold[len(cold) // 2], 1)
        s["latency_cold_ms_p95"] = round(cold[min(len(cold) - 1, int(0.95 * len(cold)))], 1)
        s["components_ms_p50"] = {k: round(sorted(v)[len(v) // 2], 1) for k, v in ctx.timing.items()}
        s["rerank_fresh_pairs"] = ctx.rr.fresh_pairs
        s["rerank_ms_per_pair"] = round(ctx.rr.fresh_ms / ctx.rr.fresh_pairs, 1) if ctx.rr.fresh_pairs else None
        s["ranks"] = ranks
        save(name, a, s, split)
        results[a] = s
        print(f"{name:26} {a:8} found8 {s['found8']:4}/{s['n']}  hit1 {s['hit1']:4}  mrr {s['mrr']:.3f}  "
              f"chars p50 {s['chars_p50']:7}  found@8k {s['found@8k']:4}  found@16k {s['found@16k']:4}  "
              f"lat p50 {s['latency_ms_p50']:.0f} ms cold {s['latency_cold_ms_p50']:.0f} ms", flush=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--sets", nargs="+", default=DEV_SETS)
    ap.add_argument("--split", default="dev")
    a = ap.parse_args()
    for name in a.sets:
        run(name, a.arms, a.split)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
