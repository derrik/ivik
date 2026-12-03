"""Record the inference environment of the Experiment 004A neural extension.

Run with the interpreter that runs IVIK (the embeddings venv). Writes the
Python, torch/transformers versions, every installed package, the CPU, the
embedding device setting, the git revision and each model's manifest hash.
Usage: VENV/bin/python environment.py OUT.json
"""

import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ivik.retrieval.models import BY_KEY, model_status  # noqa: E402
from ivik.retrieval.registry import model_dir  # noqa: E402


def cpu_model():
    for line in Path('/proc/cpuinfo').read_text().splitlines():
        if line.startswith('model name'):
            return line.split(':', 1)[1].strip()
    return platform.processor()


def main(out):
    import torch
    import transformers
    models = {}
    for key, spec in BY_KEY.items():
        if spec.builtin:
            continue
        manifest = Path(model_dir()) / key / 'manifest.json'
        models[key] = {'repo': spec.repo, 'revision': spec.revision,
                       'status': model_status(key),
                       'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
                       'precision_cpu': spec.precision_cpu, 'pooling': spec.pooling,
                       'max_seq': spec.max_seq, 'query_prefix': spec.query_prefix}
    record = {
        'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'code_revision': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                        capture_output=True, text=True).stdout.strip(),
        'python': sys.version.split()[0], 'interpreter': 'embeddings venv on /usr/bin/python3.12',
        'torch': torch.__version__, 'transformers': transformers.__version__,
        'torch_cuda_available': torch.cuda.is_available(),
        'torch_threads': torch.get_num_threads(),
        'IVIK_EMBED_DEVICE': os.environ.get('IVIK_EMBED_DEVICE'),
        'model_dir': 'IVIK_MODEL_DIR (machine-local, outside the repository)',
        'cpu': cpu_model(), 'logical_cpus': os.cpu_count(),
        'platform': platform.platform(),
        'packages': sorted('%s==%s' % (d.metadata['Name'], d.version)
                           for d in importlib.metadata.distributions()),
        'models': models,
    }
    Path(out).write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print('ENVIRONMENT torch=%s transformers=%s device=%s cpu=%s'
          % (record['torch'], record['transformers'], record['IVIK_EMBED_DEVICE'],
             record['cpu']))


if __name__ == '__main__':
    main(sys.argv[1])
