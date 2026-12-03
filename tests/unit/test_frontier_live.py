"""Budgets, live provider adapters and credential protection (T4)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ivik.llm.base import ProviderError, ProviderTimeout
from ivik.llm.http_provider import (AnthropicMessagesProvider, OpenAIChatProvider,
                                     make_provider, validate_endpoint)

try:  # importable as tests.unit.* and as a top-level module during discovery
    from .live_server import ProviderServer, anthropic_reply, openai_reply
except ImportError:  # pragma: no cover
    from live_server import ProviderServer, anthropic_reply, openai_reply

from ivik.runner.frontier import Budget

ROOT = Path(__file__).resolve().parents[2]
KEY = 'sk-live-ABCDEF0123456789abcdef'


def request(text='{"status":"answer","value":"Alpha"}', temperature=None):
    return {'model': 'm-1', 'system': 'Answer carefully.',
            'messages': [{'role': 'user', 'content': 'Q?'}],
            'max_output_tokens': 32, 'temperature': temperature}


class BudgetTests(unittest.TestCase):
    """AC16 and AC17: limits are applied before a call is made."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / 'home'

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier', '--seed', '1', *args],
            cwd=ROOT, env=dict(os.environ, IVIK_HOME=str(self.home)),
            capture_output=True, text=True, timeout=120)

    def artifacts(self):
        run = self.home / 'frontier/fr-0001'
        read = lambda name: [json.loads(line) for line in
                             (run / name).read_text().splitlines()]
        return (json.loads((run / 'result.json').read_text()),
                read('responses.jsonl'), read('records.jsonl'))

    def test_max_calls_stops_the_run_wide_call_count(self):
        done = self.run_cli('--candidates', 'llm-none,llm-corpus', '--max-calls', '2')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        self.assertEqual(sum(c['calls'] for c in result['candidates']), 2)
        self.assertEqual(len(responses), 2)
        self.assertEqual(sum(1 for r in records if r['outcome'] == 'budget_exceeded'),
                         len(records) - 2)
        for candidate in result['candidates']:
            self.assertEqual(candidate['outcomes']['budget_exceeded']
                             + candidate['outcomes']['ok'],
                             sum(candidate['outcomes'].values()))
        # Every record is still counted in responses=, including the skipped ones.
        questions = int(done.stdout.split('questions=')[1].split('\n')[0])
        for name in ('llm-none', 'llm-corpus'):
            line = [l for l in done.stdout.splitlines()
                    if l.startswith('CANDIDATE %s ' % name)][0]
            self.assertEqual(int(line.split('responses=')[1].split()[0]), questions)
        self.assertIn('calls=2', ' '.join(
            l for l in done.stdout.splitlines() if l.startswith('USAGE ')))

    def test_one_reservation_over_the_limit_makes_no_call(self):
        done = self.run_cli('--candidates', 'llm-none', '--max-cost-usd', '0.000001',
                            '--input-price-per-mtok', '3', '--output-price-per-mtok', '3')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        self.assertEqual(result['candidates'][0]['calls'], 0)
        self.assertEqual(responses, [])
        self.assertTrue(all(r['outcome'] == 'budget_exceeded' for r in records))
        self.assertIn('calls=0', done.stdout)

    def test_cost_limit_without_prices_is_an_error(self):
        done = self.run_cli('--candidates', 'llm-none', '--max-cost-usd', '1')
        self.assertEqual((done.returncode, done.stderr),
                         (2, 'error: cost limit requires --input-price-per-mtok '
                             'and --output-price-per-mtok\n'))
        self.assertFalse(self.home.exists())

