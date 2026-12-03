"""Experiment 003 preflight: one minimal live call through the isolated broker.

Verifies the credential, endpoint, model id and the Landlock broker before any
configuration is frozen. The credential is read from IVIK_LLM_API_KEY, handed
only to the broker (exactly as run-frontier does) and never written or printed.
Usage: python3 samples/experiment-003/scripts/preflight.py OUT.json
"""

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ivik import registry  # noqa: E402
from ivik.llm.client import Broker  # noqa: E402
from ivik.llm.http_provider import ENDPOINTS  # noqa: E402

MODEL = 'claude-sonnet-4-6'
PRICES = (3.0, 15.0)


def main(out):
    key = os.environ.get('IVIK_LLM_API_KEY') or ''
    if not key:
        print('PREFLIGHT unexecuted: IVIK_LLM_API_KEY not set')
        return 3
    package = ROOT / 'ivik'
    request = {'model': MODEL,
               'system': 'Reply with exactly one JSON object and nothing else.',
               'messages': [{'role': 'user', 'content':
                             'Reply with {"status":"abstain","value":null}'}],
               'max_output_tokens': 16, 'temperature': 0.0}
    with Broker('anthropic-messages', forbidden=[
            Path(registry.home()).resolve(), package / 'evaluation', package / 'validation'],
            api_key=key, endpoint=ENDPOINTS['anthropic-messages']) as broker:
        reply = broker.call(request, 60.0)
        security = broker.security
    response = reply['response'] or {}
    tokens = response.get('input_tokens'), response.get('output_tokens')
    cost = (None if None in tokens else
            (tokens[0] * PRICES[0] + tokens[1] * PRICES[1]) / 1e6)
    record = {'purpose': 'Experiment 003 preflight (credential, model, broker)',
              'request': request, 'outcome': reply['outcome'], 'error': reply['error'],
              'latency_ms': reply['latency_ms'], 'broker': security,
              'response': {k: response.get(k) for k in ('text', 'stop_reason', 'model')},
              'input_tokens': tokens[0], 'output_tokens': tokens[1], 'cost_usd': cost,
              'prices_per_mtok': {'input': PRICES[0], 'output': PRICES[1]}}
    text = json.dumps(record, indent=2, sort_keys=True) + '\n'
    if key in text:
        raise SystemExit('refusing to write: credential present in record')
    Path(out).write_text(text, encoding='utf-8')
    print('PREFLIGHT outcome=%s model=%s text=%r tokens=%s cost_usd=%s broker=%s'
          % (reply['outcome'], response.get('model'), response.get('text'), tokens,
             cost, security))
    return 0 if response.get('text') else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
