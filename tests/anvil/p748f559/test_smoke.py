import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ChronicleSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, HOME=str(self.root), IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"), IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)], cwd=os.getcwd(),
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def mock_run(self):
        return self.cli("run-frontier", "--chronicle", "--worlds", "1", "--arms", "none")

    def test_ac1_audit_passes_for_first_world(self):
        lines = self.cli("validate-benchmark", "--chronicle", "--worlds", "1")
        self.assertEqual(lines[-1], "AUDIT pass")

    def test_ac6_mock_frontier_completes(self):
        lines = self.cli("run-frontier", "--chronicle", "--worlds", "1", "--arms",
                         "none,pkg:sqlite-bm25@T256,pkg:dense-bge-small@T256")
        self.assertEqual(lines[0],
                         "CHRONICLE cf-0001 stage=main protocol=modified provider=mock planned=87")
        self.assertEqual(lines[-1], "STATUS complete")

    def test_ac13_list_runs_shows_completed_mock_run(self):
        self.mock_run()
        lines = self.cli("list-runs", "--chronicle")
        self.assertRegex(lines[0], r"^CHRONICLE cf-0001 .* status=complete completed=29/29 .* "
                                   r"verification=unchecked$")

    def test_ac14_replay_verifies_mock_run(self):
        self.mock_run()
        self.assertEqual(self.cli("replay-frontier", "--chronicle", "cf-0001")[-1], "VERIFIED")

    def test_ac16_export_labels_mock_run(self):
        self.mock_run()
        out = self.root / "report"
        lines = self.cli("export-results", "--chronicle", "cf-0001", "--out", out)
        self.assertEqual(lines[0], "STATUS implementation-test")
        self.assertTrue((out / "analysis.json").is_file())

    def test_ac19_scaling_summary_covers_all_candidates_and_sizes(self):
        lines = self.cli("export-results", "--chronicle-scaling")
        self.assertEqual(sum(line.startswith("SCALING ") for line in lines), 21)
