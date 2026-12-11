"""006.6 held-out analysis: the preregistered criteria, nothing else.

    analyze.py RUN_DIR

RUN_DIR holds:
- ``standard/evaluate.json`` and ``wide/evaluate.json``;
- ``replay-standard.json`` and ``replay-wide.json``;
- ``exclusions.json``;
- ``costbench.json``.

Criteria and verdict rules are defined in ``PREREGISTRATION.md``. Every
interval is a paired world-cluster bootstrap: 2000 replicates, seed
20261210, 95%. An interval that contains its threshold is reported as
INCONCLUSIVE, never as equivalence.
"""

import json
import os
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from ivik.evaluation.uncertainty import interval  # noqa: E402

SEED, REPS, MARGIN = 20261210, 2000, -0.05
ML, TEXT = "modular-learned", "text"
SECONDARY = ("modular-wide",)


def load(path):
    with open(path) as handle:
        return json.load(handle)


def rows_of(run, excluded, width):
    keep, dropped = [], []
    for r in run["questions"]:
        key = "%d|%d" % (width, r["seed"])
        (dropped if r["question_id"] in excluded.get(key, []) else
         keep).append(r)
    return keep, dropped


def right(r, arm):
    return int(r["arms"][arm]["answer"] == r["expected"])


def follow(r, arm):
    got = r["counterfactual"]["arms"].get(arm)
    return None if got is None else int(
        got["answer"] == r["counterfactual"]["expected"])


def original(r, arm):
    got = r["counterfactual"]["arms"].get(arm)
    return None if got is None else int(got["answer"] == r["expected"])


def paired(rows, score, arm, base):
    per = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        a, b = score(r, arm), score(r, base)
        if a is None or b is None:
            continue
        w = per[r["seed"]]
        w[0] += a
        w[1] += b
        w[2] += 1
    deltas = [(a - b) / n for a, b, n in (per[k] for k in sorted(per))]
    ci = interval(deltas, REPS, SEED)["ci95"]
    return sum(deltas) / len(deltas), ci[0], ci[1]


def rate(rows, score, arm):
    vals = [v for v in (score(r, arm) for r in rows) if v is not None]
    return sum(vals) / len(vals) if vals else None


def noninferior(est):
    mean, lo, hi = est
    if lo > MARGIN:
        return "PASS"
    if hi < MARGIN:
        return "FAIL"
    return "INCONCLUSIVE"


def fmt(est):
    return "%+.3f [%+.3f, %+.3f]" % est


