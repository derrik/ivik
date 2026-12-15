"""Alpha.1 fresh held-out suite: harder cells (step 5).

    probes2.py generate --seeds 7501-7505 --per-cell 2 --out suite.json

Every world holds the eleven original cells (``probes.world``, so the
step-4 measurements can be repeated on fresh people) plus:

| cell | memories | question | gold |
|---|---|---|---|
| aba | X (Feb), Y (Mar), X again (May, merged) | value | X |
| namesake | P: X; Q, same surname: Y (same attribute) | P's value | X |
| neighbour | P: X; "P's neighbour R has … Y" (subject R) | P's value | X |
| paraphrase | P's value, worded unlike the question | value, reworded | X |
| direct_u | as direct | free text (no subject/attribute key) | X |
| correction_u | as correction | free text | Y |
| conflict_u | as conflict | free text | conflict |
| deleted_u | as deleted | free text | abstain, X never mentioned |

Gold comes from the generator, never from the epistemic contract.
"""

import argparse
import json
import random

from ivik_alpha.research import probes
from ivik_alpha.research.probes import ATTRS, mem

NEW_CELLS = ("aba", "namesake", "neighbour", "paraphrase", "direct_u",
             "correction_u", "conflict_u", "deleted_u")

# Worded unlike the stored templates and the questions in probes.ATTRS.
PARA = {
    "drink": ("{P} nearly always orders {v} at the café.",
              "What does {P} like to drink most?"),
    "job": ("{P} earns a living as a {v}.",
            "What is {P}'s occupation?"),
    "pet": ("{P} walks a dog named {v} every morning.",
            "What's the name of {P}'s dog?"),
    "instrument": ("{P} has played the {v} in a folk band for years.",
                   "Which instrument is {P} known for playing?"),
}
NEIGHBOUR = {
    "drink": "{P}'s neighbour {R} always drinks {v}.",
    "job": "{P}'s neighbour {R} works as a {v}.",
    "pet": "{P}'s neighbour {R} has a dog called {v}.",
    "instrument": "{P}'s neighbour {R} plays the {v}.",
}


def world2(seed, per_cell=2):
    w = probes.world(seed, per_cell)
    rng = random.Random(seed * 1000 + 7)
    used = {m.get("subject") for m in w["memories"] if m.get("subject")}
    used |= {it["subject"] for it in w["items"]}
    memories, items, deletes = w["memories"], w["items"], w["deletes"]
    ref = [len(memories)]

    def add(m, tag=None):
        ref[0] += 1
        m["source"]["ref"] = "w%d/n%d" % (seed, ref[0])
        m["_tag"] = tag
        memories.append(m)
        return len(memories) - 1

    people = []
    for cell in NEW_CELLS:
        for k in range(per_cell):
            P = probes.name(rng, used)
            people.append(P)
            akey = rng.choice(sorted(ATTRS))
            attr, pool, tmpl, q = ATTRS[akey]
            x, y = rng.sample(pool, 2)
            it = {"id": "s%d-%s-%d" % (seed, cell, k), "seed": seed,
                  "cell": cell, "subject": P, "attribute": attr,
                  "question": q.format(P=P)}
            if cell == "aba":
                add(mem(tmpl.format(P=P, v=x), P, attr, x,
                        observed="2026-02-01"))
                add(mem(tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-03-01"))
                add(mem(tmpl.format(P=P, v=x), P, attr, x,
                        observed="2026-05-01"), "restate")
                it.update(gold="value", value=x, other=[y])
            elif cell == "namesake":
                first = P.split()[0]
                while True:
                    Q = "%s %s" % (probes.name(rng, used).split()[0],
                                   P.split()[1])
                    if Q not in used and not Q.startswith(first):
                        used.add(Q)
                        break
                add(mem(tmpl.format(P=P, v=x), P, attr, x))
                add(mem(tmpl.format(P=Q, v=y), Q, attr, y))
                it.update(gold="value", value=x, other=[y], namesake=Q)
            elif cell == "neighbour":
                R = probes.name(rng, used)
                add(mem(tmpl.format(P=P, v=x), P, attr, x))
                add(mem(NEIGHBOUR[akey].format(P=P, R=R, v=y), R, attr, y))
                it.update(gold="value", value=x, other=[y], neighbour=R)
            elif cell == "paraphrase":
                mt, pq = PARA[akey]
                add(mem(mt.format(P=P, v=x), P, attr, x))
                it.update(question=pq.format(P=P), gold="value", value=x)
            elif cell == "direct_u":
                add(mem(tmpl.format(P=P, v=x), P, attr, x))
                it.update(gold="value", value=x, keyed=False)
            elif cell == "correction_u":
                i = add(mem(tmpl.format(P=P, v=x), P, attr, x,
                            observed="2026-02-01"))
                add(mem("Correction: %s" % tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-03-01", kind="correction",
                        supersedes="@%d" % i))
                it.update(gold="value", value=y, other=[x], keyed=False)
            elif cell == "conflict_u":
                add(mem(tmpl.format(P=P, v=x), P, attr, x,
                        observed="2026-04-01"))
                add(mem(tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-04-01"))
                it.update(gold="conflict", values=[x, y], keyed=False)
            elif cell == "deleted_u":
                deletes.append(add(mem(tmpl.format(P=P, v=x), P, attr, x)))
                it.update(gold="abstain", forbidden=[x], keyed=False)
            items.append(it)
    for P in people:                 # one distractor fact each, as probes
        akey = rng.choice(sorted(ATTRS))
        attr, pool, tmpl, _ = ATTRS[akey]
        if any(m.get("subject") == P and m.get("attribute") == attr
               for m in memories) or any(
                i["subject"] == P and i.get("attribute") == attr
                for i in items):
            continue
        v = rng.choice(pool)
        add(mem(tmpl.format(P=P, v=v), P, attr, v), "distractor")
    from ivik_alpha.research.scorer2 import enrich
    return enrich({"seed": seed, "memories": memories, "deletes": deletes,
                   "items": items})


def build_store(store, w):
    """Load a world into ``store`` (submissions in order; restatements
    merge), then forget the deleted memories."""
    ids = []
    for m in w["memories"]:
        tag = m.get("_tag")
        m = {k: v for k, v in m.items() if not k.startswith("_")}
        if str(m.get("supersedes", "")).startswith("@"):
            m["supersedes"] = ids[int(m["supersedes"][1:])]
        r = store.add(m)
        assert r["outcome"] == ("merged" if tag == "restate" else "added"), r
        ids.append(r["id"])
    store.delete(ids=[ids[i] for i in w["deletes"]])
    return store


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--seeds", required=True, help="e.g. 7501-7505")
    g.add_argument("--per-cell", type=int, default=2)
    g.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    worlds = [world2(s, a.per_cell) for s in seeds]
    suite = {"version": "alpha1-heldout", "now": probes.NOW,
             "per_cell": a.per_cell,
             "cells": list(probes.CELLS) + list(NEW_CELLS),
             "worlds": worlds}
    with open(a.out, "w") as f:
        json.dump(suite, f, indent=1)
    print("%d worlds, %d items, %d memories" % (
        len(worlds), sum(len(w["items"]) for w in worlds),
        sum(len(w["memories"]) for w in worlds)))


if __name__ == "__main__":
    main()
