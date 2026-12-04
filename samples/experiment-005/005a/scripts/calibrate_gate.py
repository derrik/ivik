"""Score-threshold sufficiency gate: calibrate on development, apply frozen.

For each retriever whose hit score is a relevance score (bm25 and the dense
retrievers; hop numbers and gate passes are excluded), a question is judged
"answerable" when its rank-1 score is >= tau, else "absent". Calibration
(development report only) picks the tau maximising balanced accuracy =
mean(answerable_supported, unanswerable_absent); ties go to the smallest tau.
Candidate taus are the observed rank-1 scores, plus +inf (always absent).
Evaluation applies the frozen taus unchanged. Scores of 0 hits count as
"absent". This is an offline analysis of ranked lists, not a run candidate.

Usage: calibrate_gate.py calibrate DEV_REPORT.json OUT.json
       calibrate_gate.py apply TAUS.json EVAL_REPORT.json OUT.json
"""
import json
import math
import sys

SCORED = ('sqlite-bm25', 'dense-hash', 'dense-minilm', 'dense-bge-small',
          'dense-qwen3-0.6b')


def tops(report, name):
    out = []
    for row in report['questions']:
        if row['candidate'] != name:
            continue
        top = row['ranked'][0]['score'] if row['ranked'] else None
        out.append((row['seed'], row['available'], top))
    return out


def judge(rows, tau):
    ans = [r for r in rows if r[1]]
    una = [r for r in rows if not r[1]]
    supported = sum(1 for r in ans if r[2] is not None and r[2] >= tau) / len(ans)
    absent = sum(1 for r in una if r[2] is None or r[2] < tau) / len(una)
    return {'answerable_supported': supported, 'unanswerable_absent': absent,
            'balanced_accuracy': (supported + absent) / 2}


def calibrate(report):
    taus = {}
    for name in SCORED:
        rows = tops(report, name)
        cands = sorted({r[2] for r in rows if r[2] is not None}) + [math.inf]
        best = None
        for tau in cands:
            score = judge(rows, tau)['balanced_accuracy']
            if best is None or score > best[0] + 1e-12:
                best = (score, tau)
        tau = best[1]
        taus[name] = dict(judge(rows, tau), tau=None if tau == math.inf else tau,
                          always_absent=tau == math.inf)
    return taus


def apply(taus, report):
    out = {}
    for name, frozen in taus.items():
        tau = math.inf if frozen['always_absent'] else frozen['tau']
        rows = tops(report, name)
        if not rows:  # retriever not in this report (e.g. skipped at size 20)
            out[name] = {'skipped': 'not in report', 'tau': frozen['tau']}
            continue
        out[name] = dict(judge(rows, tau), tau=frozen['tau'])
        by_world = {}
        for seed in sorted({r[0] for r in rows}):
            by_world[str(seed)] = judge([r for r in rows if r[0] == seed], tau)
        out[name]['per_world'] = by_world
    return out


if __name__ == '__main__':
    if sys.argv[1] == 'calibrate':
        result = calibrate(json.load(open(sys.argv[2])))
        out = sys.argv[3]
    else:
        result = apply(json.load(open(sys.argv[2])), json.load(open(sys.argv[3])))
        out = sys.argv[4]
    with open(out, 'w') as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
    for name, v in result.items():
        if 'skipped' in v:
            print('%-18s skipped (%s)' % (name, v['skipped']))
            continue
        print('%-18s tau=%s supported=%.3f absent=%.3f balanced=%.3f'
              % (name, v['tau'], v['answerable_supported'], v['unanswerable_absent'],
                 v['balanced_accuracy']))
