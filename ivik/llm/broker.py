"""Isolated inference broker: the only process that talks to a provider.

Runs from a disposable copy of ``ivik/llm`` plus ``os_sandbox.py``. It speaks
JSON lines on stdin/stdout. It receives instructions, model settings, question
text, as_of and permitted document text; never evaluator data.
"""

import json
import os
import sys
import time


def _reply(message):
    sys.stdout.write(json.dumps(message) + '\n')
    sys.stdout.flush()


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, root)
    try:
        from os_sandbox import restrict_broker
        setup = json.loads(sys.stdin.readline())
        security = restrict_broker(setup['read_paths'])
        # Provider code is imported only after the restriction is in force.
        from llm.base import ProviderError, ProviderTimeout
        from llm.mock import MockProvider
        if setup['provider'] != 'mock':
            raise RuntimeError('unsupported provider')
        provider = MockProvider(setup['mock_script'], setup['calls'])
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
            outcome, error = 'timeout', str(exc)
        except ProviderError as exc:
            outcome, error = 'provider_error', str(exc)
        except Exception as exc:
            outcome, error = 'provider_error', type(exc).__name__
        _reply({'ok': True, 'response': response, 'outcome': outcome, 'error': error,
                'latency_ms': (time.perf_counter() - started) * 1000})
    return 0


if __name__ == '__main__':
    sys.exit(main())
