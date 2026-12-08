#!/usr/bin/env python3
"""Offline mock of the pinned local llama.cpp server (006 Weaver pilots).

Serves ``GET /props`` (the pinned model identity recorded in
``samples/experiment-005/005g/llm/frozen-heldout-local.json``) and
``POST /v1/chat/completions`` with a deterministic abstention reply, so a
Weaver-profile run can be exercised end to end on a host without a real
local model. This is a rehearsal tool for the pilot recorded in
``samples/experiment-006/``; it is not part of the CLI.

Usage::

    python3 samples/experiment-006/mock_local_llm.py --port 8765

then ``IVIK_LOCAL_LLM_URL=http://127.0.0.1:8765/v1/chat/completions``.
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PINNED_MODEL_FILE = "Qwen4-35B-A3B-Q4_K_M.gguf"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/props":
            self._send({"build_info": "mock-006-pilot",
                        "model_path": "/models/" + PINNED_MODEL_FILE,
                        "default_generation_settings": {"n_ctx": 4096}})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._send({"choices": [{"message": {"content":
                         '{"status": "abstain", "value": null}'},
                         "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 8, "completion_tokens": 4}})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print("mock local model on http://127.0.0.1:%d/v1/chat/completions"
          % args.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
