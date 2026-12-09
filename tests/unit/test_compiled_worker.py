"""Unit tests for the weaver backend: the neural worker client (T3).

A loopback mock worker (an in-process ``ThreadingHTTPServer``) stands in
for the Weaver neural worker, so the acceptance criteria AC15-AC21 are
checked end to end through the CLI without any model.
"""

import collections
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = Path(__file__).resolve().parents[2]

MODEL = "weaver-test"
SHA256 = "0123456789abcdef" * 4
INTERFACE = "ivik.neural-worker/v2"
PARAMETERS = "fedcba9876543210" * 4
METHODS = ("none", "text", "prefix-cache", "neural")


class MockState:
    """The mutable behaviour and call log of one mock worker."""

    def __init__(self, home=None):
        self.home = home
        self.identity = {"model": MODEL, "model_sha256": SHA256,
                         "parameter_sha256": PARAMETERS,
                         "interface": INTERFACE, "methods": list(METHODS)}
        self.audit_parameters = PARAMETERS
        self.compile_status = 200
        self.reply_model = MODEL
        self.reply = "Work: 1 + 1 = 2\nAnswer: 42\n"
        self.prompt_tokens = 100
        self.completion_tokens = 2
        self.latency_ms = 10
        self.compile_bytes = 1000
        self.compile_ms = 5
        self.omit = set()          # generate reply fields to omit
        self.generate_hook = None  # fn(body) -> reply dict or None
        self.compile_calls = []
        self.generate_calls = []
        self.release_calls = []
        self.compiled = {}         # artifact id -> source documents
        self.released = []
        self.violations = []       # artifacts used before compile/after release
        self._counter = 0

    # -- oracle support (AC20) -------------------------------------------
    def oracle_answers(self):
        """{question text: expected answer} from the run's benchmark files."""
        answers = {}
        base = Path(self.home) / "compiled"
        if not base.is_dir():
            return answers
        for run in sorted(base.iterdir()):
            questions = run / "questions.json"
            key = run / "answer-key.json"
            if not (questions.is_file() and key.is_file()):
                continue
            texts = {}
            for entry in json.loads(key.read_text()):
                texts[(entry["seed"], entry["question_id"])] = entry
            for question in json.loads(questions.read_text()):
                entry = texts[(question["seed"], question["question_id"])]
                answers[question["question"]] = entry["expected"]
        return answers


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path == "/v1/identity":
            self._send(200, self.server.state.identity)
        elif self.path == "/v1/audit":
            state = self.server.state
            self._send(200, {"model": state.reply_model,
                             "parameter_sha256": state.audit_parameters,
                             "peak_rss_bytes": 1})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        state = self.server.state
        body = self._body()
        if self.path == "/v1/compile":
            state.compile_calls.append(body)
            if state.compile_status != 200:
                self._send(state.compile_status, {"error": "boom"})
                return
            state._counter += 1
            artifact = "art-%04d" % state._counter
            state.compiled[artifact] = body.get("documents")
            self._send(200, {
                "model": state.reply_model,
                "artifact": artifact,
                "artifact_sha256": hashlib.sha256(
                    artifact.encode()).hexdigest(),
                "bytes": state.compile_bytes,
                "compile_ms": state.compile_ms})
        elif self.path == "/v1/generate":
            state.generate_calls.append(body)
            for artifact in body.get("artifacts", []):
                if artifact not in state.compiled:
                    state.violations.append(("uncompiled", artifact))
                elif artifact in state.released:
                    state.violations.append(("released", artifact))
            reply = None
            if state.generate_hook is not None:
                reply = state.generate_hook(body)
            if reply is None:
                reply = {"text": state.reply,
                         "prompt_tokens": state.prompt_tokens,
                         "completion_tokens": state.completion_tokens,
                         "latency_ms": state.latency_ms}
            payload = {"model": body.get("model", MODEL)}
            payload.update(reply)
            for name in state.omit:
                payload.pop(name, None)
            self._send(200, payload)
        elif self.path == "/v1/release":
            state.release_calls.append(body.get("artifact"))
            state.released.append(body.get("artifact"))
            self._send(200, {"model": body.get("model", MODEL),
                             "artifact": body.get("artifact")})
        else:
            self._send(404, {"error": "not found"})


class MockServer(ThreadingHTTPServer):
    daemon_threads = True


