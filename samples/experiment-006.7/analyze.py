"""006.7 held-out analysis: the preregistered criteria, nothing else.

    analyze.py RUN_DIR

RUN_DIR holds:

| File | Contents |
|---|---|
| ``meta.json`` | ``{"selected": ARM, "reference": ARM or null}`` |
| ``w6/``, ``w24/``, ``w48/evaluate.json`` | evaluation at each width |
| ``replay-w6.json``, ``replay-w24.json``, ``replay-w48.json`` | independent replays |
| ``exclusions.json``, ``leakage.txt`` | the leakage audit |
| ``reuse.json`` | ``reuse.py`` on the held-out IVIK traces with the held-out cost model, ``--copy paged`` |
| ``realrun.json`` | real-run validation of the simulator, ``--copy hf`` |

Criteria and verdict rules are defined in ``PREREGISTRATION.md``.

Every interval is a paired world-cluster bootstrap: 2000 replicates,
seed 20261210, 95%. A non-inferiority interval that contains the
−0.05 margin is INCONCLUSIVE, never equivalence.
"""

import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from ivik.evaluation.uncertainty import interval  # noqa: E402

SEED, REPS, MARGIN = 20261210, 2000, -0.05
TEXT = "text"
WIDTHS = (6, 24, 48)
CONTROLS = ("text", "exact", "radix", "radix-canon-name", "radix-canon-pop")
RATIO, SHARE = 0.8, 0.75           # efficiency thresholds
REPLAY_MIN, SIM_TOL = 0.95, 0.15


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
    cf = r["counterfactual"]
    if not cf or arm not in cf["arms"]:
        return None
    return int(cf["arms"][arm]["answer"] == cf["expected"])


def original(r, arm):
    cf = r["counterfactual"]
    if not cf or arm not in cf["arms"]:
        return None
    return int(cf["arms"][arm]["answer"] == r["expected"])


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


def primary_scenarios(rows):
    """IVIK retrieval streams with repeats and revisions: 2 retrievers x
    3 widths x 2 modes."""
    out = defaultdict(dict)
    for r in rows:
        sc = r["scenario"]
        if (sc["stream"] != "ivik" or sc.get("repeat") != 0.3
                or sc.get("revise") != 0.05 or "total_s" not in r):
            continue
        key = (sc["retriever"], sc["width"], sc["mode"], r["capacity"])
        out[key][r["arm"]] = r
    return out


def efficiency(reuse_rows):
    prim = primary_scenarios(reuse_rows)
    text = {k[:3]: v["text"] for k, v in prim.items() if "text" in v}
    # A host tier is optional: at "gpu4+host32" every arm (modular
    # included) is charged the better of using and not using it, since
    # demotion costs can make an unused host tier a net loss.
    for key in list(prim):
        if key[3] == "gpu4+host32":
            base = prim.get(key[:3] + ("gpu4",), {})
            for arm, r in list(prim[key].items()):
                if arm in base and base[arm]["total_s"] < r["total_s"]:
                    prim[key][arm] = base[arm]
    table, res = [], {}
    for key in sorted(prim):
        arms = dict(prim[key])
        arms.setdefault("text", text.get(key[:3]))
        if "modular" not in arms or any(arms.get(c) is None
                                        for c in CONTROLS):
            continue
        best = min(CONTROLS, key=lambda c: arms[c]["total_s"])
        ratio = arms["modular"]["total_s"] / arms[best]["total_s"]
        p95 = arms["modular"]["p95_ms"] <= arms[best]["p95_ms"]
        table.append({"retriever": key[0], "width": key[1], "mode": key[2],
                      "capacity": key[3], "best_control": best,
                      "ratio": ratio, "p95_ok": p95,
                      "modular_s": arms["modular"]["total_s"],
                      "best_s": arms[best]["total_s"]})
    for cap in ("gpu4", "gpu4+host32"):
        sub = [t for t in table if t["capacity"] == cap]
        res[cap] = {"n": len(sub),
                    "ratio_ok": sum(t["ratio"] <= RATIO for t in sub),
                    "p95_ok": sum(t["p95_ok"] for t in sub)}
        for w in WIDTHS:
            sw = [t for t in sub if t["width"] == w]
            res[cap]["w%d" % w] = {
                "n": len(sw), "ratio_ok": sum(t["ratio"] <= RATIO
                                              for t in sw),
                "p95_ok": sum(t["p95_ok"] for t in sw)}
    return table, res


