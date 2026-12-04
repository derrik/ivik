"""Pathfinder core: components, pool identity, budgets and search-corpus."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QP = "Which faction controls the settlement where Ann Lee lives?"
CORPUS_P = {
    "chr": ("Ann Lee", "Ann Lee is a pilot.", "Ann Lee is tall.",
            "Ann Lee lives in Port Zed on the planet Kor.",
            "Ann Lee is a member of the Night Club."),
    "port": ("Port Zed", "Port Zed is controlled by the Red Guild."),
    "guild": ("Red Guild", "The Red Guild is a faction."),
    "kor": ("Kor", "Kor is cold."),
    "club": ("Night Club", "The Night Club is a society."),
}


class PathfinderSearch(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        for name, (heading, *lines) in CORPUS_P.items():
            (self.corpus / (name + ".md")).write_text(
                "# %s\nYear: 0\n\n%s\n" % (heading, "\n".join(lines)),
                encoding="utf-8")
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "ivik.py"), *args], cwd=self.root,
            env=self.env, capture_output=True, text=True, timeout=60)

    def search(self, retriever, *extra):
        return self.run_cli("search-corpus", "--corpus", str(self.corpus),
                            "--retriever", retriever, "--query", QP,
                            "--as-of", "0", *extra)

    def hits(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return [line.split(" ", 4) for line in result.stdout.splitlines()
                if line.startswith("HIT ")]

    def test_components(self):
        lines = self.run_cli("list-retrievers", "--components").stdout.splitlines()
        self.assertEqual(len(lines), 29)
        self.assertEqual(lines[16], "POOL graph-id-h1 architecture=graph-id")
        self.assertEqual(lines[23], "RANKER minilm model=minilm")

    def test_rankers_share_the_pool_and_hop_top_keeps_explorer_order(self):
        explorer = self.hits(self.search("graph-h2", "--depth", "100"))
        for ranker in ("hop", "bm25", "hash", "hop-bm25"):
            hits = self.hits(self.search("graph-h2+%s+top" % ranker,
                                         "--depth", "100"))
            self.assertEqual({h[2] for h in hits}, {h[2] for h in explorer})
            if ranker == "hop":
                self.assertEqual([h[4] for h in hits], [h[4] for h in explorer])

    def test_budgets_and_trace(self):
        for selector in ("top", "mmr", "path", "adaptive"):
            trace = self.root / "trace.json"
            result = self.search("graph-h2+bm25+" + selector, "--depth", "50",
                                 "--token-budget", "12", "--trace", str(trace))
            hits = self.hits(result)
            self.assertLessEqual(sum(len(h[4].split()) for h in hits), 12)
            record = json.loads(trace.read_text(encoding="utf-8"))
            self.assertEqual(record["budgets"], {"lines": 50, "tokens": 12})
            self.assertEqual(record["initial_entities"], ["Ann Lee"])
            # 005E pre-freeze audit: lines left by an adaptive early stop are
            # counted in stopped_early, not as budget rejections.
            self.assertEqual(len(record["selected"]) + record["rejected_budget"]
                             + record["stopped_early"], len(record["pool"]))
            if selector != "adaptive":
                self.assertEqual(record["stopped_early"], 0)
            self.assertTrue(record["traversed_relationships"])

    def test_path_selector_keeps_the_later_hop_fact(self):
        trace = self.root / "trace.json"
        hits = self.hits(self.search("graph-h2+bm25+path", "--depth", "2",
                                     "--trace", str(trace)))
        self.assertEqual([h[2] for h in hits], ["chr.md:6", "port.md:4"])
        record = json.loads(trace.read_text(encoding="utf-8"))
        self.assertEqual(record["selected"], ["chr.md:6", "port.md:4"])
        self.assertIn(["chr.md:6", "port.md:4"],
                      [path["refs"] for path in record["paths"]])

    def test_adaptive_stops_on_low_marginal_value(self):
        result = self.search("graph-h2+bm25+adaptive", "--depth", "50")
        self.assertIn(" stop=low-marginal-value ", result.stdout)

    def test_identity_pool_keeps_entities_without_documents(self):
        (self.corpus / "port.md").unlink()
        (self.corpus / "kor.md").unlink()
        result = self.search("graph-id-h2+hop+top")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("IDENTITY entities=5 heading=3 assertion_only=2 "
                      "ambiguous=0", result.stdout.splitlines())

    def test_errors(self):
        for retriever, extra, message in (
                ("graph-h2", ("--token-budget", "5"),
                 "option requires a pathfinder retriever: --token-budget"),
                ("graph-h2+bm25+top", ("--token-budget", "0"),
                 "--token-budget must be at least 1"),
                ("graph-h2+bm99+top", (),
                 "unknown retriever: graph-h2+bm99+top"),
                ("graph-h2+minilm+top", (),
                 "retriever unavailable: graph-h2+minilm+top: "
                 "model artifacts missing: minilm")):
            result = self.search(retriever, *extra)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr.strip(), "error: " + message)


if __name__ == "__main__":
    unittest.main()
