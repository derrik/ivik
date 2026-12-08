"""Unit tests for the 006 neural-memory freeze mode (T1, AC1)."""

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

from ivik.runner import neural_config
from ivik.runner.neural_config import NeuralConfigError, freeze, read_config


class FreezeModeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = os.path.join(temporary.name, "home")
        self.env = {"IVIK_HOME": self.home}

    def cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, "ivik.py", *args], cwd=str(REPO),
            env=dict(os.environ, **(env or self.env)),
            capture_output=True, text=True, timeout=60)

    def test_freeze_twice_identical_digest_matches_bytes(self):
        first = self.cli("freeze-retrieval", "--neural-memory")
        second = self.cli("freeze-retrieval", "--neural-memory")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first.stderr, "")
        line = first.stdout
        self.assertRegex(line, r"^FROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        path, digest = line.rstrip("\n").removeprefix("FROZEN ").rsplit(
            " sha256=", 1)
        self.assertEqual(digest,
                         hashlib.sha256(Path(path).read_bytes()).hexdigest())
        self.assertEqual(line, second.stdout)

    def test_config_declares_cpu_and_no_evaluation_seeds(self):
        line = self.cli("freeze-retrieval", "--neural-memory").stdout
        path = line.rstrip("\n").removeprefix("FROZEN ").rsplit(
            " sha256=", 1)[0]
        config = json.loads(Path(path).read_bytes().decode("utf-8"))
        self.assertEqual(config["schema"], "ivik.neural-memory-config/v1")
        self.assertEqual(config["profile"], "cpu")
        self.assertEqual(config["models"], {})
        text = Path(path).read_bytes().decode("utf-8")
        self.assertTrue(text.endswith("\n"))
        self.assertNotIn('"seeds"', text)

    def test_same_digest_under_another_home_with_rooted_path(self):
        first = self.cli("freeze-retrieval", "--neural-memory").stdout
        other = os.path.join(os.path.dirname(self.home), "other")
        second = self.cli("freeze-retrieval", "--neural-memory",
                          env={"IVIK_HOME": other}).stdout
        self.assertEqual(first, second.replace(other, self.home))
        self.assertTrue(second.startswith("FROZEN " + other))

    def test_legacy_out_still_required_with_parser_diagnostic(self):
        result = self.cli("freeze-retrieval")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr,
                         "error: the following arguments are required: "
                         "--out\n")

    def test_profile_outside_mode_rejected(self):
        result = self.cli("freeze-retrieval", "--profile", "cpu")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr,
                         "error: --profile requires --neural-memory\n")

    def test_legacy_flag_outside_mode_rejected_in_argv_order(self):
        result = self.cli("freeze-retrieval", "--neural-memory", "--size", "3",
                          "--out", "x")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(
            result.stderr,
            "error: option not allowed with --neural-memory: --size\n")

    def test_invalid_profile(self):
        result = self.cli("freeze-retrieval", "--neural-memory",
                          "--profile", "gpu")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr,
                         "error: --profile must be cpu or weaver\n")
        self.assertFalse(os.path.isdir(os.path.join(
            self.home, "neural-memory", "configs")))

    def test_reader_rejects_bad_digests(self):
        with self.assertRaisesRegex(NeuralConfigError,
                                    "must be a SHA-256 digest"):
            read_config("zz", self.env)
        digest = "0" * 64
        with self.assertRaisesRegex(NeuralConfigError,
                                    "config not found: " + digest):
            read_config(digest, self.env)

    def test_reader_rejects_tampered_bytes(self):
        path, digest = freeze("cpu", self.env)
        with open(path, "wb") as handle:
            handle.write(b"{}")
        with self.assertRaisesRegex(NeuralConfigError,
                                    "invalid neural memory config: " + digest):
            read_config(digest, self.env)

    def test_verify_inputs_detects_code_change(self):
        path, digest = freeze("cpu", self.env)
        config = read_config(digest, self.env)
        neural_config.verify_inputs(config, self.env)
        config["code_fingerprint"]["sources"]["runner/retrieval.py"] = "0" * 64
        with self.assertRaisesRegex(NeuralConfigError,
                                    "frozen neural memory inputs changed"):
            neural_config.verify_inputs(config, self.env)


if __name__ == "__main__":
    unittest.main()
