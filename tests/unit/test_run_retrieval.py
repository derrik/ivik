"""Unit tests for T3: the run-retrieval tournament (``ivik.runner.retrieval``)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ivik.runner.retrieval import (RetrievalError, budget_prefix_length,
                                   next_retrieval_id, parse_candidate_names,
                                   parse_positive_ints, parse_seeds,
                                   run_retrieval)


class ParserTests(unittest.TestCase):
    def test_unknown_candidate(self):
        with self.assertRaisesRegex(RetrievalError, "unknown candidate: nope"):
            parse_candidate_names("nope")

    def test_duplicate_candidate(self):
        with self.assertRaisesRegex(RetrievalError, "candidate names must be unique"):
            parse_candidate_names("sqlite-fts,sqlite-fts")

    def test_candidate_order_preserved(self):
        self.assertEqual(parse_candidate_names("hybrid-hash,sqlite-fts"),
                         ["hybrid-hash", "sqlite-fts"])

    def test_seeds_must_be_distinct(self):
        with self.assertRaisesRegex(RetrievalError, "seeds must be distinct"):
            parse_seeds("1,1")
        self.assertEqual(parse_seeds("2, 3"), [2, 3])

    def test_depths_and_budgets_positive_integers(self):
        with self.assertRaisesRegex(RetrievalError, "depths must be positive integers"):
            parse_positive_ints("0", "depths must be positive integers")
        with self.assertRaisesRegex(RetrievalError, "token budgets must be positive integers"):
            parse_positive_ints("x", "token budgets must be positive integers")
        self.assertEqual(parse_positive_ints("1, 3,5", "m"), [1, 3, 5])

    def test_budget_prefix_is_longest_fitting_contiguous_prefix(self):
        ranked = [{"document": "a.md", "line": 1}, {"document": "a.md", "line": 2},
                  {"document": "a.md", "line": 3}]
        tokens = [2, 3, 1]
        self.assertEqual(budget_prefix_length(ranked, tokens, 1), 0)
        self.assertEqual(budget_prefix_length(ranked, tokens, 2), 1)
        self.assertEqual(budget_prefix_length(ranked, tokens, 4), 1)  # 2+3 > 4
        self.assertEqual(budget_prefix_length(ranked, tokens, 5), 2)
        self.assertEqual(budget_prefix_length(ranked, tokens, 100), 3)

    def test_next_retrieval_id(self):
        with tempfile.TemporaryDirectory() as base:
            self.assertEqual(next_retrieval_id(base), "rt-0001")
            os.makedirs(os.path.join(base, "retrieval", "rt-0007"))
            self.assertEqual(next_retrieval_id(base), "rt-0008")


class TournamentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = os.path.join(temporary.name, "home")
        self.environ = dict(os.environ, IVIK_HOME=self.home,
                            IVIK_MODEL_DIR=os.path.join(temporary.name, "models"))
        self._saved = dict(os.environ)
        os.environ.update(self.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)

    def test_report_structure_and_stdout(self):
        study_id, report, path, lines = run_retrieval(seeds="1,2")
        self.assertEqual(study_id, "rt-0001")
        self.assertTrue(path.endswith(os.path.join("retrieval", "rt-0001",
                                                   "report.json")))
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(lines[-1], "REPORT %s" % path)
        self.assertEqual(lines[0], "RETRIEVAL rt-0001 role=development worlds=2 questions=%d"
                         % report["total_questions"])
        self.assertEqual(lines[1].split()[0], "WORLD")
        # One question entry per world, candidate and question, ranked lists
        # capped at the maximum depth, each carrying its category.
        self.assertEqual(len(report["questions"]),
                         len(report["candidate_names"]) * report["total_questions"])
        self.assertTrue(all(set(e["ranked"][0]) == {"document", "line", "score"}
                            for e in report["questions"] if e["ranked"]))
        self.assertTrue(all(len(e["ranked"]) <= max(report["depths"])
                            for e in report["questions"]))
        self.assertTrue(all("category" in e and "ranked" in e
                            for e in report["questions"]))
        # Per-category path recall exists per depth for every candidate.
        for name in report["candidate_names"]:
            per_category = report["candidates"][name]["per_category"]
            for category in per_category.values():
                self.assertEqual(set(category["path_recall"]),
                                 {str(k) for k in report["depths"]})
        # Paired world-level comparisons carry non-null 95% intervals with
        # two worlds, and every pair is present through recall metrics.
        self.assertGreater(len(report["paired"]["comparisons"]), 0)
        self.assertTrue(all(c["ci95"] is not None
                            for c in report["paired"]["comparisons"]))
        pairs = {(c["first"], c["second"]) for c in report["paired"]["comparisons"]}
        self.assertEqual(len(pairs), 6)

    def test_stdout_depth_and_budget_layout(self):
        _id, report, _path, lines = run_retrieval(seeds="1")
        index = 1  # after RETRIEVAL line
        self.assertEqual(lines[index].split()[0], "WORLD")
        index += 1
        for name in report["candidate_names"]:
            block = report["candidates"][name]
            if block["status"] != "ok":
                self.assertEqual(lines[index].split()[:2], ["SKIPPED", name])
                index += 1
                continue
            for k in report["depths"]:
                self.assertEqual(lines[index].split()[:2], ["DEPTH", name])
                self.assertIn("k=%d" % k, lines[index])
                index += 1
            for budget in report["token_budgets"]:
                self.assertEqual(lines[index].split()[:2], ["BUDGET", name])
                self.assertIn("tokens=%d" % budget, lines[index])
                index += 1
            self.assertEqual(lines[index].split()[:2], ["COST", name])
            for field in ("ingest_ms=", "cold_ms=", "warm_p50_ms=", "warm_p95_ms=",
                          "storage_bytes="):
                self.assertIn(field, lines[index])
            index += 1
        self.assertEqual(lines[index].split()[0], "REPORT")

    def test_depth_metrics_monotone_and_deterministic(self):
        def numbers(lines, prefix, field):
            values = []
            for line in lines:
                if line.startswith(prefix):
                    value = dict(p.split("=", 1) for p in line.split()[3:])
                    raw = value[field]
                    values.append(None if raw == "n/a" else float(raw))
            return values

        _a, _r, _p, lines = run_retrieval(seeds="3")
        for name in ("sqlite-bm25", "dense-hash", "hybrid-hash"):
            recalls = numbers([l for l in lines if l.startswith("DEPTH %s" % name)],
                              "DEPTH", "recall")
            paths = numbers([l for l in lines if l.startswith("DEPTH %s" % name)],
                            "DEPTH", "path_recall")
            for series in (recalls, paths):
                self.assertTrue(all(b is None or a is None or b >= a
                                    for a, b in zip(series, series[1:])))
        for name in ("sqlite-bm25", "dense-hash", "hybrid-hash"):
            mean_lines = numbers([l for l in lines if l.startswith("BUDGET %s" % name)],
                                 "BUDGET", "mean_lines")
            self.assertTrue(all(b >= a for a, b in zip(mean_lines, mean_lines[1:])))
        second_home = os.environ["IVIK_HOME"] + "-again"
        os.environ["IVIK_HOME"] = second_home
        _b, report2, _q, lines2 = run_retrieval(seeds="3")
        core1 = [l for l in lines if l.startswith(("DEPTH", "BUDGET"))]
        core2 = [l for l in lines2 if l.startswith(("DEPTH", "BUDGET"))]
        self.assertEqual(core1, core2)
        first = json.loads(Path(os.path.join(second_home.replace("-again", ""),
                                             "retrieval", "rt-0001",
                                             "report.json")).read_text())
        self.assertEqual(first["questions"], report2["questions"])

    def test_world_hash_matches_generate_world(self):
        import subprocess
        with tempfile.TemporaryDirectory() as worlds:
            result = subprocess.run(
                [sys.executable, str(REPO / "ivik.py"), "generate-world",
                 "--seed", "3", "--size", "5", "--mutations", "4", "--out", worlds],
                capture_output=True, text=True, cwd=str(REPO), env=os.environ)
        printed = result.stdout.splitlines()[0].split()[1]
        _id, report, _path, lines = run_retrieval(seeds="3")
        world_line = next(l for l in lines if l.startswith("WORLD "))
        self.assertIn("world_hash=%s" % printed, world_line)

    def test_unavailable_candidate_is_skipped_not_fatal(self):
        _id, report, _path, lines = run_retrieval(
            seeds="1", candidates="sqlite-bm25,dense-minilm")
        self.assertIn("SKIPPED dense-minilm model artifacts missing: minilm", lines)
        self.assertEqual(report["skipped"],
                         [{"name": "dense-minilm",
                           "reason": "model artifacts missing: minilm"}])
        self.assertEqual(report["candidates"]["dense-minilm"]["status"], "skipped")
        self.assertTrue(all(e["candidate"] == "sqlite-bm25"
                            for e in report["questions"]))


class CliErrorTests(unittest.TestCase):
    """The CLI maps every documented validation failure to 'error: ...', exit 2."""

    def run_cli(self, *args):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, IVIK_HOME=home,
                       IVIK_MODEL_DIR=os.path.join(home, "models"))
            return subprocess.run(
                [sys.executable, str(REPO / "ivik.py"), "run-retrieval", *map(str, args)],
                capture_output=True, text=True, cwd=str(REPO), env=env, timeout=120)

    def test_documented_errors(self):
        cases = [
            (("--candidates", "nope", "--seeds", "1"), "unknown candidate: nope"),
            (("--candidates", "sqlite-fts,sqlite-fts", "--seeds", "1"),
             "candidate names must be unique"),
            (("--seeds", "1,1"), "seeds must be distinct"),
            (("--seeds", "1", "--depths", "0"), "depths must be positive integers"),
            (("--seeds", "1", "--token-budgets", "x"),
             "token budgets must be positive integers"),
            (("--fresh-worlds", "3"), "--fresh-worlds requires --config"),
            (("--config", "missing.json"), "--config requires --fresh-worlds"),
        ]
        for args, message in cases:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertEqual(result.stderr.strip(), "error: " + message)

    def test_skipped_model_candidate_exits_zero(self):
        result = self.run_cli("--seeds", "1", "--candidates",
                              "sqlite-bm25,dense-minilm")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SKIPPED dense-minilm model artifacts missing: minilm",
                      result.stdout.splitlines())


class HashConsistencyTests(unittest.TestCase):
    def test_report_hashes_are_64_hex(self):
        import re
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, IVIK_HOME=home,
                       IVIK_MODEL_DIR=os.path.join(home, "models"))
            result = subprocess.run(
                [sys.executable, str(REPO / "ivik.py"), "run-retrieval",
                 "--seeds", "1,2"],
                capture_output=True, text=True, cwd=str(REPO), env=env, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            world_lines = [l for l in lines if l.startswith("WORLD ")]
            self.assertEqual(len(world_lines), 2)
            for line in world_lines:
                fields = dict(p.split("=", 1) for p in line.split()[1:])
                for key in ("world_hash", "corpus_hash", "benchmark_hash"):
                    self.assertRegex(fields[key], r"^[0-9a-f]{64}$")
            self.assertTrue(lines[-1].startswith("REPORT "))
            report = json.loads(Path(lines[-1][len("REPORT "):]).read_text())
            self.assertEqual(len(report["worlds"]), 2)


if __name__ == "__main__":
    unittest.main()
