"""Analysis of 005D measurements (world-level, paired over worlds).

Usage: python3 analyze.py RUN_DIR OUT_JSON [--primary 256] [--reps 5000]

RUN_DIR holds <study>/<candidate>.json.gz from measure.py. Standard library
only. The unit of resampling is the world (ivik.evaluation.uncertainty.
interval: paired percentile bootstrap, seed 20261202); questions are never
resampled. Within a world, metrics are question-macro over answerable
questions.

Factorial (per candidate, per budget, per world, then bootstrapped):
  question effect     = A - control
  document effect     = B - control
  combined effect     = C - control
  interaction         = C - A - B + control
Realism: B-delayed - B and C-delayed - C over questions answerable in both.
Candidate contrasts: first minus second in each condition and the
difference-in-differences (C - control)_first - (C - control)_second.
"""

import argparse
import collections
import glob
import gzip
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 4))
sys.path.insert(0, ROOT)
from ivik.evaluation.uncertainty import interval  # noqa: E402

FACTORIAL = ("control", "A", "B", "C")
CONDITIONS = ("control", "A", "B", "C", "B-delayed", "C-delayed", "v4",
              "B-lex", "C-lex", "B-full", "C-full")
# S3 mechanism decomposition (diagnostic projections): name -> (minuend, subtrahend)
MECHANISM = {"B:entity_recognition": ("B", "B-lex"),
             "B:relation_extraction": ("B-lex", "B-full"),
             "B:residual": ("B-full", "control"),
             "C:entity_recognition": ("C", "C-lex"),
             "C:relation_extraction": ("C-lex", "C-full"),
             "C:residual": ("C-full", "A")}
CLASSES = ("success", "infeasible", "retrieval", "traversal", "budget", "selection")


def load(run_dir):
    data = collections.defaultdict(dict)  # candidate -> study -> payload
    for path in sorted(glob.glob(os.path.join(run_dir, "*", "*.json.gz"))):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
        found = data[payload["candidate"]].get(payload["study"])
        if found is None:
            data[payload["candidate"]][payload["study"]] = payload
        else:  # oracle projections are archived in a second file
            found["records"].extend(payload["records"])
            found["resources"].update(payload["resources"])
    return data


def rate(values):
    return sum(values) / len(values) if values else None


def world_metrics(payload, budgets, depths):
    """condition -> metric name -> value for one (candidate, world)."""
    by_cond = collections.defaultdict(list)
    for rec in payload["records"]:
        by_cond[rec["condition"]].append(rec)
    out = {}
    for cond, recs in by_cond.items():
        ans = [r for r in recs if r["answerable"]]
        multi = [r for r in ans if r["hops"] and r["hops"] >= 2]
        m = {"n": len(ans), "n_multihop": len(multi), "n_all": len(recs)}
        for b in budgets:
            key = str(b)
            m["recall@T%s" % key] = rate([r["budgets"][key]["cov"] == "complete" for r in ans])
            m["multihop@T%s" % key] = rate([r["budgets"][key]["cov"] == "complete" for r in multi])
            m["oracle@T%s" % key] = rate([r["oracle"] is not None and r["oracle"][0] <= b for r in ans])
            m["tokens@T%s" % key] = rate([r["budgets"][key]["tokens"] for r in recs])
            m["lines@T%s" % key] = rate([r["budgets"][key]["n"] for r in recs])
            for cls in CLASSES:
                m["%s@T%s" % (cls, key)] = rate([r["budgets"][key]["class"] == cls for r in ans])
        for k in depths:
            key = str(k)
            m["recall@d%s" % key] = rate([r["depths"][key]["cov"] == "complete" for r in ans])
            m["multihop@d%s" % key] = rate([r["depths"][key]["cov"] == "complete" for r in multi])
            m["tokens@d%s" % key] = rate([r["depths"][key]["tokens"] for r in recs])
        m["reach"] = rate([r["reach"] == "complete" for r in ans])
        m["latency_ms_mean"] = rate([r["latency_ms"] for r in recs])
        out[cond] = m
        # per-category (v4 and V3 categories alike)
        cats = collections.defaultdict(list)
        for r in ans:
            cats[r["category"]].append(r)
        for cat, rs in cats.items():
            for b in budgets:
                m["cat:%s@T%s" % (cat, b)] = rate([r["budgets"][str(b)]["cov"] == "complete" for r in rs])
                m["catoracle:%s@T%s" % (cat, b)] = rate([r["oracle"] is not None and r["oracle"][0] <= b for r in rs])
            m["catn:%s" % cat] = len(rs)
    # realism: matched vs delayed on questions answerable in both
    for matched, delayed in (("B", "B-delayed"), ("C", "C-delayed")):
        mrec = {r["id"]: r for r in by_cond[matched] if r["answerable"]}
        drec = {r["id"]: r for r in by_cond[delayed] if r["answerable"]}
        both = sorted(set(mrec) & set(drec))
        rm = out.setdefault("realism:%s" % delayed, {"n_both": len(both),
                                                     "n_lost": len(set(mrec) - set(drec))})
        for b in budgets:
            key = str(b)
            rm["matched@T%s" % key] = rate([mrec[i]["budgets"][key]["cov"] == "complete" for i in both])
            rm["delayed@T%s" % key] = rate([drec[i]["budgets"][key]["cov"] == "complete" for i in both])
    out["_resources"] = payload["resources"]
    return out