class BudgetMathTests(unittest.TestCase):
    """The reservation formula and the run-wide accounting, exactly as specified."""

    def config(self, **overrides):
        config = {'max_calls': None, 'max_cost_usd': None, 'max_output_tokens': 32,
                  'input_price_per_mtok': 1000.0, 'output_price_per_mtok': 2000.0,
                  'system_prompt': 'S' * 100,
                  'messages': [{'role': 'user', 'content': 'abc'}]}
        config.update(overrides)
        return config

    def request(self):
        config = self.config()
        return {'model': 'm', 'system': config['system_prompt'],
                'messages': config['messages'], 'max_output_tokens': 32,
                'temperature': None}

    def test_reservation_formula(self):
        budget = Budget(self.config(max_cost_usd=10.0))
        expected = (103 * 1000.0 + 32 * 2000.0) / 1e6
        self.assertAlmostEqual(budget.reservation(self.request()), expected)

    def test_reservation_is_none_without_a_cost_limit(self):
        self.assertIsNone(Budget(self.config()).reservation(self.request()))

    def test_multibyte_prompt_counts_its_bytes(self):
        budget = Budget(self.config(max_cost_usd=10.0))
        request = self.request()
        request['messages'][0]['content'] = 'ä€'  # 2 + 3 bytes
        self.assertAlmostEqual(budget.reservation(request), (105 * 1000.0 + 64000.0) / 1e6)

    def test_call_limit_refuses_after_the_last_call(self):
        budget = Budget(self.config(max_calls=2))
        self.assertTrue(budget.check(self.request())[0])
        budget.record(0.0, None)
        self.assertTrue(budget.check(self.request())[0])
        budget.record(0.0, None)
        self.assertFalse(budget.check(self.request())[0])
        self.assertEqual(budget.calls, 2)

    def test_spent_accumulates_usage_and_otherwise_the_reservation(self):
        budget = Budget(self.config(max_cost_usd=0.3))
        allowed, reservation = budget.check(self.request())
        self.assertTrue(allowed)
        budget.record(reservation / 2.0, reservation)   # usage reported
        self.assertAlmostEqual(budget.spent, reservation / 2.0)
        budget.record(None, reservation)                # no usage: the reservation
        self.assertAlmostEqual(budget.spent, reservation * 1.5)
        self.assertFalse(budget.check(self.request())[0])


