"""Unit tests for the frozen application protocol (AC14-AC16)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ivik.application import ApplicationError
from ivik.application.config import (BUDGETS, CONFIG_SCHEMA, build_config,
                                     config_path, freeze, load, serialize)
from ivik.application.study import fresh_seeds


def _run_cli(home, *args):
    env = dict(os.environ, IVIK_HOME=str(home))
    for name in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL",
                 "IVIK_LOCAL_LLM_SHA256"):
        env.pop(name, None)
    result = subprocess.run([sys.executable, "ivik.py", *args],
                            cwd=os.path.dirname(os.path.dirname(
                                os.path.dirname(os.path.abspath(__file__)))),
                            env=env, capture_output=True, text=True,
                            timeout=300)
    return result.returncode, result.stdout, result.stderr


class FrozenConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = temporary.name
        patcher = mock.patch("ivik.registry.home", lambda: root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.home = root

    def test_config_is_canonical(self):
        config = build_config("deterministic")
        self.assertEqual(set(config), {"schema", "reader", "workloads", "arms",
                                       "budgets", "bootstrap",
                                       "code_fingerprint"})
        self.assertEqual(config["schema"], "ivik.application-config/v1")
        self.assertEqual(config["reader"], "deterministic")
        self.assertEqual(config["budgets"],
                         {"none": 0, "bm25": 256, "dense-hash": 256,
                          "hybrid": 256, "iterative": 256, "pack": 256,
                          "full-context": 4096, "gold-evidence": -1})
        self.assertEqual(config["bootstrap"], {"replicates": 2000,
                                               "seed": 20261208})
        self.assertEqual(config["budgets"], BUDGETS)

    def test_freeze_is_digest_addressed_and_idempotent(self):
        first = freeze("deterministic")
        second = freeze("deterministic")
        self.assertEqual(first, second)
        path, digest = first
        with open(path, "rb") as handle:
            payload = handle.read()
        self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)
        self.assertEqual(path, config_path(digest))
        self.assertTrue(payload.endswith(b"\n"))
        self.assertEqual(json.loads(payload.decode("utf-8"))["schema"],
                         CONFIG_SCHEMA)

    def test_reader_changes_the_digest(self):
        deterministic = freeze("deterministic")[1]
        local = freeze("local")[1]
        self.assertNotEqual(deterministic, local)
        config, _digest = load(local)
        self.assertEqual(config["reader"], "local")

    def test_bad_reader_is_refused(self):
        with self.assertRaises(ApplicationError) as caught:
            freeze("x")
        self.assertEqual(str(caught.exception),
                         "--reader must be deterministic or local")

    def test_unknown_digest_is_not_found(self):
        with self.assertRaises(ApplicationError) as caught:
            load("0" * 64)
        self.assertEqual(str(caught.exception),
                         "application config not found: %s" % ("0" * 64))

    def test_edited_file_is_invalid(self):
        _path, digest = freeze("deterministic")
        with open(config_path(digest), "a", encoding="utf-8") as handle:
            handle.write(" ")
        with self.assertRaises(ApplicationError) as caught:
            load(digest)
        self.assertEqual(str(caught.exception),
                         "invalid application config: %s" % digest)

    def test_changed_fingerprint_is_refused(self):
        _path, digest = freeze("deterministic")
        with open(config_path(digest), encoding="utf-8") as handle:
            config = json.loads(handle.read())
        config["code_fingerprint"] = "0" * 64
        payload = serialize(config)
        other = hashlib.sha256(payload).hexdigest()
        with open(config_path(other), "wb") as handle:
            handle.write(payload)
        with self.assertRaises(ApplicationError) as caught:
            load(other)
        self.assertEqual(str(caught.exception),
                         "frozen application inputs changed")

    def test_fresh_seeds_in_range_and_distinct(self):
        seeds = fresh_seeds(10)
        self.assertEqual(len(seeds), 10)
        self.assertTrue(all(6 <= seed <= 2147483647 for seed in seeds))


class FreezeApplicationCliTests(unittest.TestCase):
    """AC14: freeze-retrieval --application."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"

    def test_freeze_prints_digested_path(self):
        code, out, err = _run_cli(self.home, "freeze-retrieval",
                                  "--application")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 1)
        prefix, _, rest = lines[0].partition(" sha256=")
        self.assertEqual(prefix[:len("FROZEN ")], "FROZEN ")
        path = prefix[len("FROZEN "):]
        digest = rest
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(Path(path), self.home / "applied" / "configs"
                         / (digest + ".json"))
        with open(path, "rb") as handle:
            payload = handle.read()
        self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)
        config = json.loads(payload.decode("utf-8"))
        self.assertEqual(set(config), {"schema", "reader", "workloads", "arms",
                                       "budgets", "bootstrap",
                                       "code_fingerprint"})
        self.assertEqual(config["schema"], "ivik.application-config/v1")
        self.assertEqual(config["reader"], "deterministic")
        self.assertEqual(config["budgets"], BUDGETS)
        self.assertEqual(config["bootstrap"], {"replicates": 2000,
                                               "seed": 20261208})

    def test_rerun_prints_identical_line(self):
        _code, first, _err = _run_cli(self.home, "freeze-retrieval",
                                      "--application")
        _code, second, _err = _run_cli(self.home, "freeze-retrieval",
                                       "--application")
        self.assertEqual(first, second)

    def test_reader_local_changes_digest(self):
        _code, first, _err = _run_cli(self.home, "freeze-retrieval",
                                      "--application")
        _code, second, _err = _run_cli(self.home, "freeze-retrieval",
                                       "--application", "--reader", "local")
        self.assertNotEqual(first, second)
        path = second.split()[1]
        config = json.loads(open(path, encoding="utf-8").read())
        self.assertEqual(config["reader"], "local")

    def test_bad_reader(self):
        code, out, err = _run_cli(self.home, "freeze-retrieval",
                                  "--application", "--reader", "x")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "error: --reader must be deterministic or local\n")

    def test_out_not_allowed(self):
        code, out, err = _run_cli(self.home, "freeze-retrieval",
                                  "--application", "--out", "x")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(err,
                         "error: option not allowed with --application: --out\n")


