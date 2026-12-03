"""Tests for diagnose-retrieval and run-multiseed (T4)."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from ivik.cli import main
from ivik import registry
from ivik.runner.diagnose import FAILURE_CLASSES, load_traces, run_diagnose
from ivik.runner.multiseed import (MultiseedError, next_multiseed_id,
                                   parse_seeds, run_multiseed)


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(map(str, argv)))
    return code, out.getvalue().splitlines(), err.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = os.path.join(self.tmp.name, "home")

    # ---------------- diagnose-retrieval ----------------

    def test_diagnose_lines_and_run(self):
        run_id, record, lines = run_diagnose(1, 2, 2, 2, base=self.base,
                                             environ=os.environ)
        self.assertTrue(lines[0].startswith("DIAGNOSE seed=1 questions="))
        self.assertEqual([l for l in lines if l.startswith("CANDIDATE")],
                         [l for l in lines if l.startswith("CANDIDATE ")
                          and (l.startswith("CANDIDATE grep")
                               or l.startswith("CANDIDATE sqlite-fts"))])
        self.assertIn("SHARED ivik.candidates.common.compose_answer", lines)
        self.assertEqual(lines[-1], "RUN %s" % run_id)
        # The run is a normal registered run, listed by list-runs.
        runs = registry.list_runs(self.base)
        self.assertIn(run_id, [r["run_id"] for r in runs])
        self.assertTrue(os.path.isfile(os.path.join(
            registry.run_dir(self.base, run_id), "result.json")))

    def test_diagnose_counts_match_incorrect_answers(self):
        run_id, record, lines = run_diagnose(1, 2, 2, 2, base=self.base,
                                             environ=os.environ)
        traces = load_traces(registry.run_dir(self.base, run_id))
        questions = len({t["id"] for t in traces})
        self.assertEqual(lines[0], "DIAGNOSE seed=1 questions=%d" % questions)
        for name in ("grep", "sqlite-fts"):
            wrong = sum(1 for t in traces
                        if t["candidate"] == name and not t["correct"])
            line = next(l for l in lines if l.startswith("CANDIDATE " + name))
            counts = dict(pair.split("=") for pair in line.split()[2:])
            self.assertEqual(sorted(counts), sorted(FAILURE_CLASSES))
            self.assertEqual(sum(int(v) for v in counts.values()), wrong)

    def test_diagnose_identity_lines(self):
        run_id, record, lines = run_diagnose(1, 2, 2, 2, base=self.base,
                                             environ=os.environ)
        n = record["questions"]
        ev = next(l for l in lines if l.startswith("EVIDENCE_IDENTICAL"))
        ans = next(l for l in lines if l.startswith("ANSWER_IDENTICAL"))
        k_ev, n_ev = ev.split()[1].split("/")
        k_an, n_an = ans.split()[1].split("/")
        self.assertEqual((int(n_ev), int(n_an)), (n, n))
        self.assertLessEqual(int(k_ev), n)
        self.assertLessEqual(int(k_an), n)
        # Identical traces imply k == n.
        traces = load_traces(registry.run_dir(self.base, run_id))
        by = {name: {t["id"]: t for t in traces if t["candidate"] == name}
              for name in ("grep", "sqlite-fts")}
        same = all(by["grep"][qid]["evidence"] == by["sqlite-fts"][qid]["evidence"]
                   and by["grep"][qid]["answer"] == by["sqlite-fts"][qid]["answer"]
                   for qid in by["grep"])
        if same:
            self.assertEqual(int(k_ev), n)
            self.assertEqual(int(k_an), n)

    def test_diagnose_bad_version(self):
        code, lines, err = run_cli("diagnose-retrieval", "--seed", 1,
                                   "--benchmark-version", 4)
        self.assertEqual((code, lines, err),
                         (2, [], "error: benchmark version must be 1, 2 or 3\n"))

    def test_diagnose_cli(self):
        os.environ["IVIK_HOME"] = self.base
        self.addCleanup(os.environ.pop, "IVIK_HOME")
        code, lines, err = run_cli("diagnose-retrieval", "--seed", 1)
        self.assertEqual(code, 0, err)
        self.assertIn("SHARED ivik.candidates.common.compose_answer", lines)

    # ---------------- run-multiseed ----------------

    def test_parse_seeds(self):
        self.assertEqual(parse_seeds("1,2,3,4,5"), [1, 2, 3, 4, 5])
        self.assertEqual(parse_seeds(" 1 , 2 , 3 , 4 , 5 "), [1, 2, 3, 4, 5])
        self.assertEqual(parse_seeds("1,2,3,4,5,5"), [1, 2, 3, 4, 5])
        for bad in ("1,2,3", "1,2,3,3,4", "7,7,7", ""):
            with self.assertRaises(MultiseedError) as ctx:
                parse_seeds(bad)
            self.assertEqual(str(ctx.exception),
                             "at least 5 distinct seeds required")

    def test_multiseed_creates_runs_and_report(self):
        ms_id, report, path, lines = run_multiseed(
            "1,2,3,4,5", 2, 1, 2, "none", 2, base=self.base, environ=os.environ)
        self.assertEqual(ms_id, "ms-0001")
        self.assertEqual(path, os.path.join(self.base, "multiseed", "ms-0001",
                                            "report.json"))
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved, report)
        self.assertEqual(saved["benchmark_version"], 2)
        self.assertEqual(saved["seeds"], [1, 2, 3, 4, 5])
        self.assertEqual(len(saved["runs"]), 5)
        runs = [r["run_id"] for r in registry.list_runs(self.base)]
        self.assertEqual(sorted(runs), sorted(saved["runs"]))
        for entry in saved["per_seed"]:
            for key in ("seed", "world_hash", "benchmark_hash",
                        "requested_questions", "unique_questions"):
                self.assertIn(key, entry)
        cand = saved["candidates"]["none"]
        for key in ("mean_accuracy", "stdev_accuracy", "per_category",
                    "per_seed_accuracy", "latency_ms", "failures"):
            self.assertIn(key, cand)
        self.assertEqual(len(cand["per_seed_accuracy"]), 5)
        self.assertEqual(len(cand["per_category"]), 6)
        for cat in cand["per_category"].values():
            self.assertEqual(sorted(cat), ["max", "mean", "min", "stdev"])
        self.assertEqual(sorted(cand["latency_ms"]), ["max", "min", "p50", "p95"])
        self.assertLessEqual(cand["latency_ms"]["min"], cand["latency_ms"]["p50"])
        self.assertLessEqual(cand["latency_ms"]["p50"], cand["latency_ms"]["p95"])
        self.assertLessEqual(cand["latency_ms"]["p95"], cand["latency_ms"]["max"])
        self.assertEqual(lines[0], "MULTISEED ms-0001 seeds=5")
        self.assertEqual(lines[-1], "REPORT %s" % path)
        self.assertEqual(lines[-2].split("/")[0], "UNIQUE %d"
                         % saved["unique_questions"])

    def test_multiseed_invalid_seeds_creates_no_run(self):
        os.environ["IVIK_HOME"] = self.base
        self.addCleanup(os.environ.pop, "IVIK_HOME")
        code, lines, err = run_cli("run-multiseed", "--seeds", "1,2,3,3,4")
        self.assertEqual(code, 2)
        self.assertEqual(lines, [])
        self.assertEqual(err, "error: at least 5 distinct seeds required\n")
        self.assertFalse(os.path.isdir(os.path.join(self.base, "runs")))

    def test_multiseed_is_deterministic_across_homes(self):
        homes = [os.path.join(self.tmp.name, "h%d" % i) for i in (0, 1)]
        reports = []
        for home in homes:
            _id, report, _path, _lines = run_multiseed(
                "1,2,3,4,5", 2, 1, 1, "none", 2, base=home, environ=os.environ)
            reports.append(report)
        for a, b in zip(reports[0]["per_seed"], reports[1]["per_seed"]):
            self.assertEqual(a["world_hash"], b["world_hash"])
            self.assertEqual(a["benchmark_hash"], b["benchmark_hash"])
            self.assertEqual(a["requested_questions"], b["requested_questions"])
            self.assertEqual(a["unique_questions"], b["unique_questions"])

    def test_multiseed_numbering(self):
        for expected in ("ms-0001", "ms-0002"):
            ms_id, _report, _path, lines = run_multiseed(
                "1,2,3,4,5", 2, 1, 1, "none", 2, base=self.base,
                environ=os.environ)
            self.assertEqual(ms_id, expected)
            self.assertEqual(lines[0], "MULTISEED %s seeds=5" % expected)
        self.assertEqual(next_multiseed_id(self.base), "ms-0003")


if __name__ == "__main__":
    unittest.main()
