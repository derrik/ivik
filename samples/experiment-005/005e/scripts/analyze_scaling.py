"""Experiment 005E.2 scaling analysis (offline).

Usage: analyze_scaling.py OUT_PREFIX CONTRASTS.json SIZE=REPORT [SIZE=REPORT ...]

For every size: the run-retrieval metrics of each candidate, corpus
statistics (means over worlds of worlds[].corpus_stats), computational cost
(COST block, pathfinder stage latencies) and the within-size paired
contrasts (world-cluster bootstrap, ivik.evaluation.uncertainty.interval).

H5 (preregistered, secondary): for each contrast pair and metric, the
change of the mean paired difference from the smallest to the largest
*primary* size (5 -> 20): estimate = mean_d(20) - mean_d(5); 95% interval
from independent world bootstraps at each size (the sizes have different,
unpaired worlds; 5,000 replicates, seed 20261202). Sizes > 20 (stress) are
reported but not part of H5.
"""
import importlib.util
import json
from pathlib import Path
import random
import statistics
import sys

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("analyze_retrieval", HERE / "analyze_retrieval.py")
ar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ar)

REPLICATES = 5000
SEED = 20261202
PRIMARY = (5, 20)
STATS = ("documents", "lines", "tokens", "entities", "relationships", "mean_neighborhood", "density")


def deltas(report, spec):
    out = []
    for world in report["worlds"]:
        a = world["candidates"].get(spec["first"])
        b = world["candidates"].get(spec["second"])
        if a is None or b is None:
            continue
        va = ar.world_value(a, spec["metric"], spec["k"])
        vb = ar.world_value(b, spec["metric"], spec["k"])
        if va is not None and vb is not None:
            out.append(va - vb)
    return out


def change_interval(small, large):
    rng = random.Random(SEED)
    draws = []
    for _ in range(REPLICATES):
        a = sum(small[rng.randrange(len(small))] for _ in small) / len(small)
        b = sum(large[rng.randrange(len(large))] for _ in large) / len(large)
        draws.append(b - a)
    return [ar.pct(draws, 0.025), ar.pct(draws, 0.975)]


def main(prefix, contrasts_path, pairs):
    specs = json.loads(Path(contrasts_path).read_text())
    reports = {}
    for item in pairs:
        size, path = item.split("=", 1)
        reports[int(size)] = ar.load_json(path)
    out = {"sizes": {}, "h5": []}
    lines = ["# 005E.2 scaling", ""]
    for size in sorted(reports):
        report = reports[size]
        stats = {k: statistics.mean(w["corpus_stats"][k] for w in report["worlds"]) for k in STATS}
        cands = {n: ar.candidate_table(report, n) for n in report["candidate_names"]}
        stages = {n: ar.stage_latencies(report, n) for n in report["candidate_names"]}
        within = [ar.contrast(report, s) for s in specs]
        out["sizes"][size] = {"retrieval_id": report["retrieval_id"], "worlds": len(report["seeds"]),
                              "config_sha256": report.get("config_sha256"), "skipped": report.get("skipped"),
                              "corpus_stats_mean": stats, "candidates": cands, "stages": stages,
                              "contrasts": within}
        lines.append("## size %d (%s, %d worlds, %d questions)" % (size, report["retrieval_id"], len(report["seeds"]),
                                                                   report["total_questions"]))
        lines.append("corpus means: " + " ".join("%s=%.4g" % (k, v) for k, v in stats.items()))
        if report.get("skipped"):
            lines.append("SKIPPED: %s" % report["skipped"])
        lines.append("%-22s %7s %7s %7s %7s %7s %7s | %9s %8s %8s %8s %10s | %7s %7s %7s" % (
            "candidate", "mh@3", "mh@8", "mh@16", "all@3", "all@8", "all@16", "ingest_ms", "cold_ms", "warm50",
            "warm95", "storage", "expl50", "rank50", "sel8_50"))
        for n, t in cands.items():
            if "overall" not in t:
                lines.append("%-22s %s" % (n, t.get("status")))
                continue
            c = t["cost"]
            s = stages.get(n)
            lines.append("%-22s %7s %7s %7s %7s %7s %7s | %9.1f %8.1f %8.2f %8.2f %10d | %7s %7s %7s" % (
                n, ar.fmt(t["multihop"][3]), ar.fmt(t["multihop"][8]), ar.fmt(t["multihop"][16]),
                ar.fmt(t["overall"][3]), ar.fmt(t["overall"][8]), ar.fmt(t["overall"][16]),
                c["ingest_ms"] or 0, c["cold_ms"] or 0, c["warm_p50_ms"] or 0, c["warm_p95_ms"] or 0,
                c["storage_bytes"] or 0,
                ar.fmt(s["explore"]["p50"], "%.2f") if s else "-", ar.fmt(s["rank"]["p50"], "%.2f") if s else "-",
                ar.fmt(s["select_d8"]["p50"], "%.3f") if s else "-"))
        for n, t in cands.items():
            if "oracle" in t:
                o8 = t["oracle"]["8"]
                lines.append("ORACLE %-22s k=8 observed=%s oracle=%s [%d %d %d %d] pool_mean=%s cap=%s" % (
                    n, ar.fmt(o8["observed"]), ar.fmt(o8["oracle"]), o8["discovery"], o8["traversal"],
                    o8["budget"], o8["selection"], ar.fmt(stages[n]["pool"]["mean"], "%.1f"),
                    "%d/%d" % (stages[n]["paths_generated"]["at_cap_256"], stages[n]["paths_generated"]["questions"])))
        for c in within:
            lines.append("  %-22s - %-14s %-8s @%-2s %+.3f [%s, %s] (+%d =%d -%d) %s" % (
                c["first"], c["second"], c["metric"], c["k"], c["estimate"] or 0,
                ar.fmt(c["ci95"][0] if c["ci95"] else None, "%+.3f"),
                ar.fmt(c["ci95"][1] if c["ci95"] else None, "%+.3f"),
                c["worlds_first_higher"], c["worlds_equal"], c["worlds_first_lower"], c["verdict"]))
        lines.append("")
    small, large = PRIMARY
    if small in reports and large in reports:
        lines.append("## H5: change in paired difference, size %d -> %d (independent bootstraps)" % (small, large))
        seen = set()
        for spec in specs:
            key = (spec["first"], spec["second"], spec["metric"], spec["k"])
            if key in seen:
                continue
            seen.add(key)
            d_small, d_large = deltas(reports[small], spec), deltas(reports[large], spec)
            if len(d_small) < 2 or len(d_large) < 2:
                continue
            est = statistics.mean(d_large) - statistics.mean(d_small)
            ci = change_interval(d_small, d_large)
            verdict = "difference" if ci[0] > 0 or ci[1] < 0 else "no difference detected"
            row = dict(first=spec["first"], second=spec["second"], metric=spec["metric"], k=spec["k"],
                       mean_delta_small=statistics.mean(d_small), mean_delta_large=statistics.mean(d_large),
                       change=est, ci95=ci, worlds_small=len(d_small), worlds_large=len(d_large), verdict=verdict)
            out["h5"].append(row)
            lines.append("%-22s - %-14s %-8s @%-2s d5=%+.3f d20=%+.3f change=%+.3f [%+.3f, %+.3f] %s" % (
                row["first"], row["second"], row["metric"], row["k"], row["mean_delta_small"],
                row["mean_delta_large"], est, ci[0], ci[1], verdict))
    Path(prefix + ".json").write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    Path(prefix + ".txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
