"""Determinism, replication and per-category tables for the 004A neural extension.

Usage: summarize.py EXP_DIR DEV_REPORT DEV_REPEAT_REPORT
Writes EXP_DIR/determinism.json, EXP_DIR/replication.json and
EXP_DIR/evaluation/analysis.categories.csv (from EXP_DIR/evaluation/report.json).
"""

import csv
import hashlib
import json
from pathlib import Path
import re
import sys

STDLIB = ('sqlite-fts', 'sqlite-bm25', 'dense-hash', 'hybrid-hash')


def ranked(report):
    return {(q.get('world', q.get('seed')), q['candidate'], q.get('id', q.get('question_id'))):
            q['ranked'] for q in report['questions']}


def grid_lines(path, names=None):
    out = []
    for line in Path(path).read_text().splitlines():
        if re.match(r'(WORLD|DEPTH|BUDGET) ', line):
            if names is None or line.startswith('WORLD') or line.split()[1] in names:
                out.append(line)
    return out


def main(exp, dev, repeat):
    exp = Path(exp)
    a, b = (json.loads(Path(p).read_text()) for p in (dev, repeat))
    ra, rb = ranked(a), ranked(b)
    differing = sorted({k[1] for k in ra if ra[k] != rb.get(k)})
    determinism = {
        'check': 'development sweep (seeds 1-5, all ten retrievers) run twice in fresh IVIK_HOMEs',
        'ranked_lists': len(ra), 'identical_ranked_lists': sum(ra[k] == rb.get(k) for k in ra),
        'candidates_with_differences': differing,
        'grid_lines_identical': grid_lines(exp / 'development' / 'development-run.log')
        == grid_lines(exp / 'development' / 'development-repeat-run.log'),
        'repeat_report_sha256': hashlib.sha256(Path(repeat).read_bytes()).hexdigest(),
        'note': 'COST lines (timings) are expected to differ and are excluded'}
    (exp / 'determinism.json').write_text(json.dumps(determinism, indent=2) + '\n')
    original = grid_lines(exp.parent / 'development' / 'development-run.log', STDLIB)
    new = grid_lines(exp / 'development' / 'development-run.log', STDLIB)
    replication = {
        'check': 'stdlib retrievers on seeds 1-5 vs the original 004A development archive',
        'original': '../development/development-run.log', 'lines_compared': len(original),
        'identical': original == new}
    (exp / 'replication.json').write_text(json.dumps(replication, indent=2) + '\n')
    report = json.loads((exp / 'evaluation' / 'report.json').read_text())
    with open(exp / 'evaluation' / 'analysis.categories.csv', 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['candidate', 'category', 'depth', 'recall', 'precision', 'path_recall'])
        for name in report['candidate_names']:
            cats = report['per_candidate'][name]['per_category']
            for category in sorted(cats):
                for depth in sorted(cats[category]['recall'], key=int):
                    writer.writerow([name, category, depth] + [
                        cats[category][m][depth] for m in ('recall', 'precision', 'path_recall')])
    print(json.dumps(determinism), json.dumps(replication), sep='\n')


if __name__ == '__main__':
    main(*sys.argv[1:4])
