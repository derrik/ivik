"""Weaver profile tests: AC6 fail-closed preflight and AC7 executed run.

These tests reproduce the two Weaver acceptance criteria locally: with no
reachable endpoint or no installed pinned BGE artifact, freeze must fail
closed and write nothing; with prerequisites available (a fake verified
BGE artifact directory and a loopback mock of the pinned llama.cpp server),
a development run must execute all seven arms, record identities, the
shared reader and budget, costs, zero paid calls and a replayable reply
cache.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = Path(__file__).resolve().parents[2]
PINNED_MODEL_FILE = "Qwen4-35B-A3B-Q4_K_M.gguf"


class _MockLLM(BaseHTTPRequestHandler):
    """Minimal stand-in for the pinned local llama.cpp server."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/props":
            body = json.dumps({
                "build_info": "test-mock",
                "model_path": "/models/" + PINNED_MODEL_FILE,
                "default_generation_settings": {"n_ctx": 4096},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({
            "choices": [{"message": {"content":
                        '{"status": "abstain", "value": null}'},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 4},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _install_bge(model_dir):
    """A tiny verified artifact directory: manifest hashes match the files."""
    directory = Path(model_dir) / "bge-small"
    (directory / "files").mkdir(parents=True)
    content = b"mock bge-small artifact for tests\n"
    (directory / "files" / "model.safetensors").write_bytes(content)
    (directory / "files" / "config.json").write_text('{"dim": 384}')
    manifest = {"model": "bge-small", "repo": "BAAI/bge-small-en-v1.5",
                "files": {"model.safetensors":
                          hashlib.sha256(content).hexdigest(),
                          "config.json": hashlib.sha256(
                              b'{"dim": 384}').hexdigest()}}
    (directory / "manifest.json").write_text(json.dumps(manifest))


class WeaverTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"

    def environment(self, url=None):
        environment = dict(os.environ, IVIK_HOME=str(self.home),
                           IVIK_MODEL_DIR=str(self.home / "models"),
                           IVIK_EMBED_DEVICE="cpu", IVIK_LOCAL_LLM_MODEL="local",
                           IVIK_ALLOW_NEURAL_REHEARSAL="1")
        environment.pop("IVIK_LOCAL_LLM_URL", None)
        if url:
            environment["IVIK_LOCAL_LLM_URL"] = url
        return environment

    def cli(self, environment, *args):
        return subprocess.run([sys.executable, "ivik.py", *args],
                              cwd=str(REPO), env=environment,
                              capture_output=True, text=True, timeout=180)

    def test_ac6_freeze_weaver_unavailable_writes_nothing(self):
        result = self.cli(self.environment(), "freeze-retrieval",
                          "--neural-memory", "--profile", "weaver")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "error: weaver profile unavailable\n")
        self.assertFalse((self.home / "neural-memory").exists())

    def test_ac6_run_weaver_unavailable_fails_closed(self):
        result = self.cli(self.environment(), "run-retrieval",
                          "--neural-memory", "--seeds", "1",
                          "--profile", "weaver")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "error: weaver profile unavailable\n")

    def test_ac7_weaver_development_run(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _MockLLM)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        url = "http://127.0.0.1:%d/v1/chat/completions" % port
        _install_bge(self.home / "models")
        environment = self.environment(url)
        result = self.cli(environment, "run-retrieval", "--neural-memory",
                          "--seeds", "1", "--profile", "weaver")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertTrue(lines[0].startswith(
            "NEURAL-MEMORY nm-0001 protocol=development profile=weaver worlds=1"))
        arms = [line.split()[1] for line in lines if line.startswith("ARM ")]
        self.assertEqual(arms, ["raw-bm25", "connected-deterministic",
                                "sparse-edit", "neural-memory", "hybrid-memory",
                                "raw-bge", "connected-local-llm"])
        for line in lines:
            if line.startswith("ARM "):
                for metric in ("recall", "composition", "update", "deletion",
                               "interference", "abstention"):
                    self.assertIn(metric + "=", line)
        self.assertEqual(lines[-1], "REPORT %s"
                         % (self.home / "neural-memory/nm-0001/report.json"))
        report = json.loads((self.home / "neural-memory/nm-0001/report.json")
                            .read_text())
        self.assertEqual(report["profile"], "weaver")
        self.assertEqual(report["paid_calls"], 0)
        # BGE and local model identities are recorded.
        self.assertEqual(report["identities"]["bge"]["key"], "bge-small")
        self.assertEqual(report["identities"]["local_llm"]["model_file"],
                         PINNED_MODEL_FILE)
        # Shared local reader and budget.
        self.assertEqual(report["reader"]["shared"], False)
        self.assertFalse(report["weaver"]["scientific_measurement"])
        self.assertEqual(report["weaver"]["embedder"]["runtime"],
                         "stdlib-sign-projection-fallback")
        self.assertEqual(report["reader"]["budget_tokens"], 256)
        # Embedding, extraction and reader costs; zero paid cost.
        for section in ("embedding", "extraction", "reader"):
            self.assertIn(section, report["costs"])
        self.assertEqual(report["costs"]["reader"]["cost_usd"], 0.0)
        self.assertEqual(report["costs"]["extraction"]["cost_usd"], 0.0)
        # Paired probe outcomes are retained.
        self.assertIn("1", report["probe_outcomes"])
        self.assertIn("connected-local-llm", report["probe_outcomes"]["1"])
        # A replayable reply cache is retained under the state root.
        self.assertTrue(report["reply_cache"]["entries"] > 0)
        replies = self.home / "neural-memory" / "replies"
        self.assertTrue(any(replies.rglob("*.json")))


if __name__ == "__main__":
    unittest.main()
