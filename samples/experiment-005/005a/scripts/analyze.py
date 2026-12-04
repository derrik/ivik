"""Experiment 005A planned comparisons (PLAN.md) over one run-retrieval report.

Rebuilds every world from its seed, scores each recorded ranked list at
K in {1, 3, 5, 8, 16} with the laboratory's FactIndex.retrieval_metrics
(complete-path recall, evidence recall, precision), per question, and then:

* per retriever x category x K: pooled mean and the mean of per-world means;
* the planned paired contrasts, as differences of per-world means (first
  minus second) with the laboratory's world-cluster percentile bootstrap
  (`interval`, 5,000 replicates, seed 20261202);
* a cross-check that pooled overall path recall equals the report's.

Usage: analyze.py REPORT.json OUT.json [DIAGNOSTICS.json]
"""
import collections
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ivik.evaluation.uncertainty import interval  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402

KS = (1, 3, 5, 8, 16)
BASELINES = ('dense-minilm', 'dense-hash', 'sqlite-bm25')
EXPLORERS_H2 = ('graph-h2', 'adjacency-h2', 'explore-hash-h2', 'hybrid-graph-hash-h2')


def contrasts():
    out = []
    for first in EXPLORERS_H2:                                    # H1
        for second in BASELINES:
            for metric in (('multihop', 8), ('multihop', 16), ('all', 8)):
                out.append(('H1', first, second) + metric)
    for n in (1, 2, 3, 4):                                         # H5
        for metric in (('multihop', 8), ('multihop', 16), ('all', 8), ('all', 16)):
            out.append(('H5', 'graph-h%d' % n, 'adjacency-h%d' % n) + metric)
    for second in ('graph-h2', 'dense-hash'):                      # H4
        for metric in (('multihop', 8), ('multihop', 16), ('all', 8)):
            out.append(('H4', 'hybrid-graph-hash-h2', second) + metric)
    for family in ('explore-hash', 'adjacency', 'graph', 'hybrid-graph-hash'):  # hop depth
        for n in (2, 3, 4):
            for metric in (('multihop', 8), ('multihop', 16), ('all', 8)):
                out.append(('hops', '%s-h%d' % (family, n), '%s-h%d' % (family, n - 1)) + metric)
    for metric in (('multihop', 8), ('all', 8)):                   # H3 path recall
        out.append(('H3', 'gated-hash', 'dense-hash') + metric)
    return out


def main(report_path, out_path, diagnostics_path=None):
    report = json.loads(Path(report_path).read_text())
    rows = collections.defaultdict(dict)
    for row in report['questions']:
        rows[row['seed']][(row['candidate'], row['question_id'])] = row
    names = report['candidate_names']
    # score[name][seed][category][k] -> list of path recalls (answerable only)
    score = {n: collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
             for n in names}
    for seed in report['seeds']:
        world = build_world(seed, report['size'], report['mutations'], 5)
        facts, proofs, truth = world['facts'], world['proofs'], world['truth']
        for q in world['questions']:
            if not truth[q['id']]['available']:
                continue
            for name in names:
                ranked = rows[seed][(name, q['id'])]['ranked']
                refs = [{'document': h['document'], 'line': h['line']} for h in ranked]
                for k in KS:
                    pr = facts.retrieval_metrics(proofs[q['id']]['path'], q['as_of'],
                                                 refs[:k], True)['complete_path_recall']
                    for cat in ('all', q['category']):
                        score[name][seed][cat][k].append(pr)
    table = {}
    for name in names:
        table[name] = {}
        cats = sorted({c for s in score[name].values() for c in s})
        for cat in cats:
            table[name][cat] = {}
            for k in KS:
                pooled = [v for s in score[name].values() for v in s[cat][k]]
                worlds = [sum(s[cat][k]) / len(s[cat][k]) for s in score[name].values() if s[cat][k]]
                table[name][cat][str(k)] = {'pooled': sum(pooled) / len(pooled), 'n': len(pooled),
                                            'world_mean': sum(worlds) / len(worlds)}
    # cross-check against the report's own overall path recall
    mismatch = []
    for name in names:
        theirs = report['candidates'][name]['depths']
        for k in KS:
            mine = table[name]['all'][str(k)]['pooled']
            want = theirs[str(k)]['path_recall']
            if abs(mine - want) > 1e-9:
                mismatch.append((name, k, mine, want))
    results = []
    for family, first, second, cat, k in contrasts():
        diffs = []
        for seed in report['seeds']:
            a, b = score[first][seed][cat][k], score[second][seed][cat][k]
            if a and b:
                diffs.append(sum(a) / len(a) - sum(b) / len(b))
        iv = interval(diffs)
        results.append({'family': family, 'first': first, 'second': second, 'category': cat,
                        'k': k, 'estimate': iv['estimate'], 'ci95': iv['ci95'], 'worlds': iv['worlds'],
                        'excludes_zero': bool(iv['ci95'] and (iv['ci95'][0] > 0 or iv['ci95'][1] < 0))})
    out = {'report': str(report_path), 'worlds': len(report['seeds']), 'table': table,
           'crosscheck_mismatches': mismatch, 'contrasts': results}
    Path(out_path).write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    print('CROSSCHECK', 'ok' if not mismatch else mismatch[:5])
    print('%-22s %8s %8s %8s %8s' % ('retriever', 'mh@8', 'mh@16', 'all@8', 'all@16'))
    for name in names:
        t = table[name]
        print('%-22s %8.3f %8.3f %8.3f %8.3f' % (name, t['multihop']['8']['world_mean'],
              t['multihop']['16']['world_mean'], t['all']['8']['world_mean'], t['all']['16']['world_mean']))
    for r in results:
        print('%-5s %-22s - %-22s %-8s @%-2d %+.3f [%+.3f, %+.3f]%s' % (
            r['family'], r['first'], r['second'], r['category'], r['k'], r['estimate'],
            r['ci95'][0], r['ci95'][1], ' *' if r['excludes_zero'] else ''))


if __name__ == '__main__':
    main(*sys.argv[1:])
