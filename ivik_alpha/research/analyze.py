"""Paired comparisons for the step-4 probes (written before held-out
results). ``analyze.py RESULTS.jsonl [--out summary.json]``

For each pair of backends: correct rates, the paired difference with a
95% bootstrap interval over items (10,000 resamples, seed 0) and an
exact two-sided McNemar test on discordant pairs. Plus the per-backend,
per-cell summary from ``probes.summarize``.
"""

import argparse
import json
import math
import random

from ivik_alpha.research.probes import score, summarize


def mcnemar_exact(b, c):
    """Two-sided exact binomial test on discordant counts b, c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired(rows, x, y, reps=10000, seed=0):
    pairs = []
    for r in rows:
        ax, ay = r["answers"].get(x), r["answers"].get(y)
        if not ax or not ay or "error" in ax or "error" in ay:
            continue
        cx = score(r["item"], ax["answer"])[0] == "correct"
        cy = score(r["item"], ay["answer"])[0] == "correct"
        pairs.append((cx, cy))
    n = len(pairs)
    diff = sum(a - b for a, b in pairs) / n
    rng = random.Random(seed)
    boots = sorted(sum(a - b for a, b in (pairs[rng.randrange(n)]
                                          for _ in range(n))) / n
                   for _ in range(reps))
    b = sum(1 for a, c in pairs if a and not c)
    c = sum(1 for a, cc in pairs if cc and not a)
    return {"n": n, "rate_%s" % x: round(sum(a for a, _ in pairs) / n, 3),
            "rate_%s" % y: round(sum(c for _, c in pairs) / n, 3),
            "difference": round(diff, 3),
            "ci95": [round(boots[int(0.025 * reps)], 3),
                     round(boots[int(0.975 * reps) - 1], 3)],
            "only_%s_correct" % x: b, "only_%s_correct" % y: c,
            "mcnemar_p": round(mcnemar_exact(b, c), 4)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    rows = [json.loads(l) for l in open(a.results)]
    out = summarize(a.results)
    out["paired"] = {"%s_vs_%s" % (x, y): paired(rows, x, y)
                     for x, y in (("c2", "text"), ("c2", "untrained"),
                                  ("text", "untrained"))
                     if all(x in r["answers"] and y in r["answers"]
                            for r in rows)}
    times = {}
    for b in ("text", "c2", "untrained"):
        t = [r["answers"][b] for r in rows if b in r["answers"] and
             "error" not in r["answers"][b]]
        if t:
            med = lambda xs: sorted(xs)[len(xs) // 2]
            times[b] = {"ttft_s_median": med([x["ttft_s"] for x in t]),
                        "total_s_median": med([x["total_s"] for x in t]),
                        "new_tokens_median": med([x["new_tokens"] for x in t]),
                        "truncated": sum(1 for x in t if x["truncated"])}
    out["timing"] = times
    txt = json.dumps(out, indent=1)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
