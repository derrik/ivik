"""Summarize the backbone screen against the Phase 1 gate (PLAN.md).

    screen_summary.py runs/screen/*.json

Gate, on the 006.6 dev suite with text delivery:
- overall >= 0.60;
- each of chain, reference, procedure and induction >= 0.50.

The models were screened on different seed sets: 4B models on dev seeds
1-6, split models on 1-3. So every model is also reported on the common
seeds 1-3.
"""
import json
import os
import sys
from collections import defaultdict

HARD = ("chain", "reference", "procedure", "induction")


def score(rows, seeds=None):
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        if seeds and r["seed"] not in seeds:
            continue
        for key in ("overall", r["workload"]):
            by[key][0] += r["correct"]
            by[key][1] += 1
    return {k: v[0] / v[1] for k, v in by.items()}, by["overall"][1]


def main(paths):
    for path in sorted(paths):
        r = json.load(open(path))
        name = os.path.basename(path)[:-5]
        for arm in ("none", "text"):
            rows = [x for x in r["rows"] if x["arm"] == arm]
            if not rows:
                continue
            for label, seeds in (("all", None), ("seeds1-3", {1, 2, 3})):
                s, n = score(rows, seeds)
                gate = ""
                if arm == "text" and r["suite"] == "v2":
                    ok = s["overall"] >= 0.60 and all(
                        s.get(w, 0) >= 0.50 for w in HARD)
                    gate = " GATE=%s" % ("pass" if ok else "fail")
                unparsed = sum(x["answer"] is None for x in rows
                               if not seeds or x["seed"] in seeds)
                print("%-32s %-4s %-8s n=%3d overall=%.3f %s unparsed=%d%s"
                      % (name, arm, label, n, s["overall"], " ".join(
                          "%s=%.2f" % (w, s[w]) for w in sorted(s)
                          if w != "overall"), unparsed, gate))
        print("%-32s elapsed=%.0fs peak_vram=%.1fGB devices=%s" % (
            name, r["elapsed_s"], r["peak_vram_bytes"] / 1e9,
            r.get("device_map")))


if __name__ == "__main__":
    main(sys.argv[1:])
