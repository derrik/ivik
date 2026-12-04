"""Experiment 005C verification and paired analysis (offline; no provider).

Reads the runs listed in execution.jsonl from IVIK_HOME and writes
verification.json, comparison.json and traces.json into the experiment
directory. Every metric is recomputed from the archived worlds with the
laboratory's strict scorer and checked against what each run recorded.
Per-record helpers are shared with Experiment 003's analysis.

Usage: analyze.py EXPERIMENT_DIR IVIK_HOME
"""

import collections
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ivik.evaluation.strict import aggregate, score_answer  # noqa: E402
from ivik.evaluation.uncertainty import interval  # noqa: E402
from ivik.llm.parsing import parse_answer  # noqa: E402
from ivik.runner.frontier import _replay_world, replay_frontier  # noqa: E402
from ivik.runner.measurement import measure  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    'exp003_analyze', ROOT / 'samples/experiment-003/scripts/analyze.py')
exp003 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exp003)

CONFIGS = ('one-shot', 'iterative')
CATEGORIES = exp003.CATEGORIES
EXPLORER_ARMS = ('one-shot:llm-graph-h2', 'one-shot:llm-adjacency-h2',
                 'one-shot:llm-explore-hash-h1', 'one-shot:llm-hybrid-graph-hash-h1',
                 'one-shot:llm-gated-hash')
ARM_ORDER = ('one-shot:llm-corpus', 'one-shot:llm-dense-minilm', 'one-shot:llm-dense-hash',
             ) + EXPLORER_ARMS + ('iterative:llm-sqlite-fts',)
CONTRASTS = tuple(  # (label, first, second): first minus second
    [('1 %s vs dense-minilm' % a.split(':llm-')[1], a, 'one-shot:llm-dense-minilm')
     for a in EXPLORER_ARMS]
    + [('2 %s vs dense-hash' % a.split(':llm-')[1], a, 'one-shot:llm-dense-hash')
       for a in EXPLORER_ARMS]
    + [('3 graph-h2 vs adjacency-h2', 'one-shot:llm-graph-h2', 'one-shot:llm-adjacency-h2'),
       ('4 hybrid-graph-hash-h1 vs graph-h2', 'one-shot:llm-hybrid-graph-hash-h1',
        'one-shot:llm-graph-h2'),
       ('5 corpus vs dense-minilm', 'one-shot:llm-corpus', 'one-shot:llm-dense-minilm'),
       ('5 corpus vs graph-h2', 'one-shot:llm-corpus', 'one-shot:llm-graph-h2'),
       ('6 iterative fts vs graph-h2', 'iterative:llm-sqlite-fts', 'one-shot:llm-graph-h2'),
       ('6 iterative fts vs dense-minilm', 'iterative:llm-sqlite-fts', 'one-shot:llm-dense-minilm'),
       ('7 dense-minilm vs dense-hash', 'one-shot:llm-dense-minilm', 'one-shot:llm-dense-hash')])


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(experiment, home):
    runs, arms = {}, collections.defaultdict(dict)
    for entry in exp003.read_jsonl(experiment / 'execution.jsonl'):
        if not entry.get('run_id'):
            continue
        directory = home / 'frontier' / entry['run_id']
        result = json.loads((directory / 'result.json').read_text())
        rows = exp003.read_jsonl(directory / 'records.jsonl')
        responses = exp003.read_jsonl(directory / 'responses.jsonl')
        world = _replay_world(directory, 1, entry['run_id'])
        calls = collections.defaultdict(list)
        for response in responses:
            calls[(response['candidate'], response['question_id'])].append(response)
        for group in calls.values():
            group.sort(key=lambda r: r['call'])
        for row in rows:
            qid = row['question_id']
            m = measure(world['questions'][qid], world['truth'][qid], world['proofs'][qid],
                        world['facts'], row['answer'], row['evidence'],
                        None if row['outcome'] == 'ok' else row['outcome'])
            arm = '%s:%s' % (entry['config'], row['candidate'])
            arms[arm][(entry['world'], qid)] = {
                'row': row, 'measured': m, 'calls': calls.get((row['candidate'], qid), []),
                'truth': world['truth'][qid]}
        runs[(entry['world'], entry['config'])] = {
            'entry': entry, 'directory': directory, 'result': result, 'rows': rows,
            'responses': responses}
    return runs, arms


