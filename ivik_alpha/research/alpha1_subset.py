"""Step 5: comparisons on the hand-labelled subset (PLAN.md measure 4).

Where scorer agreement for a (condition, backend) is below 95%, its
comparisons are reported on hand labels only. The sample is stratified
independently per (condition, backend), so the two sides of a comparison
are mostly different items: an unpaired exact test (Fisher) on the 48 +
48 hand labels, plus a paired McNemar on the items sampled in both
strata.
"""
import json
import math
import os
import sys

from ivik_alpha.research.analyze import mcnemar_exact


def fisher(a, n1, b, n2):
    """Two-sided Fisher exact p for a/n1 vs b/n2."""
    tot = a + b
    def p(x):
        return math.comb(n1, x) * math.comb(n2, tot - x) / math.comb(n1 + n2, tot)
    obs = p(a)
    return min(1.0, sum(p(x) for x in range(max(0, tot - n2), min(n1, tot) + 1)
                        if p(x) <= obs * (1 + 1e-9)))


def main(sample_dir, pairs):
    key = json.load(open(os.path.join(sample_dir, "key.json")))["key"]
    hand = {}
    for f in sorted(os.listdir(sample_dir)):
        if f.startswith("labels") and f.endswith(".json"):
            hand.update(json.load(open(os.path.join(sample_dir, f))))
    by = {}
    for sid, k in key.items():
        c = "%s/%s" % (k["arm"], k["backend"])
        by.setdefault(c, {})[k["item"]] = hand[sid]["label"] == "correct"
    out = {"hand_correct": {c: "%d/%d" % (sum(v.values()), len(v))
                            for c, v in sorted(by.items())}, "comparisons": {}}
    for y, x in pairs:
        a, n1 = sum(by[y].values()), len(by[y])
        b, n2 = sum(by[x].values()), len(by[x])
        common = sorted(set(by[y]) & set(by[x]))
        only_y = sum(1 for i in common if by[y][i] and not by[x][i])
        only_x = sum(1 for i in common if by[x][i] and not by[y][i])
        out["comparisons"]["%s vs %s" % (y, x)] = {
            "hand": "%d/%d vs %d/%d" % (a, n1, b, n2),
            "difference": round(a / n1 - b / n2, 3),
            "fisher_p": round(fisher(a, n1, b, n2), 4),
            "paired_common_items": len(common),
            "paired_only": [only_y, only_x],
            "paired_mcnemar_p": round(mcnemar_exact(only_y, only_x), 4)}
    return out


if __name__ == "__main__":
    pairs = [p.split(" vs ") for p in sys.argv[2:]]
    print(json.dumps(main(sys.argv[1], pairs), indent=1))