def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class WeaverCli:
    """A fresh IVIK_HOME, an optional mock worker and the CLI runner."""

    def __init__(self, testCase, mock=True):
        temporary = tempfile.TemporaryDirectory()
        self.testCase = testCase
        testCase.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"))
        for name in ("IVIK_NEURAL_URL", "IVIK_NEURAL_SHA256",
                     "IVIK_LOCAL_LLM_URL"):
            self.env.pop(name, None)
        self.state = MockState(home=self.home) if mock else None
        self.server = None
        if mock:
            self.server = MockServer(("127.0.0.1", 0), Handler)
            self.server.state = self.state
            thread = threading.Thread(target=self.server.serve_forever,
                                      daemon=True)
            thread.start()
            testCase.addCleanup(self.server.server_close)
            testCase.addCleanup(self.server.shutdown)
            self.env["IVIK_NEURAL_URL"] = "http://127.0.0.1:%d" % (
                self.server.server_address[1],)

    def run(self, *args):
        return subprocess.run([sys.executable, str(REPO / "ivik.py"), *args],
                              cwd=str(REPO), env=self.env,
                              capture_output=True, text=True, timeout=300)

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


RUN = ("run-retrieval", "--compiled", "--seeds", "3", "--backend", "weaver")


class UnavailableTests(unittest.TestCase):
    """AC15: an unreachable worker fails closed before any state."""

    def assertUnavailable(self, env_extra=None):
        cli = WeaverCli(self, mock=False)
        if env_extra:
            cli.env.update(env_extra)
        cli.fail(*RUN, message="neural worker unavailable")
        self.assertFalse((cli.home / "compiled").exists())

    def test_ac15_url_unset(self):
        self.assertUnavailable()

    def test_ac15_not_loopback(self):
        self.assertUnavailable({"IVIK_NEURAL_URL": "http://example.com:8090"})

    def test_ac15_nothing_listening(self):
        self.assertUnavailable(
            {"IVIK_NEURAL_URL": "http://127.0.0.1:%d" % _free_port()})


class IdentityTests(unittest.TestCase):
    """AC16: the identity is verified before any state; pinning works."""

    def test_ac16_wrong_interface(self):
        cli = WeaverCli(self)
        cli.state.identity["interface"] = "other/v1"
        cli.fail(*RUN, message="neural worker identity unverified")
        self.assertFalse((cli.home / "compiled").exists())

    def test_ac16_methods_lacking_neural(self):
        cli = WeaverCli(self)
        cli.state.identity["methods"] = ["none", "text", "prefix-cache"]
        cli.fail(*RUN, message="neural worker identity unverified")
        self.assertFalse((cli.home / "compiled").exists())

    def test_ac16_sha256_mismatch(self):
        cli = WeaverCli(self)
        cli.env["IVIK_NEURAL_SHA256"] = "f" * 64
        cli.fail(*RUN, message="neural worker identity unverified")
        self.assertFalse((cli.home / "compiled").exists())

    def test_ac16_sha256_match_records_identity(self):
        cli = WeaverCli(self)
        cli.env["IVIK_NEURAL_SHA256"] = SHA256
        cli.ok(*RUN)
        config = json.loads(
            (cli.home / "compiled/nc-0001/config.json").read_text())
        identity = config["model_identity"]
        self.assertEqual(identity["model"], MODEL)
        self.assertEqual(identity["model_sha256"], SHA256)
        self.assertTrue(identity["sha256_verified"])


