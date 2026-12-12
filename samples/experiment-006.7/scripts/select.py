"""Apply the preregistered 006.7 dev selection rule (DEVLOG, PLAN.md)."""
import json
import sys
from collections import defaultdict

RUN = sys.argv[1] if len(sys.argv) > 1 else "runs/dev"
CANDS = ["c0", "c1", "c2"]


def point(rows, score, arm):
    per = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        w = per[r["seed"]]
        w[0] += score(r, arm)
        w[1] += score(r, "text")
        w[2] += 1
    d = [(a - b) / n for a, b, n in per.values()]
    return sum(d) / len(d)


def right(r, a):
    return int(r["arms"][a]["answer"] == r["expected"])


def follow(r, a):
    return int(r["counterfactual"]["arms"][a]["answer"]
               == r["counterfactual"]["expected"])


table = {c: {} for c in CANDS}
for w in (6, 24, 48):
    rows = json.load(open("%s/w%d/evaluate.json" % (RUN, w)))["questions"]
    cf = [r for r in rows if r["counterfactual"]]
    for c in CANDS:
        table[c]["acc%d" % w] = point(rows, right, c)
        table[c]["cf%d" % w] = point(cf, follow, c)
out = {}
for c in CANDS:
    t = table[c]
    out[c] = {"contrasts": t, "eligible": t["acc6"] >= -0.02,
              "minimum": min(t.values())}
    print(c, " ".join("%s=%+.4f" % kv for kv in t.items()),
          "min=%+.4f eligible=%s" % (out[c]["minimum"], out[c]["eligible"]))
pool = [c for c in CANDS if out[c]["eligible"]] or CANDS
best = max(out[c]["minimum"] for c in pool)
selected = next(c for c in CANDS if c in pool
                and out[c]["minimum"] >= best - 0.01)
print("eligible:", [c for c in CANDS if out[c]["eligible"]],
      "best minimum %+.4f" % best, "SELECTED", selected,
      "" if any(out[c]["eligible"] for c in CANDS) else "(none eligible)")
json.dump({"candidates": out, "selected": selected},
          open("%s/selection.json" % RUN, "w"), indent=1)
