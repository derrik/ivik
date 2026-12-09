#!/usr/bin/env python3
"""Loopback mock of the 006.4 neural worker protocol, for mechanism checks.

Serves ``GET /v1/identity``, ``GET /v1/audit`` plus ``POST /v1/compile``, ``/v1/generate`` and
``/v1/release`` with fixed, configurable replies, so
``run-retrieval --compiled --backend weaver`` can be exercised end to end
without a real model.  This is *not* a model result: the fixed reply is
chosen to verify identity checks, request bodies, the artifact lifecycle
(compile once, reuse, invalidate on revision, release at world end) and the
fail-closed messages.

Usage::

    python3 mock_worker.py --port 0 [--model ID] [--model-sha256 HEX64]
        [--interface STR] [--methods a,b,c,d] [--reply TEXT]
        [--reply-model ID] [--prompt-tokens N] [--completion-tokens N]
        [--latency-ms N] [--compile-bytes N] [--compile-ms N]
        [--compile-status N] [--omit FIELD[,FIELD...]] [--oracle]

``--oracle`` makes the ``neural`` method answer each question with the
expected answer looked up through the run's ``questions.json`` and
``answer-key.json`` under ``$IVIK_HOME/compiled`` (all other methods reply
``ABSTAIN``), which exercises the capability/efficiency verdict path.

It prints ``MOCK <url>`` once listening and then serves until killed.
"""

import argparse
import hashlib
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INTERFACE = "ivik.neural-worker/v2"
PARAMETERS = "fedcba9876543210" * 4
METHODS = ("none", "text", "prefix-cache", "neural")


def oracle_answers(home):
    """{question text: expected answer} from the run's benchmark files."""
    answers = {}
    base = os.path.join(home, "compiled")
    if not os.path.isdir(base):
        return answers
    for run in sorted(os.listdir(base)):
        questions = os.path.join(base, run, "questions.json")
        key = os.path.join(base, run, "answer-key.json")
        if not (os.path.isfile(questions) and os.path.isfile(key)):
            continue
        with open(key, encoding="utf-8") as handle:
            entries = {(e["seed"], e["question_id"]): e
                       for e in json.load(handle)}
        with open(questions, encoding="utf-8") as handle:
            for question in json.load(handle):
                entry = entries[(question["seed"], question["question_id"])]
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
            self._send(200, self.server.state["identity"])
        elif self.path == "/v1/audit":
            state = self.server.state
            self._send(200, {"model": state["reply_model"],
                             "parameter_sha256": PARAMETERS})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        state = self.server.state
        body = self._body()
        if self.path == "/v1/compile":
            if state["compile_status"] != 200:
                self._send(state["compile_status"], {"error": "boom"})
                return
            state["counter"] += 1
            artifact = "mock-art-%06d" % state["counter"]
            self._send(200, {
                "model": state["reply_model"], "artifact": artifact,
                "artifact_sha256": hashlib.sha256(
                    artifact.encode()).hexdigest(),
                "bytes": state["compile_bytes"],
                "compile_ms": state["compile_ms"]})
        elif self.path == "/v1/generate":
            reply = {"text": state["reply"],
                     "prompt_tokens": state["prompt_tokens"],
                     "completion_tokens": state["completion_tokens"],
                     "latency_ms": state["latency_ms"]}
            if state["oracle"] and body.get("method") == "neural":
                answers = oracle_answers(os.environ.get("IVIK_HOME", ""))
                answer = answers.get(body.get("question"))
                reply = dict(reply, text=("Answer: %s\n" % answer
                                          if answer else "ABSTAIN"),
                             latency_ms=1)
            for name in state["omit"]:
                reply.pop(name, None)
            self._send(200, dict(reply, model=state["reply_model"]))
        elif self.path == "/v1/release":
            self._send(200, {"model": body.get("model"),
                             "artifact": body.get("artifact")})
        else:
            self._send(404, {"error": "not found"})


class MockServer(ThreadingHTTPServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--model", default="weaver-test")
    parser.add_argument("--model-sha256", default="0123456789abcdef" * 4)
    parser.add_argument("--interface", default=INTERFACE)
    parser.add_argument("--methods", default=",".join(METHODS))
    parser.add_argument("--reply", default="Answer: 42\n")
    parser.add_argument("--reply-model", default=None,
                        help="model named in replies (defaults to --model; "
                             "set it to a different id to exercise "
                             "'neural worker identity changed')")
    parser.add_argument("--prompt-tokens", type=int, default=100)
    parser.add_argument("--completion-tokens", type=int, default=2)
    parser.add_argument("--latency-ms", type=int, default=10)
    parser.add_argument("--compile-bytes", type=int, default=1000)
    parser.add_argument("--compile-ms", type=int, default=5)
    parser.add_argument("--compile-status", type=int, default=200)
    parser.add_argument("--omit", default="",
                        help="comma-separated generate reply fields to omit")
    parser.add_argument("--oracle", action="store_true",
                        help="the neural method answers with the expected "
                             "answer from the run's benchmark files")
    args = parser.parse_args()
    server = MockServer(("127.0.0.1", args.port), Handler)
    server.state = {
        "identity": {"model": args.model, "model_sha256": args.model_sha256,
                     "parameter_sha256": PARAMETERS,
                     "interface": args.interface,
                     "methods": args.methods.split(",")},
        "reply_model": args.reply_model or args.model,
        "reply": args.reply, "prompt_tokens": args.prompt_tokens,
        "completion_tokens": args.completion_tokens,
        "latency_ms": args.latency_ms, "compile_bytes": args.compile_bytes,
        "compile_ms": args.compile_ms, "compile_status": args.compile_status,
        "omit": [name for name in args.omit.split(",") if name],
        "oracle": args.oracle, "counter": 0}
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    print("MOCK http://%s:%d" % (host, port), flush=True)
    try:
        thread.join()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())