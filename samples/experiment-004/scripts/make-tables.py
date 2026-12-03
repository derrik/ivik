#!/usr/bin/env python3
"""Extract accuracy-efficiency tables and paired comparisons from a
run-retrieval report.json (Experiment 004 helper, standard library only).

Usage: python3 make-tables.py REPORT.json OUT_PREFIX
Writes OUT_PREFIX.depths.csv, OUT_PREFIX.budgets.csv, OUT_PREFIX.cost.csv,
OUT_PREFIX.paired.csv (all comparisons) and OUT_PREFIX.pareto.csv (depths on
the recall Pareto front per candidate), and prints a short text summary.
"""

import csv
import json
import sys


def main(report_path, out_prefix):
    with open(report_path, encoding="utf-8") as handle:
        report = json.load(handle)
    candidates = report["candidate_names"]
    depths = report["depths"]
    budgets = report["token_budgets"]

    with open(out_prefix + ".depths.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["candidate", "k", "recall", "precision",
                         "path_recall", "unanswerable_empty"])
        for name in candidates:
            block = report["candidates"][name]
            if block["status"] != "ok":
                continue
            for k in depths:
                m = block["depths"][str(k)]
                writer.writerow([name, k] + [round(m[key], 4) if m[key] is not None
                                             else "" for key in
                                             ("recall", "precision", "path_recall",
                                              "unanswerable_empty")])

    with open(out_prefix + ".budgets.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["candidate", "tokens", "recall", "precision",
                         "path_recall", "mean_lines"])
        for name in candidates:
            block = report["candidates"][name]
            if block["status"] != "ok":
                continue
            for b in budgets:
                m = block["budgets"][str(b)]
                writer.writerow([name, b] + [round(m[key], 4) if m[key] is not None
                                             else "" for key in
                                             ("recall", "precision", "path_recall",
                                              "mean_lines")])

    with open(out_prefix + ".cost.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["candidate", "ingest_ms", "cold_ms", "warm_p50_ms",
                         "warm_p95_ms", "storage_bytes"])
        for name in candidates:
            block = report["candidates"][name]
            if block["status"] != "ok":
                continue
            c = block["cost"]
            writer.writerow([name] + [round(c["ingest_ms"], 3),
                                      round(c["cold_ms"], 3),
                                      round(c["warm_p50_ms"], 3),
                                      round(c["warm_p95_ms"], 3),
                                      c["storage_bytes"]])

    paired = report["paired"]
    with open(out_prefix + ".paired.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["first", "second", "metric", "estimate",
                         "ci95_low", "ci95_high", "worlds"])
        for c in paired["comparisons"]:
            low, high = (c["ci95"] if c["ci95"] else ("", ""))
            writer.writerow([c["first"], c["second"], c["metric"],
                             round(c["estimate"], 4),
                             round(low, 4) if low != "" else "",
                             round(high, 4) if high != "" else "",
                             c["worlds"]])

    # Per-candidate accuracy-efficiency Pareto fronts. A point (cost, recall)
    # is dominated when another point of the same candidate has cost <= and
    # recall >= with at least one strict; the remaining points are the front.
    # Cost is the retrieval depth k (lines returned) and, separately, the
    # token budget (mean_tokens = average lines delivered at that budget).
    with open(out_prefix + ".pareto.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["candidate", "kind", "point", "mean_tokens",
                         "recall", "path_recall", "pareto_front"])

        def front(points):
            keep = []
            for cost, recall in points:
                dominated = any(
                    recall is not None and recall2 is not None
                    and cost2 <= cost and recall2 >= recall
                    and (cost2 < cost or recall2 > recall)
                    for cost2, recall2 in points)
                keep.append(not dominated)
            return keep

        for name in candidates:
            block = report["candidates"][name]
            if block["status"] != "ok":
                continue
            d_points = [(k, block["depths"][str(k)]["recall"]) for k in depths]
            for (k, recall), ok in zip(d_points, front(d_points)):
                writer.writerow([name, "depth", k, k,
                                 round(recall, 4) if recall is not None else "",
                                 round(block["depths"][str(k)]["path_recall"], 4)
                                 if block["depths"][str(k)]["path_recall"] is not None
                                 else "", "yes" if ok else ""])
            b_points = [(b, block["budgets"][str(b)]["recall"]) for b in budgets]
            for (b, recall), ok in zip(b_points, front(b_points)):
                writer.writerow([name, "budget", b,
                                 round(block["budgets"][str(b)]["mean_lines"], 2)
                                 if block["budgets"][str(b)]["mean_lines"] is not None
                                 else "",
                                 round(recall, 4) if recall is not None else "",
                                 round(block["budgets"][str(b)]["path_recall"], 4)
                                 if block["budgets"][str(b)]["path_recall"] is not None
                                 else "", "yes" if ok else ""])

    print("candidates:", ", ".join(candidates))
    for name in candidates:
        block = report["candidates"][name]
        if block["status"] != "ok":
            print("%s: SKIPPED %s" % (name, block["reason"]))
            continue
        best_k = max(depths, key=lambda k: (block["depths"][str(k)]["recall"] or 0))
        m8 = block["depths"]["8"]["recall"]
        m16 = block["depths"][str(best_k)]["recall"]
        print("%s: recall@8=%.3f best recall@%d=%.3f path_recall@16=%.3f "
              "warm_p50=%.1fms" % (name, m8 if m8 is not None else float("nan"),
                                    best_k,
                                    m16 if m16 is not None else float("nan"),
                                    block["depths"][str(depths[-1])]["path_recall"] or 0,
                                    block["cost"]["warm_p50_ms"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
