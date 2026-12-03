"""Retrieval candidates (llm-grep, llm-sqlite-fts) in one-shot and iterative mode."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from ivik.llm.parsing import parse_answer, parse_search_request
from ivik.llm.prompt import retrieved_message, search_offer_message
from ivik.runner.frontier import PermittedLines, evidence_lines

ROOT = Path(__file__).resolve().parents[2]
SEARCH = '{"tool":"search","query":"%s"}'
ANSWER = '{"status":"answer","value":"Vreilia"}'


class RetrievalRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def run_cli(self, *args, script=None, home='home'):
        argv = [sys.executable, 'ivik.py', 'run-frontier', '--seed', '1', *args]
        if script is not None:
            path = self.root / 'script.json'
            path.write_text(json.dumps(script))
            argv += ('--mock-script', str(path))
        return subprocess.run(argv, cwd=ROOT,
                              env=dict(os.environ, IVIK_HOME=str(self.root / home)),
                              capture_output=True, text=True, timeout=300)

    def artifacts(self, home='home'):
        run = self.root / home / 'frontier/fr-0001'
        read = lambda name: [json.loads(x) for x in (run / name).read_text().splitlines()]
        return (json.loads((run / 'result.json').read_text()),
                read('responses.jsonl'), read('records.jsonl'))

    def corpus_lines(self, home='home'):
        """{document: {line number: text}} and {document: declared year}."""
        run = self.root / home / 'frontier/fr-0001/worlds/1/corpus'
        lines, years = {}, {}
        for path in sorted(run.glob('*.md')):
            text = path.read_text().splitlines()
            lines[path.name] = {n: line for n, line in enumerate(text, 1)}
            years[path.name] = int(re.search(r'^Year: (\d+)$', '\n'.join(text), re.M)[1])
        return lines, years

    def test_default_candidates_are_four_with_one_shot_retrieval(self):
        done = self.run_cli()
        self.assertEqual(done.returncode, 0, done.stderr)
        names = [line.split()[1] for line in done.stdout.splitlines()
                 if line.startswith('CANDIDATE ')]
        self.assertEqual(names, ['llm-none', 'llm-corpus', 'llm-grep', 'llm-sqlite-fts'])
        modes = {line.split()[1]: line.split()[2] for line in done.stdout.splitlines()
                 if line.startswith('CANDIDATE ')}
        self.assertEqual(modes['llm-grep'], 'mode=one-shot')
        self.assertEqual(modes['llm-sqlite-fts'], 'mode=one-shot')
        for line in done.stdout.splitlines():
            if line.startswith('CANDIDATE ') and line.split()[1] in ('llm-grep', 'llm-sqlite-fts'):
                fields = dict(p.split('=') for p in line.split()[3:])
                for metric in ('evidence_recall', 'evidence_precision', 'path_recall'):
                    self.assertNotEqual(fields[metric], 'n/a', line)
                    float(fields[metric])
            if line.startswith('CANDIDATE ') and line.split()[1] in ('llm-none', 'llm-corpus'):
                fields = dict(p.split('=') for p in line.split()[3:])
                for metric in ('evidence_recall', 'evidence_precision', 'path_recall'):
                    self.assertEqual(fields[metric], 'n/a', line)

    def test_one_shot_evidence_is_validated_cited_and_separate(self):
        done = self.run_cli('--candidates', 'llm-grep,llm-sqlite-fts')
        self.assertEqual(done.returncode, 0, done.stderr)
        result, responses, records = self.artifacts()
        lines, years = self.corpus_lines()
        self.assertEqual({r['mode'] for r in records}, {'one-shot'})
        cited = 0
        for record in records:
            evidence = record['evidence']
            self.assertIsInstance(evidence, list)
            for ref in evidence:
                self.assertEqual(set(ref), {'document', 'line'})
                self.assertIn(ref['document'], lines)
                self.assertLessEqual(years[ref['document']], record['as_of'])
                self.assertIn(ref['line'], lines[ref['document']])
                cited += 1
            answer = record['answer']
            self.assertTrue(answer is None or set(answer) == {'status', 'value'})
            for call in (r for r in responses if r['question_id'] == record['question_id']
                         and r['candidate'] == record['candidate']):
                content = '\n'.join(m['content'] for m in call['request']['messages'])
                for ref in evidence:
                    self.assertIn(lines[ref['document']][ref['line']], content)
        self.assertGreater(cited, 0)
        self.assertGreater(sum(c['storage_bytes'] for c in result['candidates']), 0)
        for candidate in result['candidates']:
            for key in ('ingestion_seconds', 'avg_retrieval_latency_ms',
                        'avg_model_latency_ms', 'avg_end_to_end_latency_ms'):
                self.assertIsInstance(candidate[key], float)
            self.assertGreaterEqual(candidate['storage_bytes'], 0)
            if candidate['name'] in ('llm-grep', 'llm-sqlite-fts'):
                self.assertGreater(candidate['avg_retrieval_latency_ms'], 0.0)
                self.assertGreater(candidate['calls'], 0)

    def test_iterative_search_then_answer(self):
        done = self.run_cli('--retrieval-mode', 'iterative', '--candidates', 'llm-grep',
                            script=[{'text': SEARCH % 'Vreilia'}, {'text': ANSWER}])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('mode=iterative', done.stdout.splitlines()[0])
        result, responses, records = self.artifacts()
        lines, years = self.corpus_lines()
        self.assertEqual(result['retrieval_mode'], 'iterative')
        self.assertEqual(len(records), 29)
        self.assertEqual({r['mode'] for r in records}, {'iterative'})
        candidate = result['candidates'][0]
        self.assertEqual(candidate['tool_calls'], len(records))
        self.assertEqual(candidate['calls'], 2 * len(records))
        for record in records:
            mine = [r for r in responses if r['question_id'] == record['question_id']]
            self.assertEqual(len(mine), 2)
            self.assertEqual(record['tool_calls'], 1)
            first = '\n'.join(m['content'] for m in mine[0]['request']['messages'])
            second = '\n'.join(m['content'] for m in mine[1]['request']['messages'])
            self.assertNotIn('Documents:', first)
            for ref in record['evidence']:
                text = lines[ref['document']][ref['line']]
                self.assertLessEqual(years[ref['document']], record['as_of'])
                self.assertIn(text, second)
                self.assertNotIn(text, first)
            self.assertIn(mine[0]['response']['text'], second)

    def test_iterative_prompt_states_configured_search_budget(self):
        # Regression (Experiment 003): the offer once said "one text search"
        # while the runner allowed --max-tool-calls searches.
        script = [{'text': SEARCH % 'Vreilia'}, {'text': SEARCH % 'control'},
                  {'text': SEARCH % 'leader'}, {'text': ANSWER}]
        done = self.run_cli('--retrieval-mode', 'iterative', '--candidates', 'llm-sqlite-fts',
                            '--max-tool-calls', '3', script=script)
        self.assertEqual(done.returncode, 0, done.stderr)
        _result, responses, records = self.artifacts()
        for record in records:
            self.assertEqual(record['outcome'], 'ok')
            self.assertEqual(record['tool_calls'], 3)
            mine = sorted((r for r in responses if r['question_id'] == record['question_id']),
                          key=lambda r: r['call'])
            self.assertEqual(len(mine), 4)
            messages = mine[-1]['request']['messages']
            offer = messages[0]['content']
            self.assertIn('up to 3 text searches before answering', offer)
            self.assertNotIn('one text search', offer)
            results = [m['content'] for m in messages if m['role'] == 'user'][1:]
            self.assertEqual(len(results), 3)
            self.assertTrue(results[0].endswith('Searches remaining: 2.'))
            self.assertTrue(results[1].endswith('Searches remaining: 1.'))
            self.assertTrue(results[2].endswith(
                'No searches remain; reply with the answer object.'))

    def test_tool_limit_and_one_shot_malformed(self):
        always = [{'text': SEARCH % 'the'}]
        done = self.run_cli('--retrieval-mode', 'iterative', '--max-tool-calls', '1',
                            script=always)
        self.assertEqual(done.returncode, 0, done.stderr)
        _result, _responses, records = self.artifacts()
        self.assertTrue(records)
        for record in records:
            self.assertEqual(record['outcome'], 'tool_limit')
            self.assertEqual(record['tool_calls'], 1)
            self.assertFalse(record['correct'])
        done = self.run_cli('--max-tool-calls', '1', script=always, home='one-shot-home')
        self.assertEqual(done.returncode, 0, done.stderr)
        _result, _responses, records = self.artifacts(home='one-shot-home')
        for record in records:
            self.assertEqual(record['outcome'], 'malformed')
            self.assertEqual(record['tool_calls'], 0)
        self.assertEqual({r['mode'] for r in records},
                         {'closed-book', 'full-corpus', 'one-shot'})

    def test_iterative_rejects_other_candidates(self):
        for candidates in ('llm-none', 'llm-corpus', 'llm-none,llm-grep'):
            done = self.run_cli('--retrieval-mode', 'iterative', '--candidates', candidates)
            self.assertEqual(done.returncode, 2)
            # T4 (AC20): message generalised — every llm-<retriever> candidate
            # is now valid in iterative mode, not just grep/sqlite-fts.
            self.assertEqual(done.stderr,
                             'error: iterative mode supports only retrieval candidates\n')
        self.assertFalse((self.root / 'home').exists())

    def test_iterative_searches_are_filtered_by_as_of(self):
        done = self.run_cli('--retrieval-mode', 'iterative', '--candidates', 'llm-sqlite-fts',
                            script=[{'text': SEARCH % 'control'}, {'text': ANSWER}])
        self.assertEqual(done.returncode, 0, done.stderr)
        _result, responses, records = self.artifacts()
        lines, years = self.corpus_lines()
        for record in records:
            for ref in record['evidence']:
                self.assertLessEqual(years[ref['document']], record['as_of'])
                self.assertTrue(lines[ref['document']][ref['line']].strip())
        self.assertTrue(any(record['evidence'] for record in records))


class ProtocolTests(unittest.TestCase):
    DOCUMENTS = {'a.md': '# A\nYear: 5\n\nAlpha is led by Antea.\nSecond line.\n',
                 'b.md': '# B\nYear: 9\n\nLater fact.\n'}

    def test_search_offer_matches_budget(self):
        self.assertIn('up to 1 text search before', search_offer_message('Q?', 3, 1))
        self.assertIn('up to 3 text searches before', search_offer_message('Q?', 3, 3))
        self.assertTrue(search_offer_message('Q?', 3, 3).endswith(
            'As of year: 3\nQuestion: Q?'))
        self.assertEqual(retrieved_message([], 1),
                         'The search matched no lines.\n\nSearches remaining: 1.')
        self.assertEqual(retrieved_message([('a.md', 4, 'Alpha.')], 0),
                         'Lines:\na.md:4 Alpha.\n\n'
                         'No searches remain; reply with the answer object.')

    def test_search_request_parsing(self):
        self.assertEqual(parse_search_request(' {"tool":"search","query":"x y"} \n'),
                         {'tool': 'search', 'query': 'x y'})
        for bad in ('', '{"tool":"read","query":"x"}', '{"tool":"search"}',
                    '{"tool":"search","query":3}',
                    '{"tool":"search","query":"x","id":1}',
                    '{"status":"abstain","value":null}', 'prose',
                    '{"tool":"search","tool":"read","query":"x"}'):
            self.assertIsNone(parse_search_request(bad), bad)
        # A search request is never an answer.
        self.assertIsNone(parse_answer('{"tool":"search","query":"x"}'))

    def test_citations_are_filtered_by_year_and_line(self):
        permitted = PermittedLines(self.DOCUMENTS)
        refs = [{'document': 'a.md', 'line': 4}, {'document': 'a.md', 'line': 4},
                {'document': 'a.md', 'line': 2}, {'document': 'a.md', 'line': 1},
                {'document': 'b.md', 'line': 4}, {'document': 'a.md', 'line': 99},
                {'document': 'zz.md', 'line': 4}, {'document': 'a.md', 'line': '4'},
                {'document': 'a.md'}, 'nope']
        self.assertEqual(evidence_lines(refs, permitted, 8),
                         [('a.md', 4, 'Alpha is led by Antea.')])
        self.assertEqual(evidence_lines(refs, permitted, 9),
                         [('a.md', 4, 'Alpha is led by Antea.'),
                          ('b.md', 4, 'Later fact.')])


if __name__ == '__main__':
    unittest.main()
