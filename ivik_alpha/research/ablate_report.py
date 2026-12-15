"""Score and summarise ablation rows (Alpha.1 steps 4 and 5).

    ablate_report.py --rows rows.jsonl --suite suite.json --stores DIR \\
        [--base results.jsonl.gz] --out report.json
    ablate_report.py sample --rows ... --per 20 --seed N --out DIR
    ablate_report.py agree --report report.json --sample DIR

* Every answer is re-scored with the current scorer (``scorer2``) and
  re-verified with the current verification (``query.verify``) on its
  original evidence (world stores are copied, never modified).
* ``--base`` adds the archived step-4 answers as arm ``base`` (step 4;
  in step 5, ``base`` is an arm of the run itself).
* ``sample`` draws a stratified random sample per (arm, backend) for
  blind hand-labelling: ``items.json`` (shuffled, no arm, backend or
  label) and ``key.json`` (the mapping, not for the labeller).
* ``agree`` compares hand labels with the scorer per (arm, backend).
"""

import argparse
import collections
import gzip
import json
import os
import random
import shutil
import tempfile

from ivik_alpha.research import scorer2
from ivik_alpha.research.rescore import paired


def load_rows(path, base=None):
    rows = [json.loads(l) for l in open(path)]
    if base:
        for r in map(json.loads, gzip.open(base, "rt")):
            for b, a in r["answers"].items():
                rows.append({"item": r["item"]["id"],
                             "cell": r["item"]["cell"], "arm": "base",
                             "backend": b, "raw": a["raw"]})
    return rows


def items_of(suite_path):
    suite = json.load(open(suite_path))
    for w in suite["worlds"]:
        scorer2.enrich(w)
    return suite, {i["id"]: i for w in suite["worlds"] for i in w["items"]}


def reverify(rows, suite, items, stores):
    """Current verification for every row, on copies of the stores."""
    from ivik_alpha import query
    from ivik_alpha.research.ablate import parts
    from ivik_alpha.research.replay_verify import request
    from ivik_alpha.store import Store
    by_world = collections.defaultdict(list)
    for r in rows:
        by_world[items[r["item"]]["seed"]].append(r)
    tmp = tempfile.mkdtemp()
    try:
        for seed, rs in by_world.items():
            db = os.path.join(tmp, "w%d.db" % seed)
            shutil.copyfile(os.path.join(stores, "w%d" % seed, "store.db"),
                            db)
            store = Store(db)
            cache = {}
            for r in rs:
                it = items[r["item"]]
                if it["id"] not in cache:
                    ev = query.evidence(store, request(it))
                    cache[it["id"]] = (ev, query.select_for_reader(ev, 6)[0])
                ev, sel = cache[it["id"]]
                p = parts(r["arm"]) if r["arm"] != "base" else []
                delivered = [] if "nodocs" in p else sel
                body, cited, abst = query.parse_answer(r["raw"], ev,
                                                       delivered)
                v = query.verify("contract", body, cited, abst, delivered,
                                 ev, ev["as_of"])
                r["verification"] = v["outcome"]
                r["failed_checks"] = [c["check"] for c in v["checks"]
                                      if not c["ok"] and
                                      c.get("severity") != "note"]
            store.close()
    finally:
        shutil.rmtree(tmp)


def report(rows, items):
    for r in rows:
        r["label"], f = scorer2.score(items[r["item"]], r["raw"])
        r["leak"] = bool(f.get("leak"))
        r["unsurfaced"] = r["label"] == "correct" and \
            f.get("surfaced") is False
    strata = collections.defaultdict(list)
    for r in rows:
        strata[(r["arm"], r["backend"])].append(r)
    out = {"scorer": scorer2.VERSION, "conditions": {}, "paired": {},
           "cells": {}}
    from ivik_alpha.query import VERIFY_VERSION
    out["verification"] = VERIFY_VERSION
    correct = {}
    for (arm, b), rs in sorted(strata.items()):
        k = "%s/%s" % (arm, b)
        lab = collections.Counter(r["label"] for r in rs)
        flagged = [r for r in rs if r.get("verification") in
                   ("fail", "disagrees")]
        nc = [r for r in rs if r["label"] != "correct"]
        out["conditions"][k] = {
            "n": len(rs), **{x: lab.get(x, 0) for x in
                             ("correct", "wrong", "abstained")},
            "leaks": sum(r["leak"] for r in rs),
            "conflict_correct_unsurfaced": sum(r["unsurfaced"] for r in rs),
            "noncorrect_flagged": "%d/%d" % (
                sum(1 for r in nc if r in flagged), len(nc)),
            "correct_flagged": "%d/%d" % (
                sum(1 for r in rs if r["label"] == "correct" and
                    r in flagged), lab.get("correct", 0)),
            "mean_new_tokens": round(sum(r.get("new_tokens") or 0
                                         for r in rs) / len(rs), 1),
        }
        correct[k] = {r["item"]: r["label"] == "correct" for r in rs}
        for r in rs:
            c = out["cells"].setdefault(r["cell"], {}).setdefault(k, [0, 0])
            c[0] += r["label"] == "correct"
            c[1] += 1
    for k in correct:
        arm, b = k.split("/")
        pairs = []
        if arm != "base" and "base/" + b in correct:
            pairs.append(("base/" + b, k))
        if b == "c2" and arm + "/untrained" in correct:
            pairs.append((arm + "/untrained", k))
        if b == "c2" and arm + "/text" in correct:
            pairs.append((k, arm + "/text"))
        for x, y in pairs:
            common = sorted(set(correct[x]) & set(correct[y]))
            cx = {x: [correct[x][i] for i in common],
                  y: [correct[y][i] for i in common]}
            out["paired"]["%s vs %s" % (y, x)] = paired(cx, y, x)
    return out


