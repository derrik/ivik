"""Experiment 005E.3 lifecycle tables from summary.json (offline).

Adapted from 005B's tables.py: the retriever list is read from
retrievers.txt next to the run directory instead of a fixed 005B list, and
the @all table covers pathfinders (whose names start with a hop-explorer
pool). For adaptive pathfinders @all is not an unlimited-pool measure: they
stop early.

Prints, for representative retrievers, path recall@16 (and, for hop
explorers, unlimited) of each scenario probe at the step that tests it,
pooled over worlds; plus historical-probe preservation over all steps.

Usage: tables.py RUN_DIR RETRIEVERS_TXT > tables.txt
"""
import json
from pathlib import Path
import sys

CELLS = (  # (column label, probe label prefix, step)
    ('move1 y1=B', 'repeat/residence-y1', 'move-1'),
    ('move2 y2=A', 'repeat/residence-y2', 'move-2'),
    ('del2 y2=B', 'repeat/residence-y2', 'delete-move-2'),
    ('del1 y1=A', 'repeat/residence-y1', 'delete-move-1'),
    ('move1 sys', 'repeat/system-y2', 'move-1'),
    ('move2 sys', 'repeat/system-y2', 'move-2'),
    ('2src E', 'sources/residence-y1', 'sources-add'),
    ('drop1 E', 'sources/residence-y1', 'sources-drop-1'),
    ('drop2 A2', 'sources/residence-y1', 'sources-drop-2'),
    ('alias res', 'alias/residence', 'alias'),
    ('alias fac', 'alias/faction', 'alias'),
    ('new res', 'new/residence-y3', 'new-entity'),
    ('new fac', 'new/faction-y3', 'new-entity'),
    ('hub sys pre', 'hub/system', 'contradiction'),
    ('hub sys post', 'hub/system', 'hub-delete'),
    ('hub fac pre', 'hub/faction', 'contradiction'),
    ('hub fac post', 'hub/faction', 'hub-delete'),
)
HISTORICAL = ('repeat/residence-hist', 'sources/residence-hist', 'conflict/residence-hist')


def cell(matrix, prefix, step, key):
    vals = [(v[key], v['available']) for k, v in matrix.items()
            if k.split('|')[1] == step and k.split('|')[0].startswith(prefix)]
    vals = [(x, a) for x, a in vals if x is not None]
    if not vals:
        return None
    total = sum(a for _, a in vals)
    return sum(x * a for x, a in vals) / total if total else None


def main(run_dir, retrievers):
    s = json.loads((Path(run_dir) / 'summary.json').read_text())
    names = [n for n in Path(retrievers).read_text().strip().split(',') if n in s]
    f = lambda v: '  -  ' if v is None else '%.2f' % v  # noqa: E731
    for key in ('path@16', 'path@all'):
        print('## Scenario path recall (%s), pooled over worlds' % key)
        print('%-22s ' % 'retriever' + ' '.join('%-12s' % c[0] for c in CELLS))
        for n in names:
            if key == 'path@all' and not n.startswith(('graph', 'adjacency', 'explore', 'hybrid-graph')):
                continue
            print('%-22s ' % n + ' '.join('%-12s' % f(cell(s[n]['matrix'], p, st, key)) for _, p, st in CELLS))
        print()
    print('## Historical probes (all steps) and contradiction visibility')
    print('%-22s %8s %8s %10s %10s %8s %8s' % ('retriever', 'hist@16', 'hist@all', 'conflict@8',
                                               'conflict@16', 'stale16', 'urSame'))
    for n in names:
        m = s[n]['matrix']
        hist = [v['path@16'] for k, v in m.items() if k.split('|')[0] in HISTORICAL and v['path@16'] is not None]
        hist_all = [v['path@all'] for k, v in m.items() if k.split('|')[0] in HISTORICAL and v['path@all'] is not None]
        c = s[n]['contradiction_visible']
        print('%-22s %8s %8s %10s %10s %8s %8s' % (
            n, f(sum(hist) / len(hist) if hist else None),
            f(sum(hist_all) / len(hist_all) if hist_all else None), f(c.get('8')), f(c.get('16')),
            f(s[n]['changed']['stale@16']), f(s[n]['unrelated']['same_as_base'])))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
