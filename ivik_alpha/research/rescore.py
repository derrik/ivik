"""Re-score archived probe answers under several labellings, with no
inference. ``rescore.py RESULTS.jsonl --hand hand_labels.json --out X``

Labellings:
* ``v1``: the frozen step-4 scorer (``probes.score``), the historical
  record;
* ``v2``: the conclusion-based scorer (``scorer2.score``);
* ``hand``: hand labels (``LABELS.md``).

The model answers are identical across labellings, so any difference
is a scoring correction, not a behaviour change. Paired comparisons use
the same bootstrap (10,000 resamples, seed 0) and exact McNemar as
``analyze.py``.
"""

import argparse
import collections
import json
import random

from ivik_alpha.research import probes, scorer2
from ivik_alpha.research.analyze import mcnemar_exact

BACKENDS = ("text", "c2", "untrained")


def labellers(hand):
    out = {"v1": lambda it, b, a: probes.score(it, a)[0],
           "v2": lambda it, b, a: scorer2.score(it, a)[0]}
    if hand:
        out["hand"] = lambda it, b, a: hand[it["id"]][b]["label"]
    return out


def paired(correct, x, y, reps=10000, seed=0):
    pairs = list(zip(correct[x], correct[y]))
    n = len(pairs)
    rng = random.Random(seed)
    boots = sorted(sum(a - b for a, b in (pairs[rng.randrange(n)]
                                          for _ in range(n))) / n
                   for _ in range(reps))
    b = sum(1 for a, c in pairs if a and not c)
    c = sum(1 for a, cc in pairs if cc and not a)
    return {"n": n, "difference": round(sum(a - b for a, b in pairs) / n, 3),
            "ci95": [round(boots[int(0.025 * reps)], 3),
                     round(boots[int(0.975 * reps) - 1], 3)],
            "only_%s_correct" % x: b, "only_%s_correct" % y: c,
            "mcnemar_p": round(mcnemar_exact(b, c), 4)}


def rescore(rows, hand=None):
    res = {}
    for name, fn in labellers(hand).items():
        counts = {b: collections.Counter() for b in BACKENDS}
        cells = {b: collections.defaultdict(collections.Counter)
                 for b in BACKENDS}
        correct = {b: [] for b in BACKENDS}
        for r in rows:
            it = r["item"]
            for b in BACKENDS:
                lab = fn(it, b, r["answers"][b]["answer"])
                counts[b][lab] += 1
                cells[b][it["cell"]][lab] += 1
                correct[b].append(lab == "correct")
        res[name] = {
            "totals": {b: dict(counts[b]) for b in BACKENDS},
            "correct_by_cell": {b: {c: v.get("correct", 0)
                                    for c, v in sorted(cells[b].items())}
                                for b in BACKENDS},
            "paired": {"%s_vs_%s" % (x, y): paired(correct, x, y)
                       for x, y in (("c2", "text"), ("c2", "untrained"),
                                    ("text", "untrained"))}}
    if hand:
        agree = {}
        for name in ("v1", "v2"):
            fn = labellers(hand)[name]
            conf = collections.Counter()
            for r in rows:
                for b in BACKENDS:
                    conf[(fn(r["item"], b, r["answers"][b]["answer"]),
                          hand[r["item"]["id"]][b]["label"])] += 1
            n = sum(conf.values())
            agree[name] = {
                "agreement": round(sum(v for (a, h), v in conf.items()
                                       if a == h) / n, 4),
                "n": n,
                "confusion_scorer_vs_hand": {"%s|%s" % k: v
                                             for k, v in sorted(conf.items())}}
        res["agreement_with_hand"] = agree
        res["false_premise_explicit_by_hand"] = {
            b: sum(1 for r in rows if r["item"]["cell"] == "false_premise"
                   and hand[r["item"]["id"]][b].get("explicit"))
            for b in BACKENDS}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--hand")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    opener = __import__("gzip").open if a.results.endswith(".gz") else open
    rows = [json.loads(l) for l in opener(a.results, "rt")]
    hand = json.load(open(a.hand))["labels"] if a.hand else None
    res = rescore(rows, hand)
    text = json.dumps(res, indent=1)
    if a.out:
        open(a.out, "w").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
