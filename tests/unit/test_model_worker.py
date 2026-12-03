"""Model-backed workers inside the OS boundary.

The setup tests always run: they check what a model-backed worker is granted
(read access to /dev/urandom, which torch opens at import, a 16 GiB
address-space cap, which qwen3-0.6b needs in fp32, and a 1800 s CPU-time cap,
since qwen3-0.6b spends about 150 CPU-seconds on one world) and that ordinary workers
get neither. The end-to-end tests run only where torch imports in this
interpreter and the model's verified artifacts are in IVIK_MODEL_DIR; they
run each neural retriever through search-corpus in the real sandbox.
"""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ivik.retrieval import registry
from ivik.runner import process

ROOT = Path(__file__).resolve().parents[2]


class RecordingProcess(process.CandidateProcess):
    """A worker that keeps the setup message it was sent."""

    def _send(self, message):
        if not hasattr(self, 'setup_message'):
            self.setup_message = message
        super()._send(message)


class ModelWorkerSetupTests(unittest.TestCase):
    def setup_for(self, name):
        worker = RecordingProcess(name)
        self.addCleanup(worker.close)
        return worker.setup_message

    def test_model_worker_reads_urandom_and_has_16_gib_cap(self):
        with tempfile.TemporaryDirectory() as models:
            old = os.environ.get('IVIK_MODEL_DIR')
            os.environ['IVIK_MODEL_DIR'] = models
            try:
                setup = self.setup_for('dense-minilm')
            finally:
                if old is None:
                    os.environ.pop('IVIK_MODEL_DIR')
                else:
                    os.environ['IVIK_MODEL_DIR'] = old
        self.assertIn('/dev/urandom', setup['read_paths'])
        self.assertIn(models, setup['read_paths'])
        self.assertEqual(setup['address_space_mb'], 16384)
        self.assertEqual(setup['cpu_seconds'], 1800)
        self.assertEqual(setup['model_dir'], models)

    def test_ordinary_worker_gets_no_model_grants(self):
        for name in ('sqlite-bm25', 'dense-hash'):
            setup = self.setup_for(name)
            self.assertNotIn('/dev/urandom', setup['read_paths'], name)
            self.assertEqual(setup['address_space_mb'], 512, name)
            self.assertEqual(setup['cpu_seconds'], 120, name)
            self.assertIsNone(setup['model_dir'], name)
            self.assertEqual(setup['dep_paths'], [], name)


def _model_ready(key):
    if importlib.util.find_spec('torch') is None or not os.environ.get('IVIK_MODEL_DIR'):
        return False
    return registry.verify_model_artifacts(key) is None


CORPUS = {'a.md': '# Fleet\nYear: 1\n\nZorvath commands the fleet.\n'
                  'The fleet sails north.\nOrin Vale rules Tarsis.\n',
          'b.md': '# Moon\nYear: 1\n\nKestrel Reach is a moon of Tarsis.\nThe moon is cold.\n',
          'c.md': '# Later\nYear: 9\n\nOrin Vale abdicated the throne of Tarsis.\n'}


class ModelWorkerSearchTests(unittest.TestCase):
    def search(self, retriever, corpus):
        argv = [sys.executable, 'ivik.py', 'search-corpus', '--corpus', corpus,
                '--retriever', retriever, '--query', 'who rules Tarsis',
                '--as-of', '5', '--depth', '3']
        env = dict(os.environ, IVIK_EMBED_DEVICE='cpu')
        return subprocess.run(argv, cwd=ROOT, env=env, capture_output=True,
                              text=True, timeout=600)

    def check(self, key):
        if not _model_ready(key):
            self.skipTest('torch or verified %s artifacts unavailable' % key)
        with tempfile.TemporaryDirectory() as corpus:
            for name, text in CORPUS.items():
                Path(corpus, name).write_text(text, encoding='utf-8')
            for retriever in ('dense-' + key, 'hybrid-' + key):
                first = self.search(retriever, corpus)
                self.assertEqual(first.returncode, 0, first.stderr)
                lines = first.stdout.splitlines()
                self.assertEqual(lines[0], 'SEARCH %s hits=3' % retriever)
                self.assertTrue(lines[1].startswith('HIT 1 a.md:6 '), lines[1])
                self.assertNotIn('c.md', first.stdout)  # Year 9 > as_of 5
                again = self.search(retriever, corpus)
                self.assertEqual(again.stdout, first.stdout)  # deterministic

    def test_minilm(self):
        self.check('minilm')

    def test_bge_small(self):
        self.check('bge-small')

    def test_qwen3(self):
        self.check('qwen3-0.6b')

    def test_qwen3_full_world_fits_worker_limits(self):
        # A whole V3 world (about 190 lines plus 29 queries) costs qwen3-0.6b
        # roughly 150 CPU-seconds across threads: more than the 120 s cap of
        # ordinary workers, which once killed it silently.
        if not _model_ready('qwen3-0.6b'):
            self.skipTest('torch or verified qwen3-0.6b artifacts unavailable')
        with tempfile.TemporaryDirectory() as home:
            done = subprocess.run(
                [sys.executable, 'ivik.py', 'run-retrieval', '--seeds', '1',
                 '--candidates', 'dense-qwen3-0.6b', '--depths', '8',
                 '--token-budgets', '64'],
                cwd=ROOT, env=dict(os.environ, IVIK_HOME=home, IVIK_EMBED_DEVICE='cpu'),
                capture_output=True, text=True, timeout=900)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn('COST dense-qwen3-0.6b ingest_ms=', done.stdout)


if __name__ == '__main__':
    unittest.main()
