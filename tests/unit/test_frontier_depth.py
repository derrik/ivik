"""T4: llm-<retriever> frontier candidates, --retrieval-depth and --search-description."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SEARCH = '{"tool":"search","query":"%s"}'
ANSWER = '{"status":"answer","value":"Vreilia"}'


class FrontierDepthTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.models = self.root / 'models'
        self.models.mkdir()

    def run_cli(self, *args, script=None, home='home'):
        argv = [sys.executable, 'ivik.py', *map(str, args)]
        if script is not None:
            path = self.root / 'script.json'
            path.write_text(json.dumps(script))
            argv += ['--mock-script', str(path)]
        return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                              timeout=300,
                              env=dict(os.environ, IVIK_HOME=str(self.root / home),
                                       IVIK_MODEL_DIR=str(self.models)))

    def artifacts(self, home='home'):
        run = self.root / home / 'frontier/fr-0001'
        read = lambda name: [json.loads(x) for x in (run / name).read_text().splitlines()]
        return (json.loads((run / 'result.json').read_text()),
                read('responses.jsonl'), read('records.jsonl'))

    def test_ac19_new_candidates_honour_retrieval_depth(self):
        done = self.run_cli('run-frontier', '--seed', 1, '--candidates',
                            'llm-sqlite-bm25,llm-hybrid-hash', '--retrieval-depth', 3)
        self.assertEqual(done.returncode, 0, done.stderr)
        for prefix in ('CANDIDATE', 'OUTCOMES', 'USAGE'):
            for name in ('llm-sqlite-bm25', 'llm-hybrid-hash'):
                self.assertTrue(any(line.startswith('%s %s ' % (prefix, name))
                                    for line in done.stdout.splitlines()),
                                '%s %s line missing' % (prefix, name))
        result, _responses, records = self.artifacts()
        chosen = [r for r in records
                  if r['candidate'] in ('llm-sqlite-bm25', 'llm-hybrid-hash')]
        self.assertTrue(chosen)
        for record in chosen:
            self.assertLessEqual(len(record['evidence']), 3)
        self.assertEqual(result['config']['retrieval_depth'], 3)
        self.assertEqual(result['config']['search_description'], 'literal')

    def test_ac19_retrieval_depth_zero_is_rejected(self):
        done = self.run_cli('run-frontier', '--seed', 1, '--retrieval-depth', '0')
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr,
                         'error: --retrieval-depth must be at least 1\n')

    def test_ac20_iterative_new_retriever_and_error_message(self):
        done = self.run_cli('run-frontier', '--seed', 1, '--retrieval-mode', 'iterative',
                            '--candidates', 'llm-dense-hash',
                            script=[{'text': SEARCH % 'fleet'}, {'text': ANSWER}])
        self.assertEqual(done.returncode, 0, done.stderr)
        usage = [line for line in done.stdout.splitlines()
                 if line.startswith('USAGE llm-dense-hash ')]
        self.assertEqual(len(usage), 1, done.stdout)
        fields = dict(p.split('=') for p in usage[0].split()[2:])
        self.assertGreaterEqual(int(fields['tool_calls']), 1)
        # Without --search-description no request mentions the semantics.
        _result, responses, _records = self.artifacts()
        for call in responses:
            for message in call['request']['messages']:
                self.assertNotIn('Search semantics:', message['content'])

    def test_ac20_iterative_rejects_non_retrieval_candidates(self):
        for candidates in ('llm-none', 'llm-corpus', 'llm-none,llm-grep'):
            done = self.run_cli('run-frontier', '--seed', 1, '--retrieval-mode',
                                'iterative', '--candidates', candidates)
            self.assertEqual(done.returncode, 2)
            self.assertEqual(done.stderr,
                             'error: iterative mode supports only retrieval candidates\n')
        self.assertFalse((self.root / 'home').exists())

    def test_ac21_accurate_search_descriptions(self):
        fts = ('Search semantics: each search returns every line containing the '
               'query words as one contiguous phrase, in that order (case and '
               'punctuation ignored); prefer a single name or short phrase.')
        bm25 = ('Search semantics: each search ranks lines by BM25 keyword '
                'relevance to any query word and returns at most 5 lines.')
        for candidates, extra, expected in (
                ('llm-sqlite-fts', [], fts),
                ('llm-sqlite-bm25', ['--retrieval-depth', '5'], bm25)):
            home = 'home-%s' % candidates.replace('.', '-')
            done = self.run_cli('run-frontier', '--seed', 1, '--retrieval-mode',
                                'iterative', '--search-description', 'accurate',
                                '--candidates', candidates, *extra, home=home)
            self.assertEqual(done.returncode, 0, done.stderr)
            _result, responses, _records = self.artifacts(home=home)
            first = sorted((c for c in responses if c['call'] == 1),
                           key=lambda c: (c['question_id'],))[0]
            contents = [m['content'] for m in first['request']['messages']]
            self.assertTrue(any(expected in content for content in contents),
                            '%s paragraph missing' % candidates)
            offer = contents[0]
            self.assertIn(expected, offer)
            self.assertLess(offer.index('reply with the answer object'),
                            offer.index(expected))  # after the offer paragraph
            self.assertLess(offer.index(expected), offer.index('As of year:'))

    def test_ac22_freeze_records_depth_and_description(self):
        config = self.root / 'frontier.json'
        done = self.run_cli('freeze-frontier', '--out', config, '--candidates',
                            'llm-sqlite-bm25', '--retrieval-depth', 5,
                            '--search-description', 'accurate')
        self.assertEqual(done.returncode, 0, done.stderr)
        digest = hashlib.sha256(config.read_bytes()).hexdigest()
        self.assertEqual(done.stdout.splitlines(), ['FROZEN %s' % digest])
        frozen = json.loads(config.read_text())
        self.assertEqual(frozen['settings']['retrieval_depth'], 5)
        self.assertEqual(frozen['settings']['search_description'], 'accurate')
        done = self.run_cli('run-frontier', '--config', str(config), '--seed', 1,
                            home='frozen')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, _responses, _records = self.artifacts(home='frozen')
        self.assertEqual(result['config']['retrieval_depth'], 5)
        self.assertEqual(result['config']['search_description'], 'accurate')

    def test_unavailable_candidate_errors_before_any_call(self):
        done = self.run_cli('run-frontier', '--seed', 1,
                            '--candidates', 'llm-dense-minilm')
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr, 'error: candidate unavailable: '
                                      'llm-dense-minilm: model artifacts missing: minilm\n')
        self.assertFalse((self.root / 'home' / 'frontier').exists())

    def test_historical_frozen_configs_default_to_depth_8_literal(self):
        # A config frozen before T4 has no retrieval_depth/search_description;
        # run-frontier --config still works and records the documented defaults.
        config = self.root / 'old.json'
        self.run_cli('freeze-frontier', '--out', config, '--candidates', 'llm-grep')
        payload = json.loads(config.read_text())
        payload['settings'].pop('retrieval_depth')
        payload['settings'].pop('search_description')
        config.write_text(json.dumps(payload, sort_keys=True, indent=2) + '\n')
        # Re-freezing is impossible (hash of bytes not checked anyway); run it.
        done = self.run_cli('run-frontier', '--config', str(config), '--seed', 1,
                            home='legacy')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, _responses, _records = self.artifacts(home='legacy')
        self.assertEqual(result['config']['retrieval_depth'], 8)
        self.assertEqual(result['config']['search_description'], 'literal')


if __name__ == '__main__':
    unittest.main()
