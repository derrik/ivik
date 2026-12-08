"""Tests for the T3 additions: ``--reader local`` (AC13, AC14) and the
Weaver local reader's live path (cache, greedy decoding, fail-closed)."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class _EchoHandler(BaseHTTPRequestHandler):
    """Minimal OpenAI-compatible server: greedy replies 'Mocked answer'."""

    calls = []

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).calls.append(request)
        body = json.dumps({"model": request["model"], "choices": [
            {"message": {"content": "Mocked answer"}, "finish_reason": "stop"}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class LocalReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home),
                        IVIK_MODEL_DIR=str(self.home / "models"))
        self.env.pop("IVIK_LOCAL_LLM_URL", None)

    def run_cli(self, *args, env=None):
        return subprocess.run([sys.executable, "ivik.py", *args],
                              cwd=str(ROOT), env=env or self.env,
                              capture_output=True, text=True, timeout=120)

    # -- AC13: the local reader fails closed when Weaver is unavailable -----

    def _assert_unavailable(self, url):
        env = dict(self.env)
        if url is None:
            env.pop("IVIK_LOCAL_LLM_URL", None)
        else:
            env["IVIK_LOCAL_LLM_URL"] = url
        result = self.run_cli("run-retrieval", "--workloads", "--seeds", "1",
                              "--reader", "local", env=env)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "error: local reader unavailable\n")
        self.assertEqual(list((self.home / "beyond-facts").glob("bf-*/report.json"))
                         if (self.home / "beyond-facts").is_dir() else [], [])

    def test_ac13_url_unset(self):
        self._assert_unavailable(None)

    def test_ac13_not_loopback(self):
        self._assert_unavailable("http://example.com:8080/v1")

    def test_ac13_nothing_listening(self):
        self._assert_unavailable("http://127.0.0.1:%d/v1/chat/completions"
                                 % free_port())

    # -- AC14: freeze records reader 'local' --------------------------------

    def test_ac14_freeze_local_reader(self):
        local = self.run_cli("freeze-retrieval", "--workloads", "--reader",
                             "local")
        self.assertEqual(local.returncode, 0, local.stderr)
        self.assertRegex(local.stdout, r"\AFROZEN .+ sha256=[0-9a-f]{64}\n\Z")
        digest = local.stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        config = json.loads((self.home / "beyond-facts/configs"
                             / (digest + ".json")).read_text())
        self.assertEqual(config["reader"], "local")
        deterministic = self.run_cli("freeze-retrieval", "--workloads")
        other = deterministic.stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        self.assertNotEqual(digest, other)

    def test_ac14_freeze_rejects_other_reader(self):
        result = self.run_cli("freeze-retrieval", "--workloads", "--reader",
                              "x")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr,
                         "error: --reader must be deterministic or local\n")

    # -- live path against a loopback mock ----------------------------------

    def test_local_run_uses_loopback_endpoint_and_caches(self):
        _EchoHandler.calls = []
        server = HTTPServer(("127.0.0.1", 0), _EchoHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        env = dict(self.env,
                   IVIK_LOCAL_LLM_URL="http://127.0.0.1:%d/v1/chat/completions"
                   % server.server_address[1],
                   IVIK_LOCAL_LLM_MODEL="weaver-mock")
        result = self.run_cli("run-retrieval", "--workloads", "--seeds", "3",
                              "--reader", "local", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reader=local", result.stdout)
        report = json.loads(
            (self.home / "beyond-facts/bf-0001/report.json").read_text())
        self.assertEqual(report["reader"], "local")
        self.assertIn("Mocked answer",
                      {r["answer"] for r in report["records"]})
        # The endpoint saw greedy decoding only.
        self.assertTrue(_EchoHandler.calls)
        self.assertTrue(all(c.get("temperature") == 0
                            for c in _EchoHandler.calls))
        self.assertTrue(all(c["model"] == "weaver-mock"
                            for c in _EchoHandler.calls))
        # Exact request/reply cache lives under the run directory.
        cached = list((self.home / "beyond-facts/bf-0001/replies"
                       ).rglob("*.json"))
        self.assertTrue(cached)
        entry = json.loads(cached[0].read_text())
        self.assertEqual(entry["request"]["model"], "weaver-mock")
        self.assertEqual(entry["request"]["temperature"], 0)
        config = json.loads(
            (self.home / "beyond-facts/bf-0001/config.json").read_text())
        self.assertEqual(config["reader"], "local")
        self.assertEqual(config["model"], "weaver-mock")

    def test_frozen_run_takes_reader_from_config(self):
        frozen = self.run_cli("freeze-retrieval", "--workloads", "--reader",
                              "local")
        self.assertEqual(frozen.returncode, 0, frozen.stderr)
        digest = frozen.stdout.rstrip("\n").rsplit(" sha256=", 1)[1]
        # Without the endpoint the frozen run must still fail closed.
        result = self.run_cli("run-retrieval", "--workloads", "--config",
                              digest, "--fresh-worlds", "1", env=self.env)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "error: local reader unavailable\n")
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()