class FrozenRunCliTests(unittest.TestCase):
    """AC15 and AC16: run-retrieval --application --config --fresh-worlds."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        _code, out, _err = _run_cli(self.home, "freeze-retrieval",
                                    "--application")
        self.digest = out.split(" sha256=")[1].strip()

    def _failure(self, *args):
        code, out, err = _run_cli(self.home, "run-retrieval", *args)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(len(err.splitlines()), 1)
        self.assertTrue(err.startswith("error: "))
        return err.strip()[len("error: "):]

    def test_ac15_frozen_run(self):
        code, out, err = _run_cli(self.home, "run-retrieval", "--application",
                                  "--config", self.digest, "--fresh-worlds",
                                  "2")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0],
                         "APPLICATION ap-0001 protocol=frozen "
                         "reader=deterministic worlds=2 questions=72")
        worlds = [line for line in lines if line.startswith("WORLD ")]
        self.assertEqual(len(worlds), 2)
        seeds = [int(line.split()[1]) for line in worlds]
        self.assertEqual(len(set(seeds)), 2)
        self.assertTrue(all(6 <= seed <= 2147483647 for seed in seeds))
        config = json.loads((self.home / "applied" / "ap-0001"
                             / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["input_config_digest"], self.digest)
        self.assertEqual(sorted(config["seeds"]), sorted(seeds))

    def test_ac16_bad_digest_format(self):
        self.assertEqual(self._failure("--application", "--config", "abc",
                                       "--fresh-worlds", "1"),
                         "--config must be a SHA-256 digest")

    def test_ac16_unknown_digest(self):
        unknown = "0" * 64
        self.assertEqual(
            self._failure("--application", "--config", unknown,
                          "--fresh-worlds", "1"),
            "application config not found: %s" % unknown)

    def test_ac16_edited_file(self):
        path = self.home / "applied" / "configs" / (self.digest + ".json")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(" ")
        self.assertEqual(
            self._failure("--application", "--config", self.digest,
                          "--fresh-worlds", "1"),
            "invalid application config: %s" % self.digest)

    def test_ac16_changed_fingerprint(self):
        path = self.home / "applied" / "configs" / (self.digest + ".json")
        config = json.loads(path.read_text(encoding="utf-8"))
        config["code_fingerprint"] = "0" * 64
        payload = serialize(config)
        other = hashlib.sha256(payload).hexdigest()
        with open(self.home / "applied" / "configs"
                  / (other + ".json"), "wb") as handle:
            handle.write(payload)
        self.assertEqual(
            self._failure("--application", "--config", other,
                          "--fresh-worlds", "1"),
            "frozen application inputs changed")

    def test_ac16_fresh_worlds_range(self):
        for count in ("0", "11"):
            self.assertEqual(
                self._failure("--application", "--config", self.digest,
                              "--fresh-worlds", count),
                "--fresh-worlds must be between 1 and 10")

    def test_ac16_reader_with_config(self):
        self.assertEqual(
            self._failure("--application", "--config", self.digest,
                          "--fresh-worlds", "1", "--reader", "local"),
            "option not allowed with --application: --reader")


if __name__ == "__main__":
    unittest.main()