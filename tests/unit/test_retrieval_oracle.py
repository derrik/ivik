"""T3: per-budget pathfinder selection, oracle ceilings and corpus statistics."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ivik.evaluation.oracle import (corpus_statistics, failure_class,
                                    oracle_feasible, question_oracle)
from ivik.runner.retrieval import RetrievalError, parse_candidate_names
from ivik.validation.facts import FactIndex

CORPUS = {
    "chr.md": ("# Ann Lee\nYear: 0\n\n"
               "Ann Lee lives in Port Zed on the planet Kor.\n"),
    "port.md": ("# Port Zed\nYear: 0\n\n"
                "Port Zed is controlled by the Red Guild.\n"),
    "guild.md": "# Red Guild\nYear: 0\n\nThe Red Guild is a faction.\n",
    "kor.md": "# Kor\nYear: 0\n\nKor is cold.\n",
}

RESIDENCE = {"subject": "Ann Lee", "predicate": "residence",
             "object": "Port Zed", "since": None}
CONTROL = {"subject": "Port Zed", "predicate": "control",
           "object": "Red Guild", "since": None}
PLANET = {"subject": "Port Zed", "predicate": "planet",
          "object": "Kor", "since": None}

RESIDENCE_REF = ("chr.md", 4)
CONTROL_REF = ("port.md", 4)


class OracleUnits(unittest.TestCase):
    def setUp(self):
        self.facts = FactIndex(CORPUS)

    def test_minimum_hitting_set_shares_a_supporting_line(self):
        # One line supports both residence and planet hops.
        record = question_oracle(self.facts, [RESIDENCE, PLANET], 0,
                                 {RESIDENCE_REF})
        self.assertEqual(record["minimum"], 1)
        self.assertTrue(oracle_feasible(record, 1))
        self.assertFalse(oracle_feasible(record, 0))

    def test_minimum_hitting_set_counts_distinct_lines(self):
        record = question_oracle(self.facts, [RESIDENCE, CONTROL], 0,
                                 {RESIDENCE_REF, CONTROL_REF})
        self.assertEqual(record["minimum"], 2)
        self.assertFalse(oracle_feasible(record, 1))
        self.assertTrue(oracle_feasible(record, 2))

    def test_failure_classes(self):
        absent = question_oracle(self.facts, [RESIDENCE, CONTROL], 0,
                                 {("guild.md", 4)})
        self.assertEqual(failure_class(absent, 8), "discovery")
        first_only = question_oracle(self.facts, [RESIDENCE, CONTROL], 0,
                                     {RESIDENCE_REF})
        self.assertEqual(failure_class(first_only, 8), "traversal")
        both = question_oracle(self.facts, [RESIDENCE, CONTROL], 0,
                               {RESIDENCE_REF, CONTROL_REF})
        self.assertEqual(failure_class(both, 1), "budget")
        self.assertEqual(failure_class(both, 2), "selection")

    def test_corpus_statistics(self):
        stats = corpus_statistics(CORPUS)
        for key in ("documents", "lines", "tokens", "entities",
                    "relationships"):
            self.assertIsInstance(stats[key], int)
        self.assertEqual(stats["documents"], 4)
        self.assertEqual(stats["lines"], 4)
        self.assertGreaterEqual(stats["entities"], 1)
        self.assertGreaterEqual(stats["relationships"], 2)
        self.assertIsInstance(stats["mean_neighborhood"], float)
        self.assertIsInstance(stats["density"], float)


class CandidateNameUnits(unittest.TestCase):
    def test_pathfinder_names_are_accepted(self):
        self.assertEqual(
            parse_candidate_names("graph-h2+bm25+path,graph-id-h1+hop+top"),
            ["graph-h2+bm25+path", "graph-id-h1+hop+top"])

    def test_unknown_names_are_rejected(self):
        with self.assertRaisesRegex(
                RetrievalError,
                re.escape("unknown candidate: graph-h2+bm99+top")):
            parse_candidate_names("graph-h2+bm99+top")


class PathfinderStudy(unittest.TestCase):
    """One CLI run shared by the stdout/report assertions."""

    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.env = dict(os.environ, IVIK_HOME=str(cls.root / "home"),
                       IVIK_MODEL_DIR=str(cls.root / "home" / "models"),
                       IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            cls.env.pop(key, None)
        result = subprocess.run(
            [sys.executable, "ivik.py", "run-retrieval", "--seeds", "7,8",
             "--candidates", "graph-h2+bm25+path,sqlite-fts",
             "--depths", "1,8", "--token-budgets", "64",
             "--bootstrap-replicates", "100"],
            cwd=str(Path(__file__).resolve().parents[2]),
            env=cls.env, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        cls.lines = result.stdout.splitlines()
        report_path = cls.lines[-1].split(" ", 1)[1]
        with open(report_path, encoding="utf-8") as handle:
            cls.report = json.load(handle)

    def test_oracle_lines_follow_cost_and_cover_each_depth(self):
        name = "graph-h2+bm25+path"
        cost_index = [i for i, line in enumerate(self.lines)
                      if line.startswith("COST %s " % name)]
        self.assertEqual(len(cost_index), 1)
        after = self.lines[cost_index[0] + 1:]
        self.assertTrue(after[0].startswith("PATHFIND %s pool_mean=" % name))
        oracles = [line for line in after[1:]
                   if line.startswith("ORACLE %s k=" % name)]
        self.assertEqual([line.split()[2] for line in oracles], ["k=1", "k=8"])
        depth = {}
        for line in self.lines:
            if line.startswith("DEPTH %s k=" % name):
                fields = dict(token.split("=", 1) for token in line.split()[3:])
                depth[line.split()[2]] = float(fields["path_recall"])
        for line in oracles:
            fields = dict(token.split("=", 1) for token in line.split()[3:])
            observed = float(fields["observed"])
            oracle = float(fields["oracle"])
            gap = float(fields["gap"])
            self.assertAlmostEqual(
                observed, depth[line.split()[2]], places=3)
            self.assertGreaterEqual(oracle + 1e-9, observed)
            self.assertAlmostEqual(gap, oracle - observed, places=3)
            for key in ("discovery", "traversal", "budget", "selection"):
                self.assertGreaterEqual(int(fields[key]), 0)

    def test_non_pathfinder_prints_no_pathfind_or_oracle(self):
        self.assertFalse(any(line.startswith(("PATHFIND sqlite-fts",
                                              "ORACLE sqlite-fts"))
                             for line in self.lines))

    def test_report_rows_and_corpus_stats(self):
        classes = {"discovery", "traversal", "budget", "selection"}
        rows = [row for row in self.report["questions"]
                if row["candidate"] == "graph-h2+bm25+path"]
        self.assertTrue(rows)
        for row in rows:
            finder = row["pathfinder"]
            for key in ("pool", "stop", "latency_ms", "failure"):
                self.assertIn(key, finder)
            self.assertEqual(set(finder["failure"]), {"1", "8"})
            for value in finder["failure"].values():
                self.assertTrue(value is None or value in classes)
            self.assertIsInstance(finder["pool"], int)
        stats = self.report["worlds"][0]["corpus_stats"]
        for key in ("documents", "lines", "tokens", "entities",
                    "relationships"):
            self.assertIsInstance(stats[key], int)
        self.assertGreaterEqual(stats["entities"], 1)
        self.assertIsInstance(stats["mean_neighborhood"], float)
        self.assertIsInstance(stats["density"], float)

    def test_mixed_run_paired_comparisons_still_work(self):
        comparisons = self.report["paired"]["comparisons"]
        self.assertTrue(comparisons)

    def test_freeze_round_trip_covers_pathfinder_sources(self):
        out = self.root / "freeze.json"
        result = subprocess.run(
            [sys.executable, "ivik.py", "freeze-retrieval", "--out", str(out),
             "--candidates", "graph-id-h2+bm25+path,graph-h2+hop-bm25+adaptive"],
            cwd=str(Path(__file__).resolve().parents[2]),
            env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = out.read_bytes()
        self.assertEqual(
            result.stdout.splitlines(),
            ["FROZEN %s" % hashlib.sha256(data).hexdigest()])
        config = json.loads(data)
        self.assertIn("pathfinder/candidate.py", config["source_hashes"])
        self.assertIn("evaluation/oracle.py", config["source_hashes"])


if __name__ == "__main__":
    unittest.main()
