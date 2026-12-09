#!/usr/bin/env python3
"""006.4 paired contrasts over a compiled run and its diagnostics.

Usage: analyze.py REPORT_JSON [DIAGNOSE_JSON]

From the CLI report (``run-retrieval --compiled --backend weaver``):
- **K1** knowledge dependence: text − none.
- **K2** control validity: prefix-cache − text, which should be 0 with
  identical answers.
- **P1/P2** the primary contrasts: neural − text and neural −
  prefix-cache. These are the CLI's COMPARE lines, recomputed here.
- Revision behaviour per arm: correct, stale, and other.

From the diagnostics on the same seeds (``diagnose.py --heldout``), each
variant (delivered, gold-only) gives these secondary contrasts:
- **S1** modular cost: all − text;
- **S2** layer restriction: 8-15 − all;
- **S3** dev-selected range: 8-23 − text;
- **S4** determinism: whether the diagnostics' 8-15 answers equal the
  CLI's neural answers question by question (delivered only);
- the cloze recall rate per range.

Every contrast is a paired world-cluster difference of accuracy. Its 95%
interval is a bootstrap over worlds with 2000 replicates and seed
20261208, the CLI's settings. An interval that includes 0 is not evidence
of equivalence.
"""

import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))

from ivik.evaluation.uncertainty import interval  # noqa: E402

REPLICATES, SEED = 2000, 20261208


def contrast(label, rows, arm, base, key):
    """Print the paired world-cluster contrast arm − base."""
    per = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        world = per[row["seed"]]
        world[0] += key(row, arm)
        world[1] += key(row, base)
        world[2] += 1
    seeds = sorted(per)
    deltas = [(per[s][0] - per[s][1]) / per[s][2] for s in seeds]
    a = sum(per[s][0] for s in seeds) / sum(per[s][2] for s in seeds)
    b = sum(per[s][1] for s in seeds) / sum(per[s][2] for s in seeds)
    ci = interval(deltas, REPLICATES, SEED)["ci95"] or [deltas[0]] * 2
    line = ("%s %s=%.3f %s=%.3f delta=%+.3f low=%+.3f high=%+.3f worlds=%d"
            % (label, arm, a, base, b, sum(deltas) / len(deltas), ci[0],
               ci[1], len(seeds)))
    print(line)
    return line


def main(report_path, diagnose_path=None):
    with open(report_path) as handle:
        report = json.load(handle)
    by = defaultdict(dict)
    for record in report["records"]:
        by[(record["seed"], record["question_id"])][record["arm"]] = record
    rows = [{"seed": s, "question_id": q, "workload": arms["text"]["workload"],
             "arms": arms} for (s, q), arms in sorted(by.items())]

    def correct(row, arm):
        return int(bool(row["arms"][arm]["correct"]))

    print("RUN %s worlds=%d questions=%d" % (
        os.path.basename(os.path.dirname(report_path)),
        len({r["seed"] for r in rows}), len(rows)))
    contrast("K1", rows, "text", "none", correct)
    contrast("K2", rows, "prefix-cache", "text", correct)
    same = sum(r["arms"]["prefix-cache"]["answer"] == r["arms"]["text"]
               ["answer"] for r in rows)
    print("K2-AGREEMENT prefix-cache text same_answer=%d/%d"
          % (same, len(rows)))
    contrast("P1", rows, "neural", "text", correct)
    contrast("P2", rows, "neural", "prefix-cache", correct)
    revised = [r for r in rows if r["workload"] == "revision"]
    for arm in ("text", "prefix-cache", "neural"):
        outcomes = defaultdict(int)
        for row in revised:
            outcomes[row["arms"][arm]["stage"] or "correct"] += 1
        print("REVISION %s %s" % (arm, " ".join(
            "%s=%d" % kv for kv in sorted(outcomes.items()))))
    if not diagnose_path:
        return
    with open(diagnose_path) as handle:
        diagnosed = json.load(handle)
    for variant in ("delivered", "gold-only"):
        drows = [r for r in diagnosed["questions"]
                 if r["variant"] == variant]

        def right(row, arm):
            return int(row["answers"][arm] == row["expected"])
        ranges = diagnosed["ranges"]
        if "all" in ranges:
            contrast("S1-%s" % variant, drows, "all", "text", right)
        if "all" in ranges and "8-15" in ranges:
            contrast("S2-%s" % variant, drows, "8-15", "all", right)
        if "8-23" in ranges:
            contrast("S3-%s" % variant, drows, "8-23", "text", right)
    if "8-15" in diagnosed["ranges"]:
        drows = {(r["seed"], r["question_id"]): r
                 for r in diagnosed["questions"] if r["variant"] == "delivered"}
        keys = [k for k in by if k in drows]
        same = sum(drows[k]["answers"]["8-15"] == by[k]["neural"]["answer"]
                   for k in keys)
        same_text = sum(drows[k]["answers"]["text"] == by[k]["text"]["answer"]
                        for k in keys)
        print("S4 diagnose-8-15 cli-neural same_answer=%d/%d "
              "diagnose-text cli-text same_answer=%d/%d"
              % (same, len(keys), same_text, len(keys)))
    cloze = diagnosed["cloze"]
    arms = list(cloze[0]["answers"])
    print("CLOZE n=%d %s" % (len(cloze), " ".join(
        "%s=%.3f" % (a, sum(tuple(r["answers"][a] or ()) == tuple(r["target"])
                            for r in cloze) / len(cloze)) for a in arms)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
