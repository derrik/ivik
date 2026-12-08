"""Summarize archived measurements and optionally export capacity figures."""

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    path = ROOT / name
    return json.loads(gzip.decompress(path.read_bytes()) if name.endswith(".gz") else path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    capacity = read("capacity/capacity.json.gz")
    groups = defaultdict(list)
    for cell in capacity:
        groups[cell["naming"], cell["dim"], cell["load_per_relation"], cell["arm"]].append(cell)
    cells = []
    for (naming, dim, load, arm), rows in sorted(groups.items()):
        entry = {"naming": naming, "dim": dim, "load": load, "arm": arm}
        for metric in ("recall", "composition", "absent"):
            entry[metric] = statistics.mean(r["metrics"][metric]["rate"] for r in rows)
        entry["update"] = statistics.mean(r["update_correct"] for r in rows)
        entry["forget"] = statistics.mean(r["forget_correct"] for r in rows)
        entry["interference"] = statistics.mean(r["interference"]["rate"] for r in rows)
        cells.append(entry)
    lm_results = [read(f"lm-poc/{split}.json.gz") for split in ("dev-pilot", "heldout")]
    lm_rows = [row for result in lm_results for row in result["rows"]]
    lm_audit = {"actual_model_forward_calls": read("lm-poc/report.json")["forward_calls"],
                "query_forward_calls_reported_in_v1_rows": sum(r["forward_calls"] for r in lm_rows),
                "unused_limit_forwards_in_v1": sum(r["truncated"] and r["tokens"][-1] != 151643 for r in lm_rows),
                "initial_key_forwards": sum(r["record_count"] for r in lm_results),
                "update_and_rollback_key_forwards": 4, "drift_forward_calls": 6,
                "note": "The actual total counter includes 93 unused forwards at the generation limit; corrected code avoids these without changing generated tokens."}
    assert lm_audit["actual_model_forward_calls"] == sum(lm_audit[k] for k in (
        "query_forward_calls_reported_in_v1_rows", "unused_limit_forwards_in_v1", "initial_key_forwards",
        "update_and_rollback_key_forwards", "drift_forward_calls"))
    lm_summary = {}
    for arm in ("base", "sparse-logit", "hidden-logit", "connected-context"):
        stats = {}
        for category in ("exact", "paraphrase", "composition", "wrong_relation", "near_name", "unrelated"):
            rows = [r for r in lm_rows if r["arm"] == arm and r["phase"] == "inserted" and r["category"] == category]
            stats[category] = {"correct": sum(r["correct"] for r in rows), "total": len(rows),
                               "fires": sum(r["fired"] for r in rows),
                               "changed_from_base": sum(not r["same_as_base"] for r in rows)}
        for phase in ("update", "rollback", "delete"):
            rows = [r for r in lm_rows if r["arm"] == arm and r["phase"] == phase and r["category"] in ("exact", "paraphrase")]
            stats[phase] = {"correct": sum(r["correct"] for r in rows), "total": len(rows),
                            "changed_from_base": sum(not r["same_as_base"] for r in rows),
                            "old_value_leaks": sum(r["old_value_leak"] for r in rows)}
        lm_summary[arm] = stats
    analysis = {"capacity": cells, "lm": lm_summary, "lm_runtime_audit": lm_audit}
    (ROOT / "analysis.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n")
    if args.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(2, 3, figsize=(12, 7), sharex=True, sharey=True)
        colors = {32: "#b55d18", 64: "#2166ac", 128: "#26815b"}
        for row, naming in enumerate(("opaque", "correlated")):
            for col, (metric, title) in enumerate((("recall", "Direct recall"), ("composition", "Two-hop recall"), ("absent", "Correct abstention"))):
                ax = axes[row, col]
                for dim in (32, 64, 128):
                    loads = [8, 32, 128, 512, 2048]
                    rates = [[c["metrics"][metric]["rate"] for c in groups[naming, dim, load, "matrix"]] for load in loads]
                    ax.plot(loads, [statistics.mean(r) for r in rates], marker="o", color=colors[dim], label=f"Matrix d={dim}")
                    ax.fill_between(loads, [min(r) for r in rates], [max(r) for r in rates], color=colors[dim], alpha=.12)
                ax.axhline(1, color="#333333", linestyle="--", linewidth=1.5, label="Sparse / connected")
                ax.set_xscale("log", base=2)
                ax.set_xticks([8, 32, 128, 512, 2048], [8, 32, 128, 512, 2048])
                ax.set_ylim(-.03, 1.06)
                ax.grid(alpha=.18)
                ax.set_title(title + ("\nOpaque names" if row == 0 else "\nCorrelated names"))
                if row == 1:
                    ax.set_xlabel("Associations per relation (same-time bucket)")
                if col == 0:
                    ax.set_ylabel("Fraction correct")
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False)
        fig.suptitle("Experiment 006: capacity under shared acquired facts", fontsize=15)
        fig.text(.5, .065, "Means over 3 seeds; shading shows the seed range. Total associations = 2 × load. Gates fixed at .55 / .25.", ha="center", fontsize=9)
        fig.tight_layout(rect=(0, .09, 1, .94))
        fig.savefig(ROOT / "capacity.png", dpi=160)
        fig.savefig(ROOT / "capacity.svg")
        svg = ROOT / "capacity.svg"
        svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    print(json.dumps(lm_audit, indent=2))


if __name__ == "__main__":
    main()