def verify(experiment, home, runs, arms, plan):
    checks = {'replay': {}}
    for (world, config), run in sorted(runs.items()):
        lines, code = replay_frontier(run['entry']['run_id'], base=home)
        checks['replay'][run['entry']['run_id']] = {'world': world, 'config': config,
                                                    'match': lines[-1]}
    checks['replay_all_match'] = all(r['match'] == 'MATCH yes' for r in checks['replay'].values())
    frozen = {c: sha256(experiment / ('config-%s.json' % c)) for c in CONFIGS}
    frozen_sources = {c: json.loads((experiment / ('config-%s.json' % c)).read_text())['source_hashes']
                      for c in CONFIGS}
    worlds = []
    for w in plan['worlds']:
        mine = {c: runs.get((w['world'], c)) for c in CONFIGS}
        present = {c: r for c, r in mine.items() if r}
        files = {}
        for rel in ('public/questions.json', 'private/answers.json',
                    'private/supporting-facts.json', 'private/world.json'):
            files[rel] = len({sha256(r['directory'] / 'worlds/1' / rel) for r in present.values()}) == 1
        files['corpus/'] = len({exp003.tree_hash(r['directory'] / 'worlds/1/corpus')
                                for r in present.values()}) == 1
        worlds.append({
            'world': w['world'], 'seed': w['seed'],
            'runs': {c: r and r['entry']['run_id'] for c, r in mine.items()},
            'complete': len(present) == len(CONFIGS),
            'hashes_match_preregistered': all(r['result']['worlds'][0]['hashes'] == w['hashes']
                                              and r['result']['worlds'][0]['seed'] == w['seed']
                                              for r in present.values()),
            'archived_files_identical': files,
            'budget_exceeded': {c: sum(s['outcomes']['budget_exceeded']
                                       for s in r['result']['candidates'])
                                for c, r in present.items()}})
    checks['worlds'] = worlds
    checks['all_worlds_complete'] = all(w['complete'] for w in worlds)
    checks['all_hashes_identical'] = all(w['hashes_match_preregistered']
                                         and all(w['archived_files_identical'].values())
                                         for w in worlds)
    checks['no_budget_exhaustion'] = all(not any(w['budget_exceeded'].values()) for w in worlds)
    keysets = {arm: sorted(records) for arm, records in arms.items()}
    checks['arms'] = {arm: len(k) for arm, k in sorted(keysets.items())}
    checks['identical_question_sets_across_arms'] = len({json.dumps(k) for k in keysets.values()}) == 1
    checks['trials'] = sorted({r['row']['trial'] for recs in arms.values() for r in recs.values()})
    per_run = []
    for (world, config), run in sorted(runs.items()):
        r = run['result']
        per_run.append({'run_id': r['run_id'], 'world': world, 'config': config,
                        'dataset_role': r['dataset_role'], 'model': r['model'],
                        'code_revision': r['code_revision'],
                        'config_matches_frozen': r.get('config_sha256') == frozen[config],
                        'source_hashes_match_frozen': r['source_hashes'] == frozen_sources[config],
                        'broker': r['broker'],
                        'response_models': sorted({c['response']['model'] for c in run['responses']
                                                   if c.get('response')})})
    checks['runs'] = per_run
    checks['single_code_revision'] = len({p['code_revision'] for p in per_run}) == 1
    checks['configs_match_frozen'] = all(p['config_matches_frozen'] for p in per_run)
    checks['source_hashes_match_frozen'] = all(p['source_hashes_match_frozen'] for p in per_run)
    checks['frozen_source_hashes_identical'] = len({json.dumps(s, sort_keys=True)
                                                    for s in frozen_sources.values()}) == 1
    checks['broker_isolation_established'] = all(
        p['broker'] == {'backend': 'landlock', 'established': True, 'fail_closed': True}
        for p in per_run)
    checks['only_model_claude_sonnet_4_6'] = all(p['response_models'] == ['claude-sonnet-4-6']
                                                 for p in per_run)
    checks['frozen_config_sha256'] = frozen
    recorded_ok = True
    for (world, config), run in runs.items():
        for summary in run['result']['candidates']:
            arm = '%s:%s' % (config, summary['name'])
            mine = [v['measured'] for (w, _q), v in arms[arm].items() if w == world]
            recorded_ok &= exp003._close(aggregate(mine)['metrics'], summary['metrics'])
    checks['recomputed_metrics_match_recorded'] = recorded_ok
    checks['recomputed_correct_match_recorded'] = all(
        bool(v['measured']['correct']) == bool(v['row']['correct'])
        for recs in arms.values() for v in recs.values())
    return checks