class HappyPathTests(unittest.TestCase):
    """AC17/AC18/AC19: a full mock run, lifecycle accounting and COMPARE."""

    def setUp(self):
        self.cli = WeaverCli(self)
        self.stdout = self.cli.ok(*RUN)
        self.lines = self.stdout.splitlines()

    def test_ac17_stdout_shape(self):
        self.assertEqual(len(self.lines), 24)
        self.assertIn("backend=weaver", self.lines[0])
        self.assertTrue(self.lines[1].startswith("WORLD "))
        arms = [line.split(" ")[1] for line in self.lines
                if line.startswith("ARM ")]
        self.assertEqual(arms, ["none", "text", "prefix-cache", "neural",
                                "symbolic"])
        symbolic = [line for line in self.lines if line.startswith("ARM ")]
        self.assertIn("overall=1.000", symbolic[4])
        self.assertEqual(self.lines[23].startswith("REPORT "), True)
        self.assertTrue(self.lines[22].startswith(
            "AUDIT parameter_sha256=%s unchanged=yes" % PARAMETERS))
        self.assertTrue(self.lines[21].startswith("VERDICT "))
        self.assertEqual(self.lines[17],
                         "AGREEMENT prefix-cache text same_answer=36/36")
        self.assertEqual(self.lines[18],
                         "AGREEMENT neural text same_answer=36/36")
        self.assertTrue(self.lines[19].startswith("COMPARE neural text "))
        self.assertTrue(self.lines[20].startswith("COMPARE neural prefix-cache "))

    def test_ac17_request_bodies(self):
        bodies = self.cli.state.generate_calls
        self.assertEqual(len(bodies), 4 * 36)
        for body in bodies:
            self.assertEqual(body["model"], MODEL)
            self.assertEqual(body["temperature"], 0)
            self.assertIn(body["method"], METHODS)
            if body["method"] in ("none", "neural", "prefix-cache"):
                self.assertEqual(body["context_documents"], [])
            if body["method"] == "text":
                self.assertNotEqual(body["context_documents"], [])
                self.assertEqual(body["artifacts"], [])
            if body["method"] == "prefix-cache":
                self.assertEqual(len(body["artifacts"]), 1)
            if body["method"] == "neural":
                self.assertGreaterEqual(len(body["artifacts"]), 2)

    def test_ac17_cost_lines(self):
        costs = [line for line in self.lines if line.startswith("COST ")]
        self.assertEqual(len(costs), 5)
        for line in costs[:4]:
            self.assertTrue(line.endswith(
                "prompt_tokens=3600 completion_tokens=72 "
                "latency_ms=360.000"), line)
        self.assertTrue(costs[4].endswith(
            "compiles=0 invalidated=0 compile_ms=0.000 "
            "peak_artifact_bytes=0 prompt_tokens=- completion_tokens=- "
            "latency_ms=-"), costs[4])

    def bundles(self):
        """(distinct delivery bundles, bundles recompiled after revision)."""
        run = self.cli.home / "compiled/nc-0001"
        key = json.loads((run / "answer-key.json").read_text())
        phases = {q["question_id"]: q["phase"] for q in
                  json.loads((run / "questions.json").read_text())}
        initial = {tuple(e["delivery"]) for e in key
                   if phases[e["question_id"]] == "initial"}
        revised = {tuple(e["delivery"]) for e in key
                   if phases[e["question_id"]] == "revised"}
        return len(initial | revised), len(revised)

    def test_ac18_artifact_lifecycle(self):
        packs = int(re.search(r"packs=(\d+)", self.lines[1]).group(1))
        revisions = int(re.search(r"revisions=(\d+)", self.lines[1]).group(1))
        bundles, rebuilt = self.bundles()
        state = self.cli.state
        compiles = (packs + revisions) + (bundles + rebuilt)
        self.assertEqual(len(state.compile_calls), compiles)
        self.assertEqual(len(state.release_calls), compiles)
        for body in state.compile_calls:
            if body["method"] == "neural":
                self.assertEqual(len(body["documents"]), 1)
        counts = collections.Counter(state.release_calls)
        self.assertEqual(set(counts), set(state.compiled))
        self.assertTrue(all(count == 1 for count in counts.values()))
        self.assertEqual(state.violations, [])
        report = self.cli.report()
        artifacts = report["artifacts"]
        self.assertEqual(len(artifacts), compiles)
        self.assertEqual(sum(a["invalidated"] for a in artifacts),
                         revisions + rebuilt)
        for entry in artifacts:
            if entry["invalidated"]:
                continue
            for name, sha in zip(entry["documents"], entry["source_sha256"]):
                path = self.cli.home / "compiled/nc-0001/store" / \
                    str(entry["seed"]) / name
                self.assertEqual(sha,
                                 hashlib.sha256(path.read_bytes()).hexdigest())

    def test_ac18_cost_accounting(self):
        packs = int(re.search(r"packs=(\d+)", self.lines[1]).group(1))
        revisions = int(re.search(r"revisions=(\d+)", self.lines[1]).group(1))
        bundles, rebuilt = self.bundles()
        costs = [line for line in self.lines if line.startswith("COST ")]
        prefix, neural = costs[2], costs[3]
        self.assertIn("compiles=%d" % (bundles + rebuilt), prefix)
        self.assertIn("invalidated=%d" % rebuilt, prefix)
        self.assertIn("compile_ms=%.3f" % (5.0 * (bundles + rebuilt)), prefix)
        self.assertIn("peak_artifact_bytes=%d" % (1000 * bundles), prefix)
        self.assertIn("compiles=%d" % (packs + revisions), neural)
        self.assertIn("invalidated=%d" % revisions, neural)
        self.assertIn("compile_ms=%.3f" % (5.0 * (packs + revisions)), neural)
        self.assertIn("peak_artifact_bytes=%d" % (1000 * packs), neural)

    def test_ac19_compare_and_verdict(self):
        packs = int(re.search(r"packs=(\d+)", self.lines[1]).group(1))
        revisions = int(re.search(r"revisions=(\d+)", self.lines[1]).group(1))
        bundles, rebuilt = self.bundles()
        ratio = (360 + 5 * (packs + revisions)) / 360.0
        prefix_ratio = (360 + 5 * (packs + revisions)) / (
            360 + 5.0 * (bundles + rebuilt))
        self.assertEqual(self.lines[19],
                         "COMPARE neural text delta=0.000 low=0.000 "
                         "high=0.000 prompt_tokens_ratio=1.000 "
                         "latency_ratio=%.3f" % ratio)
        self.assertEqual(self.lines[20],
                         "COMPARE neural prefix-cache delta=0.000 low=0.000 "
                         "high=0.000 prompt_tokens_ratio=1.000 "
                         "latency_ratio=%.3f" % prefix_ratio)
        self.assertEqual(self.lines[21],
                         "VERDICT capability=no efficiency=no")
        report = self.cli.report()
        self.assertIsNotNone(report["comparison"])
        self.assertEqual(report["model_identity"]["model"], MODEL)


