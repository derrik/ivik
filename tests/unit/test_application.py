"""Unit tests for the 006.3 application suite (AC1-AC13)."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from ivik.application import ARMS, WORKLOADS
from ivik.application import generator, reader


def _run_cli(home, *args):
    env = dict(os.environ, IVIK_HOME=str(home))
    for name in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL",
                 "IVIK_LOCAL_LLM_SHA256"):
        env.pop(name, None)
    result = subprocess.run([sys.executable, "ivik.py", *args],
                            cwd=os.path.dirname(os.path.dirname(
                                os.path.dirname(os.path.abspath(__file__)))),
                            env=env, capture_output=True, text=True,
                            timeout=120)
    return result.returncode, result.stdout, result.stderr


def _ok(home, *args):
    code, out, err = _run_cli(home, *args)
    assert code == 0, (code, err)
    return out.splitlines()


def _rates(line):
    return dict(part.split("=", 1) for part in line.split()[2:])


class ApplicationRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.home = Path(temporary.name) / "home"
        cls.lines = _ok(cls.home, "run-retrieval", "--application",
                        "--seeds", "3")
        cls.directory = cls.home / "applied" / "ap-0001"

    def test_ac1_shape(self):
        self.assertEqual(len(self.lines), 34)
        self.assertEqual(self.lines[0],
                         "APPLICATION ap-0001 protocol=development "
                         "reader=deterministic worlds=1 questions=36")
        self.assertRegex(self.lines[1],
                         r"^WORLD 3 questions=36 corpus_hash=[0-9a-f]{64} "
                         r"benchmark_hash=[0-9a-f]{64}$")
        self.assertEqual([line.split()[1] for line in self.lines
                          if line.startswith("ARM ")], list(ARMS))
        self.assertEqual(self.lines[-2],
                         "CANDIDATE induction class=consumption-limited")
        self.assertEqual(self.lines[-1],
                         "REPORT %s" % (self.directory / "report.json"))
        self.assertTrue((self.directory / "report.json").is_file())

    def test_ac3_failures_and_cost(self):
        arms = {line.split()[1]: _rates(line) for line in self.lines
                if line.startswith("ARM")}
        for line in self.lines:
            if line.startswith("FAILURES"):
                arm = line.split()[1]
                parts = dict(part.split("=", 1) for part in line.split()[2:])
                counts = [int(parts[key]) for key in
                          ("correct", "retrieval", "consumption", "reasoning",
                           "generalization")]
                self.assertEqual(sum(counts), 36)
                self.assertEqual(counts[0], sum(
                    round(float(arms[arm][w]) * 6) for w in WORKLOADS))
            if line.startswith("COST"):
                self.assertIn("prompt_tokens=-", line)
                self.assertIn("completion_tokens=-", line)
        failures = [line for line in self.lines if line.startswith("FAILURES")]
        self.assertEqual(failures[0],
                         "FAILURES none correct=0 retrieval=36 consumption=0 "
                         "reasoning=0 generalization=0")
        self.assertIn("retrieval=0",
                      failures[-1])  # gold-evidence delivers the gold lines

    def test_ac5_diagnosis(self):
        arms = {line.split()[1]: _rates(line) for line in self.lines
                if line.startswith("ARM")}
        diagnosis = [line for line in self.lines if line.startswith("DIAGNOSIS")]
        self.assertEqual(len(diagnosis), 6)
        for line, workload in zip(diagnosis, WORKLOADS):
            parts = dict(part.split("=", 1) for part in line.split()[2:])
            best = max((float(arms[arm][workload]) for arm in
                        ("bm25", "dense-hash", "hybrid", "iterative", "pack",
                         "full-context")))
            first = next(arm for arm in ("bm25", "dense-hash", "hybrid",
                                         "iterative", "pack", "full-context")
                         if abs(float(arms[arm][workload]) - best) < 1e-9)
            self.assertEqual(parts["best_arm"], first)
            self.assertAlmostEqual(float(parts["best"]), best, delta=0.001)
            gold = float(arms["gold-evidence"][workload])
            self.assertAlmostEqual(float(parts["gold"]), gold, delta=0.001)
            self.assertAlmostEqual(float(parts["retrieval_gap"]),
                                   gold - best, delta=0.001)
            self.assertAlmostEqual(float(parts["consumption_gap"]),
                                   1 - gold, delta=0.001)
            if 1 - gold >= 0.100 - 1e-9:
                expected = "consumption-limited"
            elif gold - best >= 0.100 - 1e-9:
                expected = "retrieval-limited"
            else:
                expected = "solved"
            self.assertEqual(parts["class"], expected)
            self.assertGreater(float(parts["pack_words"]), 0)
            self.assertGreaterEqual(float(parts["repeat_factor"]), 1.000)
        rule = next(line for line in diagnosis
                    if line.startswith("DIAGNOSIS rule-application"))
        self.assertIn("repeat_factor=3.000", rule)

    def test_ac6_induction(self):
        line = next(line for line in self.lines
                    if line.startswith("DIAGNOSIS induction"))
        self.assertTrue(line.startswith("DIAGNOSIS induction "
                                        "class=consumption-limited"))
        parts = dict(part.split("=", 1) for part in line.split()[2:])
        self.assertEqual(parts["gold"], "0.000")
        self.assertEqual(parts["consumption_gap"], "1.000")
        self.assertEqual(self.lines[-2],
                         "CANDIDATE induction class=consumption-limited")

    def test_ac7_report(self):
        report = json.loads((self.directory / "report.json").read_text())
        self.assertEqual(report["schema"], "ivik.application-report/v1")
        self.assertEqual(report["run"], "ap-0001")
        self.assertEqual(report["seeds"], [3])
        self.assertEqual(len(report["records"]), 288)
        keys = {"seed", "workload", "question_id", "arm", "expected",
                "answer", "correct", "stage", "evidence_lines",
                "evidence_words", "prompt_tokens", "completion_tokens",
                "prior_answer"}
        for record in report["records"]:
            self.assertEqual(set(record), keys)
            self.assertEqual(record["stage"] is None, record["correct"])
            self.assertIsNone(record["prompt_tokens"])
            self.assertIsNone(record["completion_tokens"])
            self.assertEqual(record["prior_answer"] is not None,
                             record["workload"] == "counter-parametric")
            if record["prior_answer"] is not None:
                self.assertNotEqual(record["prior_answer"],
                                    record["expected"])
        correct = {}
        for record in report["records"]:
            key = (record["arm"], record["workload"])
            total, hits = correct.get(key, (0, 0))
            correct[key] = (total + 1, hits + record["correct"])
        for arm in ARMS:
            for workload in WORKLOADS:
                total, hits = correct[(arm, workload)]
                rate = hits / total
                low = report["intervals"][arm][workload]["low"]
                high = report["intervals"][arm][workload]["high"]
                self.assertLessEqual(low - 1e-9, rate)
                self.assertLessEqual(rate, high + 1e-9)
                self.assertLessEqual(0, low)
                self.assertLessEqual(high, 1)

    def test_ac8_preregistration(self):
        report = json.loads((self.directory / "report.json").read_text())
        for name, digest in (("questions.json", report["questions_sha256"]),
                             ("answer-key.json",
                              report["answer_key_sha256"])):
            data = (self.directory / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
        questions = json.loads((self.directory / "questions.json")
                               .read_text())
        self.assertEqual(len(questions), 36)
        for question in questions:
            self.assertEqual(set(question),
                             {"seed", "question_id", "workload", "question"})
        key = json.loads((self.directory / "answer-key.json").read_text())
        self.assertEqual(len(key), 36)
        expected = {(r["seed"], r["question_id"]): r["expected"]
                    for r in report["records"]}
        for entry in key:
            self.assertEqual(set(entry),
                             {"seed", "question_id", "expected", "gold",
                              "prior_answer"})
            self.assertEqual(entry["expected"],
                             expected[(entry["seed"], entry["question_id"])])
            self.assertTrue(entry["gold"])
            for ref in entry["gold"]:
                self.assertEqual(set(ref), {"document", "line", "text"})
                self.assertIsInstance(ref["line"], int)

    def test_ac11_next_run(self):
        before = (self.directory / "report.json").read_bytes()
        lines = _ok(self.home, "run-retrieval", "--application", "--seeds", "3")
        self.assertTrue(lines[0].startswith("APPLICATION ap-0002"))
        self.assertEqual(lines[-1],
                         "REPORT %s" % (self.home / "applied" / "ap-0002"
                                        / "report.json"))
        self.assertEqual((self.directory / "report.json").read_bytes(), before)


class ApplicationMultiWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.home = Path(temporary.name) / "home"
        cls.lines = _ok(cls.home, "run-retrieval", "--application",
                        "--seeds", "3,7")
        cls.report = json.loads(
            (cls.home / "applied" / "ap-0001" / "report.json").read_text())

    def test_ac2_and_ac4(self):
        self.assertEqual(self.lines[0],
                         "APPLICATION ap-0001 protocol=development "
                         "reader=deterministic worlds=2 questions=72")
        self.assertTrue(self.lines[1].startswith("WORLD 3 "))
        self.assertTrue(self.lines[2].startswith("WORLD 7 "))
        hashes = set()
        for line in self.lines[1:3]:
            hashes.add(line.split("corpus_hash=")[1].split()[0])
        self.assertEqual(len(hashes), 2)
        arms = {line.split()[1]: _rates(line) for line in self.lines
                if line.startswith("ARM")}
        for arm, rates in arms.items():
            for rate in rates.values():
                value = float(rate)
                self.assertAlmostEqual(value * 12, round(value * 12),
                                       delta=0.006)
        gold = arms["gold-evidence"]
        self.assertEqual([gold[w] for w in WORKLOADS],
                         ["1.000", "1.000", "1.000", "1.000", "1.000",
                          "0.000"])
        failures = {line.split()[1]: line for line in self.lines
                    if line.startswith("FAILURES")}
        self.assertEqual(
            failures["gold-evidence"],
            "FAILURES gold-evidence correct=60 retrieval=0 consumption=0 "
            "reasoning=0 generalization=12")

    def test_ac9_evidence_budgets(self):
        for record in self.report["records"]:
            if record["arm"] in ("bm25", "dense-hash", "hybrid", "iterative",
                                 "pack"):
                self.assertLessEqual(record["evidence_words"], 256)
            elif record["arm"] == "full-context":
                self.assertLessEqual(record["evidence_words"], 4096)
            elif record["arm"] == "none":
                self.assertEqual(record["evidence_lines"], 0)
                self.assertEqual(record["evidence_words"], 0)


class ApplicationReproducibilityTests(unittest.TestCase):
    def test_ac10_two_homes(self):
        homes = []
        outputs = []
        for _ in range(2):
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            home = Path(temporary.name) / "home"
            homes.append(home)
            outputs.append(_ok(home, "run-retrieval", "--application",
                               "--seeds", "3,7"))
        first = outputs[0][-1].removeprefix("REPORT %s" % homes[0])
        second = outputs[1][-1].removeprefix("REPORT %s" % homes[1])
        self.assertEqual(first, second)
        self.assertEqual(outputs[0][:-1], outputs[1][:-1])
        self.assertEqual(
            (homes[0] / "applied" / "ap-0001" / "questions.json")
            .read_bytes(),
            (homes[1] / "applied" / "ap-0001" / "questions.json")
            .read_bytes())
        one = json.loads((homes[0] / "applied" / "ap-0001" / "report.json")
                         .read_text())
        two = json.loads((homes[1] / "applied" / "ap-0001" / "report.json")
                         .read_text())
        self.assertEqual(one["records"], two["records"])


class ApplicationValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"

    def _failure(self, *args):
        code, out, err = _run_cli(self.home, *args)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertFalse((self.home / "applied").exists())
        return err

    def test_ac12(self):
        self.assertEqual(
            self._failure("run-retrieval", "--application"),
            "error: choose --seeds or --config with --fresh-worlds\n")
        for seeds in ("1,1", "1,2,3,4,5,6", "-1"):
            self.assertEqual(
                self._failure("run-retrieval", "--application", "--seeds",
                              seeds),
                "error: --seeds must contain 1 to 5 distinct integers in "
                "0..2147483647\n")
        self.assertEqual(
            self._failure("run-retrieval", "--application", "--seeds", "1",
                          "--size", "5"),
            "error: option not allowed with --application: --size\n")
        self.assertEqual(
            self._failure("run-retrieval", "--application", "--seeds", "1",
                          "--reader", "gpt"),
            "error: --reader must be deterministic or local\n")

    def test_ac13(self):
        self.assertEqual(
            self._failure("run-retrieval", "--workloads", "--application",
                          "--seeds", "1"),
            "error: choose --workloads or --application\n")
        self.assertFalse((self.home / "beyond-facts").exists())
        self.assertEqual(
            self._failure("freeze-retrieval", "--workloads", "--application"),
            "error: choose --workloads or --application\n")
        self.assertFalse((self.home / "beyond-facts").exists())


class ReaderUnitTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(reader.normalize("  Alpha\tBETA. "), "alpha beta")
        self.assertEqual(reader.normalize("x.."), "x.")
        self.assertIsNone(reader.normalize(None))

    def test_induction_abstains_on_gold(self):
        world = generator.build_world(3)
        for question in world["questions"]:
            evidence = [ref["text"] for ref in question["gold"]]
            answer = reader.read(question["question"], evidence)
            if question["workload"] == "induction":
                self.assertIsNone(answer)
            else:
                self.assertEqual(reader.normalize(answer),
                                 reader.normalize(question["expected"]))

    def test_missing_rule_abstains(self):
        self.assertIsNone(reader.read("Apply the vorn rule to 42.", []))

    def test_worlds_are_seed_deterministic(self):
        first = generator.build_world(3)
        second = generator.build_world(3)
        self.assertEqual(first["corpus_hash"], second["corpus_hash"])
        self.assertEqual(first["benchmark_hash"], second["benchmark_hash"])
        self.assertEqual(first["questions"], second["questions"])


if __name__ == "__main__":
    unittest.main()