class LiveGatingTests(unittest.TestCase):
    """AC18 and AC21: a live run is opt-in, cost-limited, named and safe."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / 'home'
        self.base = ['--seed', '1', '--candidates', 'llm-none', '--provider', 'openai-chat',
                     '--live', '--max-cost-usd', '1', '--input-price-per-mtok', '1',
                     '--output-price-per-mtok', '1', '--model', 'm-1']

    def run_cli(self, extra=(), env=(), provider='openai-chat'):
        environ = dict(os.environ, IVIK_HOME=str(self.home))
        for name in ('IVIK_LLM_API_KEY', 'IVIK_LLM_MODEL', 'IVIK_LLM_URL'):
            environ.pop(name, None)
        environ.update(dict(env))
        args = [a for a in self.base]
        if provider != 'openai-chat':
            args[args.index('openai-chat')] = provider
        return subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier'] + args + list(extra),
            cwd=ROOT, env=environ, capture_output=True, text=True, timeout=120)

    def test_missing_live_flag(self):
        args = [a for a in self.base if a != '--live']
        done = subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier'] + args, cwd=ROOT,
            env=dict(os.environ, IVIK_HOME=str(self.home)),
            capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr),
                         (2, 'error: live providers require --live\n'))

    def test_max_cost_usd_required(self):
        args = [a for a in self.base]
        index = args.index('--max-cost-usd')
        del args[index:index + 2]
        done = subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier'] + args, cwd=ROOT,
            env=dict(os.environ, IVIK_HOME=str(self.home)),
            capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr),
                         (2, 'error: live runs require --max-cost-usd\n'))

    def test_model_required(self):
        args = [a for a in self.base]
        index = args.index('--model')
        del args[index:index + 2]
        done = subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier'] + args, cwd=ROOT,
            env=dict(os.environ, IVIK_HOME=str(self.home)),
            capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr), (2, 'error: model required\n'))

    def test_without_credential_nothing_is_executed_or_written(self):
        done = self.run_cli()
        self.assertEqual((done.returncode, done.stdout, done.stderr),
                         (3, 'LIVE unexecuted: IVIK_LLM_API_KEY not set\n', ''))
        self.assertFalse((self.home / 'frontier').exists())
        self.assertFalse(self.home.exists())

    def test_insecure_endpoint(self):
        for url in ('http://api.example.com/v1/chat/completions', 'ftp://x.invalid/y',
                    'http://10.0.0.1/v1', 'http://localhost.example.com/v1'):
            done = self.run_cli(env={'IVIK_LLM_URL': url})
            self.assertEqual((done.returncode, done.stderr),
                             (2, 'error: insecure provider URL\n'), url)

    def test_loopback_http_endpoint_is_accepted(self):
        done = self.run_cli(env={'IVIK_LLM_URL': 'http://127.0.0.1:9/v1/chat/completions',
                                 'IVIK_LLM_API_KEY': KEY})
        self.assertNotEqual(done.stderr, 'error: insecure provider URL\n')

    def test_credential_never_reaches_the_broker_environment(self):
        # Only the broker process may hold it, and only in memory.
        done = self.run_cli(env={'IVIK_LLM_URL': 'http://127.0.0.1:9/v1/chat/completions',
                                 'IVIK_LLM_API_KEY': KEY})
        self.assertNotIn(KEY, done.stdout + done.stderr)


class AdapterTests(unittest.TestCase):
    """AC19: the documented wire format, and every failure outcome."""

    @classmethod
    def setUpClass(cls):
        cls.server = ProviderServer()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def openai(self, timeout=5.0, temperature=None):
        provider = OpenAIChatProvider(api_key=KEY, endpoint=self.server.url)
        return provider.complete(request(temperature=temperature), timeout)

    def anthropic(self, timeout=5.0, temperature=None):
        provider = AnthropicMessagesProvider(
            api_key=KEY, endpoint=self.server.url.replace('/v1/chat/completions',
                                                          '/v1/messages'))
        return provider.complete(request(temperature=temperature), timeout)

    def test_openai_request_and_response(self):
        self.server.reset('ok', openai_reply())
        result = self.openai(temperature=0.25)
        entry = self.server.requests[-1]
        self.assertEqual({h: v for h, v in entry['headers'].items()
                          if h in ('authorization', 'content-type')}['authorization'],
                         'Bearer %s' % KEY)
        body = entry['body']
        self.assertEqual(body['model'], 'm-1')
        self.assertEqual(body['max_tokens'], 32)
        self.assertEqual(body['temperature'], 0.25)
        self.assertEqual(body['messages'][0], {'role': 'system', 'content': 'Answer carefully.'})
        self.assertEqual(body['messages'][1], {'role': 'user', 'content': 'Q?'})
        self.assertEqual(result['text'], '{"status":"answer","value":"Alpha"}')
        self.assertFalse(result['refusal'])
        self.assertEqual((result['input_tokens'], result['output_tokens']), (13, 5))
        self.assertEqual(result['model'], 'srv-model')
        self.assertEqual(result['stop_reason'], 'stop')
        self.assertIn('Alpha', result['raw'])

    def test_openai_temperature_is_omitted_when_unset(self):
        self.server.reset('ok', openai_reply())
        self.openai()
        self.assertNotIn('temperature', self.server.requests[-1]['body'])

    def test_openai_refusal(self):
        self.server.reset('ok', openai_reply(text=None, refusal='I cannot help',
                                             finish='content_filter'))
        result = self.openai()
        self.assertTrue(result['refusal'])
        self.assertEqual(result['text'], 'I cannot help')

    def test_anthropic_request_and_response(self):
        self.server.reset('ok', anthropic_reply())
        result = self.anthropic(temperature=0.5)
        entry = self.server.requests[-1]
        self.assertEqual(entry['headers']['x-api-key'], KEY)
        self.assertEqual(entry['headers']['anthropic-version'], '2023-06-01')
        body = entry['body']
        self.assertEqual(body['system'], 'Answer carefully.')
        self.assertEqual([m['role'] for m in body['messages']], ['user'])
        self.assertEqual(body['max_tokens'], 32)
        self.assertEqual(body['temperature'], 0.5)
        self.assertEqual(result['text'], '{"status":"answer","value":"Alpha"}')
        self.assertEqual((result['input_tokens'], result['output_tokens']), (9, 4))
        self.assertEqual(result['model'], 'srv-anthropic')
        self.assertEqual(result['stop_reason'], 'end_turn')

    def test_anthropic_refusal(self):
        self.server.reset('ok', anthropic_reply(text=None, refusal='no', stop='refusal'))
        result = self.anthropic()
        self.assertTrue(result['refusal'])
        self.assertEqual(result['text'], 'no')

    def test_http_500_is_a_provider_error(self):
        self.server.reset('error')
        with self.assertRaises(ProviderError) as caught:
            self.openai()
        self.assertIn('500', str(caught.exception))

    def test_redirect_is_not_followed(self):
        self.server.reset('redirect')
        before = len(self.server.requests)
        with self.assertRaises(ProviderError):
            self.openai()
        self.assertEqual(len(self.server.requests), before + 1)

    def test_slow_response_is_a_timeout(self):
        self.server.reset('slow')
        with self.assertRaises(ProviderTimeout):
            self.openai(timeout=0.3)

    def test_unparsable_body_is_a_provider_error(self):
        self.server.reset('garbage')
        with self.assertRaises(ProviderError):
            self.openai()

    def test_connection_failure_is_a_provider_error(self):
        provider = OpenAIChatProvider(api_key=KEY, endpoint='http://127.0.0.1:9/x')
        with self.assertRaises(ProviderError):
            provider.complete(request(), 1.0)

    def test_loopback_endpoint_ignores_proxy_settings(self):
        self.server.reset('ok', openai_reply())
        os.environ['HTTP_PROXY'] = os.environ['http_proxy'] = 'http://127.0.0.1:9'
        self.addCleanup(os.environ.pop, 'HTTP_PROXY', None)
        self.addCleanup(os.environ.pop, 'http_proxy', None)
        self.assertIn('Alpha', self.openai()['text'])

    def test_insecure_endpoints_are_refused(self):
        for url in ('http://api.example.com/v1/chat/completions', 'http://[::ffff]/x',
                    'ftp://127.0.0.1/x', 'not a url'):
            with self.assertRaises(ProviderError, msg=url):
                OpenAIChatProvider(api_key=KEY, endpoint=url)
            with self.assertRaises(ProviderError, msg=url):
                validate_endpoint(url)
        validate_endpoint('https://api.anthropic.com/v1/messages')
        validate_endpoint('http://localhost:8123/v1/messages')

    def test_no_credential_no_call(self):
        with self.assertRaises(ProviderError):
            OpenAIChatProvider(api_key='', endpoint=self.server.url)
        with self.assertRaises(ProviderError):
            make_provider('nope', api_key=KEY)


class CredentialTests(unittest.TestCase):
    """AC20: the key is redacted from everything that leaves the broker."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / 'home'
        self.server = ProviderServer(api_key=KEY)
        self.addCleanup(self.server.stop)

    def run_cli(self, provider='openai-chat', scenario='ok', reply=None, extra=()):
        self.server.reset(scenario, reply)
        environ = dict(os.environ, IVIK_HOME=str(self.home), IVIK_LLM_API_KEY=KEY,
                       IVIK_LLM_URL=self.server.url)
        return subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier', '--seed', '1',
             '--candidates', 'llm-none', '--per-category', '1', '--provider', provider,
             '--live', '--max-cost-usd', '10', '--input-price-per-mtok', '1',
             '--output-price-per-mtok', '1', '--model', 'm-1', *extra],
            cwd=ROOT, env=environ, capture_output=True, text=True, timeout=240)

    def test_key_appears_nowhere(self):
        # The server echoes the credential in success and error bodies and headers.
        done = self.run_cli(reply=openai_reply())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('live=yes', done.stdout)
        texts = [done.stdout, done.stderr]
        for path in sorted(self.home.rglob('*')):
            if path.is_file():
                texts.append(path.read_text(errors='replace'))
        joined = '\n'.join(texts)
        self.assertNotIn(KEY, joined)
        self.assertNotIn('redacted', done.stdout)
        responses = (self.home / 'frontier/fr-0001/responses.jsonl').read_text()
        self.assertIn('[redacted]', responses)
        outcomes = json.loads((self.home / 'frontier/fr-0001/result.json').read_text())
        self.assertTrue(outcomes['live'])
        self.assertEqual(outcomes['candidates'][0]['calls'],
                         len(responses.splitlines()))

    def test_key_is_redacted_in_error_bodies_too(self):
        done = self.run_cli(scenario='error')
        self.assertEqual(done.returncode, 0, done.stderr)
        run = self.home / 'frontier/fr-0001'
        responses = (run / 'responses.jsonl').read_text()
        self.assertNotIn(KEY, responses + done.stdout + done.stderr)
        self.assertIn('"outcome": "provider_error"',
                      (run / 'records.jsonl').read_text())
        self.assertIn('provider_error=', done.stdout)

    def test_live_anthropic_run_is_recorded_and_scrubbed(self):
        done = self.run_cli(provider='anthropic-messages', reply=anthropic_reply())
        self.assertEqual(done.returncode, 0, done.stderr)
        run = self.home / 'frontier/fr-0001'
        lines = [json.loads(line) for line in
                 (run / 'responses.jsonl').read_text().splitlines()]
        self.assertTrue(lines)
        for line in lines:
            self.assertEqual(line['response']['model'], 'srv-anthropic')
            self.assertEqual((line['input_tokens'], line['output_tokens']), (9, 4))
            self.assertNotIn(KEY, json.dumps(line))
        self.assertEqual(json.loads((run / 'result.json').read_text())['provider'],
                         'anthropic-messages')

    def test_provider_object_scrubs_the_credential(self):
        provider = OpenAIChatProvider(api_key=KEY, endpoint=self.server.url)
        self.server.reset('ok', openai_reply(text='echo ' + KEY))
        result = provider.complete(request(), 5.0)
        self.assertNotIn(KEY, json.dumps(result))
        self.assertIn('[redacted]', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
