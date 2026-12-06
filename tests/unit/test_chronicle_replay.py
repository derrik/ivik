"""Offline replay verification of Chronicle runs (AC14, AC15)."""

import gc
import json
import os
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path


class ChronicleReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, HOME=str(self.root),
                        IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"),
                        IVIK_EMBED_DEVICE="cpu")
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            self.env.pop(key, None)

    def tearDown(self):
        # Force pending finalizers (e.g. sqlite connections closed by earlier
        # tests) to run here instead of during a later test whose stderr is
        # redirected; a stray ResourceWarning would then pollute that output.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            gc.collect()

    def cli(self, *args):
        result = subprocess.run([sys.executable, "ivik.py", *map(str, args)],
                                cwd=os.path.dirname(os.path.dirname(
                                    os.path.dirname(os.path.abspath(__file__)))),
                                env=self.env, capture_output=True, text=True,
                                timeout=120)
        return result

    def mock_run(self):
        result = self.cli("run-frontier", "--chronicle", "--worlds", "1",
                          "--arms", "none")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_replay_verifies_untouched_run(self):
        self.mock_run()
        result = self.cli("replay-frontier", "--chronicle", "cf-0001")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertRegex(lines[-2], r"^REPLAY cf-0001 calls=\d+ mismatches=0$")
        self.assertEqual(lines[-1], "VERIFIED")
        listed = self.cli("list-runs", "--chronicle").stdout.splitlines()
        self.assertRegex(listed[0], r"verification=verified$")

    def test_replay_flags_flipped_correctness(self):
        self.mock_run()
        calls = Path(self.env["IVIK_HOME"]) / "chronicle/cf-0001/calls.jsonl"
        lines = calls.read_text().splitlines()
        record = json.loads(lines[0])
        record["correct"] = not record["correct"]
        lines[0] = json.dumps(record, sort_keys=True)
        calls.write_text("\n".join(lines) + "\n")
        result = self.cli("replay-frontier", "--chronicle", "cf-0001")
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISMATCH %s correct" % record["key"],
                      result.stdout.splitlines())
        self.assertIn("NOT VERIFIED", result.stdout.splitlines())
        listed = self.cli("list-runs", "--chronicle").stdout.splitlines()
        self.assertRegex(listed[0], r"verification=failed$")

    def test_missing_run_is_an_error(self):
        result = self.cli("replay-frontier", "--chronicle", "cf-0099")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), "error: run not found: cf-0099")


if __name__ == "__main__":
    unittest.main()

class LiveEndpointTest(unittest.TestCase):
    """Regression: an unset IVIK_LLM_URL must fall back to the public endpoint."""

    def test_default_and_override(self):
        from ivik.llm.http_provider import ENDPOINTS, validate_endpoint
        from ivik.runner.chronicle import live_endpoint
        url = live_endpoint("anthropic-messages", {})
        self.assertEqual(url, ENDPOINTS["anthropic-messages"])
        validate_endpoint(url)
        self.assertEqual(live_endpoint("anthropic-messages",
                                       {"IVIK_LLM_URL": "http://127.0.0.1:9/x"}),
                         "http://127.0.0.1:9/x")
