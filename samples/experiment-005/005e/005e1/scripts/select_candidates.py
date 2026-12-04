"""005E.1 candidate selection from the development report (rules of
docs/experiment-005e.md, "Candidate-selection rule"), applied mechanically.

Usage: select_candidates.py DEVELOPMENT_REPORT.json OUT.json

Rule 1: among '+path' candidates with ranker hop, bm25 or hop-bm25, the
        highest multi-hop complete-path recall at depth 8.
Rule 2: the same among '+path' candidates with ranker hash or minilm, or pool
        hybrid-graph-hash-h1.
Rule 3: the '+adaptive' candidate with the highest overall path recall at
        depth 8; it enters 005E.4 only if that is no more than 0.05 below the
        rule-1 candidate's overall path recall at depth 8 AND its BUDGET
        tokens=512 mean_lines is lower than the rule-1 candidate's.
Rule 4 (ties): higher overall path recall at depth 8, then lower summed p50
        explore+rank+select latency (the PATHFIND line values), then no
        neural model, then name order.

Multi-hop recall at depth 8 is candidates.<c>.per_category.multihop
.path_recall["8"] (equal-weight mean over worlds), overall is
candidates.<c>.depths["8"].path_recall, as printed by run-retrieval.
"""
import gzip
import json
import sys



def load_json(path):
    """A JSON file, or its gzip-compressed archive copy (``.gz``)."""
    path = str(path)
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def metrics(report, name):
    block = report["candidates"][name]
    if block.get("status") != "ok":
        return None
    pf = block.get("pathfind") or {}
    latency = sum(pf.get(k) or 0.0 for k in ("explore_ms_p50", "rank_ms_p50",
                                             "select_ms_p50"))
    return {
        "name": name,
        "multihop@8": block["per_category"]["multihop"]["path_recall"]["8"],
        "overall@8": block["depths"]["8"]["path_recall"],
        "latency_p50_sum_ms": latency,
        "neural": "+minilm+" in name,
        "mean_lines@512": block["budgets"]["512"]["mean_lines"],
        "path_recall@512": block["budgets"]["512"]["path_recall"],
    }


def tie_key(m, primary):
    return (-m[primary], -m["overall@8"], m["latency_p50_sum_ms"],
            m["neural"], m["name"])


def choose(rows, primary):
    ranked = sorted(rows, key=lambda m: tie_key(m, primary))
    return ranked[0], ranked


def main(report_path, out_path):
    report = load_json(report_path)
    names = [n for n in report["candidate_names"] if n.count("+") == 2]
    rows = [m for m in (metrics(report, n) for n in names) if m is not None]
    parts = {m["name"]: m["name"].split("+") for m in rows}
    rule1_pool = [m for m in rows if parts[m["name"]][2] == "path"
                  and parts[m["name"]][1] in ("hop", "bm25", "hop-bm25")]
    rule2_pool = [m for m in rows if parts[m["name"]][2] == "path"
                  and (parts[m["name"]][1] in ("hash", "minilm")
                       or parts[m["name"]][0] == "hybrid-graph-hash-h1")]
    rule3_pool = [m for m in rows if parts[m["name"]][2] == "adaptive"]
    first, ranked1 = choose(rule1_pool, "multihop@8")
    second, ranked2 = choose(rule2_pool, "multihop@8")
    third, ranked3 = choose(rule3_pool, "overall@8")
    admitted = (third["overall@8"] >= first["overall@8"] - 0.05 - 1e-12
                and third["mean_lines@512"] < first["mean_lines@512"])
    skipped = [s for s in report.get("skipped", [])]
    result = {
        "report": report_path, "retrieval_id": report["retrieval_id"],
        "seeds": report["seeds"], "role": report["role"],
        "skipped_candidates": skipped,
        "rule1": first, "rule1_ranking": ranked1,
        "rule2": second, "rule2_ranking": ranked2,
        "rule3": third, "rule3_ranking": ranked3,
        "rule3_admitted_to_005e4": admitted,
        "rule3_check": {
            "overall@8_difference_vs_rule1": third["overall@8"] - first["overall@8"],
            "mean_lines@512": third["mean_lines@512"],
            "rule1_mean_lines@512": first["mean_lines@512"]},
    }
    json.dump(result, open(out_path, "w"), indent=1, sort_keys=True)
    f = "%-34s multihop@8=%.3f overall@8=%.3f lat_p50_sum=%.2fms lines@512=%.1f"
    for label, ranked in (("RULE1", ranked1), ("RULE2", ranked2), ("RULE3", ranked3)):
        for m in ranked[:5]:
            print(label, f % (m["name"], m["multihop@8"], m["overall@8"],
                              m["latency_p50_sum_ms"], m["mean_lines@512"]))
    print("SELECTED rule1=%s rule2=%s rule3=%s admitted=%s"
          % (first["name"], second["name"], third["name"], admitted))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
