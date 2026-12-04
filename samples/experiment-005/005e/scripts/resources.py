"""Experiment 005E resource measurement: peak RAM per candidate (offline).

For each candidate, a fresh child interpreter (the interpreter running this
script) builds one world, ingests its corpus and answers all of its
questions in-process, as run-retrieval's worker would: a pathfinder with one
search_multi per question over the given depths and token budgets, other
candidates with one search at the largest depth. The parent reads the
child's peak resident set size from os.wait4 (ru_maxrss, KiB on Linux). A
child that only builds the world gives the baseline. CPU only
(IVIK_EMBED_DEVICE=cpu), so no VRAM is used. Machine load is recorded before
and after.

Usage: VENV/bin/python resources.py SEED SIZE CANDIDATES OUT.json
       (CANDIDATES comma separated; IVIK_MODEL_DIR for neural ones)
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
DEPTHS = [1, 3, 5, 8, 16, 32]
BUDGETS = [32, 64, 128, 256, 512]

CHILD = r'''
import sys, time, json
sys.path.insert(0, %(root)r)
from ivik.candidates import CANDIDATES
from ivik.runner.frontier import build_world
world = build_world(%(seed)d, %(size)d, 4, 5)
name = %(name)r
if name:
    c = CANDIDATES[name]()
    t = time.perf_counter(); c.ingest(%(corpus)r, {}); ingest = time.perf_counter() - t
    t = time.perf_counter()
    for q in world['questions']:
        if '+' in name:
            c.search_multi(q['question'], q['as_of'], line_budgets=%(depths)r,
                           token_budgets=%(budgets)r)
        elif getattr(c, 'ranked', False):
            c.search(q['question'], q['as_of'], depth=%(top)d)
        else:
            c.search(q['question'], q['as_of'])
    query = (time.perf_counter() - t) / len(world['questions'])
    print(json.dumps({'ingest_s': ingest, 'mean_query_ms': query * 1000,
                      'storage_bytes': c.storage_bytes()}))
else:
    print(json.dumps({}))
'''


def measure(name, seed, size, corpus):
    code = CHILD % {'root': str(ROOT), 'name': name, 'seed': seed, 'size': size,
                    'corpus': corpus, 'depths': DEPTHS, 'budgets': BUDGETS,
                    'top': max(DEPTHS)}
    env = dict(os.environ, IVIK_EMBED_DEVICE='cpu')
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen([sys.executable, '-c', code], stdout=out, stderr=err,
                                env=env, cwd=ROOT)
        _pid, status, usage = os.wait4(proc.pid, 0)
        out.seek(0)
        err.seek(0)
        text, errors = out.read().decode(), err.read().decode()
    if status != 0:
        return {'error': errors[-800:]}
    result = json.loads(text.strip().splitlines()[-1])
    result['peak_rss_mib'] = usage.ru_maxrss / 1024.0
    return result


def main(seed, size, names, out):
    sys.path.insert(0, str(ROOT))
    from ivik.runner.frontier import build_world
    world = build_world(seed, size, 4, 5)
    corpus = tempfile.mkdtemp(prefix='005e-res-')
    for doc, text in world['documents'].items():
        Path(corpus, doc).write_text(text)
    result = {'seed': seed, 'size': size, 'documents': len(world['documents']),
              'questions': len(world['questions']), 'device': 'cpu', 'vram_mib': 0,
              'depths': DEPTHS, 'token_budgets': BUDGETS,
              'load_before': os.getloadavg(),
              'measured_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'baseline': measure('', seed, size, corpus), 'candidates': {}}
    for name in names:
        r = measure(name, seed, size, corpus)
        result['candidates'][name] = r
        if 'error' in r:
            print('RESOURCE size=%d %-34s ERROR %s' % (size, name, r['error'][-200:]), flush=True)
        else:
            print('RESOURCE size=%d %-34s peak_rss=%.1f MiB ingest=%.3f s query=%.2f ms storage=%d'
                  % (size, name, r['peak_rss_mib'], r['ingest_s'], r['mean_query_ms'],
                     r['storage_bytes']), flush=True)
    result['load_after'] = os.getloadavg()
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(','), sys.argv[4])
