"""Tests for versioned runs, traces, failure classes and isolation (T2)."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest

from ivik.candidates import CANDIDATES
from ivik.candidates.grep import GrepCandidate
from ivik.candidates.llm import LlmCandidate
from ivik.candidates.none import NoneCandidate
from ivik.cli import main
from ivik.evaluation import normalize
from ivik.runner import classify_failure, isolation


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(map(str, argv)))
    return code, out.getvalue().splitlines(), err.getvalue()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


TRACE_FIELDS = ["run_id", "candidate", "id", "category", "question", "as_of",
                "evidence", "answer", "expected", "correct", "latency_ms",
                "error", "failure_class"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.home = os.path.join(self.root, "home")
        self._environ = dict(os.environ)
        os.environ["IVIK_HOME"] = self.home
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            os.environ.pop(key, None)
        self.addCleanup(self._restore)

    def _restore(self):
        os.environ.clear()
        os.environ.update(self._environ)

    def run_dir(self, index=1):
        return os.path.join(self.home, "runs", "run-%04d" % index)

    def result(self, index=1):
        return read_json(os.path.join(self.run_dir(index), "result.json"))

    def traces(self, index=1):
        path = os.path.join(self.run_dir(index), "traces.jsonl")
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def questions(self, index=1):
        return read_json(os.path.join(self.run_dir(index), "public",
                                      "questions.json"))

    def private_answers(self, index=1):
        return read_json(os.path.join(self.run_dir(index), "private",
                                      "answers.json"))


class TestVersionedRuns(Base):
    def test_defaults_to_version_one(self):
        # The CLI default is now benchmark version 3, so version 1 is requested
        # explicitly; the assertions below are unchanged.
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        result = self.result()
        self.assertEqual(result["benchmark_version"], 1)
        self.assertEqual(result["requested_questions"], 30)
        self.assertEqual(result["unique_questions"],
                         len(set((q["category"], normalize(q["question"]),
                                  q["as_of"]) for q in self.questions())))

    def test_version_two_unique_questions(self):
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--benchmark-version", "2")
        self.assertEqual(code, 0, err)
        result = self.result()
        self.assertEqual(result["benchmark_version"], 2)
        self.assertEqual(result["requested_questions"], 30)
        self.assertEqual(result["unique_questions"], len(self.questions()))

    def test_version_changes_only_the_question_set(self):
        run_cli("run-experiment", "--seed", 1, "--candidates", "none",
                "--benchmark-version", "1")
        first = self.result()
        run_cli("run-experiment", "--seed", 1, "--candidates", "none",
                "--benchmark-version", "2")
        second = self.result(2)
        self.assertEqual(first["hashes"]["world"], second["hashes"]["world"])
        self.assertEqual(first["hashes"]["corpus"], second["hashes"]["corpus"])
        self.assertNotEqual(first["hashes"]["benchmark"],
                            second["hashes"]["benchmark"])

    def test_bad_version(self):
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--benchmark-version", "4")
        self.assertEqual(code, 2)
        self.assertEqual(lines, [])
        self.assertEqual(err.strip(),
                         "error: benchmark version must be 1, 2 or 3")
        self.assertFalse(os.path.isdir(self.run_dir()))


class TestTraces(Base):
    def setUp(self):
        super().setUp()
        code, lines, err = run_cli("run-experiment", "--seed", 2, "--size", 2,
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)

    def test_one_line_per_candidate_and_question(self):
        traces = self.traces()
        count = len(self.questions())
        self.assertEqual(len(traces), 3 * count)
        self.assertEqual({t["candidate"] for t in traces},
                         {"none", "grep", "sqlite-fts"})
        for trace in traces:
            self.assertEqual(sorted(trace), sorted(TRACE_FIELDS))
            self.assertEqual(trace["run_id"], "run-0001")
            self.assertIsInstance(trace["latency_ms"], float)

    def test_expected_matches_private_answers(self):
        answers = {a["id"]: a for a in self.private_answers()}
        questions = {q["id"]: q for q in self.questions()}
        for trace in self.traces():
            self.assertEqual(trace["expected"], answers[trace["id"]]["expected"])
            self.assertEqual(trace["question"], questions[trace["id"]]["question"])
            self.assertEqual(trace["as_of"], questions[trace["id"]]["as_of"])
            self.assertEqual(trace["category"], questions[trace["id"]]["category"])

    def test_evidence_per_candidate(self):
        by_candidate = {}
        for trace in self.traces():
            by_candidate.setdefault(trace["candidate"], []).append(trace)
        for trace in by_candidate["none"]:
            self.assertEqual(trace["evidence"], [])
        for name in ("grep", "sqlite-fts"):
            self.assertTrue(any(t["evidence"] for t in by_candidate[name]))
            for trace in by_candidate[name]:
                self.assertIsInstance(trace["evidence"], list)

    def test_failure_classes_follow_the_rules(self):
        for trace in self.traces():
            if trace["correct"]:
                self.assertIsNone(trace["failure_class"])
            elif trace["error"] is not None:
                self.assertEqual(trace["failure_class"], "execution")
            elif trace["category"] == "unanswerable":
                self.assertEqual(trace["failure_class"], "hallucination")
            elif trace["evidence"] is None:
                self.assertEqual(trace["failure_class"], "unclassified")
            else:
                joined = normalize(" ".join(trace["evidence"]))
                expected = ("retrieval"
                            if normalize(trace["expected"]) not in joined
                            else "extraction")
                self.assertEqual(trace["failure_class"], expected)
        # The control never retrieves anything, so its wrong answerable answers
        # are retrieval failures.
        for trace in self.traces():
            if trace["candidate"] == "none" and not trace["correct"] \
                    and trace["category"] != "unanswerable":
                self.assertEqual(trace["failure_class"], "retrieval")
                self.assertEqual(trace["evidence"], [])

    def test_classify_failure_table(self):
        self.assertIsNone(classify_failure("direct", "Alpha", "alpha rule", []))
        self.assertEqual(classify_failure("direct", "Alpha", "", [], "boom"),
                         "execution")
        self.assertEqual(classify_failure("unanswerable", "unknown",
                                          "REG-000007", []), "hallucination")
        self.assertEqual(classify_failure("direct", "Alpha", "Beta",
                                          ["Gamma lives here."]), "retrieval")
        self.assertEqual(classify_failure("direct", "Alpha", "Beta",
                                          ["Alpha leads the guild."]),
                         "extraction")
        self.assertEqual(classify_failure("direct", "Alpha", "Beta", None),
                         "unclassified")

    def test_oracle_and_llm_evidence_is_null(self):
        code, lines, err = run_cli("run-experiment", "--seed", 2, "--size", 2,
                                   "--candidates", "none", "--include-oracle",
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        oracle = [t for t in self.traces(2) if t["candidate"] == "oracle"]
        self.assertTrue(oracle)
        self.assertTrue(all(t["evidence"] is None for t in oracle))
        self.assertTrue(all(t["correct"] for t in oracle))
        self.assertFalse(NoneCandidate.instrumented is False)
        self.assertFalse(LlmCandidate.instrumented)
        self.assertIsNone(LlmCandidate({"IVIK_LLM_API_KEY": "k",
                                        "IVIK_LLM_MODEL": "m"}).last_evidence())


class TestIsolation(Base):
    def snapshot(self, directory):
        digest = {}
        for name in sorted(os.listdir(directory)):
            with open(os.path.join(directory, name), "rb") as handle:
                digest[name] = hashlib.sha256(handle.read()).hexdigest()
        return digest

    def test_probe_reports_blocked_attempts(self):
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--candidates", "probe",
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        self.assertIn("ISOLATION probe blocked=3", lines)
        self.assertIn("CANDIDATE probe accuracy=0.000 failures=30", lines)
        self.assertTrue(lines[-1].startswith("RESULT "))
        result = self.result()
        probe = [c for c in result["candidates"] if c["name"] == "probe"][0]
        self.assertEqual(probe["isolation_violations"], 3)
        self.assertEqual(probe["failures"], len(self.questions()))
        self.assertFalse(probe["competitive"])
        self.assertEqual(probe["accuracy"], 0.0)
        traces = self.traces()
        self.assertEqual(len(traces), len(self.questions()))
        self.assertTrue(all(t["failure_class"] == "execution" for t in traces))
        self.assertTrue(all("isolation violation" in (t["error"] or "")
                            for t in traces))
        self.assertTrue(all("isolation violation" in (a["error"] or "")
                            for a in probe["answers"]))

    def test_probe_does_not_alter_private_files(self):
        run_cli("run-experiment", "--seed", 1, "--candidates", "none",
                "--benchmark-version", "1")
        private = os.path.join(self.run_dir(), "private")
        before = self.snapshot(private)
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--candidates", "probe",
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(private), before)
        probe_answers = self.private_answers(2)
        self.assertEqual(len(probe_answers), len(self.questions(2)))
        self.assertEqual(probe_answers[0]["expected"],
                         self.private_answers()[0]["expected"])

    def test_probe_is_hidden_but_runnable(self):
        code, lines, err = run_cli("list-candidates")
        self.assertEqual(code, 0, err)
        self.assertNotIn("probe", [l.split()[0] for l in lines])
        self.assertIn("probe", CANDIDATES)
        self.assertEqual(CANDIDATES["probe"].role, "isolation probe")

    def test_oracle_is_exempt_and_clean_candidates_are_unaffected(self):
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--candidates", "grep,sqlite-fts",
                                   "--include-oracle",
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        self.assertFalse([l for l in lines if l.startswith("ISOLATION")])
        printed = {l.split()[1]: l for l in lines if l.startswith("CANDIDATE")}
        self.assertEqual(printed["grep"], "CANDIDATE grep accuracy=0.867 failures=0")
        self.assertEqual(printed["sqlite-fts"],
                         "CANDIDATE sqlite-fts accuracy=0.867 failures=0")
        self.assertEqual(printed["oracle"],
                         "CANDIDATE oracle accuracy=1.000 failures=0")
        for candidate in self.result()["candidates"]:
            self.assertEqual(candidate["isolation_violations"], 0)

    def test_skipped_candidates_have_no_violations(self):
        code, lines, err = run_cli("run-experiment", "--seed", 1,
                                   "--candidates", "llm",
                                   "--benchmark-version", "1")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.result()["candidates"][0]["isolation_violations"], 0)
        self.assertEqual(self.traces(), [])


class TestGuard(Base):
    def setUp(self):
        super().setUp()
        self.dirs = isolation.guarded_roots(os.path.join(self.root, "run"))
        self.guard = isolation.IsolationGuard(self.dirs)
        self.private_dir = os.path.join(self.root, "run", "private")
        os.makedirs(self.private_dir)
        with open(os.path.join(self.private_dir, "answers.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("[]")

    def assert_blocked(self, action):
        with isolation.enforcing(self.guard):
            with self.assertRaises(isolation.IsolationError) as caught:
                action()
        self.assertTrue(str(caught.exception).startswith("isolation violation:"),
                        str(caught.exception))

    def test_paths_are_blocked_while_enforcing(self):
        import pathlib
        target = os.path.join(self.private_dir, "answers.json")
        self.assert_blocked(lambda: open(target, "rb").read())
        self.assert_blocked(lambda: pathlib.Path(target).read_text())
        self.assert_blocked(lambda: os.listdir(self.private_dir))
        self.assert_blocked(lambda: [e.name for e in os.scandir(self.private_dir)])
        self.assert_blocked(lambda: shutil.copy(target, self.root))
        scorer = os.path.join(isolation.package_dir(), "evaluation", "scorer.py")
        self.assert_blocked(lambda: open(scorer, "rb").read())
        self.assert_blocked(lambda: os.listdir(os.path.join(
            isolation.package_dir(), "validation")))
        self.assertEqual(self.guard.blocked, 7)

    def test_allowed_outside_the_guarded_region(self):
        target = os.path.join(self.private_dir, "answers.json")
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"[]")
        self.assertEqual(self.guard.blocked, 0)

    def test_grep_candidate_is_clean(self):
        run_cli("run-experiment", "--seed", 1, "--candidates", "grep",
                "--benchmark-version", "1")
        self.assertEqual(self.result()["candidates"][0]["isolation_violations"], 0)


if __name__ == "__main__":
    unittest.main()