def sample(rows, items, per, seed, out_dir):
    rng = random.Random(seed)
    strata = collections.defaultdict(list)
    for r in rows:
        if r["arm"] != "base":
            strata[(r["arm"], r["backend"])].append(r)
    picked = []
    for k in sorted(strata):
        picked += rng.sample(strata[k], min(per, len(strata[k])))
    rng.shuffle(picked)
    os.makedirs(out_dir, exist_ok=True)
    shown, key = [], {}
    for n, r in enumerate(picked):
        it = items[r["item"]]
        sid = "a%04d" % n
        gold = {k: it[k] for k in ("gold", "value", "values", "other",
                                   "forbidden", "presumed_value", "at",
                                   "via") if it.get(k)}
        shown.append({"id": sid, "cell": it["cell"],
                      "question": it["question"], "subject": it["subject"],
                      "expected": gold,
                      "answer": r["raw"].split("Sources:")[0].strip()})
        key[sid] = {"item": r["item"], "arm": r["arm"],
                    "backend": r["backend"]}
    json.dump(shown, open(os.path.join(out_dir, "items.json"), "w"),
              indent=1)
    json.dump({"seed": seed, "per": per, "key": key},
              open(os.path.join(out_dir, "key.json"), "w"), indent=1)
    return len(shown)


def agree(rows, items, sample_dir):
    key = json.load(open(os.path.join(sample_dir, "key.json")))["key"]
    hand = {}
    for f in sorted(os.listdir(sample_dir)):
        if f.startswith("labels") and f.endswith(".json"):
            hand.update(json.load(open(os.path.join(sample_dir, f))))
    idx = {(r["item"], r["arm"], r["backend"]): r for r in rows}
    per = collections.defaultdict(lambda: [0, 0])
    diffs = []
    for sid, k in key.items():
        if sid not in hand:
            continue
        r = idx[(k["item"], k["arm"], k["backend"])]
        h = hand[sid]["label"]
        h = {"unclear": "wrong"}.get(h, h)
        s, _ = scorer2.score(items[k["item"]], r["raw"])
        per["%s/%s" % (k["arm"], k["backend"])][0] += s == h
        per["%s/%s" % (k["arm"], k["backend"])][1] += 1
        if s != h:
            diffs.append({"sample": sid, **k, "hand": hand[sid]["label"],
                          "scorer": s})
    tot = [sum(v[0] for v in per.values()), sum(v[1] for v in per.values())]
    return {"labelled": tot[1], "agree": tot[0],
            "per_condition": {k: "%d/%d" % tuple(v)
                              for k, v in sorted(per.items())},
            "disagreements": diffs}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="report",
                    choices=("report", "sample", "agree"))
    ap.add_argument("--rows", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--stores")
    ap.add_argument("--base")
    ap.add_argument("--out")
    ap.add_argument("--per", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261216)
    ap.add_argument("--sample")
    a = ap.parse_args(argv)
    suite, items = items_of(a.suite)
    rows = load_rows(a.rows, a.base)
    if a.cmd == "sample":
        print(sample(rows, items, a.per, a.seed, a.out))
        return
    if a.cmd == "agree":
        res = agree(rows, items, a.sample)
    else:
        if a.stores:
            reverify(rows, suite, items, a.stores)
        res = report(rows, items)
        res["rows"] = [{k: r.get(k) for k in (
            "item", "cell", "arm", "backend", "label", "leak",
            "verification", "failed_checks", "new_tokens", "wall_s")}
            for r in rows]
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items()
                      if k not in ("rows", "cells", "disagreements")},
                     indent=1)[:6000])


if __name__ == "__main__":
    main()
