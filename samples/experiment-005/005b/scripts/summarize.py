"""Summarize an Experiment 005B lifecycle run directory into summary.json.

Per retriever, pooled over worlds (each world-step-probe is one record);
per-world means are also kept so that world-level spread can be shown.

* changed: scenario probes whose evidence truth (answer path or availability)
  differs from the base step, answerable at that step: path recall at 8, 16
  and (hop explorers) unlimited, and the stale rate at 16;
* unchanged: scenario probes whose truth equals base (includes every
  historical probe), answerable: the same;
* by scenario probe and step: path@16 matrix (and @all for explorers);
* integrity: ghost and future lines (top 16 and, for explorers, unlimited);
  rebuild-identical rate; contradiction visible at 8 and 16;
* unrelated: path@8 and path@16 change vs base (mean over steps after base),
  share of ranked lists identical to base;
* cost: ingest, rebuild ingest (median), add and remove latency (median),
  search latency (median of step medians), storage at base and at the end.

Usage: summarize.py RUN_DIR
"""
import collections
import json
from pathlib import Path
import statistics
import sys


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def main(run_dir):
    run = Path(run_dir)
    records = collections.defaultdict(list)
    for path in sorted(run.glob('world-*/*.json')):
        if path.name == 'script.json':
            continue
        r = json.loads(path.read_text())
        records[r['retriever']].append(r)
    out = {}
    for name, recs in sorted(records.items()):
        changed, unchanged, unrelated = [], [], []
        matrix = collections.defaultdict(list)
        integrity = collections.Counter()
        conflict = collections.defaultdict(list)
        cost = collections.defaultdict(list)
        errors = [(r['seed'], r['error']) for r in recs if r['error']]
        per_world = {}
        for r in recs:
            if not r['steps']:
                continue
            base = r['steps'][0]['probes']
            cost['ingest_ms'].append(r.get('ingest_ms'))
            cost['storage_base'].append(r['steps'][0]['storage_bytes'])
            cost['storage_end'].append(r['steps'][-1]['storage_bytes'])
            world_changed = []
            for step in r['steps']:
                cost['rebuild_ingest_ms'].append(step['rebuild_ingest_ms'])
                cost['search_ms'].append(step['search_ms'])
                for op in step['operations']:
                    cost['%s_ms' % op['op']].append(op['ms'])
                for label, p in step['probes'].items():
                    integrity['probes'] += 1
                    integrity['ghost'] += p['ghost'] + p.get('ghost@all', 0)
                    integrity['future'] += p['future']
                    integrity['rebuild_identical'] += p['rebuild_identical']
                    if label.startswith('unrelated/'):
                        if step['step'] != 'base':
                            b = base[label]
                            unrelated.append({
                                'same': p['same_as_base'],
                                'd8': None if p['path@8'] is None else p['path@8'] - b['path@8'],
                                'd16': None if p['path@16'] is None else p['path@16'] - b['path@16']})
                        continue
                    if label.startswith('conflict/') and not p['available']:
                        conflict['8'].append(p.get('conflict_visible@8'))
                        conflict['16'].append(p.get('conflict_visible@16'))
                    matrix[(label, step['step'])].append(
                        (p['path@16'] if p['available'] else None, p.get('path@all') if p['available'] else None,
                         p['available']))
                    if not p['available']:
                        continue
                    b = base[label]
                    row = {k: p.get(k) for k in ('path@8', 'path@16', 'path@all', 'stale@16')}
                    if (b['available'], b['truth']) != (p['available'], p['truth']):
                        changed.append(row)
                        world_changed.append(row['path@16'])
                    else:
                        unchanged.append(row)
            per_world[str(r['seed'])] = {'changed_path@16': mean(world_changed)}

        def agg(rows):
            return {'n': len(rows), **{k: mean([float(x[k]) if x[k] is not None else None for x in rows])
                                       for k in ('path@8', 'path@16', 'path@all', 'stale@16')}}
        out[name] = {
            'worlds': len(recs), 'errors': errors,
            'changed': agg(changed), 'unchanged': agg(unchanged),
            'matrix': {'%s|%s' % key: {'path@16': mean([v[0] for v in vals]),
                                       'path@all': mean([v[1] for v in vals]),
                                       'available': sum(v[2] for v in vals), 'n': len(vals)}
                       for key, vals in sorted(matrix.items())},
            'integrity': dict(integrity, rebuild_identical_rate=integrity['rebuild_identical'] / max(1, integrity['probes'])),
            'contradiction_visible': {k: mean([float(x) for x in v if x is not None]) for k, v in conflict.items()},
            'unrelated': {'n': len(unrelated), 'same_as_base': mean([float(u['same']) for u in unrelated]),
                          'delta_path@8': mean([u['d8'] for u in unrelated]),
                          'delta_path@16': mean([u['d16'] for u in unrelated])},
            'cost': {k: median(v) for k, v in cost.items()},
            'per_world': per_world,
        }
    (run / 'summary.json').write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    print('%-22s %5s %7s %7s %7s %6s | %7s %7s | %6s %5s %6s | %6s %7s | %7s %7s %7s' % (
        'retriever', 'nchg', 'chg@8', 'chg@16', 'chg@all', 'stale', 'unc@16', 'unc@all',
        'ghost', 'fut', 'rebld', 'urSame', 'urD@8', 'add_ms', 'rm_ms', 'srch_ms'))
    f = lambda v, p=3: '-' if v is None else ('%.*f' % (p, v))  # noqa: E731
    for name, v in out.items():
        print('%-22s %5d %7s %7s %7s %6s | %7s %7s | %6d %5d %6s | %6s %7s | %7s %7s %7s' % (
            name, v['changed']['n'], f(v['changed']['path@8']), f(v['changed']['path@16']),
            f(v['changed']['path@all']), f(v['changed']['stale@16']), f(v['unchanged']['path@16']),
            f(v['unchanged']['path@all']), v['integrity']['ghost'], v['integrity']['future'],
            f(v['integrity']['rebuild_identical_rate']), f(v['unrelated']['same_as_base']),
            f(v['unrelated']['delta_path@8']), f(v['cost'].get('add_ms'), 1),
            f(v['cost'].get('remove_ms'), 1), f(v['cost']['search_ms'], 1)))
        if v['errors']:
            print('   ERRORS', v['errors'])


if __name__ == '__main__':
    main(sys.argv[1])
