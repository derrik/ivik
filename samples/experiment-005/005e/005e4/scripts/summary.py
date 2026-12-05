"""Plain-text summary of comparison.json (005E.4). Usage: summary.py EXPERIMENT_DIR"""
import json
from pathlib import Path
import sys


def f(v, fmt="%6.3f"):
    return fmt % v if v is not None else "%6s" % "-"


def ci(d):
    return "%+.3f [%+.3f, %+.3f]" % (d["estimate"], d["ci95"][0], d["ci95"][1])


def main(experiment):
    c = json.loads((Path(experiment) / "comparison.json").read_text())
    out = ["# 005E.4 summary (from comparison.json)", "",
           "%-32s %4s %-20s %6s %6s %6s %6s %6s %6s %8s %8s %7s %s" % (
               "arm", "n", "overall [Wilson95]", "fact", "abst", "mh", "corr", "path", "ev_r",
               "in_tok/q", "$/q", "lat_ms", "outcomes != ok")]
    for arm, s in c["arms"].items():
        m, bc = s["metrics"], s["by_category"]
        oc = {k: v for k, v in s["outcomes"].items() if k != "ok" and v}
        out.append("%-32s %4d %.3f [%.3f, %.3f]  %6.3f %6.3f %6.3f %6.3f %s %s %8.0f %8.4f %7.0f %s" % (
            arm, s["records"], s["overall_accuracy"], s["overall_wilson95"][0], s["overall_wilson95"][1],
            m["factual_answer_accuracy"], m["abstention_accuracy"], bc["multihop"]["accuracy"],
            bc["correction"]["accuracy"], f(m["complete_path_recall"]), f(m["evidence_recall"]),
            s["usage"]["input_tokens_per_question"]["mean"], s["usage"]["cost_usd_per_question"],
            s["latency_ms"]["end_to_end"]["mean"], oc or "-"))
    out += ["", "## Contrasts: first minus second; world-cluster bootstrap 95% over 7 worlds; "
                "pooled paired difference with exact McNemar p"]
    for label, x in c["contrasts"].items():
        o, mh = x["overall"], x["multihop"]
        out.append("%-40s overall %s | pooled %+.3f (n=%d, +%d/-%d, p=%.2g) | factual %s | abstention %s | multihop pooled %+.3f (n=%d, +%d/-%d, p=%.2g)" % (
            label, ci(x["world_bootstrap_overall_accuracy"]), o["difference"], o["n"], o["first_only"],
            o["second_only"], o["mcnemar_exact_p"], ci(x["world_bootstrap_factual_answer_accuracy"]),
            ci(x["world_bootstrap_abstention_accuracy"]), mh["difference"], mh["n"], mh["first_only"],
            mh["second_only"], mh["mcnemar_exact_p"]))
    out += ["", "## Pareto (factual accuracy against cost per question / mean latency)"]
    for arm, p in c["pareto"].items():
        out.append("%-32s cost_front=%s latency_front=%s" % (arm, p["on_cost_front"], p["on_latency_front"]))
    out += ["", "spend_usd %s" % json.dumps(c["spend_usd"])]
    text = "\n".join(out) + "\n"
    (Path(experiment) / "summary.txt").write_text(text)
    print(text)


if __name__ == "__main__":
    main(sys.argv[1])
