"""Paired study builder and run-retrieval --study."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ID = re.compile(r"\b(sys|pla|set|chr|fac|evt|ins|exp|nch|clm)-\d{3,}")


class PairedStudyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.study = os.path.join(cls.temp.name, "study")
        cls.build = cls.run_cli("generate-benchmark", "--paired", "--seed", "3",
                                "--out", cls.study)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def run_cli(cls, *args):
        env = dict(os.environ, IVIK_HOME=os.path.join(cls.temp.name, "home"))
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "ivik.py")] + list(args),
            capture_output=True, text=True, env=env, timeout=300)

    def load(self, *parts):
        with open(os.path.join(self.study, *parts), encoding="utf-8") as handle:
            return json.load(handle)

    def test_pairing_and_public_split(self):
        self.assertEqual(self.build.returncode, 0, self.build.stderr)
        questions = {c: self.load("public", c, "questions.json")
                     for c in ("control", "A", "B", "C")}
        self.assertEqual(questions["control"], questions["B"])
        self.assertEqual(questions["A"], questions["C"])
        for old, new in zip(questions["control"], questions["A"]):
            self.assertNotEqual(old["question"], new["question"])
            self.assertEqual(old["as_of"], new["as_of"])
        for directory, _, files in os.walk(os.path.join(self.study, "public")):
            for name in files:
                with open(os.path.join(directory, name), encoding="utf-8") as handle:
                    self.assertIsNone(ID.search(name + "\n" + handle.read()))

    def test_study_measurement(self):
        done = self.run_cli("run-retrieval", "--study", self.study,
                            "--candidates", "sqlite-bm25", "--depths", "2,500")
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(lines[0], "NARRATIVE-STUDY nv-0001")
        self.assertEqual(sum(l.startswith("RESULT ") for l in lines), 10)
        self.assertEqual(sum(l.startswith("ATTRIBUTION ") for l in lines), 2)
        # Unlimited depth covers every proof of the template corpus.
        self.assertTrue(any("condition=control k=500" in l
                            and "path_recall=1.000" in l for l in lines))

    def test_errors(self):
        cases = [
            (("generate-benchmark", "--paired", "--seed", "3", "--out",
              self.study), "--out must be empty or absent"),
            (("run-retrieval", "--study", self.study, "--seeds", "1"),
             "settings are fixed by --study"),
            (("run-retrieval", "--study", "/nonexistent"),
             "study not found: /nonexistent"),
            (("run-retrieval", "--study", self.study, "--candidates", "nope"),
             "unknown candidate: nope"),
            (("run-retrieval", "--study", self.study, "--depths", "0"),
             "depths must be positive integers"),
        ]
        for args, message in cases:
            done = self.run_cli(*args)
            self.assertEqual((done.returncode, done.stderr),
                             (2, "error: %s\n" % message))


if __name__ == "__main__":
    unittest.main()
