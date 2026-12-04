"""Experiment 005C format control: --response-format json-schema."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ivik.llm.http_provider import (AnthropicMessagesProvider, OpenAIChatProvider,
                                    ProviderError)
from ivik.llm.parsing import ANSWER_SCHEMA, ITERATIVE_SCHEMA, parse_answer
from ivik.runner import frontier

ROOT = Path(__file__).resolve().parents[2]


class _Broker:
    def __init__(self):
        self.requests = []

    def call(self, request, timeout):
        self.requests.append(request)
        return {'response': {'text': '{"status":"abstain","value":null}',
                             'stop_reason': 'end_turn', 'model': 'm', 'raw': '{}',
                             'metadata': {}, 'input_tokens': 1, 'output_tokens': 1},
                'error': None, 'latency_ms': 1.0, 'outcome': 'ok'}


def _config(**overrides):
    config = dict(frontier.DEFAULT_SETTINGS, model='m', system_prompt='s')
    config.update(overrides)
    return config


class RequestTest(unittest.TestCase):
    def ask(self, **overrides):
        broker = _Broker()
        frontier._ask(broker, _config(**overrides), [{'role': 'user', 'content': 'q'}])
        return broker.requests[0]

    def test_free_format_request_has_no_schema_key(self):
        request = self.ask()
        self.assertEqual(sorted(request), ['max_output_tokens', 'messages', 'model',
                                           'system', 'temperature'])

    def test_json_schema_attaches_the_answer_schema(self):
        self.assertEqual(self.ask(response_format='json-schema')['output_schema'],
                         ANSWER_SCHEMA)
        self.assertEqual(self.ask(response_format='json-schema',
                                  retrieval_mode='iterative')['output_schema'],
                         ITERATIVE_SCHEMA)

    def test_anthropic_payload_carries_output_config(self):
        provider = AnthropicMessagesProvider(api_key='x', endpoint='https://api.anthropic.com/v1/messages')
        request = self.ask(response_format='json-schema')
        payload = provider.payload(request)
        self.assertEqual(payload['output_config'],
                         {'format': {'type': 'json_schema', 'schema': ANSWER_SCHEMA}})
        self.assertNotIn('output_config', provider.payload(self.ask()))
        self.assertNotIn('output_schema', payload)

    def test_openai_refuses_an_output_schema(self):
        with self.assertRaises(ProviderError):
            OpenAIChatProvider(api_key='x', endpoint='https://api.openai.com/v1/chat/completions').payload(self.ask(response_format='json-schema'))
        with self.assertRaises(frontier.FrontierError):
            frontier._check_settings(_config(response_format='json-schema',
                                             provider='openai-chat'))
        with self.assertRaises(frontier.FrontierError):
            frontier._check_settings(_config(response_format='xml'))

    def test_schema_conforming_abstention_with_a_value_stays_malformed(self):
        # The schema cannot tie value=null to abstain; the strict parser does.
        self.assertIsNone(parse_answer('{"status":"abstain","value":"unknown"}'))
        self.assertEqual(parse_answer('{"status":"abstain","value":null}'),
                         {'status': 'abstain', 'value': None})


class FreezeTest(unittest.TestCase):
    def test_freeze_records_setting_and_old_configs_still_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, 'c.json')
            frontier.freeze_frontier(str(out), response_format='json-schema')
            frozen = frontier.load_frozen_config(out)
            self.assertEqual(frozen['settings']['response_format'], 'json-schema')
            old = json.loads(out.read_text())
            del old['settings']['response_format']
            out.write_text(json.dumps(old))
            self.assertNotIn('response_format',
                             frontier.load_frozen_config(out)['settings'])

    def test_mock_run_with_json_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, IVIK_HOME=tmp)
            env.pop('IVIK_LLM_API_KEY', None)
            done = subprocess.run(
                [sys.executable, 'ivik.py', 'run-frontier', '--seed', '1',
                 '--candidates', 'llm-sqlite-fts,llm-graph-h2',
                 '--response-format', 'json-schema'],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            responses = [json.loads(line) for line in
                         Path(tmp, 'frontier', 'fr-0001', 'responses.jsonl').read_text().splitlines()]
            self.assertTrue(responses)
            self.assertTrue(all(r['request']['output_schema'] == ANSWER_SCHEMA
                                for r in responses))
            result = json.loads(Path(tmp, 'frontier', 'fr-0001', 'result.json').read_text())
            self.assertEqual(result['config']['response_format'], 'json-schema')
            replay = subprocess.run([sys.executable, 'ivik.py', 'replay-frontier',
                                     '--run', 'fr-0001'], cwd=ROOT, env=env,
                                    capture_output=True, text=True, timeout=120)
            self.assertIn('MATCH yes', replay.stdout)


if __name__ == '__main__':
    unittest.main()
