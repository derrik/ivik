"""005E.3 fixture checks for cases the 005B harness cannot script.

Usage: fixtures.py RETRIEVERS OUT_DIR   (run from the repository root)

Cases (hand-written corpora, independent of the V3 generator):

* alias-ambiguity: two people claim the alias "Red"; a third alias "Zed"
  is unique. Questions asked by alias.
* additive: Ann Lee is a member of the Night Club (year 0) and, from a
  year-2 register, also of the Star League (a second membership, not a
  replacement). Asked at as_of 1 and 3.
* dated: a year-0 settlement document states "From year 3, Port Zed is
  controlled by the Blue Guild." after the Red Guild line. Asked at as_of 2
  and 3 (the line must not appear at 2 and must supersede at 3).
* hub-deleted: Port Zed has no document of its own; the faction's control
  list and the residence line still state the path.

Each retriever answers each probe through ``ivik.py search-corpus --depth 8
--trace``. Recorded: the selected refs and texts, the trace fields, and
descriptive checks (does the selection contain the line(s) a complete answer
needs, a superseded/future line, ...). These are functional checks on
designed fixtures, not measurements over a population of worlds.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[5]
QF = "Which faction controls the settlement where Ann Lee lives?"

FIXTURES = {
    "alias-ambiguity": {
        "ann": ("Ann Lee", 0, "Ann Lee is also known as Red.", "Ann Lee lives in Port Zed on the planet Kor."),
        "bob": ("Bob Ray", 0, "Bob Ray is also known as Red.", "Bob Ray lives in Port Ash on the planet Kor."),
        "cy": ("Cy Moss", 0, "Cy Moss is also known as Zed.", "Cy Moss lives in Port Ash on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild."),
        "ash": ("Port Ash", 0, "Port Ash is controlled by the Blue Guild."),
        "kor": ("Kor", 0, "Kor is cold."),
        "red": ("Red Guild", 0, "The Red Guild is a faction."),
        "blue": ("Blue Guild", 0, "The Blue Guild is a faction."),
    },
    "additive": {
        "ann": ("Ann Lee", 0, "Ann Lee is a pilot.", "Ann Lee is a member of the Night Club."),
        "reg": ("Register 2", 2, "Ann Lee is a member of the Star League."),
        "club": ("Night Club", 0, "The Night Club is a society."),
        "league": ("Star League", 0, "The Star League is a society."),
    },
    "dated": {
        "ann": ("Ann Lee", 0, "Ann Lee lives in Port Zed on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild.",
                 "From year 3, Port Zed is controlled by the Blue Guild."),
        "kor": ("Kor", 0, "Kor is cold."),
        "red": ("Red Guild", 0, "The Red Guild is a faction."),
        "blue": ("Blue Guild", 0, "The Blue Guild is a faction."),
    },
    "hub-deleted": {
        "ann": ("Ann Lee", 0, "Ann Lee is a pilot.", "Ann Lee lives in Port Zed on the planet Kor."),
        "red": ("Red Guild", 0, "The Red Guild is a faction.",
                "Settlements controlled by the Red Guild: Port Zed."),
        "kor": ("Kor", 0, "Kor is cold."),
    },
}

# (fixture, label, question, as_of, required lines (all needed), forbidden lines)
PROBES = [
    ("alias-ambiguity", "ambiguous-alias", "Where does Red live?", 0, [], []),
    ("alias-ambiguity", "unique-alias", "Where does Zed live?", 0,
     ["Cy Moss lives in Port Ash on the planet Kor."], []),
    ("additive", "before-second-membership", "Which organizations is Ann Lee a member of?", 1,
     ["Ann Lee is a member of the Night Club."], ["Ann Lee is a member of the Star League."]),
    ("additive", "after-second-membership", "Which organizations is Ann Lee a member of?", 3,
     ["Ann Lee is a member of the Night Club.", "Ann Lee is a member of the Star League."], []),
    ("dated", "before-date", QF, 2,
     ["Ann Lee lives in Port Zed on the planet Kor.", "Port Zed is controlled by the Red Guild."],
     ["From year 3, Port Zed is controlled by the Blue Guild."]),
    ("dated", "after-date", QF, 3,
     ["Ann Lee lives in Port Zed on the planet Kor.", "From year 3, Port Zed is controlled by the Blue Guild."],
     []),
    ("hub-deleted", "hub-path", QF, 0,
     ["Ann Lee lives in Port Zed on the planet Kor.", "Settlements controlled by the Red Guild: Port Zed."], []),
]
STALE = {("dated", "after-date"): "Port Zed is controlled by the Red Guild."}


def write(corpus, files):
    corpus.mkdir(parents=True)
    for name, (heading, year, *lines) in files.items():
        (corpus / (name + ".md")).write_text("# %s\nYear: %d\n\n%s\n" % (heading, year, "\n".join(lines)))


def main(retrievers, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    text = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name, files in FIXTURES.items():
            write(tmp / name, files)
        env = dict(os.environ, IVIK_HOME=str(tmp / "home"))
        for fixture, label, question, as_of, required, forbidden in PROBES:
            for retriever in retrievers:
                args = ["search-corpus", "--corpus", str(tmp / fixture), "--retriever", retriever,
                        "--query", question, "--as-of", str(as_of), "--depth", "8"]
                trace_path = tmp / "trace.json"
                if trace_path.exists():
                    trace_path.unlink()
                if "+" in retriever:
                    args += ["--trace", str(trace_path)]
                proc = subprocess.run([sys.executable, str(ROOT / "ivik.py")] + args, cwd=str(ROOT),
                                      env=env, capture_output=True, text=True, timeout=120)
                hits = [line.split(" ", 4) for line in proc.stdout.splitlines() if line.startswith("HIT ")]
                texts = [h[4] for h in hits]
                trace = json.loads(trace_path.read_text()) if trace_path.exists() else None
                row = {
                    "fixture": fixture, "probe": label, "retriever": retriever, "question": question,
                    "as_of": as_of, "exit": proc.returncode, "stderr": proc.stderr.strip()[-300:],
                    "refs": [h[2] for h in hits], "texts": texts,
                    "complete": all(r in texts for r in required) if required else None,
                    "forbidden_returned": [f for f in forbidden if f in texts],
                    "stale_returned": STALE.get((fixture, label)) in texts if (fixture, label) in STALE else None,
                    "other_lines": [t for t in texts if t not in required],
                    "trace": None if trace is None else {k: trace.get(k) for k in (
                        "initial_entities", "ambiguous", "pool", "selected", "stop", "future_dated",
                        "duplicates", "sufficiency")},
                    "identity": next((l for l in proc.stdout.splitlines() if l.startswith("IDENTITY")), None),
                }
                results.append(row)
                text.append("%-16s %-26s %-40s as_of=%d complete=%s forbidden=%s stale=%s hits=%d %s" % (
                    fixture, label, retriever, as_of, row["complete"], row["forbidden_returned"] or "-",
                    row["stale_returned"], len(hits), row["identity"] or ""))
    (out / "fixtures.json").write_text(json.dumps({"fixtures": FIXTURES, "probes": PROBES, "results": results},
                                                  indent=1, sort_keys=True) + "\n")
    (out / "fixtures.txt").write_text("\n".join(text) + "\n")
    print("\n".join(text))


if __name__ == "__main__":
    main(sys.argv[1].split(","), sys.argv[2])
