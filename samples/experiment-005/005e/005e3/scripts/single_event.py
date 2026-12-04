"""Summarize the 005E.3 single-event checks (run-lifecycle --seed S --event E).

Usage: single_event.py SINGLE_EVENT_LOG [RESULTS_DIR]

RESULTS_DIR holds archived copies of the result files as <lc-id>.json;
without it the RESULT paths in the log (under IVIK_HOME) are read.

run-lifecycle's CLASSIFY verdicts score answers by exact match. For
retrieval-only candidates the "answer" is the concatenated retrieved lines,
so those verdicts are uninformative here. This reports the retrieval metric
instead: complete-path recall per phase and probe, over the probes whose
truth is available (the "current" probe is unavailable before the event
document is added and after it is deleted, by design). It also counts the
REBUILD match lines and exit statuses.
"""
import collections
import json
import sys


def main(log, results_dir=None):
    lines = open(log).read().splitlines()
    paths = [l.split()[1] for l in lines if l.startswith("RESULT ")]
    if results_dir:
        paths = ["%s/%s.json" % (results_dir, p.rstrip("/").split("/")[-2]) for p in paths]
    rebuild = collections.Counter(l.split()[2] for l in lines if l.startswith("REBUILD "))
    exits = collections.Counter(l.split()[-1] for l in lines if l.startswith("EXIT "))
    agg = collections.defaultdict(list)
    for p in paths:
        for c in json.load(open(p))["candidates"]:
            for phase, probes in c["phases"].items():
                for label, rec in probes.items():
                    agg[(c["name"], phase, label)].append(rec)
    print("results=%d rebuild=%s exits=%s" % (len(paths), dict(rebuild), dict(exits)))
    print("%-24s %s" % ("candidate", "  ".join("%s/%s" % (ph, lab) for ph in ("before", "after-update", "after-delete")
                                             for lab in ("historical", "current"))))
    for name in sorted({k[0] for k in agg}):
        cells = []
        for phase in ("before", "after-update", "after-delete"):
            for label in ("historical", "current"):
                recs = agg[(name, phase, label)]
                avail = [r["complete_path_recall"] for r in recs if r["available"]]
                cells.append("%.2f (n=%d)" % (sum(avail) / len(avail), len(avail)) if avail
                             else "unavailable (n=%d)" % len(recs))
        print("%-24s %s" % (name, "  ".join(cells)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
