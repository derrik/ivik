"""T4: llm-<explorer> frontier candidates (one-shot only) and iterative rejection."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ivik.retrieval import registry as retrieval_registry
from ivik.runner import frontier

ROOT = Path(__file__).resolve().parents[2]


class FrontierExplorerCandidatesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.env = dict(os.environ, IVIK_HOME=str(self.root / 'home'),
                        IVIK_MODEL_DIR=str(self.root / 'models'))
        for key in ('IVIK_LLM_API_KEY', 'IVIK_LLM_MODEL', 'IVIK_LLM_URL'):
            self.env.pop(key, None)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, 'ivik.py', *map(str, args)], cwd=ROOT, env=self.env,
            capture_output=True, text=True, timeout=300)

    def test_workers_include_every_explorer(self):
        for name in retrieval_registry.EXPLORER_NAMES:
            self.assertEqual(frontier.RETRIEVAL_WORKERS['llm-' + name], name)
            self.assertIn(name, frontier.DEPTH_WORKERS)
        self.assertNotIn('sqlite-fts', frontier.DEPTH_WORKERS)
        self.assertEqual(frontier.RETRIEVAL_WORKERS['llm-grep'], 'grep')

    def test_defaults_unchanged(self):
        self.assertEqual(
            frontier.DEFAULT_CANDIDATES,
            {'one-shot': 'llm-none,llm-corpus,llm-grep,llm-sqlite-fts',
             'iterative': 'llm-grep,llm-sqlite-fts'})

    def test_parse_candidates_rejects_explorers_only_when_iterative(self):
        names = frontier.parse_candidates('llm-graph-h2,llm-gated-hash', 'one-shot')
        self.assertEqual(names, ['llm-graph-h2', 'llm-gated-hash'])
        with self.assertRaises(frontier.FrontierError) as caught:
            frontier.parse_candidates('llm-adjacency-h2', 'iterative')
        self.assertEqual(str(caught.exception),
                         'exploration candidates support only one-shot mode: '
                         'llm-adjacency-h2')
        self.assertEqual(frontier.parse_candidates('llm-sqlite-fts', 'iterative'),
                         ['llm-sqlite-fts'])

    def test_run_frontier_one_shot_with_explorer_candidates(self):
        result = self.cli('run-frontier', '--seed', 1, '--provider', 'mock',
                          '--candidates', 'llm-graph-h2,llm-gated-hash')
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertTrue(any(line.startswith('CANDIDATE llm-graph-h2 mode=one-shot ')
                            for line in lines), lines)
        self.assertTrue(any(line.startswith('CANDIDATE llm-gated-hash mode=one-shot ')
                            for line in lines), lines)

    def test_run_frontier_iterative_rejection_records_no_run(self):
        result = self.cli('run-frontier', '--seed', 1, '--retrieval-mode', 'iterative',
                          '--candidates', 'llm-adjacency-h2')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr,
                         'error: exploration candidates support only one-shot mode: '
                         'llm-adjacency-h2\n')
        self.assertFalse((self.root / 'home' / 'frontier').exists())

    def test_freeze_frontier_accepts_and_rejects_like_run(self):
        out = self.root / 'frontier.json'
        result = self.cli('freeze-frontier', '--out', out,
                          '--candidates', 'llm-hybrid-graph-hash-h4')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ['FROZEN %s' % hashlib.sha256(out.read_bytes()).hexdigest()])
        other = self.root / 'other.json'
        result = self.cli('freeze-frontier', '--out', other,
                          '--retrieval-mode', 'iterative',
                          '--candidates', 'llm-grep,llm-explore-hash-h2')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr,
                         'error: exploration candidates support only one-shot mode: '
                         'llm-explore-hash-h2\n')
        self.assertFalse(other.exists())


if __name__ == '__main__':
    unittest.main()