def malformed_diagnostic(records):
    """Malformed responses whose trailing JSON object would have scored correct."""
    total = would = 0
    for r in records.values():
        if r['row']['outcome'] != 'malformed':
            continue
        total += 1
        text = r['row']['raw_text'] or ''
        tail = parse_answer(text[text.rfind('{'):]) if '{' in text else None
        if tail and score_answer(r['truth']['expected'], r['truth']['available'], tail):
            would += 1
    return {'malformed': total, 'trailing_json_would_be_correct': would}


def contrast(arms, first, second, plan):
    a, b = arms[first], arms[second]
    keys = sorted(set(a) & set(b))
    out = {'first': first, 'second': second, 'direction': 'first minus second', 'pairs': len(keys)}
    for label, subset in (('overall', keys),
                          ('answerable', [k for k in keys if a[k]['measured']['available']]),
                          ('unanswerable', [k for k in keys if not a[k]['measured']['available']]),
                          ('multihop', [k for k in keys if a[k]['row']['category'] == 'multihop'])):
        t = collections.Counter((bool(a[k]['measured']['correct']), bool(b[k]['measured']['correct']))
                                for k in subset)
        out[label] = {'n': len(subset), 'first_only': t[(True, False)], 'second_only': t[(False, True)],
                      'difference': ((t[(True, False)] - t[(False, True)]) / len(subset)
                                     if subset else None),
                      'mcnemar_exact_p': exp003.mcnemar(t[(True, False)], t[(False, True)])}
    out['by_category'] = {}
    for category in CATEGORIES:
        subset = [k for k in keys if a[k]['row']['category'] == category]
        out['by_category'][category] = {
            'n': len(subset), 'first_correct': sum(bool(a[k]['measured']['correct']) for k in subset),
            'second_correct': sum(bool(b[k]['measured']['correct']) for k in subset)}
    worlds = [w['world'] for w in plan['worlds']]
    def overall(records):
        return sum(bool(v['measured']['correct']) for v in records) / len(records) if records else None

    def multihop(records):
        records = [v for v in records if v['row']['category'] == 'multihop']
        return overall(records)
    for metric in ('overall_accuracy', 'factual_answer_accuracy', 'abstention_accuracy',
                   'multihop_accuracy', 'complete_path_recall'):
        deltas = []
        for w in worlds:
            ra = [v for (ww, _), v in a.items() if ww == w]
            rb = [v for (ww, _), v in b.items() if ww == w]
            if metric == 'overall_accuracy':
                ma, mb = overall(ra), overall(rb)
            elif metric == 'multihop_accuracy':
                ma, mb = multihop(ra), multihop(rb)
            else:
                ma = aggregate([v['measured'] for v in ra])['metrics'][metric]
                mb = aggregate([v['measured'] for v in rb])['metrics'][metric]
            if ma is not None and mb is not None:
                deltas.append(ma - mb)
        out['world_bootstrap_' + metric] = dict(interval(deltas), per_world=deltas)
    return out


def pareto(summaries, cost_key, latency_key):
    points = {arm: (s['metrics']['factual_answer_accuracy'], s['usage']['cost_usd_per_question'],
                    s['latency_ms']['end_to_end']['mean']) for arm, s in summaries.items()}
    front = {}
    for name, (acc, cost, lat) in points.items():
        front[name] = {
            'factual_accuracy': acc, 'cost_usd_per_question': cost, 'mean_latency_ms': lat,
            'on_cost_front': not any(o[0] >= acc and o[1] <= cost and (o[0] > acc or o[1] < cost)
                                     for n, o in points.items() if n != name),
            'on_latency_front': not any(o[0] >= acc and o[2] <= lat and (o[0] > acc or o[2] < lat)
                                        for n, o in points.items() if n != name)}
    return front


