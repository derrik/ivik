import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock

from ivik.workloads import WorkloadError
from ivik.workloads.config import (CONFIG_SCHEMA, build_config, code_fingerprint,
                                   config_path, freeze, load, serialize)
from ivik.workloads.study import fresh_seeds


class FrozenConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = temporary.name
        patcher = mock.patch("ivik.registry.home", lambda: root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.home = root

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
        self.assertEqual(list(json.loads(payload)), sorted(json.loads(payload)))

    def test_reader_changes_the_digest(self):
        deterministic = freeze("deterministic")[1]
        local = freeze("local")[1]
        self.assertNotEqual(deterministic, local)
        config, _digest = load(local)
        self.assertEqual(config["reader"], "local")

    def test_unknown_digest_is_not_found(self):
        with self.assertRaises(WorkloadError) as caught:
            load("0" * 64)
        self.assertEqual(str(caught.exception),
                         "workload config not found: %s" % ("0" * 64))

    def test_edited_file_is_invalid(self):
        _path, digest = freeze("deterministic")
        with open(config_path(digest), "a", encoding="utf-8") as handle:
            handle.write(" ")
        with self.assertRaises(WorkloadError) as caught:
            load(digest)
        self.assertEqual(str(caught.exception),
                         "invalid workload config: %s" % digest)

    def test_changed_fingerprint_is_refused(self):
        _path, digest = freeze("deterministic")
        config = build_config("deterministic")
        config["code_fingerprint"] = "f" * 64
        payload = serialize(config)
        other = hashlib.sha256(payload).hexdigest()
        self.assertNotEqual(other, digest)
        with open(config_path(other), "wb") as handle:
            handle.write(payload)
        with self.assertRaises(WorkloadError) as caught:
            load(other)
        self.assertEqual(str(caught.exception), "frozen workload inputs changed")

    def test_malformed_fingerprint_is_invalid(self):
        freeze("deterministic")  # creates the configs directory
        config = build_config("deterministic")
        del config["code_fingerprint"]
        payload = serialize(config)
        digest = hashlib.sha256(payload).hexdigest()
        with open(config_path(digest), "wb") as handle:
            handle.write(payload)
        with self.assertRaises(WorkloadError) as caught:
            load(digest)
        self.assertEqual(str(caught.exception),
                         "invalid workload config: %s" % digest)

    def test_fingerprint_covers_the_workload_package(self):
        self.assertRegex(code_fingerprint(), r"^[0-9a-f]{64}$")


class FreshSeedsTests(unittest.TestCase):
    def test_distinct_seeds_in_range(self):
        seeds = fresh_seeds(10)
        self.assertEqual(len(seeds), 10)
        for seed in seeds:
            self.assertIsInstance(seed, int)
            self.assertTrue(6 <= seed <= 2147483647)

    def test_repeated_draws_differ(self):
        self.assertNotEqual(fresh_seeds(3), fresh_seeds(3))


if __name__ == "__main__":
    unittest.main()