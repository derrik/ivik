"""T5: frozen configurations, fresh worlds, offline replay (AC22-AC25)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GOOD = '{"status":"answer","value":"x"}'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FrontierConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / 'home'

    def cli(self, *args, home=None):
        env = dict(os.environ, IVIK_HOME=str(home or self.home))
        for key in ('IVIK_LLM_API_KEY', 'IVIK_LLM_MODEL', 'IVIK_LLM_URL'):
            env.pop(key, None)
        return subprocess.run([sys.executable, 'ivik.py', *args], cwd=ROOT,
                              env=env, capture_output=True, text=True, timeout=120)

    def frontier(self, *args, home=None):
        result = self.cli('run-frontier', *args, home=home)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def freeze(self, *args, out=None):
        out = out or self.root / 'config.json'
        result = self.cli('freeze-frontier', '--out', str(out), *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return out, result.stdout.splitlines()

    def run_cli(self, *args):
        result = self.cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def read_result(self, run_id='fr-0001'):
        path = self.home / 'frontier' / run_id / 'result.json'
        return json.loads(path.read_text(encoding='utf-8'))

    # --- AC22 ------------------------------------------------------------

    def test_freeze_prints_hash_of_written_file(self):
        out, lines = self.freeze('--candidates', 'llm-none', '--trials', '2')
        self.assertEqual(lines, ['FROZEN %s' % sha256(out)])
        payload = json.loads(out.read_text())
        self.assertEqual(payload['settings']['trials'], 2)
        self.assertEqual(payload['settings']['candidates'], ['llm-none'])
        self.assertIsInstance(payload['system_prompt'], str)
        self.assertIn('runner/frontier.py', payload['source_hashes'])

    def test_fresh_worlds_use_frozen_settings_on_evaluation_worlds(self):
        out, _ = self.freeze('--candidates', 'llm-none', '--trials', '2')
        lines = self.frontier('--config', str(out), '--fresh-worlds', '2')
        self.assertIn('role=evaluation', lines[0])
        worlds = [line for line in lines if line.startswith('WORLD ')]
        self.assertEqual(len(worlds), 2)
        seeds = [int(line.split('seed=')[1].split()[0]) for line in worlds]
        self.assertEqual(len(set(seeds)), 2)
        self.assertTrue(any(line.startswith('CANDIDATE llm-none ')
                            and 'trials=2' in line for line in lines))
        self.assertFalse(any(line.startswith('CANDIDATE llm-corpus ')
                             for line in lines))
        result = self.read_result()
        self.assertEqual(result['dataset_role'], 'evaluation')
        self.assertEqual(result['config_sha256'], sha256(out))
        self.assertEqual(result['config']['trials'], 2)
        self.assertEqual([w['seed'] for w in result['worlds']], seeds)

    def test_config_with_seed_is_development(self):
        out, _ = self.freeze('--candidates', 'llm-none')
        lines = self.frontier('--config', str(out), '--seed', '3')
        self.assertIn('role=development', lines[0])
        self.assertIn('WORLD seed=3 ', '\n'.join(lines) + '\n')

    # --- AC23 ------------------------------------------------------------

    def test_settings_are_fixed_by_config(self):
        out, _ = self.freeze('--candidates', 'llm-none')
        for extra in (('--trials', '2'), ('--size', '6'), ('--provider', 'openai-chat'),
                      ('--retrieval-mode', 'iterative'), ('--temperature', '0.2')):
            result = self.cli('run-frontier', '--config', str(out), *extra,
                              '--seed', '1')
            self.assertEqual(result.returncode, 2, extra)
            self.assertEqual(result.stderr.strip(),
                             'error: settings are fixed by --config')

    def test_fresh_worlds_requires_config(self):
        result = self.cli('run-frontier', '--seed', '1', '--fresh-worlds', '2')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(),
                         'error: --fresh-worlds requires --config')

    def test_fresh_worlds_bounds(self):
        out, _ = self.freeze('--candidates', 'llm-none')
        for bad in ('0', '21'):
            result = self.cli('run-frontier', '--config', str(out),
                              '--fresh-worlds', bad)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr.strip(),
                             'error: --fresh-worlds must be 1..20')

    def test_altered_source_hashes_are_refused(self):
        out, _ = self.freeze('--candidates', 'llm-none')
        payload = json.loads(out.read_text())
        tampered = out.parent / 'tampered.json'
        key = sorted(payload['source_hashes'])[0]
        payload['source_hashes'][key] = '0' * 64
        tampered.write_text(json.dumps(payload))
        result = self.cli('run-frontier', '--config', str(tampered),
                          '--fresh-worlds', '1')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(),
                         'error: implementation changed since configuration was frozen')

    def test_invalid_config(self):
        bad = self.root / 'bad.json'
        bad.write_text('not json at all')
        result = self.cli('run-frontier', '--config', str(bad), '--seed', '1')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), 'error: invalid config')
        result = self.cli('run-frontier', '--config', str(self.root / 'missing.json'),
                          '--seed', '1')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), 'error: invalid config')

    def test_freeze_reports_the_same_option_errors(self):
        for bad in (('--candidates', 'nonsense'), ('--trials', '0'),
                    ('--candidates', 'llm-none,llm-none'),
                    ('--retrieval-mode', 'iterative', '--candidates', 'llm-none'),
                    ('--max-cost-usd', '1.0')):
            result = self.cli('freeze-frontier', '--out', str(self.root / 'x.json'),
                              *bad)
            self.assertEqual(result.returncode, 2, bad)
            self.assertTrue(result.stderr.startswith('error: '), result.stderr)

    # --- AC24 / AC25 ------------------------------------------------------

    def assert_replay_clean(self, run_id, original_lines):
        run = self.home / 'frontier' / run_id
        before = {p.name: sha256(p) for p in sorted(run.iterdir()) if p.is_file()}
        result = self.cli('replay-frontier', '--run', run_id)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], 'REPLAY %s' % run_id)
        self.assertEqual(lines[-1], 'MATCH yes')
        replayed = [line for line in lines
                    if line.split(' ', 1)[0] in ('CANDIDATE', 'OUTCOMES', 'USAGE')]
        self.assertEqual(replayed, original_lines)
        after = {p.name: sha256(p) for p in sorted(run.iterdir()) if p.is_file()}
        self.assertEqual(before, after)

    def test_replay_matches_plain_mock_run(self):
        lines = self.frontier('--seed', '1', '--candidates', 'llm-none,llm-corpus')
        original = [line for line in lines
                    if line.split(' ', 1)[0] in ('CANDIDATE', 'OUTCOMES', 'USAGE')]
        self.assert_replay_clean('fr-0001', original)

    def test_replay_matches_mixed_outcomes_and_retrieval(self):
        script = self.root / 'script.json'
        script.write_text(json.dumps([
            {'text': GOOD}, {'text': 'prose'}, {'refusal': 'no'},
            {'error': 'timeout'}, {'error': 'provider_error'},
            {'text': '{"tool":"search","query":"moon"}'},
        ]))
        for extra in (('--candidates', 'llm-none,llm-corpus,llm-grep,llm-sqlite-fts'),
                      ('--retrieval-mode', 'iterative'),
                      ('--candidates', 'llm-grep', '--max-tool-calls', '0'),
                      ('--max-calls', '2'),
                      ('--max-context-chars', '10')):
            lines = self.frontier('--seed', '5', '--mock-script', str(script), *extra)
            run_id = lines[0].split()[1]
            original = [line for line in lines
                        if line.split(' ', 1)[0] in ('CANDIDATE', 'OUTCOMES', 'USAGE')]
            self.assert_replay_clean(run_id, original)

    def test_replay_needs_no_key_and_ignores_live(self):
        lines = self.frontier('--seed', '1', '--candidates', 'llm-none')
        env_result = subprocess.run(
            [sys.executable, 'ivik.py', 'replay-frontier', '--run', 'fr-0001'],
            cwd=ROOT, env=dict(os.environ, IVIK_HOME=str(self.home),
                               IVIK_LLM_API_KEY=''),
            capture_output=True, text=True, timeout=120)
        self.assertEqual(env_result.returncode, 0, env_result.stderr)
        self.assertEqual(env_result.stdout.splitlines()[-1], 'MATCH yes')
        self.assertTrue(any(line.startswith('CANDIDATE llm-none ') for line in lines))

    def test_edited_responses_are_rejected(self):
        self.frontier('--seed', '1', '--candidates', 'llm-none')
        path = self.home / 'frontier/fr-0001/responses.jsonl'
        path.write_text(path.read_text() + '{"tampered": true}\n')
        result = self.cli('replay-frontier', '--run', 'fr-0001')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(),
                         'error: recorded artifacts do not match: responses.jsonl')

    def test_edited_records_are_rejected(self):
        self.frontier('--seed', '1', '--candidates', 'llm-none')
        path = self.home / 'frontier/fr-0001/records.jsonl'
        path.write_text(path.read_text().replace('"correct": false',
                                                 '"correct": true'))
        result = self.cli('replay-frontier', '--run', 'fr-0001')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(),
                         'error: recorded artifacts do not match: records.jsonl')

    def test_inconsistent_records_report_match_no(self):
        self.frontier('--seed', '1', '--candidates', 'llm-none')
        records = self.home / 'frontier/fr-0001/records.jsonl'
        lines = records.read_text().splitlines()
        row = json.loads(lines[0])
        self.assertFalse(row['correct'])
        row['correct'] = True
        lines[0] = json.dumps(row)
        records.write_text('\n'.join(lines) + '\n')
        result_path = self.home / 'frontier/fr-0001/result.json'
        result = json.loads(result_path.read_text())
        result['records_sha256'] = sha256(records)
        result_path.write_text(json.dumps(result, sort_keys=True) + '\n')
        replay = self.cli('replay-frontier', '--run', 'fr-0001')
        self.assertEqual(replay.returncode, 1)
        self.assertEqual(replay.stdout.splitlines()[-1], 'MATCH no')

    def test_unknown_run(self):
        self.frontier('--seed', '1', '--candidates', 'llm-none')
        for run_id in ('fr-9999', 'run-0001', 'nonsense'):
            result = self.cli('replay-frontier', '--run', run_id)
            self.assertEqual(result.returncode, 2, run_id)
            self.assertEqual(result.stderr.strip(), 'error: unknown run: %s' % run_id)

    def test_result_records_artifact_hashes(self):
        self.frontier('--seed', '1', '--candidates', 'llm-none')
        run = self.home / 'frontier/fr-0001'
        result = self.read_result()
        self.assertEqual(result['responses_sha256'], sha256(run / 'responses.jsonl'))
        self.assertEqual(result['records_sha256'], sha256(run / 'records.jsonl'))

    def test_mock_script_and_live_may_accompany_config(self):
        out, _ = self.freeze('--candidates', 'llm-none')
        script = self.root / 's.json'
        script.write_text(json.dumps([{'text': GOOD}]))
        lines = self.frontier('--config', str(out), '--seed', '1',
                              '--mock-script', str(script), '--live')
        self.assertTrue(any('outcomes' not in line and
                            line.startswith('OUTCOMES llm-none ok=')
                            for line in lines))


if __name__ == '__main__':
    unittest.main()
