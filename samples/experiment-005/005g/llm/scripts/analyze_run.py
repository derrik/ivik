#!/usr/bin/env python3
"""Exploratory analyses of a finished 005G.2 run (declared in the
preregistration as exploratory; nothing here is confirmatory).

Writes OUT_DIR/analysis-<run>.json and prints Markdown tables:
  - per-category strict accuracy per arm;
  - accuracy by evidence class (interpretable / factual only / not factual);
  - lenient - strict gap per arm;
  - canonical-name drift: learned entities whose store name is a gold
    alias rather than the gold name, and the questions affected;
  - extraction recall with symmetric predicates scored order-insensitively;
  - extraction misses and false claims by predicate (local-llm);
  - descriptive paired contrasts with world-cluster intervals.

Usage: analyze_run.py IVIK_HOME RUN_ID OUT_DIR [EXTRACTOR, default local-llm]
"""

import collections
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__),
                                                *[".."] * 5)))

SYMMETRIC = ("trades_with", "diplomatic_relation")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main(home, run_id, out_dir, extractor="local-llm"):
    from ivik.acquisition.study import bootstrap
    from ivik.knowledge.evaluate import (_match, _match_all, gold_units,
                                         compared_predicate, load_annotations)
    from ivik.knowledge.grammar import key
    run = os.path.join(home, "acquisition", run_id)
    config = load(os.path.join(run, "config.json"))
    arms = config["arms"]
    results = {s: load(os.path.join(run, "worlds", str(s), "result.json"))
               for s in config["seeds"]}
    out = {"run": run_id, "categories": {}, "evidence": {}, "lenient_gap": {},
           "drift": [], "symmetric": {}, "predicates": {}, "contrasts": []}
    # Per-category accuracy and evidence classes.
    for arm in arms:
        cats = collections.defaultdict(lambda: [0, 0])
        ev = collections.defaultdict(lambda: [0, 0])
        strict = lenient = n = 0
        for r in results.values():
            for row in r["arms"][arm]["rows"]:
                cats[row["category"]][0] += 1
                cats[row["category"]][1] += row["strict"]
                if row["answerable"]:
                    n += 1
                    strict += row["strict"]
                    lenient += row["lenient"]
                    cls = ("interpretable" if row["interpretable"] else
                           "factual_only" if row["factual"] else "not_factual")
                    ev[cls][0] += 1
                    ev[cls][1] += row["strict"]
        out["categories"][arm] = {c: v for c, v in sorted(cats.items())}
        out["evidence"][arm] = dict(ev)
        out["lenient_gap"][arm] = (lenient - strict) / n if n else None
    # Canonical-name drift and symmetric-predicate recall (local-llm).
    sym = {"matched": 0, "matched_symmetric": 0, "gold": 0}
    misses, false = collections.Counter(), collections.Counter()
    for seed in config["seeds"]:
        world = os.path.join(run, "worlds", str(seed))
        store_path = os.path.join(world, "store-" + extractor, "knowledge.json")
        if not os.path.isfile(store_path):
            continue
        store = load(store_path)
        gold_dir = os.path.join(world, "study", "private", "annotations-delayed")
        entities, _claims, _ev = load_annotations(gold_dir)
        canonical = {}
        for e in entities:
            for name in [e["name"]] + list(e.get("aliases", [])):
                canonical[key(name)] = e["name"]
        drifted = [e["name"] for e in store["entities"]
                   if key(e["name"]) in canonical
                   and canonical[key(e["name"])] != e["name"]]
        out["drift"].append({"world": seed, "drifted_entities": drifted,
                             "store_entities": len(store["entities"])})
        units = gold_units(gold_dir)
        pairs = _match_all(store["claims"], units)
        used = {id(u) for _c, u in pairs}
        matched_claims = {c["id"] for c, _u in pairs}
        extra = 0
        # Re-try unmatched claims with subject/object swapped for symmetric
        # predicates.
        for claim in store["claims"]:
            if claim["id"] in matched_claims or claim["predicate"] not in SYMMETRIC:
                continue
            swapped = dict(claim, subject=claim["object"], object=claim["subject"])
            for unit in units:
                if id(unit) not in used and _match(swapped, unit):
                    used.add(id(unit))
                    matched_claims.add(claim["id"])
                    extra += 1
                    break
        sym["matched"] += len(pairs)
        sym["matched_symmetric"] += len(pairs) + extra
        sym["gold"] += len(units)
        for unit in units:
            if id(unit) not in used:
                misses[compared_predicate(unit["predicate"])] += 1
        for claim in store["claims"]:
            if claim["id"] not in matched_claims:
                false[claim["predicate"]] += 1
    out["symmetric"] = dict(sym, recall=sym["matched"] / sym["gold"] if sym["gold"] else None,
                            recall_symmetric=(sym["matched_symmetric"] / sym["gold"]
                                              if sym["gold"] else None))
    out["predicates"] = {"misses": dict(misses.most_common()),
                         "false": dict(false.most_common())}
    # Descriptive paired contrasts (exploratory).
    pairs = [("strict", "connected-frontier", "normalized-frontier"),
             ("lenient", "connected-local-llm", "raw-bm25"),
             ("lenient", "connected-local-llm", "raw-bge"),
             ("lenient", "connected-local-llm", "connected-oracle"),
             ("strict", "raw-bge", "raw-bm25"),
             ("strict", "normalized-local-llm", "raw-bm25"),
             ("strict", "oracle-evidence", "connected-oracle"),
             ("factual", "connected-local-llm", "raw-bge")]
    for metric, first, second in pairs:
        if first not in arms or second not in arms:
            continue
        per_world = []
        for r in results.values():
            a, b = r["arms"][first]["rows"], r["arms"][second]["rows"]
            d = [(x[metric] or 0) - (y[metric] or 0) for x, y in zip(a, b)
                 if x["answerable"]]
            per_world.append((sum(d), len(d)))
        est, lo, hi = bootstrap(per_world, 5000)
        out["contrasts"].append({"metric": metric, "first": first,
                                 "second": second, "delta": est,
                                 "ci95": [lo, hi]})
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "analysis-%s.json" % run_id), "w") as h:
        json.dump(out, h, indent=2, ensure_ascii=False)
    print("## Exploratory contrasts")
    for c in out["contrasts"]:
        print("- %s %s - %s: %+.3f [%+.3f, %+.3f]" % (
            c["metric"], c["first"], c["second"], c["delta"], *c["ci95"]))
    print("\n## Evidence classes (n, correct)")
    for arm, v in out["evidence"].items():
        print("- %s %s" % (arm, json.dumps(v)))
    print("\n## Lenient - strict")
    for arm, v in out["lenient_gap"].items():
        print("- %s %+.3f" % (arm, v))
    print("\n## Drift", json.dumps([d for d in out["drift"] if d["drifted_entities"]],
                                   ensure_ascii=False))
    print("\n## Symmetric", json.dumps(out["symmetric"]))
    print("\n## Predicates", json.dumps(out["predicates"]))
    cats = sorted({c for v in out["categories"].values() for c in v})
    print("\n## Categories (strict correct / n)")
    print("| arm | " + " | ".join(cats) + " |")
    for arm, v in out["categories"].items():
        print("| %s | %s |" % (arm, " | ".join(
            "%d/%d" % (v[c][1], v[c][0]) if c in v else "-" for c in cats)))


if __name__ == "__main__":
    main(*sys.argv[1:5])
