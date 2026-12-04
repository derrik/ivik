"""Experiment 005E retrieval analysis over one run-retrieval report (offline).

Usage: analyze_retrieval.py REPORT.json OUT_PREFIX [CONTRASTS.json] [--replay]

Writes OUT_PREFIX.json (everything) and OUT_PREFIX.txt (tables):

* per candidate: overall and multi-hop complete-path recall at every depth,
  per-category recall at depth 8, precision, unanswerable_empty, token-budget
  recall and lines, line and token oracle ceilings with failure classes,
  stage latencies (explore / rank / the depth-8 selection, p50 and p95 over
  questions), ingest / cold / warm query cost and storage (from the report);
* minimum recovering depth per answerable question (smallest evaluated depth
  whose selection holds a complete supporting path; pathfinders from the
  report's per-depth failure entries, other candidates from the ranked list
  prefix scored with FactIndex);
* paired contrasts (CONTRASTS.json: [{"id", "first", "second", "metric",
  "k"}], metric in multihop|all|budget|<category>), as differences of
  world-level values with the laboratory's world-cluster percentile bootstrap
  (ivik.evaluation.uncertainty.interval, 5,000 replicates, seed 20261202),
  plus the count of worlds where first > second / equal / lower;
* with --replay: every world is rebuilt from its seed and every pathfinder is
  re-run in-process (no worker) with the report's depths and budgets. The
  replayed depth-max selection must equal the report's ranked list for every
  question (replay verification). The replay also yields the depth-8
  selection, from which redundancy is measured: selected lines that support
  no hop of the supporting path, lines that support a hop already supported
  by an earlier selected line, and selected words. For non-pathfinders the
  depth-8 selection is the first 8 lines of the ranked list.

Exploratory measures (redundancy, minimum depth) are descriptive.
"""
import collections
import gzip
import json
from pathlib import Path
import statistics
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ivik.evaluation.uncertainty import interval  # noqa: E402
from ivik.render import write_corpus  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402



def load_json(path):
    """A JSON file, or its gzip-compressed archive copy (``.gz``)."""
    path = str(path)
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)

REPLICATES = 5000


def pct(values, p):
    values = sorted(values)
    if not values:
        return None
    i = (len(values) - 1) * p
    lo = int(i)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (i - lo)


def is_pathfinder(name):
    return name.count("+") == 2


def world_value(world_block, metric, k):
    if metric == "all":
        return world_block["depths"][str(k)]["path_recall"]
    if metric == "budget":
        return world_block["budgets"][str(k)]["path_recall"]
    if metric == "precision":
        return world_block["depths"][str(k)]["precision"]
    if metric == "unanswerable_empty":
        return world_block["depths"][str(k)]["unanswerable_empty"]
    return world_block["per_category"][metric]["path_recall"][str(k)]


def contrast(report, spec):
    deltas, firsts, seconds = [], [], []
    for world in report["worlds"]:
        a = world["candidates"].get(spec["first"])
        b = world["candidates"].get(spec["second"])
        if a is None or b is None:
            continue
        va = world_value(a, spec["metric"], spec["k"])
        vb = world_value(b, spec["metric"], spec["k"])
        if va is None or vb is None:
            continue
        deltas.append(va - vb)
        firsts.append(va)
        seconds.append(vb)
    result = interval(deltas, REPLICATES) if deltas else {"estimate": None, "ci95": None, "worlds": 0}
    ci = result.get("ci95")
    verdict = ("difference" if ci and (ci[0] > 0 or ci[1] < 0)
               else "no difference detected")
    return dict(spec, estimate=result["estimate"], ci95=ci, worlds=result["worlds"],
                first_mean=statistics.mean(firsts) if firsts else None,
                second_mean=statistics.mean(seconds) if seconds else None,
                worlds_first_higher=sum(d > 0 for d in deltas),
                worlds_equal=sum(d == 0 for d in deltas),
                worlds_first_lower=sum(d < 0 for d in deltas),
                verdict=verdict)


def candidate_table(report, name):
    block = report["candidates"][name]
    if block.get("status") != "ok":
        return {"status": block.get("status"), "reason": block.get("reason")}
    depths = report["depths"]
    out = {
        "overall": {k: block["depths"][str(k)]["path_recall"] for k in depths},
        "multihop": {k: block["per_category"]["multihop"]["path_recall"][str(k)] for k in depths},
        "precision": {k: block["depths"][str(k)]["precision"] for k in depths},
        "unanswerable_empty": {k: block["depths"][str(k)]["unanswerable_empty"] for k in depths},
        "per_category@8": {c: v["path_recall"].get("8") for c, v in block["per_category"].items()},
        "budgets": {b: {"path_recall": block["budgets"][str(b)]["path_recall"],
                        "mean_lines": block["budgets"][str(b)]["mean_lines"]}
                    for b in report["token_budgets"]},
        "cost": block["cost"],
    }
    if "oracle" in block:
        out["oracle"] = block["oracle"]
    if "token_oracle" in block:
        out["token_oracle"] = block["token_oracle"]
    if "pathfind" in block:
        out["pathfind"] = block["pathfind"]
    return out


