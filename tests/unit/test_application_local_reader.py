"""Unit tests for ``--application --reader local`` (AC17-AC20).

Each test starts a loopback mock of the Weaver endpoint (an
OpenAI-compatible ``/v1/models`` plus ``/v1/chat/completions``) in-process
and drives the real CLI as a subprocess, checking the fail-closed messages,
the request bodies, the recorded token usage and the run state.
"""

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

ROOT = Path(__file__).resolve().parents[2]


def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class _Handler(BaseHTTPRequestHandler):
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

    def do_GET(self):
        server = self.server
        if self.path == "/v1/models":
            self._send(200, {"data": [{"id": model} for model in
                                      server.model_ids]})
        elif self.path == "/props":
            self._send(200, {"model_path": server.model_path})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        server = self.server
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        server.requests.append(body)
        if server.chat_status != 200:
            self._send(server.chat_status, {"error": "boom"})
            return
        reply = {"model": server.reply_model,
                 "choices": [{"message": {"content": server.reply_text},
                              "finish_reason": "stop"}]}
        if server.usage is not None:
            reply["usage"] = dict(server.usage)
        self._send(200, reply)


class _MockServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, model_ids=("weaver-test",), reply_model="weaver-test",
                 reply_text="42", usage=None, chat_status=200,
                 model_path=None):
        super().__init__(("127.0.0.1", _free_port()), _Handler)
        self.model_ids = list(model_ids)
        self.reply_model = reply_model
        self.reply_text = reply_text
        self.usage = ({"prompt_tokens": 100, "completion_tokens": 2}
                      if usage is None else usage)
        self.chat_status = chat_status
        self.model_path = model_path
        self.requests = []
        self.thread = threading.Thread(target=self.serve_forever,
                                       daemon=True)
        self.thread.start()

    @property
    def url(self):
        host, port = self.server_address[:2]
        return "http://%s:%d/v1/chat/completions" % (
            "127.0.0.1" if host == "0.0.0.0" else host, port)

    def close(self):
        self.shutdown()
        self.server_close()


class LocalReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home))
        for name in ("IVIK_LOCAL_LLM_URL", "IVIK_LOCAL_LLM_MODEL",
                     "IVIK_LOCAL_LLM_SHA256"):
            self.env.pop(name, None)

    def start_mock(self, **kwargs):
        server = _MockServer(**kwargs)
        self.addCleanup(server.close)
        return server

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "ivik.py"), *args],
            cwd=str(ROOT), env=env or self.env, capture_output=True,
            text=True, timeout=180)

    def assert_refused(self, result, message):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "error: %s\n" % message)

    # -- AC17 ---------------------------------------------------------------
    def test_ac17_unavailable(self):
        cases = {
            "url unset": {},
            "not loopback": {"IVIK_LOCAL_LLM_URL":
                             "http://example.com:8080/v1/chat/completions"},
        }
        for name, overrides in cases.items():
            with self.subTest(name):
                env = dict(self.env, **overrides)
                result = self.run_cli("run-retrieval", "--application",
                                      "--seeds", "1", "--reader", "local",
                                      env=env)
                self.assert_refused(result, "local reader unavailable")
                self.assertFalse((self.home / "applied").exists())
        # A loopback port with nothing listening.
        dead = _free_port()
        env = dict(self.env, IVIK_LOCAL_LLM_URL=(
            "http://127.0.0.1:%d/v1/chat/completions" % dead))
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local", env=env)
        self.assert_refused(result, "local reader unavailable")
        self.assertFalse((self.home / "applied").exists())

    # -- AC18 ---------------------------------------------------------------
    def test_ac18_successful_local_run(self):
        server = self.start_mock()
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "3", "--reader", "local")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertIn("APPLICATION ap-0001 protocol=development "
                      "reader=local worlds=1 questions=36", lines)
        # Every POST body names the served model and decodes greedily.
        self.assertTrue(server.requests)
        for body in server.requests:
            self.assertEqual(body["model"], "weaver-test")
            self.assertEqual(body["temperature"], 0)
        # All 288 records carry the reply and its usage.
        report = json.loads((self.home / "applied/ap-0001/report.json"
                             ).read_text())
        self.assertEqual(len(report["records"]), 288)
        for record in report["records"]:
            self.assertEqual(record["answer"], "42")
            self.assertEqual(record["prompt_tokens"], 100)
            self.assertEqual(record["completion_tokens"], 2)
        # Every COST line totals the server-reported usage.
        cost = [line for line in lines if line.startswith("COST ")]
        self.assertEqual(len(cost), 8)
        for line in cost:
            self.assertIn("prompt_tokens=3600 completion_tokens=72", line)
        config = json.loads((self.home / "applied/ap-0001/config.json"
                             ).read_text())
        self.assertEqual(config["model_identity"]["served_model"],
                         "weaver-test")

    # -- AC19 ---------------------------------------------------------------
    def test_ac19_identity_failures(self):
        # Two served ids and IVIK_LOCAL_LLM_MODEL unset.
        server = self.start_mock(model_ids=("weaver-test", "other"))
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local model identity unverified")
        self.assertFalse((self.home / "applied").exists())
        # IVIK_LOCAL_LLM_MODEL names an unlisted id.
        self.env["IVIK_LOCAL_LLM_MODEL"] = "not-served"
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local model identity unverified")
        self.assertFalse((self.home / "applied").exists())
        del self.env["IVIK_LOCAL_LLM_MODEL"]

    def test_ac19_sha256_mismatch_and_match(self):
        model = Path(self.home.parent / "model.bin")
        model.write_bytes(b"weights")
        server = self.start_mock(model_path=str(model))
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        self.env["IVIK_LOCAL_LLM_SHA256"] = "0" * 64
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local model identity unverified")
        self.assertFalse((self.home / "applied").exists())
        import hashlib
        self.env["IVIK_LOCAL_LLM_SHA256"] = hashlib.sha256(
            b"weights").hexdigest()
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads((self.home / "applied/ap-0001/config.json"
                             ).read_text())
        identity = config["model_identity"]
        self.assertEqual(identity["model_sha256"],
                         hashlib.sha256(b"weights").hexdigest())
        self.assertTrue(identity["sha256_verified"])

    # -- AC20 ---------------------------------------------------------------
    def test_ac20_identity_changed(self):
        server = self.start_mock(reply_model="other-model")
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local model identity changed")
        self.assertEqual(list((self.home / "applied").glob("*/report.json")),
                         [])

    def test_ac20_usage_missing(self):
        server = self.start_mock(usage={})
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local reader token usage missing")
        self.assertEqual(list((self.home / "applied").glob("*/report.json")),
                         [])

    def test_ac20_call_failed(self):
        server = self.start_mock(chat_status=500)
        self.env["IVIK_LOCAL_LLM_URL"] = server.url
        result = self.run_cli("run-retrieval", "--application", "--seeds",
                              "1", "--reader", "local")
        self.assert_refused(result, "local reader call failed")
        self.assertEqual(list((self.home / "applied").glob("*/report.json")),
                         [])


if __name__ == "__main__":
    unittest.main()