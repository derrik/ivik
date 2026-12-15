"""Re-score ablation rows with the current scorer (development helper).

    rescore_ablate.py ROWS SUITE [--archive results.jsonl.gz HAND]
"""
import gzip
import json
import sys

from ivik_alpha.research import scorer2


def items_of(suite_path):
    suite = json.load(open(suite_path))
    for w in suite["worlds"]:
        scorer2.enrich(w)
    return {i["id"]: i for w in suite["worlds"] for i in w["items"]}


def archive_agreement(items, results, hand_path):
    hand = json.load(open(hand_path))["labels"]
    n = agree = 0
    bad = []
    for r in map(json.loads, gzip.open(results, "rt")):
        it = items[r["item"]["id"]]
        for b, a in r["answers"].items():
            h = hand[it["id"]][b]["label"]
            h = {"unclear": "wrong"}.get(h, h)
            label, _ = scorer2.score(it, a["raw"])
            n += 1
            agree += label == h
            if label != h:
                bad.append((it["id"], b, h, label))
    return agree, n, bad


if __name__ == "__main__":
    rows, suite = sys.argv[1], sys.argv[2]
    items = items_of(suite)
    if "--archive" in sys.argv:
        k = sys.argv.index("--archive")
        print(archive_agreement(items, sys.argv[k + 1], sys.argv[k + 2]))