def stage_latencies(report, name):
    rows = [r for r in report["questions"] if r["candidate"] == name and "pathfinder" in r]
    if not rows:
        return None
    out = {}
    keys = {"explore": lambda l: l.get("explore"), "rank": lambda l: l.get("rank"),
            "select_d8": lambda l: (l.get("select_by_selection") or {}).get("d8"),
            "select_all": lambda l: l.get("select"), "total": lambda l: l.get("total")}
    for key, get in keys.items():
        values = [get(r["pathfinder"]["latency_ms"]) for r in rows]
        values = [v for v in values if v is not None]
        out[key] = {"p50": pct(values, 0.5), "p95": pct(values, 0.95), "n": len(values)}
    paths = [r["pathfinder"].get("paths", 0) for r in rows]
    out["paths_generated"] = {"mean": statistics.mean(paths) if paths else None,
                              "at_cap_256": sum(1 for p in paths if p >= 256),
                              "questions": len(paths)}
    out["pool"] = {"mean": statistics.mean(r["pathfinder"]["pool"] for r in rows),
                   "p50": pct([r["pathfinder"]["pool"] for r in rows], 0.5)}
    out["future_dated_total"] = sum(r["pathfinder"].get("future_dated", 0) for r in rows)
    out["duplicates_total"] = sum(r["pathfinder"].get("duplicates", 0) for r in rows)
    stops = collections.Counter((r["pathfinder"].get("stops") or {}).get("d8") for r in rows)
    out["stop_d8"] = dict(stops)
    unans = [r for r in rows if not r["available"]]
    out["stop_d8_unanswerable"] = dict(collections.Counter(
        (r["pathfinder"].get("stops") or {}).get("d8") for r in unans))
    return out


def minimum_depths(report, worlds):
    """{name: Counter(min depth or 'none')} over answerable questions."""
    depths = sorted(report["depths"])
    result = collections.defaultdict(collections.Counter)
    by_cat = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for row in report["questions"]:
        if not row["available"]:
            continue
        name = row["candidate"]
        if "pathfinder" in row:
            failure = row["pathfinder"]["failure"]
            found = next((k for k in depths if failure.get(str(k)) is None), None)
        else:
            world = worlds[row["seed"]]
            path = world["proofs"][row["question_id"]]["path"]
            refs = [{"document": h["document"], "line": h["line"]} for h in row["ranked"]]
            found = None
            for k in depths:
                m = world["facts"].retrieval_metrics(path, row["as_of"], refs[:k], True)
                if m["complete_path_recall"] == 1.0:
                    found = k
                    break
        key = str(found) if found is not None else "none"
        result[name][key] += 1
        by_cat[name][row["category"]][key] += 1
    return ({n: dict(c) for n, c in result.items()},
            {n: {c: dict(v) for c, v in cats.items()} for n, cats in by_cat.items()})


def support_sets(world, question):
    path = world["proofs"][question["id"]]["path"]
    return [world["facts"].support(edge, question["as_of"]) for edge in path]


def redundancy(selection, hops, lines):
    """(irrelevant lines, redundant support lines, words) of one selection."""
    covered = [False] * len(hops)
    irrelevant = redundant = words = 0
    for doc, line in selection:
        ref = (doc, line)
        words += len(lines.get(ref, {"text": ""})["text"].split())
        hit = [i for i, hop in enumerate(hops) if ref in hop]
        if not hit:
            irrelevant += 1
        elif all(covered[i] for i in hit):
            redundant += 1
        for i in hit:
            covered[i] = True
    return irrelevant, redundant, words


