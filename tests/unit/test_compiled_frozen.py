"""Acceptance tests for the frozen compiled protocol (T2: AC12-AC14).

These exercise the CLI end to end with a fresh ``IVIK_HOME``:
``freeze-retrieval --compiled`` freezes a digest-addressed config,
``run-retrieval --compiled --config <digest> --fresh-worlds N`` evaluates
it on held-out entropy-seeded worlds, and invalid inputs fail closed with
the specified messages before any state is written.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))))


class FrozenCli:
    """A fresh IVIK_HOME and a subprocess runner for the CLI."""

    def __init__(self, case):
        temporary = tempfile.TemporaryDirectory()
        case.addCleanup(temporary.cleanup)
        self.case = case
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"))
        for name in ("IVIK_NEURAL_URL", "IVIK_NEURAL_SHA256",
                     "IVIK_LOCAL_LLM_URL"):
            self.env.pop(name, None)

    def run(self, *args):
        return subprocess.run([sys.executable, "ivik.py", *args], cwd=ROOT,
                              env=self.env, capture_output=True, text=True,
                              timeout=60)

    def ok(self, *args):
        result = self.run(*args)
        self.case.assertEqual(result.returncode, 0, result.stderr)
        self.case.assertEqual(result.stderr, "")
        return result.stdout

    def fail(self, *args, message):
        result = self.run(*args)
        self.case.assertEqual(result.returncode, 2)
        self.case.assertEqual(result.stdout, "")
        self.case.assertEqual(result.stderr, "error: %s\n" % message)
        return result.stderr


class FreezeCompiledTests(unittest.TestCase):
    """AC12: freeze-retrieval --compiled writes the canonical config."""

    def setUp(self):
        self.cli = FrozenCli(self)

    def freeze(self, *extra):
        stdout = self.cli.ok("freeze-retrieval", "--compiled", *extra)
        self.assertRegex(stdout, r"\AFROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        line = stdout.rstrip("\n")[len("FROZEN "):]
        path, digest = line.rsplit(" sha256=", 1)
        config = self.cli.home / "compiled/configs" / (digest + ".json")
        self.assertEqual(path, str(config))
        self.assertEqual(
            hashlib.sha256(config.read_bytes()).hexdigest(), digest)
        return digest, json.loads(config.read_text())

    def test_offline_config_and_idempotence(self):
        digest, data = self.freeze()
        self.assertEqual(sorted(data),
                         ["arms", "backend", "bootstrap", "code_fingerprint",
                          "schema", "workloads"])
        self.assertEqual(data["schema"], "ivik.compiled-config/v1")
        self.assertEqual(data["backend"], "offline")
        self.assertEqual(data["arms"], ["none", "symbolic"])
        self.assertEqual(data["bootstrap"], {"replicates": 2000,
                                             "seed": 20261208})
        self.assertRegex(data["code_fingerprint"], r"\A[0-9a-f]{64}\Z")
        # No timestamps and no host paths in the canonical document.
        text = (self.cli.home / "compiled/configs" / (digest + ".json")
                ).read_text()
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), data)
        self.assertNotIn(str(self.cli.home), text)
        self.assertEqual(self.cli.ok("freeze-retrieval", "--compiled"),
                         "FROZEN %s sha256=%s\n"
                         % (self.cli.home / "compiled/configs" /
                            (digest + ".json"), digest))

    def test_weaver_arms_and_distinct_digest(self):
        offline, _ = self.freeze()
        weaver, data = self.freeze("--backend", "weaver")
        self.assertEqual(data["arms"], ["none", "text", "prefix-cache",
                                        "neural", "symbolic"])
        self.assertEqual(data["backend"], "weaver")
        self.assertNotEqual(offline, weaver)

    def test_backend_value_rejected(self):
        self.cli.fail("freeze-retrieval", "--compiled", "--backend", "x",
                      message="--backend must be offline or weaver")
        self.assertFalse((self.cli.home / "compiled/configs").exists()
                         and any((self.cli.home / "compiled/configs")
                                 .iterdir()))

    def test_out_not_allowed(self):
        self.cli.fail("freeze-retrieval", "--compiled", "--out", "x",
                      message="option not allowed with --compiled: --out")

    def test_mode_conflict(self):
        self.cli.fail("freeze-retrieval", "--compiled", "--workloads",
                      message="choose only one of --workloads, --application "
                              "or --compiled")


class RunFrozenTests(unittest.TestCase):
    """AC13: run-retrieval --compiled --config d --fresh-worlds N."""

    def setUp(self):
        self.cli = FrozenCli(self)
        stdout = self.cli.ok("freeze-retrieval", "--compiled")
        self.digest = stdout.rstrip("\n").rsplit(" sha256=", 1)[1]

    def test_frozen_run_header_seeds_and_accuracy(self):
        stdout = self.cli.ok("run-retrieval", "--compiled", "--config",
                             self.digest, "--fresh-worlds", "2")
        self.assertTrue(stdout.startswith(
            "COMPILED nc-0001 protocol=frozen backend=offline worlds=2 "
            "questions=72\n"))
        worlds = re.findall(r"^WORLD (\d+) questions=36", stdout,
                            re.MULTILINE)
        self.assertEqual(len(worlds), 2)
        seeds = [int(seed) for seed in worlds]
        self.assertEqual(len(set(seeds)), 2)  # distinct
        for seed in seeds:
            self.assertTrue(6 <= seed <= 2147483647)
        self.assertIn("ARM symbolic rule-application=1.000 "
                      "procedural-execution=1.000 composition=1.000 "
                      "revision=1.000 conflict=1.000 induction=1.000 "
                      "overall=1.000\n", stdout)
        config = json.loads((self.cli.home / "compiled/nc-0001" /
                             "config.json").read_text())
        self.assertEqual(config["input_config_digest"], self.digest)
        self.assertEqual(config["mode"], "frozen")
        self.assertEqual(config["seeds"], seeds)
        self.assertEqual(config["backend"], "offline")


class FrozenValidationTests(unittest.TestCase):
    """AC14: invalid frozen inputs fail closed before any state."""

    def setUp(self):
        self.cli = FrozenCli(self)
        stdout = self.cli.ok("freeze-retrieval", "--compiled")
        self.digest = stdout.rstrip("\n").rsplit(" sha256=", 1)[1]

    def test_config_must_be_a_digest(self):
        self.cli.fail("run-retrieval", "--compiled", "--config", "abc",
                      "--fresh-worlds", "1",
                      message="--config must be a SHA-256 digest")

    def test_unknown_digest_not_found(self):
        self.cli.fail("run-retrieval", "--compiled", "--config", "0" * 64,
                      "--fresh-worlds", "1",
                      message="compiled config not found: %s" % ("0" * 64))

    def test_edited_config_is_invalid(self):
        path = self.cli.home / "compiled/configs" / (self.digest + ".json")
        data = json.loads(path.read_text())
        data["backend"] = "weaver"  # changes the bytes, not the digest
        path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
        self.cli.fail("run-retrieval", "--compiled", "--config", self.digest,
                      "--fresh-worlds", "1",
                      message="invalid compiled config: %s" % self.digest)

    def test_changed_code_fingerprint_refused(self):
        path = self.cli.home / "compiled/configs" / (self.digest + ".json")
        data = json.loads(path.read_text())
        data["code_fingerprint"] = "1" * 64  # a different valid fingerprint
        payload = (json.dumps(data, indent=1, sort_keys=True) + "\n"
                   ).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        self.assertNotEqual(digest, self.digest)
        (self.cli.home / "compiled/configs" / (digest + ".json")).write_bytes(
            payload)
        self.cli.fail("run-retrieval", "--compiled", "--config", digest,
                      "--fresh-worlds", "1",
                      message="frozen compiled inputs changed")

    def test_fresh_worlds_range(self):
        for count in ("0", "11"):
            self.cli.fail("run-retrieval", "--compiled", "--config",
                          self.digest, "--fresh-worlds", count,
                          message="--fresh-worlds must be between 1 and 10")
        self.assertFalse((self.cli.home / "compiled").glob("nc-*")
                         and any((self.cli.home / "compiled").glob("nc-*")))

    def test_backend_not_allowed_with_config(self):
        self.cli.fail("run-retrieval", "--compiled", "--config", self.digest,
                      "--fresh-worlds", "1", "--backend", "weaver",
                      message="option not allowed with --compiled: --backend")


if __name__ == "__main__":
    unittest.main()