def boot(values, reps):
    values = [v for v in values if v is not None]
    res = interval(values, reps) if values else {"estimate": None, "ci95": None, "worlds": 0}
    return {"estimate": res["estimate"], "ci95": res["ci95"], "worlds": res["worlds"]}


def analyze(run_dir, budgets=(64, 128, 256, 512, 1024, 2048), depths=(1, 3, 5, 8, 16),
            reps=5000):
    data = load(run_dir)
    candidates = sorted(data)
    studies = sorted({s for c in data.values() for s in c})
    metrics = {c: {s: world_metrics(data[c][s], budgets, depths) for s in data[c]}
               for c in candidates}
    report = {"run_dir": run_dir, "candidates": candidates, "worlds": studies,
              "budgets": list(budgets), "depths": list(depths),
              "method": "paired world-cluster percentile bootstrap (ivik.evaluation."
                        "uncertainty.interval, seed 20261202); question-macro within world",
              "replicates": reps, "summary": {}, "factorial": {}, "realism": {},
              "contrasts": {}, "resources": {}}
    keys = ["recall@T%d" % b for b in budgets] + ["multihop@T%d" % b for b in budgets] \
        + ["oracle@T%d" % b for b in budgets] + ["tokens@T%d" % b for b in budgets] \
        + ["recall@d%d" % k for k in depths] + ["multihop@d%d" % k for k in depths] \
        + ["tokens@d%d" % k for k in depths] + ["reach", "latency_ms_mean"] \
        + ["%s@T%d" % (cls, b) for cls in CLASSES for b in budgets]
    for cand in candidates:
        per = metrics[cand]
        summ = {}
        for cond in CONDITIONS:
            row = {}
            for key in keys:
                row[key] = boot([per[s][cond].get(key) for s in per if cond in per[s]], reps)
            cat_keys = sorted({k for s in per if cond in per[s] for k in per[s][cond]
                               if k.startswith(("cat:", "catoracle:"))})
            for key in cat_keys:
                row[key] = boot([per[s][cond].get(key) for s in per], reps)
            row["n_answerable"] = sum(per[s][cond]["n"] for s in per if cond in per[s])
            row["n_multihop"] = sum(per[s][cond]["n_multihop"] for s in per if cond in per[s])
            summ[cond] = row
        report["summary"][cand] = summ
        fact = {}
        for metric in ["recall@T%d" % b for b in budgets] + ["multihop@T%d" % b for b in budgets] \
                + ["recall@d%d" % k for k in depths]:
            vals = {cond: [per[s][cond][metric] for s in sorted(per)] for cond in FACTORIAL}

            def diff(f):
                out = []
                for i in range(len(vals["control"])):
                    xs = [vals[c][i] for c in FACTORIAL]
                    out.append(None if None in xs else f(*xs))
                return out
            fact[metric] = {
                "question": boot(diff(lambda c, a, b, cc: a - c), reps),
                "document": boot(diff(lambda c, a, b, cc: b - c), reps),
                "combined": boot(diff(lambda c, a, b, cc: cc - c), reps),
                "interaction": boot(diff(lambda c, a, b, cc: cc - a - b + c), reps)}
        report["factorial"][cand] = fact
        real = {}
        for delayed in ("B-delayed", "C-delayed"):
            r = {}
            for b in budgets:
                diffs = []
                for s in sorted(per):
                    rm = per[s]["realism:%s" % delayed]
                    m, d = rm["matched@T%d" % b], rm["delayed@T%d" % b]
                    diffs.append(None if m is None or d is None else d - m)
                r["delayed_minus_matched@T%d" % b] = boot(diffs, reps)
            r["questions_lost"] = sum(per[s]["realism:%s" % delayed]["n_lost"] for s in per)
            r["questions_both"] = sum(per[s]["realism:%s" % delayed]["n_both"] for s in per)
            real[delayed] = r
        report["realism"][cand] = real
        mech = {}
        for metric in ("recall@T256", "multihop@T256", "recall@T1024"):
            mech[metric] = {}
            for label, (first, second) in MECHANISM.items():
                diffs = []
                for s in sorted(per):
                    if first in per[s] and second in per[s]:
                        a, b = per[s][first].get(metric), per[s][second].get(metric)
                        diffs.append(None if a is None or b is None else a - b)
                mech[metric][label] = boot(diffs, reps)
        report.setdefault("mechanism", {})[cand] = mech
        res = collections.defaultdict(list)
        for s in per:
            for kind, rr in per[s]["_resources"].items():
                for k, v in rr.items():
                    if v is not None:
                        res["%s:%s" % (kind, k)].append(v)
        report["resources"][cand] = {k: {"mean": sum(v) / len(v), "max": max(v)}
                                     for k, v in sorted(res.items())}
    report["_per_world"] = metrics
    return report