def replay(report, worlds):
    """Re-run pathfinders in-process; verify and measure depth-8 selections."""
    from ivik.pathfinder.candidate import PathfinderCandidate
    depths, budgets = report["depths"], report["token_budgets"]
    top = max(depths)
    rows = {(r["seed"], r["candidate"], r["question_id"]): r for r in report["questions"]}
    verify = collections.Counter()
    mismatches = []
    red = collections.defaultdict(lambda: collections.defaultdict(list))
    for seed, world in worlds.items():
        corpus = tempfile.mkdtemp(prefix="005e-replay-")
        write_corpus(world["documents"], corpus)
        for name in report["candidate_names"]:
            if report["candidates"][name].get("status") != "ok":
                continue
            if is_pathfinder(name):
                cand = PathfinderCandidate(name)
                cand.ingest(corpus, {})
            for q in world["questions"]:
                row = rows[(seed, name, q["id"])]
                reported = [(h["document"], h["line"]) for h in row["ranked"]]
                if is_pathfinder(name):
                    multi = cand.search_multi(q["question"], q["as_of"], line_budgets=depths,
                                              token_budgets=budgets)
                    again = [(h[1], h[2]) for h in multi["selections"]["d%d" % top]]
                    same = again == reported
                    verify[(name, same)] += 1
                    if not same and len(mismatches) < 20:
                        mismatches.append({"seed": seed, "candidate": name, "question": q["id"]})
                    d8 = [(h[1], h[2]) for h in multi["selections"]["d8"]]
                else:
                    d8 = reported[:8]
                if world["truth"][q["id"]]["available"]:
                    irr, rdn, words = redundancy(d8, support_sets(world, q), world["facts"].lines)
                    red[name]["lines"].append(len(d8))
                    red[name]["irrelevant"].append(irr)
                    red[name]["redundant"].append(rdn)
                    red[name]["words"].append(words)
            if is_pathfinder(name):
                cand.close()
    summary = {}
    for name, values in red.items():
        summary[name] = {k: statistics.mean(v) for k, v in values.items()}
    checks = collections.defaultdict(dict)
    for (name, same), n in verify.items():
        checks[name]["identical" if same else "different"] = n
    return {"verification": dict(checks), "mismatches": mismatches,
            "all_identical": all(same for (_name, same) in verify) and not mismatches,
            "redundancy_d8_answerable_means": summary}


def fmt(v, spec="%.3f"):
    return "  -  " if v is None else spec % v


