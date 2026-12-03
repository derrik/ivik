"""Experiment 002 (fr-0002) investigation: malformed responses and path vs correctness.

Read-only over IVIK_HOME/frontier/fr-0002 (not archived in the repository);
records the run's artifact hashes so the findings can be tied to it.
Usage: investigate_exp002.py IVIK_HOME OUT.json
"""

import collections
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ivik.llm.parsing import parse_answer  # noqa: E402
from ivik.runner.frontier import _replay_world  # noqa: E402
from ivik.runner.measurement import measure  # noqa: E402


def main(home, out):
    directory = Path(home) / 'frontier' / 'fr-0002'
    result = json.loads((directory / 'result.json').read_text())
    rows = [json.loads(l) for l in (directory / 'records.jsonl').read_text().splitlines()]
    worlds = {}
    report = {'run': 'fr-0002', 'records_sha256': hashlib.sha256(
        (directory / 'records.jsonl').read_bytes()).hexdigest(),
        'recorded_records_sha256': result['records_sha256'], 'candidates': {}}
    for name in [c['name'] for c in result['candidates']]:
        mine = [r for r in rows if r['candidate'] == name]
        malformed = []
        for r in (r for r in mine if r['outcome'] == 'malformed'):
            text = r['raw_text'] or ''
            tail = text[text.rfind('{'):] if '{' in text else ''
            malformed.append({'world': r['world'], 'question_id': r['question_id'],
                              'category': r['category'],
                              'prose_then_valid_json': parse_answer(tail) is not None
                              and not text.lstrip().startswith('{'),
                              'trailing_json': tail[:80]})
        cross, by_category = collections.Counter(), collections.defaultdict(collections.Counter)
        for r in mine:
            w = worlds.setdefault(r['world'], _replay_world(directory, r['world'], 'fr-0002'))
            m = measure(w['questions'][r['question_id']], w['truth'][r['question_id']],
                        w['proofs'][r['question_id']], w['facts'], r['answer'], r['evidence'],
                        None if r['outcome'] == 'ok' else r['outcome'])
            if not m['available'] or m['complete_path_recall'] is None:
                continue
            key = 'path_%s_correct_%s' % ('complete' if m['complete_path_recall'] == 1
                                          else 'incomplete', bool(m['correct']))
            cross[key] += 1
            by_category[r['category']][key] += 1
        report['candidates'][name] = {
            'malformed': len(malformed),
            'malformed_prose_then_valid_json': sum(m['prose_then_valid_json'] for m in malformed),
            'malformed_by_category': dict(collections.Counter(m['category'] for m in malformed)),
            'malformed_records': malformed,
            'path_vs_correct_answerable': dict(sorted(cross.items())) or None,
            'path_vs_correct_by_category': {k: dict(v) for k, v in by_category.items()} or None}
    Path(out).write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    for name, c in report['candidates'].items():
        print(name, c['malformed'], c['malformed_prose_then_valid_json'],
              c['path_vs_correct_answerable'])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
