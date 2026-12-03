"""Predeclared fresh evaluation studies and distinct development studies."""

import hashlib
import json
from pathlib import Path
import secrets

from ivik import registry
from ivik.benchmark import dump_json
from ivik.evaluation.uncertainty import compare_worlds
from .experiment import RunnerError, parse_candidates, run_experiment
from .measurement import source_hashes
from .multiseed import (build_report, multiseed_lines, next_multiseed_id,
                        parse_seeds)


def run_study(seeds_text, size, mutations, per_category, candidates_text,
              base=None, dataset_role='development', fresh_worlds=None,
              repetitions=5000):
    base = base or registry.home()
    names = parse_candidates(candidates_text, False)
    if len(names) != len(set(names)):
        raise RunnerError('candidate names must be unique')
    if repetitions < 100:
        raise RunnerError('at least 100 bootstrap replicates required')
    frozen = source_hashes()
    if dataset_role == 'evaluation':
        if seeds_text is not None or fresh_worlds is None or not 5 <= fresh_worlds <= 100:
            raise RunnerError('evaluation requires --fresh-worlds 5..100 and no --seeds')
        used = {r.get('seed') for r in registry.list_runs(base)}
        seeds = []
        while len(seeds) < fresh_worlds:
            value = secrets.randbits(63)
            if value not in used:
                seeds.append(value)
                used.add(value)
    elif dataset_role == 'development':
        if fresh_worlds is not None or seeds_text is None:
            raise RunnerError('development requires --seeds; fresh worlds are reserved for evaluation')
        seeds = parse_seeds(seeds_text)
    else:
        raise RunnerError('invalid dataset role')
    # Freeze the entire implementation and design before generating a world.
    study_id = next_multiseed_id(base)
    directory = Path(base) / 'multiseed' / study_id
    directory.mkdir(parents=True)
    plan = {'study_id': study_id, 'benchmark_version': 3, 'measurement_version': 2,
            'dataset_role': dataset_role, 'seeds': seeds,
            'seed_source': 'system entropy after implementation freeze' if fresh_worlds else 'explicit development seeds',
            'world_count': len(seeds), 'size': size, 'mutations': mutations,
            'per_category': per_category, 'candidate_names': names,
            'source_hashes': frozen, 'bootstrap_replicates': repetitions,
            'publication_status_at_execution': 'unpublished' if fresh_worlds else 'development',
            'evaluation_policy': 'one pass; no candidate changes, retries, seed selection or dropped failures'}
    (directory / 'plan.json').write_bytes(dump_json(plan))
    records = []
    for seed in seeds:
        if frozen != source_hashes():
            raise RunnerError('implementation changed after study freeze; plan retained, study stopped')
        _, _, path = run_experiment(seed, size, mutations, per_category, names, False,
                                    base=base, benchmark_version=3,
                                    dataset_role=dataset_role, study_id=study_id)
        record = json.loads(Path(path).read_text())
        if not record['source_unchanged'] or record['source_hashes'] != frozen:
            raise RunnerError('implementation changed during evaluation; partial artifacts retained')
        records.append(record)
    report = build_report(study_id, 3, seeds, records, plan)
    report.update({'measurement_version': 2, 'dataset_role': dataset_role,
                   'plan_sha256': hashlib.sha256((directory / 'plan.json').read_bytes()).hexdigest(),
                   'source_hashes': frozen, 'source_unchanged': frozen == source_hashes(),
                   'publication_status_at_execution': plan['publication_status_at_execution'],
                   'uncertainty': compare_worlds(records, repetitions),
                   'execution_failures': sum(c['failures'] for r in records for c in r['candidates']),
                   'all_workers_isolated': all(c['security'].get('established') for r in records for c in r['candidates'])})
    report['measurement_valid'] = (report['all_workers_isolated'] and report['source_unchanged']
                                   and report['execution_failures'] == 0)
    path = directory / 'report.json'
    path.write_bytes(dump_json(report))
    lines = multiseed_lines(report, str(path))
    for name, metrics in report['uncertainty']['candidates'].items():
        for metric, summary in metrics.items():
            estimate = summary['estimate']
            ci = summary['ci95']
            lines.insert(-1, 'METRIC %s %s mean=%s ci95=%s worlds=%d' % (
                name, metric, 'n/a' if estimate is None else '%.4f' % estimate,
                'n/a' if ci is None else '[%.4f,%.4f]' % tuple(ci), summary['worlds']))
    for pair in report['uncertainty']['paired_comparisons']:
        for metric, summary in pair['metrics'].items():
            ci = summary['ci95']
            lines.insert(-1, 'PAIRED %s-minus-%s %s difference=%s ci95=%s worlds=%d' % (
                pair['first'], pair['second'], metric,
                'n/a' if summary['estimate'] is None else '%.4f' % summary['estimate'],
                'n/a' if ci is None else '[%.4f,%.4f]' % tuple(ci), summary['worlds']))
    lines.insert(-1, 'MEASUREMENT version=2 role=%s valid=%s' % (dataset_role, str(report['measurement_valid']).lower()))
    return study_id, report, str(path), lines
