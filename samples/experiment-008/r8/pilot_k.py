"""Factor K ingestion pilot: quality, throughput and projected compute.

Sizes every corpus in exchanges, windows and estimated tokens (no LLM), then
extracts a sample: exchanges that hold a dev question's gold message (to
measure whether extraction cites the answer) and random exchanges (for
throughput). The held-out corpus contributes counts and throughput only; its
claims are not read here.
"""
import json
import random
import statistics
import sys
import time

from . import corpus as corpus_mod
from .acquire import acquire, est_tokens, exchanges, prompt_sha, render, windows
from .common import DEV_SETS, HOME, SETS, questions

GOLD_N = {"funes-memory": 20, "swe-chat-zh": 20, "swe-chat-pt": 12, "sharegpt-en": 10, "sharegpt-zh": 10}
RANDOM_N = 15
HELD_OUT = "thomasmustier-pi-sessions"


def size(name):
    c = corpus_mod.load(name)
    exs = exchanges(c)
    wins = [windows(c, e) for e in exs]
    toks = [sum(est_tokens(p) for _, p in w) for ws in wins for w in ws]
    return c, exs, {"exchanges": len(exs), "windows": len(toks), "est_tokens": sum(toks),
                    "messages": len(c)}


def main():
    rnd = random.Random(8008)
    report = {"prompt": prompt_sha(), "sets": {}}
    log = lambda m: print(m, flush=True)
    for name in list(SETS):
        c, exs, sz = size(name)
        log(f"{name}: {sz}")
        by_row = {}
        for e in exs:
            for i in range(e[1], e[2]):
                by_row[i] = e
        picked, gold_q = [], []
        if name in DEV_SETS:
            qs = questions(name, "dev")
            rnd.shuffle(qs)
            for q in qs:
                g = q["gold"][0]
                r = c.row.get((g["session_id"], g["message"]))
                e = by_row.get(r)
                if e and len(gold_q) < GOLD_N[name]:
                    gold_q.append((q, e))
                    if e not in picked:
                        picked.append(e)
        picked += [e for e in rnd.sample(exs, min(RANDOM_N, len(exs))) if e not in picked]
        t0 = time.time()
        recs = acquire(c, picked, log)
        wall = time.time() - t0
        # quality: is a gold message of the question cited by some claim of its exchange?
        cited = {}
        for rec in recs:
            for cl in rec["claims"]:
                for s in cl["sources"]:
                    cited.setdefault((rec["sid"], s), []).append(cl)
        cover = []
        for q, e in gold_q:
            first = (q["gold"][0]["session_id"], q["gold"][0]["message"])
            anyg = any((g["session_id"], g["message"]) in cited for g in q["gold"])
            cover.append({"id": q["id"], "first_cited": first in cited, "any_cited": anyg})
        metas = [r["meta"] for r in recs]
        fresh = [m for m in metas if "ms" in m]
        sz.update({
            "sample_exchanges": len(picked), "sample_windows": len(recs),
            "sample_est_tokens": sum(r["est_tokens"] for r in recs),
            "in_tokens": sum(m.get("in") or 0 for m in metas), "out_tokens": sum(m.get("out") or 0 for m in metas),
            "gpu_s": round(sum(m.get("ms", 0) for m in metas) / 1000, 1),
            "s_per_window_p50": round(statistics.median([m["ms"] for m in fresh]) / 1000, 1) if fresh else None,
            "claims": sum(len(r["claims"]) for r in recs),
            "parse_errors": sum(m.get("parse_error", 0) for m in metas),
            "dropped_claims": sum(m.get("dropped", 0) for m in metas),
            "truncated": sum(m.get("finish") == "length" for m in metas),
            "gold_questions": len(cover), "gold_first_cited": sum(x["first_cited"] for x in cover),
            "gold_any_cited": sum(x["any_cited"] for x in cover), "wall_s": round(wall, 1)})
        if sz["sample_est_tokens"]:
            sz["projected_gpu_h"] = round(sz["gpu_s"] * sz["est_tokens"] / sz["sample_est_tokens"] / 3600, 1)
        report["sets"][name] = sz
        report["sets"][name]["coverage"] = cover
        log(f"  {json.dumps({k: v for k, v in sz.items() if k != 'coverage'})}")
        (HOME / "pilot").mkdir(exist_ok=True)
        (HOME / "pilot" / f"k-{prompt_sha()}.json").write_text(json.dumps(report, indent=1))
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