def main():
    run_dir = sys.argv[1]
    meta = load(os.path.join(run_dir, "meta.json"))
    S, REF = meta["selected"], meta.get("reference")
    ex = load(os.path.join(run_dir, "exclusions.json"))["excluded"]
    runs = {w: load(os.path.join(run_dir, "w%d" % w, "evaluate.json"))
            for w in WIDTHS}
    crit, lines = {}, []

    def emit(cid, text, value, outcome):
        crit[cid] = {"text": text, "value": value, "outcome": outcome}
        lines.append("%-4s %-60s %-34s %s" % (cid, text, value, outcome))

    rows, n = {}, {}
    for w in WIDTHS:
        rows[w], dropped = rows_of(runs[w], ex, w)
        n["w%d" % w] = len(rows[w])
        n["w%d_excluded" % w] = len(dropped)

    # -- validity -----------------------------------------------------------
    digests = {r.get("parameter_sha256_start") for r in runs.values()} | \
        {r.get("parameter_sha256_end") for r in runs.values()}
    unchanged = all(r.get("backbone_unchanged") for r in runs.values())
    reps = {w: load(os.path.join(run_dir, "replay-w%d.json" % w))
            for w in WIDTHS}
    rr = load(os.path.join(run_dir, "realrun.json"))
    unchanged &= all(x.get("backbone_unchanged") for x in reps.values())
    unchanged &= bool(rr.get("backbone_unchanged"))
    digests |= {x.get("parameter_sha256") for x in reps.values()}
    digests.add(rr.get("parameter_sha256"))
    emit("V1", "backbone unchanged in every run, one digest",
         "%s, %d digest(s)" % (unchanged, len(digests)),
         "PASS" if unchanged and len(digests) == 1 else "FAIL")
    sym = [r["arms"]["symbolic"]["answer"] == r["expected"]
           for w in WIDTHS for r in runs[w]["questions"]]
    emit("V2", "symbolic control equals answer key, all widths",
         "%d/%d" % (sum(sym), len(sym)), "PASS" if all(sym) else "FAIL")
    keys_ok = all(x["summary"]["key_agrees"] == x["summary"]["sample"]
                  for x in reps.values())
    agree = {"w%d/%s" % (w, a): v["agree_with_recorded"]
             for w, x in reps.items()
             for a, v in x["summary"]["arms"].items()}
    emit("V3", "replay: keys agree; answers agree with record >= %.2f"
         % REPLAY_MIN, "keys %s; min agree %.3f" % (keys_ok,
                                                    min(agree.values())),
         "PASS" if keys_ok and min(agree.values()) >= REPLAY_MIN
         else "FAIL")
    sim = {x["arm"]: x["ratio_sim_over_real"] for x in rr["rows"]}
    worst = max(abs(v - 1) for v in sim.values())
    emit("V4", "simulator vs real run, every arm within +-%d%%"
         % (100 * SIM_TOL), "max |sim/real-1| %.3f" % worst,
         "PASS" if worst <= SIM_TOL else "FAIL")
    with open(os.path.join(run_dir, "leakage.txt")) as handle:
        leak = "LEAKAGE PASS" in handle.read()
    emit("V5", "leakage audit", "PASS" if leak else "FAIL",
         "PASS" if leak else "FAIL")
    valid = all(crit[c]["outcome"] == "PASS"
                for c in ("V1", "V2", "V3", "V4", "V5"))

    # -- reliability -------------------------------------------------------
    rel, contr = {}, {}
    for i, w in enumerate(WIDTHS):
        a = paired(rows[w], right, S, TEXT)
        cf = [r for r in rows[w] if r["counterfactual"]]
        f = paired(cf, follow, S, TEXT)
        stale_s, stale_t = rate(cf, original, S), rate(cf, original, TEXT)
        emit("R%d" % (2 * i + 1), "accuracy, %s - text, %d docs" % (S, w),
             fmt(a), noninferior(a))
        emit("R%d" % (2 * i + 2), "CF follow, %s - text, %d docs" % (S, w),
             fmt(f), noninferior(f))
        stale_ok = stale_s <= stale_t + 0.05
        emit("R%d" % (7 + i), "CF unedited answer: %s <= text + 0.05, %d docs"
             % (S, w), "%.3f vs %.3f" % (stale_s, stale_t),
             "PASS" if stale_ok else "FAIL")
        rel[w] = (noninferior(a) == "PASS" and noninferior(f) == "PASS"
                  and stale_ok)
        contr[w] = {"accuracy": a, "follow": f}

    # -- efficiency --------------------------------------------------------
    reuse_rows = load(os.path.join(run_dir, "reuse.json"))["rows"]
    table, eff = efficiency(reuse_rows)
    need = lambda k: k >= SHARE * 12 - 1e-9          # noqa: E731
    g4, gh = eff["gpu4"], eff["gpu4+host32"]
    emit("E1", "modular <= %.1fx best control, GPU 4 GB (of 12)" % RATIO,
         "%d/%d" % (g4["ratio_ok"], g4["n"]),
         "PASS" if g4["n"] == 12 and need(g4["ratio_ok"]) else "FAIL")
    emit("E2", "modular <= %.1fx best control, GPU 4 + host 32 GB" % RATIO,
         "%d/%d" % (gh["ratio_ok"], gh["n"]),
         "PASS" if gh["n"] == 12 and need(gh["ratio_ok"]) else "FAIL")
    emit("E3", "modular p95 <= best control's p95, GPU 4 GB",
         "%d/%d" % (g4["p95_ok"], g4["n"]),
         "PASS" if g4["n"] == 12 and need(g4["p95_ok"]) else "FAIL")
    eff_w = {w: all(eff[c]["w%d" % w]["ratio_ok"] >= 3 for c in eff)
             and eff["gpu4"]["w%d" % w]["p95_ok"] >= 3 for w in WIDTHS}

    # -- verdict -----------------------------------------------------------
    eff_all = all(crit[c]["outcome"] == "PASS" for c in ("E1", "E2", "E3"))
    verdict = {"valid": valid, "reliable": {w: rel[w] for w in WIDTHS},
               "efficient": {w: eff_w[w] for w in WIDTHS},
               "efficient_overall": eff_all}
    if not valid:
        decision = "invalid run: no verdict"
    elif all(rel.values()) and eff_all:
        decision = "integrate: general (bundles up to 48 documents)"
    else:
        bound = 0
        for w in WIDTHS[:2]:
            if all(rel[v] and eff_w[v] for v in WIDTHS if v <= w):
                bound = w
        decision = ("integrate: bounded to bundles of <= %d documents"
                    % bound if bound else "integration not justified")
    verdict["decision"] = decision

    # -- descriptive -------------------------------------------------------
    desc = {"n": n}
    for w in WIDTHS:
        arms = [a for a in runs[w]["arms"] if a != "symbolic"]
        desc["w%d_accuracy" % w] = {a: rate(rows[w], right, a)
                                    for a in arms}
        cf = [r for r in rows[w] if r["counterfactual"]]
        desc["w%d_follow" % w] = {a: rate(cf, follow, a)
                                  for a in runs[w]["cf_arms"]}
        if REF:
            desc["w%d_reference_vs_text" % w] = fmt(paired(rows[w], right,
                                                           REF, TEXT))
            desc["w%d_selected_vs_reference" % w] = fmt(
                paired(rows[w], right, S, REF))
        # Sensitivity: including the excluded questions.
        allrows = runs[w]["questions"]
        if n["w%d_excluded" % w]:
            desc["w%d_sensitivity_accuracy" % w] = fmt(
                paired(allrows, right, S, TEXT))
    out = {"criteria": crit, "verdict": verdict, "efficiency_table": table,
           "efficiency_counts": eff, "contrasts": {
               str(w): {k: list(v) for k, v in c.items()}
               for w, c in contr.items()},
           "sim_over_real": sim, "replay_agreement": agree,
           "descriptive": desc}
    with open(os.path.join(run_dir, "analysis.json"), "w") as handle:
        json.dump(out, handle, indent=1)
    print("n: %s" % n)
    for line in lines:
        print(line)
    print()
    for t in table:
        print("EFF %-11s w%-2d %-11s %-11s best=%-16s ratio=%.3f p95_ok=%s"
              % (t["retriever"], t["width"], t["mode"], t["capacity"],
                 t["best_control"], t["ratio"], t["p95_ok"]))
    print()
    for k, v in desc.items():
        print(k, v)
    print()
    print("VERDICT " + json.dumps(verdict))


if __name__ == "__main__":
    main()