def contrast(report, first, second, metric, reps=5000):
    """Paired over worlds: first - second per condition and DiD vs control."""
    per = report["_per_world"]
    worlds = sorted(set(per[first]) & set(per[second]))
    out = {}
    for cond in CONDITIONS:
        if not all(cond in per[first][s] and cond in per[second][s] for s in worlds):
            continue
        out[cond] = boot([per[first][s][cond][metric] - per[second][s][cond][metric]
                          if None not in (per[first][s][cond][metric], per[second][s][cond][metric])
                          else None for s in worlds], reps)
    for cond in ("A", "B", "C"):
        out["did_%s_vs_control" % cond] = boot([
            (per[first][s][cond][metric] - per[first][s]["control"][metric])
            - (per[second][s][cond][metric] - per[second][s]["control"][metric])
            for s in worlds], reps)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir")
    parser.add_argument("out")
    parser.add_argument("--reps", type=int, default=5000)
    parser.add_argument("--contrasts", default="",
                        help="semicolon-separated first,second pairs")
    parser.add_argument("--metric", default="recall@T256")
    args = parser.parse_args()
    report = analyze(args.run_dir, reps=args.reps)
    for pair in filter(None, args.contrasts.split(";")):
        first, second = pair.split(",")
        report["contrasts"]["%s - %s" % (first, second)] = {
            args.metric: contrast(report, first, second, args.metric, args.reps)}
    with open(args.out, "w") as handle:
        json.dump(report, handle, indent=1, sort_keys=True)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
