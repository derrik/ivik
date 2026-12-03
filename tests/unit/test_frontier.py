"""run-frontier core: isolation, parsing, provider errors and leakage."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ivik.llm.client import Broker, BrokerError
from ivik.llm.mock import validate_script
from ivik.llm.parsing import parse_answer

ROOT = Path(__file__).resolve().parents[2]
GOOD = '{"status":"answer","value":"x"}'


class ParsingTests(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(parse_answer(' %s\n' % GOOD), {'status': 'answer', 'value': 'x'})
        self.assertIsNotNone(parse_answer('{"status":"abstain","value":null}'))
        for bad in ('x', '```json\n%s\n```' % GOOD, GOOD + GOOD, '[1]', None,
                    '{"status":"answer","value":"x","why":""}',
                    '{"status":"answer","value":""}', '{"status":"abstain","value":"x"}',
                    '{"status":"answer","status":"answer","value":"x"}',
                    '{"tool":"search","query":"x"}'):
            self.assertIsNone(parse_answer(bad), bad)

    def test_script_validation(self):
        for bad in ([], {}, [{}], [{'text': 1}], [{'error': 'x'}],
                    [{'text': 'a', 'refusal': 'b'}]):
            with self.assertRaises(ValueError):
                validate_script(bad)


class BrokerTests(unittest.TestCase):
    def test_filesystem_and_environment_are_restricted(self):
        with tempfile.TemporaryDirectory() as home:
            private = Path(home) / 'secret'
            private.write_text('x')
            targets = [private, home, ROOT / 'ivik/evaluation/strict.py',
                       ROOT / 'ivik/validation', '/etc/hosts']
            with mock.patch.dict(os.environ, {'IVIK_LLM_API_KEY': 'k', 'IVIK_HOME': home}):
                with Broker() as broker:
                    self.assertNotEqual(broker.process.pid, os.getpid())
                    reply = broker.probe(targets)
        self.assertEqual(reply['readable'], [False, False, False, False, True])
        self.assertNotIn('IVIK_HOME', reply['environment_keys'])
        self.assertNotIn('IVIK_LLM_API_KEY', reply['environment_keys'])

    def test_fails_closed(self):
        with self.assertRaises(BrokerError):
            Broker(forbidden=['/etc/private'])
        with self.assertRaises(BrokerError):
            Broker(provider='nonesuch')


class RunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def run_cli(self, *args, script=None, home='home'):
        if script is not None:
            path = self.root / 'script.json'
            path.write_text(json.dumps(script))
            args += ('--mock-script', str(path))
        return subprocess.run(
            [sys.executable, 'ivik.py', 'run-frontier', '--seed', '1', *args], cwd=ROOT,
            env=dict(os.environ, IVIK_HOME=str(self.root / home)),
            capture_output=True, text=True, timeout=60)

    def artifacts(self, home='home'):
        run = self.root / home / 'frontier/fr-0001'
        read = lambda n: [json.loads(x) for x in (run / n).read_text().splitlines()]
        return (json.loads((run / 'result.json').read_text()),
                read('responses.jsonl'), read('records.jsonl'))

    def test_failures_are_counted_and_kept(self):
        script = [{'text': GOOD}, {'text': 'prose'}, {'text': '```%s```' % GOOD},
                  {'text': '{"status":"answer","value":"x","a":1}'}, {'refusal': 'no'},
                  {'error': 'timeout'}, {'error': 'provider_error'}]
        done = self.run_cli('--candidates', 'llm-none', script=script)
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        counts = result['candidates'][0]['outcomes']
        self.assertEqual(len(records), len(responses))
        self.assertEqual(sum(counts.values()), len(records))
        for outcome in ('ok', 'malformed', 'refusal', 'timeout', 'provider_error'):
            self.assertGreater(counts[outcome], 0)
        self.assertFalse(any(r['correct'] for r in records if r['outcome'] != 'ok'))
        self.assertIn('failures=%d' % (len(records) - counts['ok']), done.stdout)
        self.assertIn('cost_usd=n/a', done.stdout)

    def test_requests_do_not_leak_and_are_equal_across_candidates(self):
        done = self.run_cli('--input-price-per-mtok', '2', '--output-price-per-mtok', '4',
                            '--temperature', '0.5', '--model', 'm-x', '--trials', '2')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        run = self.root / 'home/frontier/fr-0001'
        documents = [p.read_text() for p in (run / 'worlds/1/corpus').glob('*.md')]
        settings = {(r['request']['system'], r['request']['model'],
                     r['request']['temperature'], r['request']['max_output_tokens'])
                    for r in responses}
        self.assertEqual(len(settings), 1)
        self.assertEqual({r['trial'] for r in records}, {1, 2})
        by_id = {r['question_id']: r for r in records}
        for line in responses:
            question = by_id[line['question_id']]
            content = line['request']['messages'][0]['content']
            for document in documents:
                year = int(document.split('Year: ')[1].split('\n')[0])
                expected = line['candidate'] == 'llm-corpus' and year <= question['as_of']
                self.assertEqual(document in content, expected)
            if line['candidate'] == 'llm-none':
                self.assertEqual(content, 'As of year: %d\nQuestion: %s'
                                 % (question['as_of'], question['question']))
            text = json.dumps(line['request'])
            for word in ('unanswerable', 'multihop', 'paraphrase', 'supporting',
                         'private', 'seed'):
                self.assertNotIn(word, text)
            self.assertAlmostEqual(
                line['cost_usd'], (line['input_tokens'] * 2 + line['output_tokens'] * 4) / 1e6)

    def test_context_limit_makes_no_call(self):
        # AC12 made all four candidates the default, so the two-candidate
        # comparison this test makes is now stated explicitly.
        done = self.run_cli('--candidates', 'llm-none,llm-corpus',
                            '--max-context-chars', '10')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        self.assertEqual({r['candidate'] for r in responses}, {'llm-none'})
        corpus = result['candidates'][1]
        self.assertEqual(corpus['calls'], 0)
        self.assertEqual(corpus['outcomes']['context_exceeded'], len(responses))

    def test_option_errors(self):
        for args, message in (
                (('--candidates', 'x'), 'unknown candidate: x'),
                (('--candidates', 'llm-none,llm-none'), 'candidate names must be unique'),
                (('--trials', '0'), '--trials must be at least 1')):
            done = self.run_cli(*args)
            self.assertEqual((done.returncode, done.stderr), (2, 'error: %s\n' % message))
        done = self.run_cli(script=[])
        self.assertEqual((done.returncode, done.stderr), (2, 'error: invalid mock script\n'))
        self.assertFalse((self.root / 'home').exists())


if __name__ == '__main__':
    unittest.main()