class AccuracyTests(unittest.TestCase):
    """AC20: a mock that answers the neural arm correctly flips the verdict."""

    def setUp(self):
        self.cli = WeaverCli(self)

        def hook(body):
            if body["method"] != "neural":
                return {"text": "ABSTAIN", "prompt_tokens": 100,
                        "completion_tokens": 2, "latency_ms": 10}
            answers = self.cli.state.oracle_answers()
            answer = answers.get(body["question"])
            return {"text": "Answer: %s\n" % answer if answer else "ABSTAIN",
                    "prompt_tokens": 100, "completion_tokens": 2,
                    "latency_ms": 1}

        self.cli.state.generate_hook = hook
        self.stdout = self.cli.ok(*RUN)
        self.lines = self.stdout.splitlines()

    def test_ac20_accurate_neural(self):
        packs = int(re.search(r"packs=(\d+)", self.lines[1]).group(1))
        revisions = int(re.search(r"revisions=(\d+)", self.lines[1]).group(1))
        neural_latency = 36 * 1 + 5 * (packs + revisions)
        neural = [line for line in self.lines if line.startswith("ARM neural")]
        self.assertIn("overall=1.000", neural[0])
        failures = {line.split(" ")[1]: line
                    for line in self.lines if line.startswith("FAILURES ")}
        for arm in ("text", "prefix-cache"):
            self.assertIn("abstained=36", failures[arm])
        run = self.cli.home / "compiled/nc-0001"
        key = json.loads((run / "answer-key.json").read_text())
        phases = {q["question_id"]: q["phase"] for q in
                  json.loads((run / "questions.json").read_text())}
        bundles = len({tuple(e["delivery"]) for e in key})
        rebuilt = len({tuple(e["delivery"]) for e in key
                       if phases[e["question_id"]] == "revised"})
        for index, base in ((19, "text"), (20, "prefix-cache")):
            base_latency = 360 + (5 * (bundles + rebuilt)
                                  if base == "prefix-cache" else 0)
            self.assertEqual(self.lines[index],
                             "COMPARE neural %s delta=1.000 low=1.000 "
                             "high=1.000 prompt_tokens_ratio=1.000 "
                             "latency_ratio=%.3f" % (
                                 base, neural_latency / base_latency))
        self.assertEqual(self.lines[-3],
                         "VERDICT capability=yes efficiency=yes")
        self.assertTrue(self.lines[-1].startswith("REPORT "))


class FailureModeTests(unittest.TestCase):
    """AC21: changed identity and failed calls fail closed, no report."""

    def assertNoReport(self, cli):
        base = cli.home / "compiled"
        if base.exists():
            self.assertEqual(list(base.rglob("report.json")), [])

    def test_ac21_identity_changed(self):
        cli = WeaverCli(self)
        cli.state.reply_model = "other-model"
        cli.fail(*RUN, message="neural worker identity changed")
        self.assertNoReport(cli)

    def test_ac21_compile_http_error(self):
        cli = WeaverCli(self)
        cli.state.compile_status = 500
        cli.fail(*RUN, message="neural worker call failed")
        self.assertNoReport(cli)

    def test_ac21_backbone_changed(self):
        cli = WeaverCli(self)
        cli.state.audit_parameters = "1" * 64
        cli.fail(*RUN, message="neural worker identity changed")
        self.assertNoReport(cli)

    def test_ac16_missing_parameter_digest(self):
        cli = WeaverCli(self)
        del cli.state.identity["parameter_sha256"]
        cli.fail(*RUN, message="neural worker identity unverified")
        self.assertFalse((cli.home / "compiled").exists())

    def test_ac21_generate_missing_field(self):
        cli = WeaverCli(self)
        cli.state.omit = {"prompt_tokens"}
        cli.fail(*RUN, message="neural worker call failed")
        self.assertNoReport(cli)


if __name__ == "__main__":
    unittest.main()