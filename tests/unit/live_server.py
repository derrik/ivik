"""A local provider stand-in used by the live-adapter unit tests."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    """Echoes the request, the credential and whatever scenario is configured."""

    server_version = 'ivik-test/1.0'
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def _send(self, code, payload, extra=None, content_type='application/json'):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the client gave up: that is the timeout scenario

    def do_GET(self):
        self._send(200, {'requests': self.server.requests})

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode())
        except ValueError:
            body = {'raw': raw.decode('utf-8', 'replace')}
        headers = {key.lower(): value for key, value in self.headers.items()}
        self.server.requests.append({'method': 'POST', 'path': self.path,
                                     'headers': headers, 'body': body})
        scenario = self.server.scenario
        key = self.server.api_key
        if scenario == 'redirect':
            self._send(302, {'Location': '/moved'},
                       extra={'Location': '/moved', 'echo': key})
        elif scenario == 'error':
            self._send(500, {'error': 'boom', 'echo': key}, extra={'x-key': key})
        elif scenario == 'slow':
            time.sleep(self.server.slow_seconds)
            self._send(200, self.echoed(), extra={'x-key': key})
        elif scenario == 'garbage':
            self._send(200, b'not json at all', extra={'x-key': key},
                       content_type='text/plain')
        else:
            self._send(200, self.echoed(), extra={'x-key': key})

    def echoed(self):
        """The configured reply with the credential echoed in its body."""
        reply = self.server.reply
        if isinstance(reply, dict):
            reply = dict(reply, credential=self.server.api_key)
        return reply


class ProviderServer:
    def __init__(self, reply=None, scenario='ok', api_key='super-secret-key-0123456789',
                 slow_seconds=1.5):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.httpd.daemon_threads = True
        self.httpd.requests = []
        self.httpd.scenario = scenario
        self.httpd.api_key = api_key
        self.httpd.slow_seconds = slow_seconds
        self.httpd.reply = reply or {'choices': [{'message': {
            'content': '{"status":"abstain","value":null}'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 11, 'completion_tokens': 7}, 'model': 'srv-model'}
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]

    @property
    def requests(self):
        return self.httpd.requests

    @property
    def url(self):
        return 'http://127.0.0.1:%d/v1/chat/completions' % self.port

    def reset(self, scenario='ok', reply=None):
        self.httpd.requests = []
        self.httpd.scenario = scenario
        if reply is not None:
            self.httpd.reply = reply

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def openai_reply(text='{"status":"answer","value":"Alpha"}', refusal=None,
                 finish='stop', usage=None, model='srv-model'):
    message = {'content': text}
    if refusal is not None:
        message['refusal'] = refusal
    return {'choices': [{'message': message, 'finish_reason': finish}],
            'usage': {'prompt_tokens': 13, 'completion_tokens': 5} if usage is None else usage,
            'model': model}


def anthropic_reply(text='{"status":"answer","value":"Alpha"}', refusal=None,
                    stop='end_turn', usage=None, model='srv-anthropic'):
    blocks = [{'type': 'text', 'text': text}]
    if refusal is not None:
        blocks = [{'type': 'refusal', 'refusal': refusal}]
    return {'content': blocks, 'stop_reason': stop,
            'usage': {'input_tokens': 9, 'output_tokens': 4} if usage is None else usage,
            'model': model}
