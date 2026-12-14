"""Replay verification on archived probe answers, with no inference.

    replay_verify.py --results results.jsonl[.gz] --suite suite.json \\
        --stores DIR --hand hand_labels.json --out replay.json

For each archived item this rebuilds the evidence and the reader
selection from the archived world store (the same memories and ids the
readers saw, copied first so the archive is not touched). It then runs
verification v1 (``verify_v1``, frozen) and the current
``query.verify`` on the archived raw answers.

The first check is that v1 reproduces the archived outcome for every
answer. If it does not, the replay is not faithful and its numbers
mean nothing.

Quality is measured against the hand labels. For non-correct answers
(wrong, abstained, unclear) it reports the share flagged (`fail` or
`disagrees`); for correct answers, the share flagged.
"""

import argparse
import collections
import gzip
import json
import os
import shutil
import tempfile

from ivik_alpha import query
from ivik_alpha.research import verify_v1
from ivik_alpha.research.probes import NOW
from ivik_alpha.store import Store

BACKENDS = ("text", "c2", "untrained")
FLAGGED = ("fail", "disagrees")


def request(it):
    req = {"question": it["question"], "as_of": NOW}
    if it.get("keyed", True):
        req.update(subject=it["subject"], attribute=it.get("attribute"))
    if it.get("at"):
        req["at"] = it["at"]
    if it.get("presumed"):
        req["presumed"] = it["presumed"]
    return req


def v1(raw, sel, ev):
    body, cited, abst = verify_v1.parse_answer(raw)
    return verify_v1.verify("contract", body, cited, abst, sel, ev,
                            ev["as_of"])


def v2(raw, sel, ev):
    body, cited, abst = query.parse_answer(raw, ev, sel)
    return query.verify("contract", body, cited, abst, sel, ev, ev["as_of"])


def replay(rows, stores, limit=6):
    tmp = tempfile.mkdtemp(prefix="replay-")
    out = []
    by_seed = collections.defaultdict(list)
    for r in rows:
        by_seed[r["item"]["seed"]].append(r)
    try:
        for seed, rs in sorted(by_seed.items()):
            src = os.path.join(stores, "w%d" % seed, "store.db")
            dst = os.path.join(tmp, "w%d.db" % seed)
            shutil.copyfile(src, dst)
            store = Store(dst)
            for r in rs:
                ev = query.evidence(store, request(r["item"]))
                sel, _ = query.select_for_reader(ev, limit)
                for b in BACKENDS:
                    a = r["answers"][b]
                    o1, o2 = v1(a["raw"], sel, ev), v2(a["raw"], sel, ev)
                    out.append({
                        "item": r["item"]["id"], "cell": r["item"]["cell"],
                        "backend": b, "archived": a["verification"],
                        "v1": o1["outcome"], "v2": o2["outcome"],
                        "v1_failed": [c["check"] for c in o1["checks"]
                                      if not c["ok"]],
                        "v2_failed": [c["check"] for c in o2["checks"]
                                      if not c["ok"]]})
            store.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def summarize(out, hand):
    res = {"answers": len(out),
           "v1_reproduces_archive": sum(o["v1"] == o["archived"]
                                        for o in out)}
    for ver in ("v1", "v2"):
        q = {}
        for b in BACKENDS + ("all",):
            sel = [o for o in out if b in ("all", o["backend"])]
            cor = [o for o in sel if hand[o["item"]][o["backend"]]["label"]
                   == "correct"]
            non = [o for o in sel if o not in cor]
            q[b] = {"noncorrect_flagged": "%d/%d" % (
                        sum(o[ver] in FLAGGED for o in non), len(non)),
                    "correct_flagged": "%d/%d" % (
                        sum(o[ver] in FLAGGED for o in cor), len(cor)),
                    "outcomes": dict(collections.Counter(o[ver]
                                                         for o in sel))}
        res[ver] = q
        res[ver + "_failed_checks"] = dict(collections.Counter(
            c for o in out for c in o[ver + "_failed"]))
    # by hand label and cell: which non-correct answers still pass in v2
    res["v2_noncorrect_passed"] = [
        {k: o[k] for k in ("item", "backend", "v2")} for o in out
        if hand[o["item"]][o["backend"]]["label"] != "correct"
        and o["v2"] not in FLAGGED]
    res["v2_correct_flagged"] = [
        {k: o[k] for k in ("item", "backend", "v2", "v2_failed")}
        for o in out if hand[o["item"]][o["backend"]]["label"] == "correct"
        and o["v2"] in FLAGGED]
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--stores", required=True)
    ap.add_argument("--hand", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    opener = gzip.open if a.results.endswith(".gz") else open
    rows = [json.loads(l) for l in opener(a.results, "rt")]
    hand = json.load(open(a.hand))["labels"]
    out = replay(rows, a.stores)
    res = summarize(out, hand)
    if a.out:
        json.dump({"summary": res, "answers": out}, open(a.out, "w"),
                  indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
