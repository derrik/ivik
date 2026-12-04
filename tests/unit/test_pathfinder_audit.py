"""Experiment 005E pre-freeze audit: regression tests for the fixes.

* a restated sentence in a later document is not a duplicate (A -> B -> A);
* a line dated after as_of inside an earlier document is not in the pool;
* adaptive early stops are not reported as budget rejections;
* the token-budget oracle (controller side) and its report lines;
* per-selection latency and path counts from search_multi.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ivik.evaluation.oracle import (minimum_hitting_tokens, token_failure_class,
                                    token_feasible)

ROOT = Path(__file__).resolve().parents[2]


def write(corpus, files):
    for name, (heading, year, *lines) in files.items():
        (corpus / (name + ".md")).write_text(
            "# %s\nYear: %d\n\n%s\n" % (heading, year, "\n".join(lines)),
            encoding="utf-8")


class CliCase(unittest.TestCase):
    FILES = {}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        write(self.corpus, self.FILES)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"))

    def search(self, retriever, query, as_of, *extra):
        result = subprocess.run(
            [sys.executable, str(ROOT / "ivik.py"), "search-corpus",
             "--corpus", str(self.corpus), "--retriever", retriever,
             "--query", query, "--as-of", str(as_of), *extra],
            cwd=self.root, env=self.env, capture_output=True, text=True,
            timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    @staticmethod
    def refs(lines):
        return [line.split()[2] for line in lines if line.startswith("HIT ")]


class RestatementIsNotDuplicate(CliCase):
    # A -> B -> A: the year-3 restatement is identical to the year-1 line.
    FILES = {
        "chr": ("Ann Lee", 0, "Ann Lee is a pilot."),
        "c1": ("Census 1", 1, "Ann Lee lives in Port Zed on the planet Kor."),
        "c2": ("Census 2", 2, "In year 2, Ann Lee moved from Port Zed to Port Ash."),
        "c3": ("Census 3", 3, "Ann Lee lives in Port Zed on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild."),
        "ash": ("Port Ash", 0, "Port Ash is controlled by the Red Guild."),
        "kor": ("Kor", 0, "Kor is cold."),
    }

    def test_later_restatement_survives(self):
        for retriever in ("graph-h2+hop+top", "adjacency-h2+bm25+top",
                          "graph-id-h2+bm25+path"):
            refs = self.refs(self.search(retriever, "Where does Ann Lee live?",
                                         3, "--depth", "20"))
            self.assertIn("c3.md:4", refs, retriever)

    def test_same_year_duplicate_still_dropped(self):
        write(self.corpus, {"c4": ("Census 4", 3,
                                   "Ann Lee lives in Port Zed on the planet Kor.")})
        lines = self.search("graph-h2+hop+top", "Where does Ann Lee live?", 3,
                            "--depth", "20")
        refs = self.refs(lines)
        self.assertEqual(len([r for r in refs if r in ("c3.md:4", "c4.md:4")]), 1)
        self.assertTrue(any(" duplicates=1 " in line for line in lines
                            if line.startswith("PATHFIND ")))


class FutureDatedStatement(CliCase):
    FILES = {
        "chr": ("Ann Lee", 0, "Ann Lee lives in Port Zed on the planet Kor."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild.",
                 "From year 3, Port Zed is controlled by the Blue Guild."),
        "red": ("Red Guild", 0, "The Red Guild is a faction."),
        "blue": ("Blue Guild", 0, "The Blue Guild is a faction."),
    }
    QUERY = "Which faction controls the settlement where Ann Lee lives?"

    def test_not_in_pool_before_its_date(self):
        for retriever in ("adjacency-h2+bm25+top", "explore-hash-h2+bm25+top",
                          "hybrid-graph-hash-h1+hash+mmr",
                          "graph-id-h2+bm25+path"):
            before = self.refs(self.search(retriever, self.QUERY, 2,
                                           "--depth", "20"))
            after = self.refs(self.search(retriever, self.QUERY, 3,
                                          "--depth", "20"))
            self.assertNotIn("port.md:5", before, retriever)
            self.assertIn("port.md:5", after, retriever)

    def test_trace_counts_future_dated(self):
        trace = self.root / "trace.json"
        self.search("adjacency-h2+bm25+top", self.QUERY, 2, "--depth", "20",
                    "--trace", str(trace))
        self.assertEqual(json.loads(trace.read_text())["future_dated"], 1)


class AdaptiveStopIsNotBudgetRejection(CliCase):
    FILES = {
        "chr": ("Ann Lee", 0, "Ann Lee is a pilot.", "Ann Lee is tall.",
                "Ann Lee lives in Port Zed on the planet Kor.",
                "Ann Lee is a member of the Night Club."),
        "port": ("Port Zed", 0, "Port Zed is controlled by the Red Guild."),
        "guild": ("Red Guild", 0, "The Red Guild is a faction."),
        "kor": ("Kor", 0, "Kor is cold."),
        "club": ("Night Club", 0, "The Night Club is a society."),
    }
    QUERY = "Which faction controls the settlement where Ann Lee lives?"

    def test_counts_partition_the_pool(self):
        trace = self.root / "trace.json"
        lines = self.search("graph-h2+bm25+adaptive", self.QUERY, 0,
                            "--depth", "50", "--trace", str(trace))
        record = json.loads(trace.read_text())
        self.assertEqual(len(record["selected"]) + record["rejected_budget"]
                         + record["stopped_early"], len(record["pool"]))
        if record["stop"] == "low-marginal-value":
            self.assertGreater(record["stopped_early"], 0)
            # No line or token budget bound, so nothing was a budget rejection.
            self.assertEqual(record["rejected_budget"], 0)
            self.assertTrue(any(" rejected_budget=0 " in line for line in lines))

    def test_top_unchanged(self):
        trace = self.root / "trace.json"
        self.search("graph-h2+bm25+top", self.QUERY, 0, "--depth", "2",
                    "--trace", str(trace))
        record = json.loads(trace.read_text())
        self.assertEqual(record["stopped_early"], 0)
        self.assertEqual(len(record["selected"]) + record["rejected_budget"],
                         len(record["pool"]))


class TokenOracleUnits(unittest.TestCase):
    def test_minimum_tokens(self):
        cost = {("a", 1): 5, ("a", 2): 9, ("b", 1): 3}.get
        self.assertEqual(minimum_hitting_tokens([{("a", 1), ("a", 2)}, {("b", 1)}],
                                                cost), 8)
        # A shared line counts once.
        self.assertEqual(minimum_hitting_tokens([{("a", 2)}, {("a", 2), ("b", 1)}],
                                                cost), 9)
        self.assertIsNone(minimum_hitting_tokens([{("a", 1)}, set()], cost))
        self.assertEqual(minimum_hitting_tokens([], cost), 0)

    def test_feasible_and_classes(self):
        record = {"hops": [{("a", 1)}, {("b", 1)}], "minimum": 2,
                  "minimum_tokens": 8}
        self.assertTrue(token_feasible(record, 8))
        self.assertFalse(token_feasible(record, 7))
        self.assertEqual(token_failure_class(record, 7), "budget")
        self.assertEqual(token_failure_class(record, 8), "selection")
        self.assertEqual(token_failure_class(
            {"hops": [set(), {("b", 1)}], "minimum": None,
             "minimum_tokens": None}, 64), "discovery")
        self.assertEqual(token_failure_class(
            {"hops": [{("a", 1)}, set()], "minimum": None,
             "minimum_tokens": None}, 64), "traversal")


class TokenOracleReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        root = Path(temporary.name)
        env = dict(os.environ, IVIK_HOME=str(root / "home"),
                   IVIK_MODEL_DIR=str(root / "home" / "models"))
        result = subprocess.run(
            [sys.executable, "ivik.py", "run-retrieval", "--seeds", "7",
             "--candidates", "graph-h2+bm25+path,graph-h2+bm25+adaptive",
             "--depths", "1,8", "--token-budgets", "32,128",
             "--bootstrap-replicates", "100"],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        cls.lines = result.stdout.splitlines()
        with open(cls.lines[-1].split(" ", 1)[1], encoding="utf-8") as handle:
            cls.report = json.load(handle)

    def test_token_oracle_lines(self):
        for name in ("graph-h2+bm25+path", "graph-h2+bm25+adaptive"):
            budget = {}
            for line in self.lines:
                if line.startswith("BUDGET %s tokens=" % name):
                    fields = dict(t.split("=", 1) for t in line.split()[2:])
                    budget[fields["tokens"]] = float(fields["path_recall"])
            oracles = [line for line in self.lines
                       if line.startswith("TOKEN-ORACLE %s " % name)]
            self.assertEqual([line.split()[2] for line in oracles],
                             ["b=32", "b=128"])
            for line in oracles:
                fields = dict(t.split("=", 1) for t in line.split()[2:])
                self.assertAlmostEqual(float(fields["observed"]),
                                       budget[fields["b"]], places=3)
                self.assertGreaterEqual(float(fields["oracle"]) + 1e-9,
                                        float(fields["observed"]))

    def test_question_rows(self):
        rows = [row for row in self.report["questions"]
                if row["candidate"] == "graph-h2+bm25+path"]
        self.assertTrue(rows)
        for row in rows:
            record = row["pathfinder"]
            self.assertEqual(sorted(record["failure_tokens"]), ["128", "32"])
            self.assertEqual(sorted(record["latency_ms"]["select_by_selection"]),
                             ["b128", "b32", "d1", "d8"])
            self.assertIn("paths", record)
            self.assertEqual(sorted(record["stops"]), ["b128", "b32", "d1", "d8"])
            if row["available"]:
                self.assertIn("oracle_minimum_tokens", record)


if __name__ == "__main__":
    unittest.main()


class ProviderErrorSummary(unittest.TestCase):
    """005E.4 preflight: a provider error records the API's error type and
    message (not the rest of the body), so account conditions are visible."""

    def test_summary(self):
        from ivik.llm.http_provider import _error_summary
        body = json.dumps({"type": "error", "error": {
            "type": "invalid_request_error",
            "message": "Your credit balance is too low."}}).encode()
        self.assertEqual(_error_summary(body),
                         ": invalid_request_error: Your credit balance is too low.")
        self.assertEqual(_error_summary(b"not json"), "")
        self.assertEqual(_error_summary(b'{"x": 1}'), "")
        long = json.dumps({"error": {"type": "t", "message": "m" * 500}}).encode()
        self.assertEqual(len(_error_summary(long)), len(": t: ") + 200)
