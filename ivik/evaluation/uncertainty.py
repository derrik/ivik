"""Paired percentile bootstrap over independent worlds, never questions.

Estimand: equally weighted mean of world-level question-macro metrics.
Within-world dependence (paraphrases, shared facts, temporal probes) is kept
intact. Missing metrics are reported, not converted into zero or hidden.
"""

import itertools
import random
import statistics

from .strict import METRICS


def quantile(values, p):
    values = sorted(values)
    position = (len(values) - 1) * p
    left = int(position)
    right = min(left + 1, len(values) - 1)
    return values[left] + (values[right] - values[left]) * (position - left)


def interval(values, repetitions=5000, seed=20261202):
    if repetitions < 100:
        raise ValueError('at least 100 bootstrap replicates required')
    result = {'estimate': statistics.mean(values) if values else None,
              'ci95': None, 'worlds': len(values)}
    if len(values) < 2:
        return result
    rng = random.Random(seed)
    draws = [sum(values[rng.randrange(len(values))] for _ in values) / len(values)
             for _ in range(repetitions)]
    result['ci95'] = [quantile(draws, 0.025), quantile(draws, 0.975)]
    return result


def compare_worlds(run_records, repetitions=5000):
    seeds = [r['seed'] for r in run_records]
    if len(seeds) != len(set(seeds)):
        raise ValueError('worlds must have distinct seeds')
    names = sorted({c['name'] for r in run_records for c in r['candidates'] if c['competitive'] or c['name'] == 'none'})
    by_world = [{c['name']: c for c in r['candidates']} for r in run_records]
    summaries = {}
    paired = []
    for name in names:
        summaries[name] = {}
        for metric in METRICS:
            values = [(r['seed'], b.get(name, {}).get('metrics', {}).get(metric))
                      for r, b in zip(run_records, by_world)]
            observed = [(s, v) for s, v in values if v is not None]
            summaries[name][metric] = dict(interval([v for _, v in observed], repetitions),
                per_world=[{'seed': s, 'value': v} for s, v in values],
                missing_worlds=len(values) - len(observed))
    for first, second in itertools.combinations(names, 2):
        metrics = {}
        for metric in METRICS:
            deltas = []
            for result, blocks in zip(run_records, by_world):
                a = blocks.get(first, {}).get('metrics', {}).get(metric)
                b = blocks.get(second, {}).get('metrics', {}).get(metric)
                if a is not None and b is not None:
                    deltas.append({'seed': result['seed'], 'difference': a - b})
            metrics[metric] = dict(interval([d['difference'] for d in deltas], repetitions),
                                    per_world= deltas,
                                    missing_worlds=len(run_records) - len(deltas))
        paired.append({'first': first, 'second': second,
                       'direction': 'first minus second', 'metrics': metrics})
    return {'method': 'paired world-cluster percentile bootstrap',
            'estimand': 'equal-weight mean of world-level question-macro metrics',
            'confidence_level': 0.95, 'replicates': repetitions,
            'bootstrap_seed': 20261202, 'independent_unit': 'world',
            'question_resampling': False, 'multiple_comparison_adjustment': None,
            'candidates': summaries, 'paired_comparisons': paired}