def main():
    run_dir = sys.argv[1]
    S = load(os.path.join(run_dir, "standard", "evaluate.json"))
    W = load(os.path.join(run_dir, "wide", "evaluate.json"))
    ex = load(os.path.join(run_dir, "exclusions.json"))["excluded"]
    rS, xS = rows_of(S, ex, 0)
    rW, xW = rows_of(W, ex, W.get("width") or 24)
    cS = [r for r in rS if r["counterfactual"]]
    cW = [r for r in rW if r["counterfactual"]]
    out = {"n": {"standard": len(rS), "standard_excluded": len(xS),
                 "wide": len(rW), "wide_excluded": len(xW),
                 "cf_standard": len(cS), "cf_wide": len(cW)},
           "criteria": {}, "descriptive": {}}
    C = out["criteria"]

    def put(key, measure, value, verdict):
        C[key] = {"measure": measure, "value": value, "verdict": verdict}
        print("%-4s %-62s %-28s %s" % (key, measure, value, verdict))

    print("n: %s" % out["n"])
    # -- validity -------------------------------------------------------
    replays = {k: load(os.path.join(run_dir, "replay-%s.json" % k))
               for k in ("standard", "wide")}
    benches = load(os.path.join(run_dir, "costbench.json"))
    unchanged = [S.get("backbone_unchanged"), W.get("backbone_unchanged"),
                 benches.get("backbone_unchanged")] + \
        [r.get("backbone_unchanged") for r in replays.values()]
    digests = {S["parameter_sha256_start"], W["parameter_sha256_start"],
               benches["parameter_sha256"]} | \
        {r["parameter_sha256"] for r in replays.values()}
    put("V1", "backbone unchanged in all 5 runs, one digest",
        "%s, %d digest(s)" % (all(unchanged), len(digests)),
        "PASS" if all(x is True for x in unchanged) and len(digests) == 1
        else "FAIL")
    sym = [right(r, "symbolic") for r in rS + rW]
    put("V2", "symbolic control equals answer key (standard+wide)",
        "%d/%d" % (sum(sym), len(sym)),
        "PASS" if all(sym) else "FAIL")
    key_ok = all(r["summary"]["key_agrees"] == r["summary"]["sample"]
                 for r in replays.values())
    agree = {"%s:%s" % (k, a): v["agree_with_recorded"]
             for k, r in replays.items()
             for a, v in r["summary"]["arms"].items()}
    put("V3", "replay: keys agree; answers agree with record >= 0.90",
        "keys %s; min agree %.3f" % (key_ok, min(agree.values())),
        "PASS" if key_ok and min(agree.values()) >= 0.90 else "FAIL")
    pt = sum(r["arms"]["prefix"]["answer"] == r["arms"][TEXT]["answer"]
             for r in rS) / len(rS)
    put("V4", "prefix-cache answers agree with text (standard)",
        "%.3f" % pt, "PASS" if pt >= 0.95 else "FAIL")
    # -- primary --------------------------------------------------------
    h1 = paired(rS, right, ML, TEXT)
    put("H1", "accuracy, modular-learned - text (standard, 6 docs)",
        fmt(h1), noninferior(h1))
    h2 = paired(cS, follow, ML, TEXT)
    put("H2", "CF follow, modular-learned - text (standard)", fmt(h2),
        noninferior(h2))
    h3 = paired(rW, right, ML, TEXT)
    put("H3", "accuracy, modular-learned - text (wide, 24 docs)", fmt(h3),
        noninferior(h3))
    h4 = paired(cW, follow, ML, TEXT)
    put("H4", "CF follow, modular-learned - text (wide)", fmt(h4),
        noninferior(h4))
    h5 = paired(rS, right, ML, "modular")
    put("H5", "accuracy, modular-learned - modular untrained (standard)",
        fmt(h5), "PASS" if h5[1] > 0.30 else "FAIL")
    pri = {k: (rate(c, original, ML), rate(c, original, TEXT))
           for k, c in (("standard", cS), ("wide", cW))}
    ok6 = all(m <= t + 0.05 for m, t in pri.values())
    put("H6", "CF answered with unedited value: ML <= text + 0.05",
        "; ".join("%s %.3f vs %.3f" % (k, m, t) for k, (m, t) in
                  pri.items()), "PASS" if ok6 else "FAIL")
    # -- secondary compiler: same measures, no verdict weight ---------
    sec = {}
    for arm in SECONDARY:
        if arm not in S["arms"] or arm not in W["arms"]:
            continue
        sec[arm] = {
            "H1_accuracy_standard": fmt(paired(rS, right, arm, TEXT)),
            "H2_follow_standard": fmt(paired(cS, follow, arm, TEXT)),
            "H3_accuracy_wide": fmt(paired(rW, right, arm, TEXT)),
            "H4_follow_wide": fmt(paired(cW, follow, arm, TEXT)),
            "vs_primary_standard": fmt(paired(rS, right, arm, ML)),
            "vs_primary_wide": fmt(paired(rW, right, arm, ML))}
        for k, v in sec[arm].items():
            print("S-%s %-24s %s" % (arm, k, v))
    out["secondary"] = sec
    # -- efficiency -----------------------------------------------------
    ws = S["worlds"]

    def per_world(field, arm):
        return statistics.mean(w[field].get(arm, 0) for w in ws)

    bytes_ratio = per_world("artifact_bytes", ML) / \
        per_world("artifact_bytes", "prefix")
    compile_s = {arm: per_world("compile_s", arm) for arm in (ML, "prefix")}
    compile_ratio = compile_s[ML] / compile_s["prefix"]

    def ttft(run, rows, arm):
        return statistics.median(r["arms"][arm]["ttft_s"] for r in rows)
    t = {"standard": {a: ttft(S, rS, a) for a in (TEXT, "prefix", ML)},
         "wide": {a: ttft(W, rW, a) for a in (TEXT, ML) if a in W["arms"]}}
    put("E1", "stored bytes per world, modular-learned / prefix (std)",
        "%.3f" % bytes_ratio, "PASS" if bytes_ratio <= 0.5 else "FAIL")
    put("E2", "compile seconds per world, modular-learned / prefix (std)",
        "%.3f (%.2f vs %.2f s)" % (compile_ratio, compile_s[ML],
                                   compile_s["prefix"]),
        "PASS" if compile_ratio <= 0.5 else "FAIL")
    e3 = t["standard"][ML] / t["standard"]["prefix"]
    put("E3", "median TTFT, modular-learned / prefix hit (standard)",
        "%.2f (%.1f vs %.1f ms)" % (e3, 1e3 * t["standard"][ML],
                                     1e3 * t["standard"]["prefix"]),
        "PASS" if e3 <= 1.5 else "FAIL")
    # costbench at 24 documents: hit TTFT of modular-learned vs prefix
    cb = benches["sizes"].get("24", {}).get("arms", {})
    if ML in cb and "prefix" in cb and "error" not in cb[ML]:
        e4 = cb[ML]["hit_ttft_s"] / cb["prefix"]["hit_ttft_s"]
        put("E4", "costbench 24 docs: hit TTFT modular-learned / prefix",
            "%.2f" % e4, "PASS" if e4 <= 1.5 else "FAIL")
    else:
        put("E4", "costbench 24 docs: hit TTFT modular-learned / prefix",
            "missing", "FAIL")
    out["descriptive"]["ttft_median_s"] = t
    # -- descriptive ----------------------------------------------------
    D = out["descriptive"]
    for name, run, rows, cf in (("standard", S, rS, cS),
                                ("wide", W, rW, cW)):
        arms = [a for a in run["arms"] if a != "symbolic"]
        D[name] = {"accuracy": {a: rate(rows, right, a) for a in arms},
                   "cf_follow": {a: rate(cf, follow, a)
                                 for a in run["cf_arms"]},
                   "cf_original": {a: rate(cf, original, a)
                                   for a in run["cf_arms"]},
                   "contrasts_vs_text": {
                       a: fmt(paired(rows, right, a, TEXT))
                       for a in arms if a not in (TEXT, "none")},
                   "by_workload": {}}
        for wl in sorted({r["workload"] for r in rows}):
            sub = [r for r in rows if r["workload"] == wl]
            D[name]["by_workload"][wl] = {a: sum(right(r, a) for r in sub)
                                          for a in arms}
            D[name]["by_workload"][wl]["n"] = len(sub)
        D[name]["artifacts"] = {
            a: {"compiles_per_world": per_world_of(run, "compiles", a),
                "bytes_per_world": per_world_of(run, "artifact_bytes", a),
                "compile_s_per_world": per_world_of(run, "compile_s", a)}
            for a in sorted({k for w in run["worlds"]
                             for k in w["compiles"]})}
        D[name]["kv_len_mean"] = {
            a: statistics.mean(r["arms"][a]["kv_len"] for r in rows)
            for a in arms}
        print("\n%s accuracy %s" % (name, {a: round(v, 3) for a, v in
                                           D[name]["accuracy"].items()}))
        print("%s cf follow %s" % (name, {a: round(v, 3) for a, v in
                                          D[name]["cf_follow"].items()}))
        print("%s contrasts %s" % (name, D[name]["contrasts_vs_text"]))
    D["replay"] = {k: r["summary"] for k, r in replays.items()}
    D["costbench"] = {b: {a: v for a, v in row["arms"].items()}
                      for b, row in benches["sizes"].items()}
    D["stream"] = benches.get("stream")
    # -- verdicts -------------------------------------------------------
    valid = all(C[k]["verdict"] == "PASS" for k in ("V1", "V2", "V3",
                                                    "V4"))
    v = {}
    v["valid"] = valid
    v["matches_text"] = valid and all(
        C[k]["verdict"] == "PASS" for k in ("H1", "H2", "H6"))
    v["composes_beyond_training_width"] = v["matches_text"] and all(
        C[k]["verdict"] == "PASS" for k in ("H3", "H4"))
    v["efficiency_advantage_over_prefix_cache"] = \
        v["composes_beyond_training_width"] and all(
            C[k]["verdict"] == "PASS" for k in ("E1", "E2", "E3", "E4"))
    v["training_effect"] = valid and C["H5"]["verdict"] == "PASS"
    out["verdicts"] = v
    print("\nVERDICTS %s" % json.dumps(v))
    with open(os.path.join(run_dir, "analysis.json"), "w") as handle:
        json.dump(out, handle, indent=1)


def per_world_of(run, field, arm):
    return statistics.mean(w[field].get(arm, 0) for w in run["worlds"])


if __name__ == "__main__":
    main()
