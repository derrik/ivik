"""EXPLORATORY (not preregistered): how much of path selection's recall comes
from the lexical concept-coverage term of the path order?

Usage: ablation_coverage.py REPORT.json[.gz] OUT.json

The path selector orders candidate paths by (covered query concepts desc,
length asc, summed score desc, refs asc). Concept coverage is lexical (query
tokens or 4-character prefixes found in the path's lines), and V3 questions
are templates whose words often occur in the supporting lines. This script
re-runs pathfinders in-process on the frozen evaluation worlds with the
coverage term removed from the *path order only* (``_path_key`` without its
first element; concepts still reported), leaving pool, ranking and the
connectivity constraint unchanged, and scores path recall at each depth with
FactIndex. Variants: original (reproduces the report), no_coverage (length
ascending first: every one-line path precedes every longer path), and
longest_first (longest connected path first, no lexical term). The beam
search inside path enumeration uses the same key, as in the selector. It does not modify ivik/; the change is a monkeypatch inside this
process.
"""
import gzip
import json
from pathlib import Path
import statistics
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from ivik.pathfinder import select  # noqa: E402
from ivik.pathfinder.candidate import PathfinderCandidate  # noqa: E402
from ivik.render import write_corpus  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402

CANDIDATES = ("graph-h2+hop+path", "graph-h2+bm25+path", "graph-h2+hash+path",
              "adjacency-h2+hop+path", "adjacency-h2+bm25+path")
DEPTHS = (1, 3, 5, 8, 16)
ORIGINAL_KEY = select._path_key


def no_coverage_key(entry):
    _path, record = entry
    return (len(record["refs"]), -record["score"], record["refs"])


def longest_first_key(entry):
    """Connectivity without lexical coverage: longest connected path first."""
    _path, record = entry
    return (-len(record["refs"]), -record["score"], record["refs"])


VARIANTS = {"original": ORIGINAL_KEY, "no_coverage": no_coverage_key, "longest_first": longest_first_key}


def load(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as handle:
        return json.load(handle)


def run(report, variant):
    select._path_key = VARIANTS[variant]
    out = {}
    for name in CANDIDATES:
        per_world = {k: {"all": [], "multihop": []} for k in DEPTHS}
        for seed in report["seeds"]:
            world = build_world(seed, report["size"], report["mutations"], report["per_category"])
            corpus = tempfile.mkdtemp(prefix="005e-ablation-")
            write_corpus(world["documents"], corpus)
            cand = PathfinderCandidate(name)
            cand.ingest(corpus, {})
            values = {k: {"all": [], "multihop": []} for k in DEPTHS}
            for q in world["questions"]:
                if not world["truth"][q["id"]]["available"]:
                    continue
                multi = cand.search_multi(q["question"], q["as_of"], line_budgets=DEPTHS)
                path = world["proofs"][q["id"]]["path"]
                for k in DEPTHS:
                    refs = [{"document": h[1], "line": h[2]} for h in multi["selections"]["d%d" % k]]
                    pr = world["facts"].retrieval_metrics(path, q["as_of"], refs, True)["complete_path_recall"]
                    values[k]["all"].append(pr)
                    if q["category"] == "multihop":
                        values[k]["multihop"].append(pr)
            cand.close()
            for k in DEPTHS:
                for cat in ("all", "multihop"):
                    per_world[k][cat].append(statistics.mean(values[k][cat]))
        out[name] = {str(k): {cat: statistics.mean(v) for cat, v in per_world[k].items()} for k in DEPTHS}
    select._path_key = ORIGINAL_KEY
    return out


def main(report_path, out_path):
    report = load(report_path)
    result = {"label": "EXPLORATORY - not preregistered", "report": report["retrieval_id"],
              "worlds": len(report["seeds"]), "depths": DEPTHS,
              **{v: run(report, v) for v in VARIANTS}}
    Path(out_path).write_text(json.dumps(result, indent=1) + "\n")
    for name in CANDIDATES:
        for v in VARIANTS:
            line = ["k%d mh %.3f all %.3f" % (k, result[v][name][str(k)]["multihop"], result[v][name][str(k)]["all"])
                    for k in DEPTHS]
            print("%-26s %-14s %s" % (name, v, "  ".join(line)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
