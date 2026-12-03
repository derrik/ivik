"""Isolated inference broker: the only process that talks to a provider.

Runs from a disposable copy of ``ivik/llm`` plus ``os_sandbox.py``. It speaks
JSON lines on stdin/stdout. It receives instructions, model settings, question
text, as_of and permitted document text; never evaluator data.

The provider credential arrives on stdin, is held only here, and is removed
from every reply (bodies, metadata and error text alike) before that reply
leaves the process.
"""

import json
import os
import sys
import time

#: The credential to strip from every reply; empty for the mock provider.
SECRET = ''
REPLACEMENT = '[redacted]'


def _scrub_text(text):
    """Remove the credential from text, in literal and JSON-escaped spelling."""
    if not SECRET or not isinstance(text, str):
        return text
    for form in (SECRET, json.dumps(SECRET)[1:-1]):
        if form and form != REPLACEMENT:
            text = text.replace(form, REPLACEMENT)
    return text


def _scrub(value):
    if isinstance(value, str):
        return _scrub_text(value)
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(item) for item in value]
    return value


def _reply(message):
    # Twice on purpose: the object, then the serialized line it becomes.
    sys.stdout.write(_scrub_text(json.dumps(_scrub(message))) + '\n')
    sys.stdout.flush()


def main():
    global SECRET
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, root)
    try:
        from os_sandbox import restrict_broker
        setup = json.loads(sys.stdin.readline())
        security = restrict_broker(setup['read_paths'])
        key = setup.get('api_key')
        SECRET = key if isinstance(key, str) else ''
        name = setup['provider']
        # Provider code is imported only after the restriction is in force.
        from llm.base import ProviderError, ProviderTimeout
        if name == 'mock':
            from llm.mock import MockProvider
            provider = MockProvider(setup['mock_script'], setup['calls'])
        else:
            from llm.http_provider import make_provider
            provider = make_provider(name, api_key=SECRET, endpoint=setup.get('endpoint'))
    except Exception as exc:
        _reply({'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)})
        return 1
    _reply({'ok': True, 'security': security})
    for line in sys.stdin:
        message = json.loads(line)
        if message['op'] == 'probe':
            readable = []
            for path in message['paths']:
                try:
                    if os.path.isdir(path):
                        os.listdir(path)
                    else:
                        with open(path, 'rb') as handle:
                            handle.read(1)
                    readable.append(True)
                except PermissionError:
                    readable.append(False)
            _reply({'ok': True, 'readable': readable,
                    'environment_keys': sorted(os.environ)})
            continue
        response, outcome, error = None, None, None
        started = time.perf_counter()
        try:
            response = provider.complete(message['request'], message['timeout'])
        except ProviderTimeout as exc:
            outcome, error = 'timeout', str(exc) or 'provider call timed out'
        except ProviderError as exc:
            outcome, error = 'provider_error', str(exc) or 'provider call failed'
        except Exception as exc:  # never let an unexpected error escape the broker
            outcome, error = 'provider_error', type(exc).__name__
        _reply({'ok': True, 'response': response, 'outcome': outcome, 'error': error,
                'latency_ms': (time.perf_counter() - started) * 1000})
    return 0


if __name__ == '__main__':
    sys.exit(main())