def text_tables(report, out):
    lines = []
    depths = report["depths"]
    lines.append("# %s role=%s worlds=%d size=%s mutations=%s config=%s" % (
        report["retrieval_id"], report["role"], len(report["seeds"]), report["size"],
        report["mutations"], report.get("config_sha256")))
    lines.append("")
    lines.append("## Complete-path recall: multi-hop | overall, by depth")
    lines.append("%-34s %s | %s" % ("candidate", " ".join("mh@%-3d" % k for k in depths),
                                     " ".join("all@%-3d" % k for k in depths)))
    for name, t in out["candidates"].items():
        if "overall" not in t:
            lines.append("%-34s %s" % (name, t.get("status")))
            continue
        lines.append("%-34s %s | %s" % (name, " ".join("%-6s" % fmt(t["multihop"][k]) for k in depths),
                                         " ".join("%-7s" % fmt(t["overall"][k]) for k in depths)))
    lines.append("")
    lines.append("## Per category @8, precision@8, unanswerable_empty@8")
    cats = ("direct", "paraphrase", "reverse", "multihop", "correction")
    lines.append("%-34s %s %8s %8s" % ("candidate", " ".join("%-10s" % c[:10] for c in cats), "prec@8", "unansE@8"))
    for name, t in out["candidates"].items():
        if "overall" not in t:
            continue
        lines.append("%-34s %s %8s %8s" % (name, " ".join("%-10s" % fmt(t["per_category@8"].get(c)) for c in cats),
                                            fmt(t["precision"][8]), fmt(t["unanswerable_empty"][8])))
    lines.append("")
    lines.append("## Token budgets: path recall (mean lines)")
    for name, t in out["candidates"].items():
        if "overall" not in t:
            continue
        lines.append("%-34s %s" % (name, " ".join("b%-4d %s (%s)" % (b, fmt(v["path_recall"]), fmt(v["mean_lines"], "%.1f"))
                                                   for b, v in t["budgets"].items())))
    lines.append("")
    lines.append("## Line oracle (overall): observed / oracle [discovery traversal budget selection]")
    for name, t in out["candidates"].items():
        if "oracle" not in t:
            continue
        cells = []
        for k in depths:
            o = t["oracle"][str(k)]
            cells.append("k%d %s/%s [%d %d %d %d]" % (k, fmt(o["observed"]), fmt(o["oracle"]), o["discovery"],
                                                      o["traversal"], o["budget"], o["selection"]))
        lines.append("%-34s %s" % (name, "  ".join(cells)))
    lines.append("")
    lines.append("## Token oracle (overall): observed / oracle [discovery traversal budget selection]")
    for name, t in out["candidates"].items():
        if "token_oracle" not in t:
            continue
        cells = []
        for b in report["token_budgets"]:
            o = t["token_oracle"][str(b)]
            cells.append("b%d %s/%s [%d %d %d %d]" % (b, fmt(o["observed"]), fmt(o["oracle"]), o["discovery"],
                                                      o["traversal"], o["budget"], o["selection"]))
        lines.append("%-34s %s" % (name, "  ".join(cells)))
    lines.append("")
    lines.append("## Cost: ingest_ms cold_ms warm_p50 warm_p95 storage | stages p50 (explore rank select@8) | pool | paths@cap")
    for name, t in out["candidates"].items():
        if "overall" not in t:
            continue
        c = t["cost"]
        s = out["stages"].get(name)
        stage = ("%s %s %s | pool %s | cap %d/%d" % (
            fmt(s["explore"]["p50"], "%.2f"), fmt(s["rank"]["p50"], "%.2f"), fmt(s["select_d8"]["p50"], "%.3f"),
            fmt(s["pool"]["mean"], "%.1f"), s["paths_generated"]["at_cap_256"], s["paths_generated"]["questions"])
            if s else "")
        lines.append("%-34s %9.1f %8.1f %8.2f %8.2f %9d | %s" % (
            name, c["ingest_ms"] or 0, c["cold_ms"] or 0, c["warm_p50_ms"] or 0, c["warm_p95_ms"] or 0,
            c["storage_bytes"] or 0, stage))
    lines.append("")
    lines.append("## Minimum recovering depth (answerable questions): counts by depth, 'none' = not within %d" % max(depths))
    for name, counts in out["minimum_depth"].items():
        order = [k for k in depths] + ["none"]
        lines.append("%-34s %s" % (name, " ".join("%s:%d" % (k, counts.get(str(k), 0)) for k in order)))
    if out.get("contrasts"):
        lines.append("")
        lines.append("## Paired contrasts (first - second, world-cluster bootstrap 95%)")
        for c in out["contrasts"]:
            lines.append("%-4s %-30s - %-30s %-10s @%-3s %+.3f [%s, %s] worlds=%d (+%d =%d -%d) %s" % (
                c["id"], c["first"], c["second"], c["metric"], c["k"], c["estimate"] or 0,
                fmt(c["ci95"][0] if c["ci95"] else None, "%+.3f"), fmt(c["ci95"][1] if c["ci95"] else None, "%+.3f"),
                c["worlds"], c["worlds_first_higher"], c["worlds_equal"], c["worlds_first_lower"], c["verdict"]))
    if out.get("replay"):
        lines.append("")
        lines.append("## Replay verification and depth-8 redundancy (answerable; means per question)")
        lines.append("all_identical=%s" % out["replay"]["all_identical"])
        for name, v in out["replay"]["verification"].items():
            lines.append("VERIFY %-34s identical=%d different=%d" % (name, v.get("identical", 0), v.get("different", 0)))
        for name, v in out["replay"]["redundancy_d8_answerable_means"].items():
            lines.append("RED    %-34s lines=%.2f irrelevant=%.2f redundant_support=%.2f words=%.1f" % (
                name, v["lines"], v["irrelevant"], v["redundant"], v["words"]))
    return "\n".join(lines) + "\n"


def main(argv):
    report_path, prefix = argv[0], argv[1]
    contrasts_path = next((a for a in argv[2:] if not a.startswith("--")), None)
    report = load_json(report_path)
    worlds = {seed: build_world(seed, report["size"], report["mutations"], report["per_category"])
              for seed in report["seeds"]}
    for seed, world in worlds.items():
        reported = next(w for w in report["worlds"] if w["seed"] == seed)
        assert world["hashes"]["corpus"] == reported["corpus_hash"], seed
        assert world["hashes"]["benchmark"] == reported["benchmark_hash"], seed
    out = {"report": str(report_path), "retrieval_id": report["retrieval_id"], "role": report["role"],
           "seeds": report["seeds"], "config_sha256": report.get("config_sha256"),
           "skipped": report.get("skipped"),
           "candidates": {n: candidate_table(report, n) for n in report["candidate_names"]},
           "stages": {n: stage_latencies(report, n) for n in report["candidate_names"]},
           "corpus_stats": {w["seed"]: w["corpus_stats"] for w in report["worlds"]}}
    out["minimum_depth"], out["minimum_depth_by_category"] = minimum_depths(report, worlds)
    if contrasts_path:
        out["contrasts"] = [contrast(report, spec) for spec in json.loads(Path(contrasts_path).read_text())]
    if "--replay" in argv:
        out["replay"] = replay(report, worlds)
    Path(prefix + ".json").write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    Path(prefix + ".txt").write_text(text_tables(report, out))
    print(Path(prefix + ".txt").read_text())


if __name__ == "__main__":
    main(sys.argv[1:])
