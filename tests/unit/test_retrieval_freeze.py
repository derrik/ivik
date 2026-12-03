"""Unit tests for T5: frozen retrieval configs and fresh-world evaluation."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ivik.retrieval import registry
from ivik.runner.retrieval import (RetrievalError, freeze_retrieval,
                                   load_configuration, run_retrieval)


class FreezeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = os.path.join(temporary.name, "home")
        self.models = os.path.join(temporary.name, "models")
        self._saved = dict(os.environ)
        os.environ.update(IVIK_HOME=self.home, IVIK_MODEL_DIR=self.models)
        self.out = os.path.join(temporary.name, "cfg", "retrieval.json")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)

    def test_freeze_reports_hash_of_file(self):
        lines = freeze_retrieval(self.out, size=4,
                                 candidates="sqlite-bm25,dense-hash")
        data = Path(self.out).read_bytes()
        self.assertEqual(lines, ["FROZEN %s" % hashlib.sha256(data).hexdigest()])

    def test_frozen_settings_are_normalised(self):
        freeze_retrieval(self.out, size=4, candidates="sqlite-bm25,dense-hash")
        config = load_configuration(self.out)
        settings = config["settings"]
        self.assertEqual(settings["size"], 4)
        self.assertEqual(settings["candidates"], ["sqlite-bm25", "dense-hash"])
        self.assertEqual(settings["depths"], [1, 3, 5, 8, 16])
        self.assertEqual(settings["token_budgets"], [32, 64, 128, 256])
        self.assertEqual(settings["bootstrap_replicates"], 5000)
        self.assertIn("runner/retrieval.py", config["source_hashes"])

    def test_freeze_rejects_invalid_settings(self):
        with self.assertRaisesRegex(RetrievalError, "unknown candidate: nope"):
            freeze_retrieval(self.out, candidates="nope")
        with self.assertRaisesRegex(RetrievalError,
                                    "depths must be positive integers"):
            freeze_retrieval(self.out, depths="0")

    def test_evaluation_on_fresh_worlds_records_config_hash(self):
        freeze_retrieval(self.out, size=4, candidates="sqlite-bm25,dense-hash")
        sha = hashlib.sha256(Path(self.out).read_bytes()).hexdigest()
        _id, report, path, lines = run_retrieval(config=self.out,
                                                 fresh_worlds=2)
        self.assertEqual(lines[0].split()[:4],
                         ["RETRIEVAL", _id, "role=evaluation", "worlds=2"])
        self.assertEqual(report["config_sha256"], sha)
        self.assertEqual(report["role"], "evaluation")
        self.assertEqual(report["size"], 4)
        self.assertEqual(len(report["seeds"]), 2)
        self.assertEqual(len(set(report["seeds"])), 2)
        # Development runs record no configuration hash.
        _id, dev, _path, _lines = run_retrieval(seeds="7")
        self.assertIsNone(dev["config_sha256"])

    def test_settings_are_fixed_by_config(self):
        freeze_retrieval(self.out, candidates="sqlite-bm25")
        with self.assertRaisesRegex(RetrievalError, "--config requires"):
            run_retrieval(config=self.out)
        with self.assertRaisesRegex(RetrievalError, "settings are fixed"):
            run_retrieval(config=self.out, fresh_worlds=1, seeds="1")

    def test_source_hash_change_refuses_and_writes_nothing(self):
        freeze_retrieval(self.out, candidates="sqlite-bm25")
        payload = json.loads(Path(self.out).read_text(encoding="utf-8"))
        key = sorted(payload["source_hashes"])[0]
        payload["source_hashes"][key] = "0" * 64
        Path(self.out).write_text(json.dumps(payload, sort_keys=True,
                                             indent=2) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(
                RetrievalError,
                "implementation changed since configuration was frozen"):
            run_retrieval(config=self.out, fresh_worlds=1)
        self.assertFalse(os.path.exists(os.path.join(self.home, "retrieval")))

    def test_model_artifact_change_refuses(self):
        source = os.path.join(os.environ["IVIK_MODEL_DIR"], "..", "src")
        os.makedirs(os.path.join(source, "1_Pooling"))
        listing = subprocess.run(
            [sys.executable, "ivik.py", "list-models"], capture_output=True,
            text=True, env=os.environ, cwd=str(REPO)).stdout.splitlines()
        names = next(line for line in listing
                     if line.startswith("MODEL minilm ")
                     ).split(" files=")[1].split(" status=")[0].split(",")
        for name in names:
            with open(os.path.join(source, name), "w") as handle:
                handle.write(name)
        subprocess.run([sys.executable, "ivik.py", "fetch-model",
                        "--model", "minilm", "--source", source],
                       check=True, capture_output=True, env=os.environ,
                       cwd=str(REPO))
        freeze_retrieval(self.out, candidates="dense-minilm")
        # Unchanged artifacts: the run proceeds. The artifacts are dummies, so
        # the inference dependency is hidden even where torch is installed:
        # the candidate is skipped for a missing optional dependency, which
        # is not an error, instead of loading the dummy files.
        with mock.patch.object(registry, "INFERENCE_DEPENDENCIES",
                               ("ivik_absent_inference_dependency",)):
            _id, report, _path, _lines = run_retrieval(config=self.out,
                                                       fresh_worlds=1)
        self.assertEqual(report["role"], "evaluation")
        with open(os.path.join(os.environ["IVIK_MODEL_DIR"], "minilm",
                               "files", "config.json"), "w") as handle:
            handle.write("tampered")
        with self.assertRaisesRegex(
                RetrievalError,
                "model artifacts changed since configuration was frozen"):
            run_retrieval(config=self.out, fresh_worlds=1)


class CliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.env = dict(os.environ,
                        IVIK_HOME=os.path.join(temporary.name, "home"),
                        IVIK_MODEL_DIR=os.path.join(temporary.name, "models"))
        self.out = os.path.join(temporary.name, "retrieval.json")

    def cli(self, *args):
        return subprocess.run([sys.executable, "ivik.py", *map(str, args)],
                              cwd=str(REPO), env=self.env,
                              capture_output=True, text=True, timeout=60)

    def test_cli_freeze_then_run(self):
        frozen = self.cli("freeze-retrieval", "--out", self.out, "--size", "4",
                          "--candidates", "sqlite-bm25,dense-hash")
        self.assertEqual(frozen.returncode, 0, frozen.stderr)
        sha = frozen.stdout.strip().split()[-1]
        self.assertEqual(sha, hashlib.sha256(
            Path(self.out).read_bytes()).hexdigest())
        run = self.cli("run-retrieval", "--config", self.out,
                       "--fresh-worlds", "2")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertRegex(run.stdout.splitlines()[0],
                         r"^RETRIEVAL rt-\d{4} role=evaluation worlds=2 "
                         r"questions=\d+$")
        report = json.loads(Path(run.stdout.strip().splitlines()[-1]
                                [len("REPORT "):]).read_text(encoding="utf-8"))
        self.assertEqual(report["config_sha256"], sha)
        self.assertEqual(report["size"], 4)
        bad = self.cli("run-retrieval", "--config", self.out,
                       "--fresh-worlds", "2", "--size", "5")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stderr.strip(),
                         "error: settings are fixed by --config")
        alone = self.cli("run-retrieval", "--config", self.out)
        self.assertEqual(alone.returncode, 2)
        self.assertEqual(alone.stderr.strip(),
                         "error: --config requires --fresh-worlds")


if __name__ == "__main__":
    unittest.main()
