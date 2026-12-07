#!/usr/bin/env python3
"""Matched contrasts across 005G.2 runs on the same held-out worlds.

The paid arms run as separate frozen runs on the worlds of the local run
(`--worlds-of`). This script pairs their rows by world seed and question id
and computes the contrasts declared in PREREGISTRATION-PAID.md with the
study's world-cluster bootstrap (5,000 replicates, seed 20261207).

Usage: paired_runs.py IVIK_HOME SPEC_JSON OUT_JSON [LABEL=RUN,...]

The optional mapping binds the spec's stage labels (P1, P2) to run ids.

SPEC_JSON: {"contrasts": [
   {"name", "kind": "extraction", "metric": "recall"|"precision",
    "first": [run, extractor], "second": [run, extractor], "prediction"},
   {"name", "kind": "answer", "metric": "accuracy"|"lenient"|"factual",
    "first": [run, arm], "second": [run, arm], "prediction"}]}
prediction is ">0" (directional) or "two-sided".
"""

import json
import math
import os
import random
import sys

SEED = 20261207
REPLICATES = 5000


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def completed(home, run):
    state = load(os.path.join(home, "acquisition", run, "state.json"))
    return set(state["completed"])


def result(home, run, seed):
    return load(os.path.join(home, "acquisition", run, "worlds", str(seed),
                             "result.json"))


def boot(worlds, statistic):
    """worlds: per-world tuples; statistic: list of tuples -> float."""
    estimate = statistic(worlds)
    rng = random.Random(SEED)
    k = len(worlds)
    values = sorted(statistic([worlds[rng.randrange(k)] for _ in range(k)])
                    for _ in range(REPLICATES))
    lo = values[int(math.floor(0.025 * (len(values) - 1)))]
    hi = values[int(math.ceil(0.975 * (len(values) - 1)))]
    return estimate, lo, hi


def extraction_worlds(home, spec, seeds):
    (run_a, ex_a), (run_b, ex_b) = spec["first"], spec["second"]
    out = []
    for seed in seeds:
        a = result(home, run_a, seed)["extraction"][ex_a]
        b = result(home, run_b, seed)["extraction"][ex_b]
        assert a["gold"] == b["gold"], "worlds differ"
        out.append((a["matched"], a["extracted"], b["matched"], b["extracted"],
                    a["gold"]))
    if spec["metric"] == "recall":
        stat = lambda w: (sum(x[0] for x in w) - sum(x[2] for x in w)) / sum(
            x[4] for x in w)
    else:
        stat = lambda w: (sum(x[0] for x in w) / sum(x[1] for x in w)
                          - sum(x[2] for x in w) / sum(x[3] for x in w))
    return out, stat


def answer_worlds(home, spec, seeds):
    (run_a, arm_a), (run_b, arm_b) = spec["first"], spec["second"]
    key = "strict" if spec["metric"] == "accuracy" else spec["metric"]
    out = []
    for seed in seeds:
        a = {r["id"]: r for r in result(home, run_a, seed)["arms"][arm_a]["rows"]}
        b = {r["id"]: r for r in result(home, run_b, seed)["arms"][arm_b]["rows"]}
        assert set(a) == set(b), "questions differ"
        diffs = [(a[q][key] or 0) - (b[q][key] or 0) for q in a
                 if a[q]["answerable"]]
        out.append((sum(diffs), len(diffs)))
    stat = lambda w: sum(x[0] for x in w) / sum(x[1] for x in w)
    return out, stat


def main(home, spec_path, out_path, mapping=""):
    spec = load(spec_path)
    names = dict(m.split("=", 1) for m in mapping.split(",") if m)
    results = []
    for c in spec["contrasts"]:
        c = dict(c, first=[names.get(c["first"][0], c["first"][0]), c["first"][1]],
                 second=[names.get(c["second"][0], c["second"][0]), c["second"][1]])
        if any(not os.path.isfile(os.path.join(home, "acquisition", r, "state.json"))
               for r in (c["first"][0], c["second"][0])):
            continue
        runs = {c["first"][0], c["second"][0]}
        done = set.intersection(*(completed(home, r) for r in runs))
        order = load(os.path.join(home, "acquisition", c["first"][0],
                                  "config.json"))["seeds"]
        seeds = [s for s in order if s in done]
        if c["kind"] == "extraction":
            worlds, stat = extraction_worlds(home, c, seeds)
        else:
            worlds, stat = answer_worlds(home, c, seeds)
        est, lo, hi = boot(worlds, stat)
        if c.get("prediction") == ">0":
            verdict = "supported" if lo > 0 else "not supported"
        else:
            verdict = ("first higher" if lo > 0 else "first lower" if hi < 0
                       else "inconclusive")
        row = dict(c, delta=est, ci95=[lo, hi], verdict=verdict,
                   worlds=len(seeds))
        results.append(row)
        print("PAIRED %s %s %s:%s - %s:%s delta=%+.3f ci=%+.3f,%+.3f worlds=%d %s"
              % (c["name"], c["metric"], c["first"][0], c["first"][1],
                 c["second"][0], c["second"][1], est, lo, hi, len(seeds),
                 verdict))
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"spec": spec, "contrasts": results}, handle, indent=2)


if __name__ == "__main__":
    main(*sys.argv[1:5])
