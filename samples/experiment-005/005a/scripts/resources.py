"""Experiment 005A resource measurement: peak RAM per retriever.

For each retriever, a fresh child interpreter (the interpreter running this
script) ingests one world's corpus and answers all of its questions at depth
16, in-process; the parent reads the child's peak resident set size from
os.wait4 (ru_maxrss, KiB on Linux). A child that only imports the candidate
registry gives the interpreter baseline. Everything runs on CPU
(IVIK_EMBED_DEVICE=cpu), so VRAM use is zero. Model storage is the byte size
of each model directory's files.

Usage: VENV/bin/python resources.py SEED SIZE OUT.json
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]

CHILD = r'''
import sys, time, json
sys.path.insert(0, %(root)r)
from ivik.candidates import CANDIDATES
if %(name)r:
    from ivik.runner.frontier import build_world
    world = build_world(%(seed)d, %(size)d, 4, 5)
    import os
    corpus = %(corpus)r
    c = CANDIDATES[%(name)r]()
    t = time.perf_counter(); c.ingest(corpus, {}); ingest = time.perf_counter() - t
    t = time.perf_counter()
    for q in world['questions']:
        if getattr(c, 'ranked', False):
            c.search(q['question'], q['as_of'], depth=16)
        else:
            c.search(q['question'], q['as_of'])
    query = (time.perf_counter() - t) / len(world['questions'])
    print(json.dumps({'ingest_s': ingest, 'mean_query_ms': query * 1000}))
'''


def run_child(name, seed, size, corpus):
    code = CHILD % {'root': str(ROOT), 'name': name, 'seed': seed, 'size': size,
                    'corpus': corpus}
    env = dict(os.environ, IVIK_EMBED_DEVICE='cpu')
    proc = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env, cwd=ROOT)
    out = proc.stdout.read().decode()
    err = proc.stderr.read().decode()
    _pid, status, usage = os.wait4(proc.pid, 0)
    if status != 0:
        raise RuntimeError('%s failed: %s' % (name, err[-500:]))
    result = json.loads(out.strip().splitlines()[-1]) if name else {}
    result['peak_rss_mib'] = usage.ru_maxrss / 1024.0
    return result


def main(seed, size, out):
    sys.path.insert(0, str(ROOT))
    from ivik.runner.frontier import build_world
    from ivik.retrieval.registry import RETRIEVER_NAMES, EXPLORERS
    names = list(RETRIEVER_NAMES) + [spec.name for spec in EXPLORERS]
    world = build_world(seed, size, 4, 5)
    corpus = tempfile.mkdtemp()
    for name, text in world['documents'].items():
        Path(corpus, name).write_text(text)
    lines = sum(1 for t in world['documents'].values() for l in t.splitlines()[3:] if l.strip())
    result = {'seed': seed, 'size': size, 'documents': len(world['documents']),
              'content_lines': lines, 'device': 'cpu', 'vram_mib': 0,
              'measured_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'baseline': run_child('', seed, size, corpus), 'retrievers': {}}
    for name in names:
        result['retrievers'][name] = run_child(name, seed, size, corpus)
        r = result['retrievers'][name]
        print('RESOURCE size=%d %-22s peak_rss=%.1f MiB ingest=%.3f s query=%.2f ms'
              % (size, name, r['peak_rss_mib'], r['ingest_s'], r['mean_query_ms']), flush=True)
    model_dir = Path(os.environ.get('IVIK_MODEL_DIR', ''))
    if model_dir.is_dir():
        result['model_storage_bytes'] = {
            d.name: sum(f.stat().st_size for f in d.rglob('*') if f.is_file())
            for d in sorted(model_dir.iterdir()) if d.is_dir()}
    Path(out).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
