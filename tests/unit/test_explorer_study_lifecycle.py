"""Unit tests for explorer support in run-retrieval / freeze-retrieval /
run-lifecycle (T3, AC10-AC12)."""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ExplorerStudyCli(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"),
                        IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def cli(self, *args, expect=0):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, expect, result.stderr)
        return result.stdout.splitlines()

    # -- AC10: run-retrieval ------------------------------------------------

    def test_run_retrieval_prints_explore_and_gate_lines(self):
        lines = self.cli("run-retrieval", "--seeds", 1, "--candidates",
                         "adjacency-h2,gated-hash", "--depths", 8,
                         "--token-budgets", 64, "--bootstrap-replicates", 100)
        self.assertTrue(any(l.startswith("DEPTH adjacency-h2 k=8 ") for l in lines))
        self.assertTrue(any(l.startswith("COST adjacency-h2 ") for l in lines))
        explore = [l for l in lines
                   if re.fullmatch(r"EXPLORE adjacency-h2 steps_mean=\d+\.\d{3} "
                                   r"entities_mean=\d+\.\d{3}", l)]
        self.assertEqual(len(explore), 1, lines)
        gate = [l for l in lines
                if re.fullmatch(r"GATE gated-hash answerable_supported=(?:0|1)"
                                r"\.\d{3} unanswerable_absent=(?:0|1)\.\d{3}", l)]
        self.assertEqual(len(gate), 1, lines)
        # The EXPLORE line directly follows that candidate's COST line.
        index_cost = lines.index(next(l for l in lines
                                      if l.startswith("COST adjacency-h2 ")))
        self.assertEqual(lines[index_cost + 1], explore[0])
        # GATE values lie in [0, 1].
        match = re.search(r"answerable_supported=([\d.]+) unanswerable_absent=([\d.]+)",
                          gate[0])
        for value in match.groups():
            self.assertTrue(0.0 <= float(value) <= 1.0, gate[0])

    def test_run_retrieval_non_explorer_prints_no_trailer(self):
        lines = self.cli("run-retrieval", "--seeds", 1, "--candidates",
                         "sqlite-bm25", "--depths", 8, "--token-budgets", 64,
                         "--bootstrap-replicates", 100)
        self.assertFalse([l for l in lines
                          if l.startswith(("EXPLORE ", "GATE "))], lines)

    def test_run_retrieval_report_stores_exploration(self):
        lines = self.cli("run-retrieval", "--seeds", 1, "--candidates",
                         "graph-h2", "--depths", 8, "--token-budgets", 64,
                         "--bootstrap-replicates", 100)
        import json
        report_path = next(l.split(" ", 1)[1] for l in lines
                           if l.startswith("REPORT "))
        report = json.loads(Path(report_path).read_text(encoding="utf-8"))
        summary = report["candidates"]["graph-h2"]["exploration"]
        self.assertEqual(summary["kind"], "explore")
        self.assertEqual(summary["questions"], report["total_questions"])
        self.assertTrue(0 <= summary["steps_mean"] <= 2)
        self.assertTrue(0 <= summary["entities_mean"])
        world_entry = report["worlds"][0]["candidates"]["graph-h2"]["exploration"]
        self.assertEqual(world_entry["questions"], report["total_questions"])

    # -- AC11: freeze-retrieval ---------------------------------------------

    def test_freeze_retrieval_accepts_explorers(self):
        out = self.root / "frozen.json"
        lines = self.cli("freeze-retrieval", "--out", out, "--candidates",
                         "graph-h2,hybrid-graph-hash-h3")
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        self.assertEqual(lines, ["FROZEN %s" % digest])
        self.assertRegex(digest, r"\A[0-9a-f]{64}\Z")

    # -- AC12: run-lifecycle -------------------------------------------------

    def test_run_lifecycle_accepts_explorers(self):
        lines = self.cli("run-lifecycle", "--seed", 1, "--candidates",
                         "adjacency-h2,graph-h2")
        for name in ("adjacency-h2", "graph-h2"):
            for phase in ("before", "after-update", "after-delete"):
                self.assertTrue(
                    any(l.startswith("PHASE %s candidate=%s " % (phase, name))
                        and "historical=" in l and "current=" in l
                        for l in lines), lines)
            self.assertIn("INGEST %s full=1 incremental=2" % name, lines)


if __name__ == "__main__":
    unittest.main()
