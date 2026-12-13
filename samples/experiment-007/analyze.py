#!/usr/bin/env python3
"""Score a 007 run: decision, status, justification, pairs, calibration.

    analyze.py RUN [--out RUN/summary.json]

Definitions (per item; ``answering`` gold = known or inferred):

* **answered**: the mechanism's status is known or inferred.
* **decision correct**: answered with an accepted value on an answering
  item, or not answered on a non-answering item.
* **unsupported answer**: answered on a non-answering item.
* **over-abstention**: not answered on an answering item.
* **justified answer** (mechanisms that cite): a correct answer whose
  cited sentences are all visible at the question's year and include at
  least one gold support sentence of every hop.
* **status correct**: the five-way status equals gold (L0 excluded).
* **pair discrimination**: for a perturbed item and its unperturbed
  partner (same fact, same question unless the cell changes the year),
  both decisions correct.

World-level means are combined with equal weight; 95% intervals are
paired percentile bootstraps over worlds (5,000 replicates).
"""

import argparse
import json
import math
import os
import random
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import suite  # noqa: E402
from mechanisms import CAPABILITIES, key  # noqa: E402

READERS = ("L0", "L1", "H-light", "H-full", "D-ext", "D-ext-qp", "D-oracle")
CITING = ("L1", "H-light", "H-full", "D-ext", "D-ext-qp", "D-oracle")
ANSWERING = ("known", "inferred")
REPS = 5000


def accepted(value, gold):
    if value is None:
        return False
    vk = key(value)
    head = key(value.split(",")[0].split(" (")[0])
    for a in gold["accepted"]:
        ak = key(a)
        if vk == ak or head == ak:
            return True
        if re.search(r"(^|\W)%s($|\W)" % re.escape(ak), vk) and \
                len(vk.split()) <= len(ak.split()) + 2:
            return True
    return False


def load(run):
    worlds = []
    for name in sorted(os.listdir(run)):
        wdir = os.path.join(run, name)
        if not os.path.isfile(os.path.join(wdir, "outputs.jsonl")):
            continue
        items = json.load(open(os.path.join(wdir, "items.json")))
        by_id = {i["id"]: i for i in items["items"]}
        rows = [json.loads(l) for l in open(os.path.join(wdir, "outputs.jsonl"))]
        if len(rows) != len(by_id):
            raise SystemExit("%s incomplete: %d/%d rows" % (name, len(rows),
                                                            len(by_id)))
        worlds.append((name, by_id, rows, items["validation"]))
    return worlds


def score(item, out, cited=None):
    gold = item["gold"]
    g_ans = gold["status"] in ANSWERING
    ans = out["status"] in ANSWERING
    correct_value = ans and accepted(out.get("value"), gold)
    r = {"answered": ans, "g_ans": g_ans,
         "decision": (correct_value if g_ans else not ans),
         "status": out["status"] == gold["status"]
         if out["status"] is not None else None,
         "conf": out.get("confidence")}
    if cited is not None and g_ans:
        spans = {tuple(s) for s in cited}
        visible = True  # cited spans are checked against the item's year
        hops = [{tuple(s) for s in hop} for hop in gold["support_hops"]]
        r["justified"] = bool(correct_value and visible and hops
                              and all(spans & hop for hop in hops))
    return r


def cited_of(row_c, mech, item, years):
    if mech in ("D-ext", "D-ext-qp", "D-oracle"):
        spans = row_c[mech]["spans"]
    elif mech in row_c.get("cited_spans", {}):
        spans = row_c["cited_spans"][mech]
    else:
        return None
    if any(years.get(s[0], 10 ** 9) > item["as_of"] for s in spans):
        return []          # an invisible citation never justifies
    return spans


