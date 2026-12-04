"""005E pre-freeze audit probes: fixture corpora through search-corpus.

Usage: probes.py IVIK_ROOT OUT_FILE

Builds small fixture corpora (independent of the V3 generator) in a
temporary directory and runs each probe through ``IVIK_ROOT/ivik.py
search-corpus --trace``, writing the commands, stdout and the trace fields of
interest to OUT_FILE. Run once against the pre-audit tree and once against
the fixed tree to compare.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

QP = "Which faction controls the settlement where Ann Lee lives?"

P = {
    "chr": ("Ann Lee", 0, "Ann Lee is a pilot.", "Ann Lee is tall.",
            "Ann Lee lives in Port Zed on the planet Kor.",
            "Ann Lee is a member of the Night Club."),
    "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild."),
    "guild": ("Red Guild", 0, "The Red Guild is a faction."),
    "kor": ("Kor", 0, "Kor is cold."),
    "club": ("Night Club", 0, "The Night Club is a society."),
}
FIXTURES = {
    # A -> B -> A with an identical restatement in year 3.
    "restatement": {
        "chr": ("Ann Lee", 0, "Ann Lee is a pilot."),
        "c1": ("Census 1", 1, "Ann Lee lives in Port Zed on the planet Kor."),
        "c2": ("Census 2", 2, "In year 2, Ann Lee moved from Port Zed to Port Ash."),
        "c3": ("Census 3", 3, "Ann Lee lives in Port Zed on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild."),
        "ash": ("Port Ash", 0, "Port Ash is controlled by the Red Guild."),
        "kor": ("Kor", 0, "Kor is cold."),
    },
    # A dated statement inside an otherwise permitted (year-0) document.
    "dated": {
        "chr": ("Ann Lee", 0, "Ann Lee lives in Port Zed on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild.",
                 "From year 3, Port Zed is controlled by the Blue Guild."),
        "red": ("Red Guild", 0, "The Red Guild is a faction."),
        "blue": ("Blue Guild", 0, "The Blue Guild is a faction."),
    },
    "P": P,
    # Hub deletion: Port Zed's own document is absent; the faction's list
    # and the residence line still state the path.
    "hub-deleted": {
        "chr": P["chr"],
        "guild": ("Red Guild", 0, "The Red Guild is a faction.",
                  "Settlements controlled by the Red Guild: Port Zed."),
        "kor": P["kor"], "club": P["club"],
    },
    # Ambiguous alias.
    "alias": {
        "chr": ("Ann Lee", 0, "Ann Lee is also known as AL.", "Ann Lee is a pilot."),
        "bob": ("Bob Ray", 0, "Bob Ray is also known as AL.", "Bob Ray is a cook."),
    },
}
PROBES = [
    ("restatement", "graph-h2+hop+top", "Where does Ann Lee live?", 3, ["--depth", "20"]),
    ("restatement", "adjacency-h2+bm25+top", "Where does Ann Lee live?", 3, ["--depth", "20"]),
    ("dated", "adjacency-h2+bm25+top", QP, 2, ["--depth", "20"]),
    ("dated", "adjacency-h2+bm25+top", QP, 3, ["--depth", "20"]),
    ("dated", "explore-hash-h2+bm25+top", QP, 2, ["--depth", "20"]),
    ("dated", "hybrid-graph-hash-h1+bm25+top", QP, 2, ["--depth", "20"]),
    ("dated", "graph-h2+bm25+path", QP, 2, ["--depth", "20"]),
    ("dated", "graph-h2+bm25+path", QP, 3, ["--depth", "20"]),
    ("P", "graph-h2+bm25+adaptive", QP, 0, ["--depth", "50"]),
    ("P", "graph-h2+bm25+adaptive", QP, 0, ["--depth", "50", "--token-budget", "12"]),
    ("P", "graph-h2+bm25+top", QP, 0, ["--depth", "2"]),
    ("P", "graph-h2+bm25+path", QP, 0, ["--depth", "2"]),
    ("P", "graph-h2+bm25+path", QP, 0, ["--depth", "2", "--max-expansions", "3"]),
    ("hub-deleted", "graph-h2+bm25+path", QP, 0, ["--depth", "3"]),
    ("hub-deleted", "graph-id-h2+bm25+path", QP, 0, ["--depth", "3"]),
    ("hub-deleted", "adjacency-h2+bm25+path", QP, 0, ["--depth", "3"]),
    ("alias", "graph-id-h1+hop+top", "What does AL do?", 0, ["--depth", "5"]),
]
TRACE_KEYS = ("pool", "duplicates", "future_dated", "selected", "rejected_budget",
              "rejected_tokens", "stopped_early", "stop", "sufficiency",
              "initial_entities", "ambiguous")


def write(corpus, files):
    corpus.mkdir(parents=True)
    for name, (heading, year, *lines) in files.items():
        (corpus / (name + ".md")).write_text(
            "# %s\nYear: %d\n\n%s\n" % (heading, year, "\n".join(lines)))


def main(root, out):
    root = Path(root).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name, files in FIXTURES.items():
            write(tmp / name, files)
        env = dict(os.environ, IVIK_HOME=str(tmp / "home"))
        with open(out, "w") as handle:
            handle.write("# tree: %s\n" % root)
            for fixture, retriever, query, as_of, extra in PROBES:
                trace = tmp / "trace.json"
                if trace.exists():
                    trace.unlink()
                args = ["search-corpus", "--corpus", "<%s>" % fixture,
                        "--retriever", retriever, "--query", query,
                        "--as-of", str(as_of)] + extra
                real = [a if a != "<%s>" % fixture else str(tmp / fixture) for a in args]
                result = subprocess.run(
                    [sys.executable, str(root / "ivik.py")] + real + ["--trace", str(trace)],
                    cwd=str(root), env=env, capture_output=True, text=True, timeout=120)
                handle.write("\n$ ivik.py %s\n" % " ".join(
                    '"%s"' % a if " " in a else a for a in args))
                for line in result.stdout.splitlines():
                    if not line.startswith("LATENCY"):
                        handle.write(line + "\n")
                if result.returncode:
                    handle.write("exit=%d %s\n" % (result.returncode, result.stderr.strip()))
                if trace.exists():
                    record = json.loads(trace.read_text())
                    handle.write("TRACE %s\n" % json.dumps(
                        {k: (len(record[k]) if k in ("pool", "selected") else record.get(k, "<absent>"))
                         for k in TRACE_KEYS}, sort_keys=True))
            fixtures_out = Path(out).with_name("fixtures.json")
            fixtures_out.write_text(json.dumps(FIXTURES, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
