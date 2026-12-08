#!/usr/bin/env python3
"""Loopback mock of the Weaver endpoint, for mechanism checks only.

Serves ``/v1/models`` (one id), ``/props`` (``model_path`` of the file named
by ``--model-file``) and ``/v1/chat/completions`` (fixed reply text with
fixed usage), so ``run-retrieval --application --reader local`` can be
exercised end to end without a real local model.  This is *not* a model
result: the fixed reply is chosen to verify identity checks, greedy request
bodies, the reply cache, token accounting and the fail-closed messages.

Usage::

    python3 mock_weaver.py --port 0 [--reply TEXT] [--prompt-tokens N]
                           [--completion-tokens N] [--status N]
                           [--model ID] [--extra-id ID] [--model-file PATH]

It prints ``MOCK <url>`` once listening and then serves until killed.
"""

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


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

    def do_GET(self):
        state = self.server.state
        if self.path == "/v1/models":
            self._send(200, {"data": [{"id": model} for model in
                                      state["model_ids"]]})
        elif self.path == "/props":
            self._send(200, {"model_path": state["model_path"]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        state = self.server.state
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        if state["status"] != 200:
            self._send(state["status"], {"error": "boom"})
            return
        self._send(200, {
            "model": state["reply_model"],
            "choices": [{"message": {"content": state["reply"]},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": state["prompt_tokens"],
                      "completion_tokens": state["completion_tokens"]},
        })


class MockServer(ThreadingHTTPServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--model", default="weaver-test")
    parser.add_argument("--extra-id", default=None,
                        help="a second served id (identity must then be pinned "
                             "with IVIK_LOCAL_LLM_MODEL)")
    parser.add_argument("--reply", default="42")
    parser.add_argument("--reply-model", default=None)
    parser.add_argument("--prompt-tokens", type=int, default=100)
    parser.add_argument("--completion-tokens", type=int, default=2)
    parser.add_argument("--status", type=int, default=200)
    parser.add_argument("--model-file", default=None,
                        help="path reported as /props model_path")
    args = parser.parse_args()
    server = MockServer(("127.0.0.1", args.port), Handler)
    server.state = {
        "model_ids": [args.model] + ([args.extra_id] if args.extra_id
                                     else []),
        "reply_model": args.reply_model or args.model,
        "reply": args.reply,
        "prompt_tokens": args.prompt_tokens,
        "completion_tokens": args.completion_tokens,
        "status": args.status,
        "model_path": args.model_file,
    }
    host, port = server.server_address[:2]
    print("MOCK http://%s:%d/v1/chat/completions" % (host, port), flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Event().wait()


if __name__ == "__main__":
    main()