"""Deterministic scripted provider; it never touches the network."""

import json

from .base import Provider, ProviderError, ProviderTimeout

DEFAULT_MODEL = 'mock-1'
DEFAULT_SCRIPT = [{'text': '{"status":"abstain","value":null}'}]


def validate_script(entries):
    """Return ``entries`` if it is a well formed script, else raise ValueError."""
    if not isinstance(entries, list) or not entries:
        raise ValueError('script must be a non-empty array')
    for entry in entries:
        if not isinstance(entry, dict) or len(entry) != 1:
            raise ValueError('each entry must have exactly one key')
        (key, value), = entry.items()
        if key in ('text', 'refusal') and isinstance(value, str):
            continue
        if key == 'error' and value in ('timeout', 'provider_error'):
            continue
        raise ValueError('invalid script entry')
    return entries


def _tokens(text):
    return max(1, (len(text.encode('utf-8', 'surrogatepass')) + 3) // 4)


class MockProvider(Provider):
    name = 'mock'

    def __init__(self, script=None, calls=0):
        self.script = validate_script(DEFAULT_SCRIPT if script is None else script)
        self.calls = calls

    def complete(self, request, timeout):
        entry = self.script[self.calls % len(self.script)]
        self.calls += 1
        if entry.get('error') == 'timeout':
            raise ProviderTimeout('mock timeout')
        if 'error' in entry:
            raise ProviderError('mock provider error')
        refusal = 'refusal' in entry
        text = entry['refusal'] if refusal else entry['text']
        prompt = request['system'] + ''.join(m['content'] for m in request['messages'])
        usage = {'input_tokens': _tokens(prompt), 'output_tokens': _tokens(text)}
        stop = 'refusal' if refusal else 'end_turn'
        return dict(usage, refusal=refusal, text=text, stop_reason=stop,
                    model=request['model'],
                    raw=json.dumps(dict(usage, text=text, stop_reason=stop), sort_keys=True),
                    metadata={'provider': 'mock'})
