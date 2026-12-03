"""New experiments default to benchmark V3 / measurement V2 (AC1, AC2)."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from ivik.cli import build_parser, main


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(map(str, argv)))
    return code, out.getvalue().splitlines(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self._environ = dict(os.environ)
        os.environ["IVIK_HOME"] = self.home
        self.addCleanup(self._restore)

    def _restore(self):
        os.environ.clear()
        os.environ.update(self._environ)

    def read(self, *parts):
        with open(os.path.join(self.home, *parts), encoding="utf-8") as handle:
            return json.load(handle)


class TestDefaults(Base):
    def test_run_experiment_defaults_to_version_three(self):
        code, lines, err = run_cli("run-experiment", "--seed", "1")
        self.assertEqual(code, 0, err)
        result = self.read("runs", "run-0001", "result.json")
        self.assertEqual(result["benchmark_version"], 3)
        self.assertEqual(result["measurement_version"], 2)
        self.assertTrue([l for l in lines if l.startswith("METRICS ")])

    def test_run_multiseed_defaults_to_version_three(self):
        code, lines, err = run_cli("run-multiseed", "--seeds", "1,2,3,4,5",
                                   "--candidates", "none")
        self.assertEqual(code, 0, err)
        report = self.read("multiseed", "ms-0001", "report.json")
        self.assertEqual(report["benchmark_version"], 3)
        self.assertEqual(report["measurement_version"], 2)

    def test_explicit_historical_versions_still_work(self):
        for version in (1, 2):
            run_cli("run-experiment", "--seed", "1", "--candidates", "none",
                    "--benchmark-version", str(version))
            result = self.read("runs", "run-%04d" % version, "result.json")
            self.assertEqual(result["benchmark_version"], version)
            self.assertEqual(result["measurement_version"], 1)


class TestUntouchedDefaults(unittest.TestCase):
    def _default(self, command, option, *extra):
        parser = build_parser()
        args = parser.parse_args([command, *extra])
        return getattr(args, option, "missing")

    def test_generate_benchmark_and_diagnose_retrieval_stay_on_version_one(self):
        self.assertEqual(
            self._default("generate-benchmark", "benchmark_version",
                          "--world", "w", "--out", "o"), 1)
        self.assertEqual(
            self._default("diagnose-retrieval", "benchmark_version",
                          "--seed", "1"), 1)

    def test_python_function_defaults_are_unchanged(self):
        import inspect
        from ivik.runner import run_experiment
        from ivik.runner.multiseed import run_multiseed
        self.assertEqual(inspect.signature(run_experiment).parameters[
            "benchmark_version"].default, 1)
        self.assertEqual(inspect.signature(run_multiseed).parameters[
            "benchmark_version"].default, 2)


if __name__ == "__main__":
    unittest.main()
