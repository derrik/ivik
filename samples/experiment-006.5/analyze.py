"""Experiment 006.5: compute the preregistered held-out criteria.

    analyze.py REPORT_JSON EVALUATE_JSON

REPORT_JSON is the frozen CLI run's report (H-CLI), EVALUATE_JSON is the
evaluate.py --heldout output on the same seeds (H-EVAL). Criteria follow
PREREGISTRATION.md: V1-V3 validity, A-C primary, D-E secondary. Every
interval is a paired world-cluster bootstrap, 2000 replicates, seed
20261208 (the same function the CLI and evaluate.py use).
"""

import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from ivik.evaluation.uncertainty import interval  # noqa: E402

MARGIN = 0.05


def contrast(rows, score, arm, base):
    """Mean over worlds of the per-world mean of score(arm) - score(base)."""
    per = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        world = per[row["seed"]]
        world[0] += score(row, arm)
        world[1] += score(row, base)
        world[2] += 1
    seeds = sorted(per)
    deltas = [(per[s][0] - per[s][1]) / per[s][2] for s in seeds]
    ci = interval(deltas, 2000, 20261208)["ci95"] or [deltas[0]] * 2
    return sum(deltas) / len(deltas), ci[0], ci[1]


def fmt(est):
    return "%+.3f [%+.3f, %+.3f]" % est


def verdict(low, high, threshold):
    if low > threshold:
        return "PASS"
    if high < threshold:
        return "FAIL"
    return "INCONCLUSIVE (interval includes %+.2f)" % threshold


