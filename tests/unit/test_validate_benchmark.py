"""Tests for benchmark versioning, manifest and validate-benchmark (T1)."""

import contextlib
import io
import json
import os
import re
import tempfile
import unittest

from ivik.cli import main
from ivik.render import get_renderer
from ivik.validation.truth import normalize, validate_benchmark
from ivik.world import generate_world


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(map(str, argv)))
    return code, out.getvalue().splitlines(), err.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.world_dir = os.path.join(self.root, "world")
        self.corpus_dir = os.path.join(self.root, "corpus")
        code, lines, err = run_cli("generate-world", "--seed", 2, "--size", 2,
                                   "--out", self.world_dir)
        self.assertEqual(code, 0, err)
        with open(os.path.join(self.world_dir, "world.json"),
                  encoding="utf-8") as handle:
            self.world = json.load(handle)
        self.docs = list(get_renderer("template").render(self.world).values())
        code, lines, err = run_cli("render-corpus", "--world", self.world_dir,
                                   "--out", self.corpus_dir)
        self.assertEqual(code, 0, err)

    def generate(self, name, *extra):
        out = os.path.join(self.root, name)
        code, lines, err = run_cli("generate-benchmark",
                                   "--world", self.world_dir, "--out", out,
                                   *extra)
        return code, lines, err, out

    def validate(self, bench, *extra):
        return run_cli("validate-benchmark", "--world", self.world_dir,
                       "--benchmark", bench, "--corpus", self.corpus_dir,
                       *extra)

    def load(self, bench):
        with open(os.path.join(bench, "questions.json"), encoding="utf-8") as f:
            questions = json.load(f)
        with open(os.path.join(bench, "answers.json"), encoding="utf-8") as f:
            answers = json.load(f)
        return questions, answers

    # --- AC1 / AC6 ---------------------------------------------------------
    def test_validate_version_two_clean(self):
        code, lines, err, bench = self.generate("v2", "--benchmark-version", 2)
        self.assertEqual(code, 0, err)
        self.assertTrue(lines[-1].startswith("UNIQUE "))
        code, lines, err = self.validate(bench)
        self.assertEqual(code, 0, err)
        self.assertEqual(lines[0], "TRUTH checked=%d mismatches=0"
                         % len(self.load(bench)[0]))
        self.assertEqual(lines[-1], "VALID")
        self.assertFalse([l for l in lines if l.startswith("ISSUE")])

    def test_version_two_no_duplicates(self):
        code, lines, err, bench = self.generate("v2", "--benchmark-version", 2,
                                                "--per-category", 20)
        self.assertEqual(code, 0, err)
        questions, answers = self.load(bench)
        with open(os.path.join(bench, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["unique_total"], len(questions))
        self.assertLess(len(questions), 120)
        self.assertEqual(lines[-1], "UNIQUE %d/120" % len(questions))
        by_id = {a["id"]: a for a in answers}
        for i in range(len(questions)):
            for j in range(i + 1, len(questions)):
                q1, q2 = questions[i], questions[j]
                if q1["category"] != q2["category"]:
                    continue
                a1, a2 = by_id[q1["id"]], by_id[q2["id"]]
                exact = (normalize(q1["question"]) == normalize(q2["question"])
                         and q1["as_of"] == q2["as_of"])
                caps = lambda t: set(re.findall(r"[A-Z][A-Za-z]*", t))
                equivalent = (q1["as_of"] == q2["as_of"]
                              and a1["expected"] == a2["expected"]
                              and caps(q1["question"]) == caps(q2["question"]))
                self.assertFalse(exact or equivalent, (q1, q2))
        code, lines, err = self.validate(bench, "--per-category", 20)
        self.assertEqual(code, 0, err)
        self.assertIn("duplicates=0", lines[2])
        self.assertTrue(lines[2].startswith("SAMPLE requested=120 actual=%d"
                                            % len(questions)))
        self.assertEqual(lines[-1], "VALID")

    # --- AC2 ---------------------------------------------------------------
    def test_truth_mismatch(self):
        code, lines, err, bench = self.generate("v2", "--benchmark-version", 2)
        questions, answers = self.load(bench)
        answer = next(a for a in answers if a["category"] == "direct")
        other = next(c["name"] for c in self.world["characters"]
                     if c["name"] != answer["expected"])
        answer["expected"] = other
        with open(os.path.join(bench, "answers.json"), "w",
                  encoding="utf-8") as f:
            json.dump(answers, f, indent=2, sort_keys=True)
        code, lines, err = self.validate(bench)
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], "TRUTH checked=%d mismatches=1"
                         % len(questions))
        truth = [l for l in lines if l.startswith("ISSUE truth ")]
        self.assertEqual(len(truth), 1)
        self.assertTrue(truth[0].startswith("ISSUE truth %s expected=%s "
                                            % (answer["id"], other)))
        self.assertEqual(lines[-1], "INVALID")

    # --- AC3 ---------------------------------------------------------------
    def test_evidence_present(self):
        code, lines, err, bench = self.generate("v2", "--benchmark-version", 2)
        questions, answers = self.load(bench)
        answer = next(a for a in answers if a["category"] == "unanswerable")
        with open(os.path.join(self.corpus_dir, "leak.md"), "w",
                  encoding="utf-8") as f:
            f.write("# Leak\nYear: 1\n\nCode %s recorded.\n"
                    % answer["true_answer"])
        code, lines, err = self.validate(bench)
        self.assertEqual(code, 1)
        self.assertIn("ISSUE evidence-present %s" % answer["id"], lines)
        self.assertGreaterEqual(int(re.search(r"unsupported=(\d+)",
                                              lines[1]).group(1)), 1)
        self.assertEqual(lines[-1], "INVALID")

    # --- AC4 ---------------------------------------------------------------
    def test_unsupported(self):
        code, lines, err, bench = self.generate("v2", "--benchmark-version", 2)
        questions, answers = self.load(bench)
        answer = next(a for a in answers if a["category"] == "direct")
        question = next(q for q in questions if q["id"] == answer["id"])
        removed = 0
        for name in os.listdir(self.corpus_dir):
            path = os.path.join(self.corpus_dir, name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            m = re.search(r"^Year: (\d+)$", text, re.M)
            year = int(m.group(1)) if m else 0
            if answer["expected"] in text and year <= question["as_of"]:
                os.remove(path)
                removed += 1
        self.assertGreater(removed, 0)
        code, lines, err = self.validate(bench)
        self.assertEqual(code, 1)
        self.assertIn("ISSUE unsupported %s" % answer["id"], lines)
        self.assertEqual(lines[-1], "INVALID")

    # --- AC5 ---------------------------------------------------------------
    def test_version_one_duplicates_reported(self):
        code, lines, err, bench = self.generate("v1", "--per-category", 20)
        self.assertEqual(code, 0, err)
        code, lines, err = self.validate(bench, "--per-category", 20)
        self.assertEqual(code, 1)
        sample = lines[2]
        self.assertRegex(sample, r"SAMPLE requested=120 actual=120 "
                                 r"unique=\d+ duplicates=([1-9]\d*)")
        dup = [l for l in lines if re.match(r"ISSUE duplicate q\d+ of q\d+$",
                                            l)]
        self.assertTrue(dup)
        coverage = [l for l in lines
                    if l.startswith("COVERAGE ") and " requested=20 " in l]
        self.assertEqual(len(coverage), 6)
        self.assertTrue(any(re.match(r"COVERAGE \S+ requested=20 "
                                     r"actual=(\d+) unique=(\d+)$", l)
                            and int(l.split("unique=")[1])
                            < int(l.split("actual=")[1].split()[0])
                            for l in coverage))
        self.assertEqual(lines[-1], "INVALID")

    # --- AC7 ---------------------------------------------------------------
    def test_default_matches_version_one_and_manifest(self):
        code_a, lines_a, err_a, bench_a = self.generate("a")
        code_b, lines_b, err_b, bench_b = self.generate("b",
                                                        "--benchmark-version", 1)
        self.assertEqual(lines_a, lines_b)
        for name in ("questions.json", "answers.json"):
            with open(os.path.join(bench_a, name), "rb") as fa, \
                    open(os.path.join(bench_b, name), "rb") as fb:
                self.assertEqual(fa.read(), fb.read())
        with open(os.path.join(bench_a, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["benchmark_version"], 1)
        self.assertEqual(manifest["requested_per_category"], 5)
        self.assertEqual(manifest["requested_total"], 30)
        self.assertEqual(manifest["actual_total"], len(self.load(bench_a)[0]))
        self.assertEqual(sorted(manifest["unique_per_category"]),
                         ["correction", "direct", "multihop", "paraphrase",
                          "reverse", "unanswerable"])

    def test_bad_version(self):
        code, lines, err, _ = self.generate("bad", "--benchmark-version", 4)
        self.assertEqual(code, 2)
        self.assertEqual(lines, [])
        self.assertEqual(err, "error: benchmark version must be 1, 2 or 3\n")

    def test_missing_inputs(self):
        missing = os.path.join(self.root, "nope")
        for args in (("--world", missing, "--benchmark", self.world_dir,
                      "--corpus", self.corpus_dir),
                     ("--world", self.world_dir, "--benchmark", missing,
                      "--corpus", self.corpus_dir),
                     ("--world", self.world_dir, "--benchmark", self.world_dir,
                      "--corpus", missing)):
            code, lines, err = run_cli("validate-benchmark", *args)
            self.assertEqual(code, 2)
            self.assertEqual(lines, [])
        self.assertEqual(run_cli("validate-benchmark", "--world", missing,
                                 "--benchmark", self.world_dir,
                                 "--corpus", self.corpus_dir)[2],
                         "error: world not found: %s\n"
                         % os.path.join(missing, "world.json"))

    def test_derive_answer_independence(self):
        # Truth derivation is independent: it works from the question text
        # alone and must not import the benchmark generator.
        import ivik.validation.truth as truth
        with open(truth.__file__, encoding="utf-8") as handle:
            source = handle.read()
        for line in source.splitlines():
            if line.startswith("import ") or line.startswith("from "):
                self.assertNotIn("benchmark", line)


if __name__ == "__main__":
    unittest.main()