def traces(arms):
    picks = (
        ('graph_correct_minilm_wrong', 'one-shot:llm-graph-h2', 'one-shot:llm-dense-minilm',
         lambda a, b: a['measured']['correct'] and not b['measured']['correct']),
        ('minilm_correct_graph_wrong', 'one-shot:llm-dense-minilm', 'one-shot:llm-graph-h2',
         lambda a, b: a['measured']['correct'] and not b['measured']['correct']),
        ('graph_multihop_wrong', 'one-shot:llm-graph-h2', 'one-shot:llm-corpus',
         lambda a, b: a['row']['category'] == 'multihop' and not a['measured']['correct']),
        ('gated_abstains_correctly_hash_does_not', 'one-shot:llm-gated-hash', 'one-shot:llm-dense-hash',
         lambda a, b: not a['measured']['available'] and a['measured']['correct']
         and not b['measured']['correct']),
        ('corpus_correct_graph_wrong', 'one-shot:llm-corpus', 'one-shot:llm-graph-h2',
         lambda a, b: a['measured']['correct'] and not b['measured']['correct']),
    )
    out = {}
    for kind, first, second, test in picks:
        a, b = arms.get(first, {}), arms.get(second, {})
        matches = [k for k in sorted(a) if k in b and test(a[k], b[k])]
        if not matches:
            out[kind] = {'count': 0}
            continue
        k = matches[0]
        out[kind] = {'count': len(matches), 'chosen': 'first match in (world, question_id) order',
                     'world': k[0], 'question_id': k[1], 'category': a[k]['row']['category'],
                     'question': a[k]['row']['question'], 'expected': a[k]['row']['expected'],
                     first: exp003._trace(a[k]), second: exp003._trace(b[k])}
    return out


def main(experiment, home):
    experiment, home = Path(experiment).resolve(), Path(home).resolve()
    plan = json.loads((experiment / 'seeds.json').read_text())
    runs, arms = load(experiment, home)
    checks = verify(experiment, home, runs, arms, plan)
    summaries = {}
    for arm in ARM_ORDER:
        if arm not in arms:
            continue
        records = [arms[arm][k] for k in sorted(arms[arm])]
        summary = exp003.arm_summary(records)
        summary['malformed_diagnostic'] = malformed_diagnostic(arms[arm])
        per_world = []
        for w in plan['worlds']:
            mine = [v['measured'] for (ww, _), v in arms[arm].items() if ww == w['world']]
            per_world.append(aggregate(mine)['metrics']['factual_answer_accuracy'])
        summary['factual_by_world'] = per_world
        present = [v for v in per_world if v is not None]
        summary['factual_world_bootstrap'] = dict(
            interval(present), stdev=statistics.pstdev(present) if present else None)
        summaries[arm] = summary
    comparison = {
        'experiment': 'IVIK Experiment 005C - frontier exploration tournament',
        'design': 'preregistered paired study, %d entropy-drawn worlds passed as explicit '
                  'seeds, %d arms, response_format json-schema' % (len(plan['worlds']), len(summaries)),
        'arms': summaries,
        'contrasts': {label: contrast(arms, a, b, plan) for label, a, b in CONTRASTS
                      if arms.get(a) and arms.get(b)},
        'pareto': pareto(summaries, 'cost_usd_per_question', 'end_to_end'),
        'spend_usd': {'before_execution': json.loads((experiment / 'budget.json').read_text())
                      ['spent_before_execution_usd'],
                      'runs': sum(s['usage']['cost_usd'] for s in summaries.values())}}
    comparison['spend_usd']['total'] = sum(comparison['spend_usd'].values())
    for name, data in (('verification.json', checks), ('comparison.json', comparison),
                       ('traces.json', traces(arms))):
        (experiment / name).write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')
    for key in ('replay_all_match', 'all_worlds_complete', 'all_hashes_identical',
                'no_budget_exhaustion', 'identical_question_sets_across_arms',
                'single_code_revision', 'configs_match_frozen', 'source_hashes_match_frozen',
                'frozen_source_hashes_identical', 'broker_isolation_established',
                'only_model_claude_sonnet_4_6', 'recomputed_metrics_match_recorded',
                'recomputed_correct_match_recorded'):
        print('CHECK %s %s' % (key, checks[key]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