def main(report_path, evaluate_path):
    report = json.load(open(report_path))
    results = json.load(open(evaluate_path))

    cli = defaultdict(dict)
    for record in report["records"]:
        cli[(record["seed"], record["question_id"])][record["arm"]] = record
    cli_rows = [{"seed": s, "question_id": q, "arms": a}
                for (s, q), a in sorted(cli.items())]

    print("== Validity")
    same = sum(r["arms"]["prefix-cache"]["answer"]
               == r["arms"]["text"]["answer"] for r in cli_rows)
    print("V1 prefix-cache == text answers: %d/%d %s"
          % (same, len(cli_rows), "PASS" if same == len(cli_rows) else "FAIL"))
    audit = report["audit"]
    unchanged = audit["parameter_sha256"] == audit["parameter_sha256_at_start"]
    print("V2 CLI audit parameter_sha256=%s unchanged=%s; H-EVAL "
          "backbone_unchanged=%s %s"
          % (audit["parameter_sha256"][:16], unchanged,
             results.get("backbone_unchanged"),
             "PASS" if unchanged and results.get("backbone_unchanged")
             else "FAIL"))
    rows = results["questions"]
    matched = [r for r in rows if (r["seed"], r["question_id"]) in cli]
    v3 = sum(r["answers"]["adapted-8-15"]
             == cli[(r["seed"], r["question_id"])]["neural"]["answer"]
             for r in matched)
    print("V3 H-EVAL adapted-8-15 == H-CLI neural answers: %d/%d (of %d "
          "H-EVAL rows) %s" % (v3, len(matched), len(rows),
                               "PASS" if v3 == len(rows) == len(cli_rows)
                               else "FAIL"))
    text_same = sum(r["answers"]["text"]
                    == cli[(r["seed"], r["question_id"])]["text"]["answer"]
                    for r in matched)
    print("   (descriptive) H-EVAL text == H-CLI text answers: %d/%d"
          % (text_same, len(matched)))

    print("\n== Primary")

    def cli_right(row, arm):
        return int(bool(row["arms"][arm]["correct"]))
    a = contrast(cli_rows, cli_right, "neural", "text")
    print("A  adapted-8-15 (CLI neural) - text, accuracy: %s  -> %s"
          % (fmt(a), verdict(a[1], a[2], -MARGIN)))
    print("   CLI COMPARE neural text (primary source): %s" % json.dumps(
        report["comparison"]["comparisons"]["text"], sort_keys=True))

    cf = [r for r in rows if r["counterfactual"]]
    configs = [c["name"] for c in results["configs"]]

    def original(row, arm):
        if arm == "none":
            # none never sees the edit: its answer on the unedited
            # question is what it would say from priors.
            return int(row["answers"]["none"] == str(row["expected"]))
        return int(row["counterfactual"]["answers"][arm]
                   == str(row["expected"]))

    def follow(row, arm):
        return int(row["counterfactual"]["answers"][arm]
                   == row["counterfactual"]["expected"])
    rate = {arm: sum(original(r, arm) for r in cf) / len(cf)
            for arm in ["none", "text"] + configs}
    b_pass = rate["adapted-8-15"] <= rate["none"] + MARGIN
    print("B  counterfactual answered with the unedited value (n=%d): %s"
          % (len(cf), " ".join("%s=%.3f" % kv for kv in rate.items())))
    print("   adapted-8-15 %.3f <= none %.3f + %.2f -> %s"
          % (rate["adapted-8-15"], rate["none"], MARGIN,
             "PASS" if b_pass else "FAIL"))
    print("   (descriptive) adapted-8-15 - none: %s"
          % fmt(contrast(cf, original, "adapted-8-15", "none")))
    rates = {arm: sum(follow(r, arm) for r in cf) / len(cf)
             for arm in ["text"] + configs}
    print("   counterfactual follow rates: %s"
          % " ".join("%s=%.3f" % kv for kv in rates.items()))
    c = contrast(cf, follow, "adapted-8-15", "text")
    print("C  counterfactual follow, adapted-8-15 - text: %s  -> %s"
          % (fmt(c), verdict(c[1], c[2], -MARGIN)))

    print("\n== Secondary")

    def right(row, arm):
        return int(row["answers"][arm] == str(row["expected"]))
    d = contrast(rows, right, "adapted-8-15", "untrained-8-15")
    print("D  adapted-8-15 - untrained-8-15, accuracy: %s  -> %s"
          % (fmt(d), verdict(d[1], d[2], 0.0)))
    print("E  adapted-8-15 - adapted-all, accuracy: %s"
          % fmt(contrast(rows, right, "adapted-8-15", "adapted-all")))
    print("E  adapted-8-15 - adapted-all, counterfactual follow: %s"
          % fmt(contrast(cf, follow, "adapted-8-15", "adapted-all")))

    print("\n== Descriptive (H-EVAL)")
    arms = ["text", "none"] + configs
    print("accuracy n=%d %s" % (len(rows), " ".join(
        "%s=%.3f" % (arm, sum(right(r, arm) for r in rows) / len(rows))
        for arm in arms)))
    for arm in configs:
        print("  %s - text accuracy: %s"
              % (arm, fmt(contrast(rows, right, arm, "text"))))
        print("  %s - text follow:   %s"
              % (arm, fmt(contrast(cf, follow, arm, "text"))))
    for w in sorted({r["workload"] for r in rows}):
        sub = [r for r in rows if r["workload"] == w]
        sub_cf = [r for r in sub if r["counterfactual"]]
        line = "  %-21s n=%3d correct %s" % (w, len(sub), " ".join(
            "%s=%d" % (arm, sum(right(r, arm) for r in sub)) for arm in arms))
        if sub_cf:
            line += " | cf n=%d follow %s" % (len(sub_cf), " ".join(
                "%s=%d" % (arm, sum(follow(r, arm) for r in sub_cf))
                for arm in ["text"] + configs))
        print(line)
    clozes = results["cloze"]
    print("cloze n=%d %s" % (len(clozes), " ".join(
        "%s=%.3f" % (arm, sum(r["answers"][arm] == r["target"]
                              for r in clozes) / len(clozes))
        for arm in arms)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
