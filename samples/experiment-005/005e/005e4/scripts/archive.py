"""Copy Experiment 005E.4's runs into the repository and write its manifests.

Copies each run listed in execution.jsonl (result.json, records.jsonl,
responses.jsonl, worlds/1/...) from IVIK_HOME/frontier/<run> to
EXPERIMENT_DIR/runs/<run>, writes dataset-manifest.json (per world: seed,
recorded hashes and sha256 of every archived dataset file) and
integrity-manifest.json (sha256 and size of every file in the experiment
directory except the manifest itself).

Usage: archive.py EXPERIMENT_DIR IVIK_HOME [--manifest-only]
"""

import hashlib
import json
from pathlib import Path
import shutil
import sys


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(experiment, home, manifest_only=False):
    experiment, home = Path(experiment).resolve(), Path(home).resolve()
    entries = [json.loads(line) for line in
               (experiment / 'execution.jsonl').read_text().splitlines() if line.strip()]
    if not manifest_only:
        datasets = []
        for entry in entries:
            if not entry.get('run_id'):
                continue
            source = home / 'frontier' / entry['run_id']
            target = experiment / 'runs' / entry['run_id']
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
            result = json.loads((target / 'result.json').read_text())
            world = target / 'worlds' / '1'
            datasets.append({
                'run_id': entry['run_id'], 'world': entry['world'], "config": entry["config"],
                'seed': result['worlds'][0]['seed'], 'recorded_hashes': result['worlds'][0]['hashes'],
                'files': {p.relative_to(world).as_posix(): sha256(p)
                          for p in sorted(world.rglob('*')) if p.is_file()}})
        (experiment / 'dataset-manifest.json').write_text(
            json.dumps({'dataset_role': 'development (explicit preregistered seeds)',
                        'runs': datasets}, indent=2) + '\n')
    files = {p.relative_to(experiment).as_posix(): {'sha256': sha256(p), 'bytes': p.stat().st_size}
             for p in sorted(experiment.rglob('*'))
             if p.is_file() and p.name != 'integrity-manifest.json' and '__pycache__' not in p.parts}
    (experiment / 'integrity-manifest.json').write_text(
        json.dumps({'algorithm': 'sha256', 'files': files}, indent=2, sort_keys=True) + '\n')
    print('ARCHIVED files=%d' % len(files))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], '--manifest-only' in sys.argv[3:])