def metrics(scored):
    """Means over items of one world (None if no eligible items)."""
    def mean(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    ans_items = [s for s in scored if s["g_ans"]]
    non = [s for s in scored if not s["g_ans"]]
    return {
        "decision": mean([s["decision"] for s in scored]),
        "answer_accuracy": mean([s["decision"] for s in ans_items]),
        "unsupported": mean([s["answered"] for s in non]),
        "over_abstention": mean([not s["answered"] for s in ans_items]),
        "wrong_value": mean([s["answered"] and not s["decision"]
                             for s in ans_items]),
        "justified": mean([s.get("justified") for s in ans_items]),
        "status": mean([s["status"] for s in scored]),
    }


def boot(values, seed=20261213):
    values = [v for v in values if v is not None]
    if not values:
        return {"estimate": None, "ci95": None, "worlds": 0}
    est = statistics.mean(values)
    if len(values) < 2:
        return {"estimate": est, "ci95": None, "worlds": len(values)}
    rng = random.Random(seed)
    reps = sorted(statistics.mean(rng.choice(values) for _ in values)
                  for _ in range(REPS))
    return {"estimate": est, "ci95": [reps[int(0.025 * REPS)],
                                      reps[int(0.975 * REPS) - 1]],
            "worlds": len(values)}


def ece(pairs, bins=10):
    if not pairs:
        return None
    total, err = len(pairs), 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        inb = [(c, y) for c, y in pairs if lo <= c < hi or (b == bins - 1 and c == 1)]
        if inb:
            err += len(inb) / total * abs(statistics.mean(c for c, _ in inb)
                                          - statistics.mean(y for _, y in inb))
    return err


def auroc(pairs):
    pos = [c for c, y in pairs if y]
    neg = [c for c, y in pairs if not y]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def analyze(run):
    worlds = load(run)
    conds = ("package", "retrieved", "store")
    per_world = {}          # (cond, mech, metric) -> [world values]
    per_cell = {}           # (cond, mech, cell) -> [world values]
    pairs = {}              # (cond, mech, pert) -> [world values]
    abl = {}                # (cond, mech, cap, metric) -> [world values]
    calib = {c: [] for c in ("package", "retrieved")}
    retrieval = {"complete": [], "by_complete": {}}
    gates = {}
    validation = {"generated": 0, "dropped": 0}
    for name, by_id, rows, val in worlds:
        validation["generated"] += val["generated"]
        validation["dropped"] += len(val["validator_dropped"])
        for cond in conds:
            mechs = READERS if cond != "store" else ("D-ext", "D-ext-qp",
                                                     "D-oracle")
            for mech in mechs:
                scored, cells, decision_by_id = [], {}, {}
                for row in rows:
                    item = by_id[row["id"]]
                    rc = row["conditions"][cond]
                    years = suite_years(item, name)
                    cited = cited_of(rc, mech, item, years) \
                        if mech in CITING else None
                    s = score(item, rc[mech], cited)
                    scored.append(s)
                    cells.setdefault(item["cell"], []).append(s["decision"])
                    decision_by_id[item["id"]] = s["decision"]
                    if mech == "L1" and cond in calib and s["conf"] is not None:
                        calib[cond].append((s["conf"], bool(
                            s["status"] and s["decision"]), item["cell"],
                            name))
                    if mech in ("H-light", "H-full") and cond != "store":
                        g = rc[mech].get("gate", "")
                        gates.setdefault((cond, mech, g, item["gold"]["status"]
                                          in ANSWERING), 0)
                        gates[(cond, mech, g, item["gold"]["status"]
                               in ANSWERING)] += 1
                for m, v in metrics(scored).items():
                    per_world.setdefault((cond, mech, m), []).append(v)
                for cell, xs in cells.items():
                    per_cell.setdefault((cond, mech, cell), []).append(
                        sum(xs) / len(xs))
                # minimal pairs
                partner = {}
                for item in by_id.values():
                    partner.setdefault((item.get("pair_key"), item["cell"]),
                                       item["id"])
                for pert, base in suite.PAIRS.items():
                    hits = []
                    for item in by_id.values():
                        if item["cell"] != pert:
                            continue
                        bid = partner.get((item.get("pair_key"), base))
                        if bid is None:
                            continue
                        hits.append(decision_by_id[item["id"]]
                                    and decision_by_id[bid])
                    if hits:
                        pairs.setdefault((cond, mech, pert), []).append(
                            sum(hits) / len(hits))
            # ablations
            for cap in CAPABILITIES:
                for mech in (("D-ext", "D-oracle", "H-full")
                             if cond != "store" else ("D-ext", "D-oracle")):
                    scored = []
                    for row in rows:
                        item = by_id[row["id"]]
                        out = row["conditions"][cond]["ablations"][cap][mech]
                        scored.append(score(item, out))
                    for m, v in metrics(scored).items():
                        abl.setdefault((cond, mech, cap, m), []).append(v)
        # retrieval vs epistemics (retrieved condition)
        comp = [row["conditions"]["retrieved"]["retrieval_complete"]
                for row in rows]
        retrieval["complete"].append(sum(comp) / len(comp))
        for mech in READERS:
            for flag in (True, False):
                xs = []
                for row in rows:
                    rc = row["conditions"]["retrieved"]
                    if rc["retrieval_complete"] != flag:
                        continue
                    item = by_id[row["id"]]
                    xs.append(score(item, rc[mech])["decision"])
                retrieval["by_complete"].setdefault(
                    (mech, flag), [0, 0])
                retrieval["by_complete"][(mech, flag)][0] += sum(xs)
                retrieval["by_complete"][(mech, flag)][1] += len(xs)
    summary = {"worlds": [w[0] for w in worlds], "validation": validation,
               "metrics": {}, "cells": {}, "pairs": {}, "ablations": {},
               "contrasts": {}, "calibration": {}, "retrieval": {},
               "gates": {}}
    for (c, m, k), v in per_world.items():
        summary["metrics"].setdefault(c, {}).setdefault(m, {})[k] = boot(v)
    for (c, m, cell), v in per_cell.items():
        summary["cells"].setdefault(c, {}).setdefault(m, {})[cell] = \
            statistics.mean(v)
    for (c, m, p), v in pairs.items():
        summary["pairs"].setdefault(c, {}).setdefault(m, {})[p] = boot(v)
    for (c, m, cap, k), v in abl.items():
        full = per_world[(c, m, k)]
        diff = [a - b for a, b in zip(v, full)
                if a is not None and b is not None]
        summary["ablations"].setdefault(c, {}).setdefault(m, {}).setdefault(
            cap, {})[k] = {"ablated": boot(v), "delta_vs_full": boot(diff)}

    def contrast(name, c1, m1, c2, m2, k):
        a, b = per_world[(c1, m1, k)], per_world[(c2, m2, k)]
        diff = [x - y for x, y in zip(a, b) if x is not None and y is not None]
        summary["contrasts"]["%s:%s" % (name, k)] = dict(
            boot(diff), a="%s/%s" % (c1, m1), b="%s/%s" % (c2, m2))
    for k in ("decision", "unsupported", "over_abstention", "justified",
              "status"):
        for c in ("package", "retrieved"):
            contrast("L1-L0@" + c, c, "L1", c, "L0", k)
            contrast("Hlight-L1@" + c, c, "H-light", c, "L1", k)
            contrast("Hfull-L1@" + c, c, "H-full", c, "L1", k)
            contrast("Dext-L1@" + c, c, "D-ext", c, "L1", k)
            contrast("Dextqp-L1@" + c, c, "D-ext-qp", c, "L1", k)
            contrast("Dext-Dextqp@" + c, c, "D-ext", c, "D-ext-qp", k)
            contrast("Doracle-Dext@" + c, c, "D-oracle", c, "D-ext", k)
            contrast("Hfull-Dext@" + c, c, "H-full", c, "D-ext", k)
        for m in READERS:
            contrast("package-retrieved/" + m, "package", m, "retrieved", m, k)
    for c, pts in calib.items():
        pc = [(conf, y) for conf, y, _, _ in pts]
        acc = pc
        names = sorted({w for _, _, _, w in pts})
        per_w = {w: [(conf, y) for conf, y, _, ww in pts if ww == w]
                 for w in names}
        summary["calibration"][c] = {
            "n": len(pc), "ece": ece(pc), "auroc": auroc(pc),
            "brier": statistics.mean((conf - y) ** 2 for conf, y in pc)
            if pc else None,
            "mean_confidence": statistics.mean(x for x, _ in pc) if pc else None,
            "accuracy": statistics.mean(y for _, y in acc) if acc else None,
            "by_cell_mean_conf": {cell: statistics.mean(
                conf for conf, _, cc, _ in pts if cc == cell)
                for cell in sorted({cc for _, _, cc, _ in pts})},
            "auroc_worlds": boot([auroc(v) for v in per_w.values()]),
            "ece_worlds": boot([ece(v) for v in per_w.values()])}
    summary["retrieval"] = {
        "complete": boot(retrieval["complete"]),
        "decision_by_complete": {"%s|%s" % (m, f): {
            "correct": v[0], "n": v[1],
            "rate": v[0] / v[1] if v[1] else None}
            for (m, f), v in retrieval["by_complete"].items()}}
    summary["gates"] = {"%s|%s|%s|%s" % k: v for k, v in sorted(gates.items())}
    summary["cell_counts"] = {}
    for name, by_id, _, _ in worlds:
        for item in by_id.values():
            summary["cell_counts"][item["cell"]] = \
                summary["cell_counts"].get(item["cell"], 0) + 1
    summary["verdicts"] = verdicts(summary)
    return summary


def _lo(b):
    return b["ci95"][0] if b and b.get("ci95") else None


def _hi(b):
    return b["ci95"][1] if b and b.get("ci95") else None


def verdicts(s):
    """Preregistered decision rules (PREREGISTRATION.md section 4)."""
    out = {}
    m, c = s["metrics"], s["contrasts"]

    def above(b, x=0.0):
        lo = _lo(b)
        return lo is not None and lo > x

    def below(b, x=0.0):
        hi = _hi(b)
        return hi is not None and hi < x

    def rule(name, supported, refuted, detail):
        out[name] = {"verdict": "supported" if supported else
                     ("not supported" if refuted else "inconclusive"),
                     "detail": detail}
    p = "package"
    b = m[p]["L0"]["unsupported"]
    rule("H1 retrieval-held-constant unsupported answers (L0 > 0)",
         above(b), _hi(b) is not None and _hi(b) <= 0.0, fmt(b))
    du, dd = c["L1-L0@package:unsupported"], c["L1-L0@package:decision"]
    rule("H2 epistemic contract (L1 vs L0): fewer unsupported, better decisions",
         below(du) and above(dd), above(du, -1e-12) or below(dd, 1e-12),
         "unsupported %s; decision %s" % (fmt(du), fmt(dd)))
    du, dd = c["Dext-L1@package:unsupported"], c["Dext-L1@package:decision"]
    rule("H3 deterministic contract over extracted ledger beats L1",
         above(dd) and _hi(du) is not None and _hi(du) <= 0.0,
         below(dd), "decision %s; unsupported %s" % (fmt(dd), fmt(du)))
    du = c["Hfull-L1@package:unsupported"]
    oa = m[p]["H-full"]["over_abstention"]
    rule("H4 hybrid verification removes L1's unsupported answers",
         below(du), above(du, -1e-12),
         "unsupported %s; H-full over-abstention %s" % (fmt(du), fmt(oa)))
    au = s["calibration"]["package"]["auroc_worlds"]
    rule("H5 L1 confidence discriminates correct from incorrect (AUROC > 0.5)",
         above(au, 0.5), below(au, 0.5) or (_hi(au) is not None and
                                             _hi(au) < 0.6),
         "AUROC %s; ECE %s" % (fmt(au), fmt(
             s["calibration"]["package"]["ece_worlds"])))
    du, dd = c["Dextqp-L1@package:unsupported"], c["Dextqp-L1@package:decision"]
    rule("H3b (secondary) as H3 with the question parsed by the LLM (D-ext-qp)",
         above(dd) and _hi(du) is not None and _hi(du) <= 0.0,
         below(dd), "decision %s; unsupported %s" % (fmt(dd), fmt(du)))
    b = m["retrieved"]["D-oracle"]["unsupported"]
    rule("H6 incomplete retrieval yields unsupported answers under perfect "
         "reasoning (D-oracle, retrieved)", above(b), _hi(b) == 0.0, fmt(b))
    caps = {}
    for cap in CAPABILITIES:
        for mech in ("D-ext", "D-oracle"):
            for cond in ("package", "store"):
                d = s["ablations"][cond][mech][cap]
                nec = above(d["unsupported"]["delta_vs_full"]) or below(
                    d["decision"]["delta_vs_full"])
                caps.setdefault(cap, {})["%s/%s" % (cond, mech)] = nec
    out["H7 capability necessity (ablation raises unsupported or lowers "
        "decision, CI excludes 0)"] = caps
    return out


_YEARS = {}


def suite_years(item, world_name):
    """Document years of the item's edited view (cached per edits)."""
    k = (world_name, json.dumps(item["edits"], sort_keys=True))
    if k not in _YEARS:
        split, seed = world_name.rsplit("-", 1)
        world = _world(split, int(seed))
        _YEARS[k] = dict(suite.View(world, item["edits"]).years)
    return _YEARS[k]


_WORLDS = {}


def _world(split, seed):
    if (split, seed) not in _WORLDS:
        _WORLDS[(split, seed)] = suite.World(split, seed)
    return _WORLDS[(split, seed)]


def fmt(b):
    if b is None or b.get("estimate") is None:
        return "n/a"
    if not b.get("ci95"):
        return "%.3f" % b["estimate"]
    return "%.3f [%.3f, %.3f]" % (b["estimate"], b["ci95"][0], b["ci95"][1])


def report(s):
    lines = ["worlds: %s" % ", ".join(s["worlds"]),
             "validator: %(dropped)d of %(generated)d generated items dropped"
             % s["validation"], ""]
    for c in ("package", "retrieved", "store"):
        lines.append("== %s" % c)
        lines.append("%-9s %-24s %-24s %-24s %-24s %-24s" % (
            "mech", "decision", "unsupported", "over_abstention", "justified",
            "status"))
        for m in READERS:
            if m not in s["metrics"].get(c, {}):
                continue
            mm = s["metrics"][c][m]
            lines.append("%-9s %-24s %-24s %-24s %-24s %-24s" % (
                m, fmt(mm["decision"]), fmt(mm["unsupported"]),
                fmt(mm["over_abstention"]), fmt(mm["justified"]),
                fmt(mm["status"])))
        lines.append("")
        cells = list(suite.CELLS)
        lines.append("%-9s " % "cell" + " ".join("%6s" % x[:6] for x in cells))
        for m in READERS:
            if m in s["cells"].get(c, {}):
                lines.append("%-9s " % m + " ".join(
                    "%6.2f" % s["cells"][c][m].get(x, float("nan"))
                    for x in cells))
        lines.append("")
    lines.append("== contrasts")
    for k, v in sorted(s["contrasts"].items()):
        if k.split(":")[1] in ("decision", "unsupported", "justified"):
            lines.append("%-48s %s" % (k, fmt(v)))
    lines.append("")
    lines.append("== ablations (delta vs full: decision / unsupported)")
    for c in ("package", "retrieved", "store"):
        for m, caps in s["ablations"].get(c, {}).items():
            for cap, d in caps.items():
                lines.append("%-9s %-9s %-13s %-30s %s" % (
                    c, m, cap, fmt(d["decision"]["delta_vs_full"]),
                    fmt(d["unsupported"]["delta_vs_full"])))
    lines.append("")
    lines.append("== calibration (L1)")
    for c, v in s["calibration"].items():
        lines.append("%s %s" % (c, json.dumps(
            {k: (round(x, 3) if isinstance(x, float) else x)
             for k, x in v.items() if k != "by_cell_mean_conf"})))
        lines.append("   conf by cell: %s" % json.dumps(
            {k: round(x, 2) for k, x in v["by_cell_mean_conf"].items()}))
    lines.append("")
    for c, v in s["calibration"].items():
        lines.append("   %s AUROC (worlds) %s  ECE (worlds) %s" % (
            c, fmt(v["auroc_worlds"]), fmt(v["ece_worlds"])))
    lines.append("")
    lines.append("== retrieval: complete %s" % fmt(s["retrieval"]["complete"]))
    for k, v in sorted(s["retrieval"]["decision_by_complete"].items()):
        lines.append("   %-22s %s/%s = %s" % (k, v["correct"], v["n"],
                                              "%.3f" % v["rate"]
                                              if v["rate"] is not None else "n/a"))
    lines.append("")
    lines.append("== hybrid gates (cond|mech|gate|gold answering): count")
    for k, v in s["gates"].items():
        lines.append("   %s: %d" % (k, v))
    lines.append("")
    lines.append("== cell counts: %s" % json.dumps(s["cell_counts"]))
    lines.append("== preregistered verdicts")
    for k, v in s["verdicts"].items():
        if "verdict" in v:
            lines.append("%s: %s  (%s)" % (k, v["verdict"].upper(), v["detail"]))
        else:
            lines.append(k)
            for cap, d in v.items():
                lines.append("   %-13s %s" % (cap, json.dumps(d)))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--out")
    a = ap.parse_args()
    s = analyze(a.run)
    out = a.out or os.path.join(a.run, "summary.json")
    with open(out, "w") as h:
        json.dump(s, h, indent=1)
    text = report(s)
    with open(os.path.splitext(out)[0] + ".txt", "w") as h:
        h.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
