"""Unit tests for the 006.4 --compiled development mode (task T1)."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]


class CompiledCli:
    """A fresh IVIK_HOME and the CLI runner for one test."""

    def __init__(self, testCase):
        temporary = tempfile.TemporaryDirectory()
        self.testCase = testCase
        testCase.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"))
        for name in ("IVIK_NEURAL_URL", "IVIK_NEURAL_SHA256",
                     "IVIK_LOCAL_LLM_URL"):
            self.env.pop(name, None)

    def run(self, *args):
        return subprocess.run([sys.executable, str(REPO / "ivik.py"), *args],
                              cwd=str(REPO), env=self.env,
                              capture_output=True, text=True, timeout=120)

    def ok(self, *args):
        result = self.run(*args)
        self.testCase.assertEqual(result.returncode, 0, result.stderr)
        self.testCase.assertEqual(result.stderr, "")
        return result.stdout

    def fail(self, *args, message):
        result = self.run(*args)
        self.testCase.assertEqual(result.returncode, 2, result.stdout)
        self.testCase.assertEqual(result.stdout, "")
        self.testCase.assertEqual(result.stderr, "error: %s\n" % message)
        return result

    def report(self, run="nc-0001"):
        path = self.home / "compiled" / run / "report.json"
        self.testCase.assertTrue(path.is_file(), str(path))
        return json.loads(path.read_text())

    def benchmark(self, name, run="nc-0001"):
        path = self.home / "compiled" / run / name
        self.testCase.assertTrue(path.is_file(), str(path))
        return json.loads(path.read_text())


def _lines(stdout):
    return stdout.splitlines()


class OutputFormatTests(unittest.TestCase):
    def setUp(self):
        self.cli = CompiledCli(self)

    def test_ac1_single_seed_run(self):
        stdout = self.cli.ok("run-retrieval", "--compiled", "--seeds", "3")
        lines = _lines(stdout)
        self.assertEqual(len(lines), 9)
        self.assertEqual(
            lines[0],
            "COMPILED nc-0001 protocol=development backend=offline "
            "worlds=1 questions=36")
        match = re.fullmatch(
            r"WORLD 3 questions=36 packs=(\d+) revisions=(\d+) "
            r"corpus_hash=[0-9a-f]{64} benchmark_hash=[0-9a-f]{64}",
            lines[1])
        self.assertIsNotNone(match, lines[1])
        self.assertGreaterEqual(int(match.group(1)), 12)
        self.assertGreaterEqual(int(match.group(2)), 1)
        self.assertTrue(lines[2].startswith("ARM none "))
        self.assertTrue(lines[5].startswith("ARM symbolic "))
        for line in lines[2:8]:
            self.assertTrue(re.fullmatch(
                r"(ARM \S+ (rule-application|procedural-execution|"
                r"composition|revision|conflict|induction|overall)=-?\d+\.\d{3}"
                r"( \S+=-?\d+\.\d{3})*|FAILURES \S+ correct=\d+( \S+=\d+){4}|"
                r"COST \S+ .+)", line), line)
        self.assertEqual(lines[8], "REPORT %s" %
                         (self.cli.home / "compiled/nc-0001/report.json"))
        self.assertTrue((self.cli.home / "compiled/nc-0001/report.json")
                        .is_file())

    def test_ac2_two_seeds_rates(self):
        stdout = self.cli.ok("run-retrieval", "--compiled", "--seeds", "3,7")
        lines = _lines(stdout)
        self.assertTrue(lines[0].endswith("worlds=2 questions=72"))
        self.assertTrue(lines[1].startswith("WORLD 3 "))
        self.assertTrue(lines[2].startswith("WORLD 7 "))
        hashes = [re.search(r"corpus_hash=([0-9a-f]{64})", line).group(1)
                  for line in lines[1:3]]
        self.assertNotEqual(hashes[0], hashes[1])
        self.assertEqual(
            lines[6],
            "ARM symbolic rule-application=1.000 procedural-execution=1.000 "
            "composition=1.000 revision=1.000 conflict=1.000 induction=1.000 "
            "overall=1.000")
        self.assertEqual(
            lines[7], "FAILURES symbolic correct=72 abstained=0 stale=0 "
                      "interference=0 wrong=0")
        self.assertTrue(lines[3].startswith("ARM none "))
        self.assertTrue(all(
            part.split("=")[1] == "0.000"
            for part in lines[3].split(" ")[1:] if "=" in part))
        self.assertEqual(
            lines[4], "FAILURES none correct=0 abstained=72 stale=0 "
                      "interference=0 wrong=0")
        tail = ("compiles=0 invalidated=0 compile_ms=0.000 "
                "peak_artifact_bytes=0 prompt_tokens=- completion_tokens=- "
                "latency_ms=-")
        # The two COST lines are the ones after each ARM/FAILURES pair.
        cost_lines = [line for line in lines if line.startswith("COST ")]
        self.assertEqual(len(cost_lines), 2)
        for line in cost_lines:
            self.assertTrue(line.endswith(tail), line)

    def test_ac9_second_run_does_not_touch_the_first(self):
        self.cli.ok("run-retrieval", "--compiled", "--seeds", "3")
        first = (self.cli.home / "compiled/nc-0001/report.json").read_bytes()
        stdout = self.cli.ok("run-retrieval", "--compiled", "--seeds", "3")
        self.assertIn("COMPILED nc-0002", stdout)
        self.assertTrue(stdout.endswith(
            "REPORT %s\n" % (self.cli.home / "compiled/nc-0002/report.json")))
        self.assertEqual(
            (self.cli.home / "compiled/nc-0001/report.json").read_bytes(),
            first)


class BenchmarkFileTests(unittest.TestCase):
    def setUp(self):
        self.cli = CompiledCli(self)
        self.cli.ok("run-retrieval", "--compiled", "--seeds", "3,7")
        self.questions = self.cli.benchmark("questions.json")
        self.key = self.cli.benchmark("answer-key.json")

    def test_ac3_questions(self):
        self.assertIsInstance(self.questions, list)
        self.assertEqual(len(self.questions), 72)
        for question in self.questions:
            self.assertEqual(set(question),
                             {"seed", "question_id", "workload", "phase",
                              "question"})
        for seed in (3, 7):
            own = [q for q in self.questions if q["seed"] == seed]
            counts = {}
            for question in own:
                counts[question["workload"]] = counts.get(
                    question["workload"], 0) + 1
            self.assertEqual(set(counts.values()), {6})
            self.assertEqual(len(counts), 6)
            texts = [q["question"] for q in own]
            self.assertEqual(len(set(texts)), len(texts))
            revised = [q for q in own if q["phase"] == "revised"]
            self.assertEqual(len(revised), 3)
            self.assertTrue(all(q["workload"] == "revision"
                                for q in revised))
            self.assertTrue(all(q["phase"] in ("initial", "revised")
                                for q in own))
            self.assertEqual(sum(q["phase"] == "initial" for q in own), 33)

    def test_ac4_answer_key(self):
        self.assertIsInstance(self.key, list)
        self.assertEqual(len(self.key), 72)
        questions = {q["question_id"] + "@" + str(q["seed"]): q
                     for q in self.questions}

        def normalize(text):
            stripped = re.sub(r"\s+", " ", text.strip())
            if stripped.endswith("."):
                stripped = stripped[:-1]
            return stripped.casefold()

        for entry in self.key:
            self.assertEqual(set(entry),
                             {"seed", "question_id", "expected", "gold",
                              "delivery", "stale_answer", "sibling_answer"})
            self.assertGreaterEqual(len(set(entry["delivery"])), 2)
            gold_documents = {ref["document"] for ref in entry["gold"]}
            self.assertTrue(gold_documents <= set(entry["delivery"]))
            question = questions[entry["question_id"] + "@" +
                                 str(entry["seed"])]
            if question["workload"] == "composition":
                self.assertGreaterEqual(len(gold_documents), 2)
            if (question["workload"] == "conflict"
                    or question["phase"] == "revised"):
                self.assertIsInstance(entry["stale_answer"], str)
                self.assertNotEqual(normalize(entry["stale_answer"]),
                                    normalize(entry["expected"]))
            for ref in entry["gold"]:
                self.assertNotIn("\n", ref["text"])


class WorldIsolationTests(unittest.TestCase):
    def test_ac5_disjoint_gold_across_worlds(self):
        texts = {}
        for seed in (1, 2, 3):
            cli = CompiledCli(self)
            cli.ok("run-retrieval", "--compiled", "--seeds", str(seed))
            key = cli.benchmark("answer-key.json")
            questions = {q["question_id"]: q["workload"]
                         for q in cli.benchmark("questions.json")}
            texts[seed] = {workload: set() for workload in
                           ("rule-application", "induction")}
            for entry in key:
                workload = questions[entry["question_id"]]
                if workload in texts[seed]:
                    for ref in entry["gold"]:
                        texts[seed][workload].add(ref["text"])
        for workload in ("rule-application", "induction"):
            for a, b in ((1, 2), (1, 3), (2, 3)):
                self.assertEqual(texts[a][workload] & texts[b][workload],
                                 set(), workload)
            self.assertTrue(all(texts[s][workload] for s in (1, 2, 3)))

    def test_ac6_store_is_authoritative(self):
        cli = CompiledCli(self)
        stdout = cli.ok("run-retrieval", "--compiled", "--seeds", "3")
        packs = int(re.search(r"packs=(\d+)", stdout).group(1))
        store = cli.home / "compiled/nc-0001/store/3"
        files = sorted(os.listdir(store))
        self.assertEqual(len(files), packs)
        key = cli.benchmark("answer-key.json")
        questions = {q["question_id"]: q for q in
                     cli.benchmark("questions.json")}
        for entry in key:
            for ref in entry["gold"]:
                self.assertIn(ref["document"], files)
                content = (store / ref["document"]).read_text(
                    encoding="utf-8").splitlines()
                if questions[entry["question_id"]]["phase"] == "revised":
                    # The store holds the revised version.
                    self.assertEqual(content[ref["line"] - 1], ref["text"])
                elif questions[entry["question_id"]]["workload"] != "revision":
                    self.assertIn(ref["text"], content)

    def test_ac7_report_contents(self):
        cli = CompiledCli(self)
        cli.ok("run-retrieval", "--compiled", "--seeds", "3")
        report = cli.report()
        self.assertEqual(report["schema"], "ivik.compiled-report/v1")
        self.assertEqual(report["run"], "nc-0001")
        self.assertEqual(report["backend"], "offline")
        self.assertEqual(report["seeds"], [3])
        self.assertEqual(report["arms"], ["none", "symbolic"])
        self.assertIsNone(report["model_identity"])
        self.assertEqual(report["artifacts"], [])
        self.assertIsNone(report["comparison"])
        records = report["records"]
        self.assertEqual(len(records), 72)
        for record in records:
            self.assertEqual(set(record), {
                "seed", "question_id", "workload", "phase", "arm",
                "expected", "answer", "correct", "stage", "artifacts",
                "prompt_tokens", "completion_tokens", "latency_ms",
                "knowledge_tokens", "reply"})
            self.assertEqual(record["stage"] is None, record["correct"])
            self.assertIsNone(record["prompt_tokens"])
            self.assertIsNone(record["completion_tokens"])
            self.assertIsNone(record["latency_ms"])
        for arm, failures in (("none", "abstained=36"),
                              ("symbolic", "correct=36")):
            own = [r for r in records if r["arm"] == arm]
            stages = [r["stage"] for r in own]
            if arm == "none":
                self.assertEqual(stages.count(None), 0)
                self.assertEqual(stages.count("abstained"), 36)
            else:
                self.assertEqual(stages.count(None), 36)
                self.assertEqual(sum(s is not None for s in stages), 0)
        for name in ("questions.json", "answer-key.json"):
            data = (cli.home / "compiled/nc-0001" / name).read_bytes()
            field = name.replace(".json", "").replace("-", "_") + "_sha256"
            self.assertEqual(report[field], hashlib.sha256(data).hexdigest())
        # Intervals bracket the exact rate per arm and workload.
        for arm in ("none", "symbolic"):
            for workload in report["workloads"]:
                rate = sum(r["correct"] for r in records
                           if r["arm"] == arm and r["workload"] == workload
                           ) / 6.0
                bounds = report["intervals"][arm][workload]
                self.assertLessEqual(bounds["low"] - 1e-9, rate)
                self.assertGreaterEqual(bounds["high"] + 1e-9, rate)
                self.assertLessEqual(bounds["low"], bounds["high"])
                self.assertGreaterEqual(bounds["low"], 0.0)
                self.assertLessEqual(bounds["high"], 1.0)

    def test_ac8_reproducible_across_homes(self):
        first, second = CompiledCli(self), CompiledCli(self)
        out1 = first.ok("run-retrieval", "--compiled", "--seeds", "3,7")
        out2 = second.ok("run-retrieval", "--compiled", "--seeds", "3,7")
        prefix1 = str(first.home)
        prefix2 = str(second.home)
        self.assertTrue(out1.startswith("COMPILED"))
        self.assertEqual(out1.replace(prefix1, "<HOME>"),
                         out2.replace(prefix2, "<HOME>"))
        for name in ("report.json", "questions.json", "answer-key.json"):
            data1 = (first.home / "compiled/nc-0001" / name).read_bytes()
            data2 = (second.home / "compiled/nc-0001" / name).read_bytes()
            if name == "report.json":
                report1 = json.loads(data1)
                report2 = json.loads(data2)
                self.assertEqual(report1["records"], report2["records"])
            else:
                self.assertEqual(data1, data2)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.cli = CompiledCli(self)

    def assertNoState(self):
        self.assertFalse((self.cli.home / "compiled").exists())
        self.assertFalse((self.cli.home / "applied").exists())
        self.assertFalse((self.cli.home / "beyond-facts").exists())

    def test_ac10_seeds_mode_errors(self):
        self.cli.fail("run-retrieval", "--compiled",
                      message="choose --seeds or --config with --fresh-worlds")
        self.assertNoState()
        for seeds in ("1,1", "1,2,3,4,5,6", "-1"):
            self.cli.fail("run-retrieval", "--compiled", "--seeds", seeds,
                          message="--seeds must contain 1 to 5 distinct "
                                  "integers in 0..2147483647")
        self.cli.fail("run-retrieval", "--compiled", "--seeds", "1", "--size",
                      "5", message="option not allowed with --compiled: --size")
        self.cli.fail("run-retrieval", "--compiled", "--seeds", "1",
                      "--reader", "local",
                      message="option not allowed with --compiled: --reader")
        self.cli.fail("run-retrieval", "--compiled", "--seeds", "1",
                      "--backend", "gpu",
                      message="--backend must be offline or weaver")
        self.assertNoState()

    def test_ac11_mode_conflicts(self):
        self.cli.fail("run-retrieval", "--compiled", "--application",
                      "--seeds", "1",
                      message="choose only one of --workloads, --application "
                              "or --compiled")
        self.cli.fail("run-retrieval", "--compiled", "--workloads",
                      "--seeds", "1",
                      message="choose only one of --workloads, --application "
                              "or --compiled")
        self.cli.fail("run-retrieval", "--seeds", "1", "--backend", "weaver",
                      message="option requires --compiled: --backend")
        self.assertNoState()

    def test_freeze_retrieval_compiled(self):
        stdout = self.cli.ok("freeze-retrieval", "--compiled")
        self.assertRegex(stdout, r"\AFROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        digest = stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        config = self.cli.home / "compiled/configs" / (digest + ".json")
        self.assertEqual(stdout, "FROZEN %s sha256=%s\n" % (config, digest))
        self.assertEqual(hashlib.sha256(config.read_bytes()).hexdigest(),
                         digest)
        data = json.loads(config.read_text())
        self.assertEqual(data["schema"], "ivik.compiled-config/v1")
        self.assertEqual(data["backend"], "offline")
        self.assertEqual(data["arms"], ["none", "symbolic"])
        self.assertEqual(data["bootstrap"], {"replicates": 2000,
                                             "seed": 20261208})
        self.assertEqual(
            self.cli.ok("freeze-retrieval", "--compiled"), stdout)


class FreezeBackendTests(unittest.TestCase):
    def setUp(self):
        self.cli = CompiledCli(self)

    def test_weaver_config_differs(self):
        stdout = self.cli.ok("freeze-retrieval", "--compiled", "--backend",
                             "weaver")
        digest = stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        data = json.loads((self.cli.home / "compiled/configs" /
                           (digest + ".json")).read_text())
        self.assertEqual(data["arms"],
                         ["none", "text", "prefix-cache", "neural",
                          "symbolic"])

    def test_backend_value_error(self):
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

    def test_backend_requires_compiled(self):
        self.cli.fail("freeze-retrieval", "--backend", "weaver",
                      message="option requires --compiled: --backend")


if __name__ == "__main__":
    unittest.main()