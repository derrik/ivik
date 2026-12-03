"""Experiment 003 verification and paired analysis (offline; no provider).

Reads the runs listed in execution.jsonl from IVIK_HOME, verifies them, and
writes verification.json, paired-comparison.json and traces.json into the
experiment directory. Every metric is recomputed from the archived worlds with
the laboratory's own strict scorer (ivik.runner.measurement.measure) and
checked against what the run recorded.

Usage: analyze.py EXPERIMENT_DIR IVIK_HOME
"""

import collections
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ivik.candidates.sqlite_fts import SqliteFtsCandidate  # noqa: E402
from ivik.evaluation.strict import aggregate, canonical  # noqa: E402
from ivik.evaluation.uncertainty import interval, quantile  # noqa: E402
from ivik.llm.parsing import parse_answer, parse_search_request  # noqa: E402
from ivik.runner.frontier import _replay_world, replay_frontier  # noqa: E402
from ivik.runner.measurement import measure  # noqa: E402

ARMS = {'A': 'passive (one-shot)', 'B': 'active (iterative, <=3 searches)'}
CATEGORIES = ('direct', 'paraphrase', 'reverse', 'multihop', 'correction', 'unanswerable')
METRICS = ('factual_answer_accuracy', 'abstention_accuracy', 'answerability_accuracy',
           'evidence_recall', 'evidence_precision', 'complete_path_recall')
CONFIGS = {'A': 'config-arm-a-passive.json', 'B': 'config-arm-b-active.json'}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree_hash(root):
    """sha256 over (relative path, file sha256) of every file under ``root``."""
    digest = hashlib.sha256()
    for path in sorted(p for p in Path(root).rglob('*') if p.is_file()):
        digest.update(('%s\0%s\n' % (path.relative_to(root).as_posix(), sha256(path))).encode())
    return digest.hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def mcnemar(b, c):
    """Exact two-sided McNemar p-value for discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [centre - half, centre + half]


def distribution(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {'n': len(values), 'mean': statistics.mean(values), 'p50': quantile(values, 0.5),
            'p90': quantile(values, 0.9), 'p95': quantile(values, 0.95),
            'min': min(values), 'max': max(values)}


def load(experiment, home):
    runs = {}
    for entry in read_jsonl(experiment / 'execution.jsonl'):
        if not entry.get('run_id'):
            continue
        directory = home / 'frontier' / entry['run_id']
        result = json.loads((directory / 'result.json').read_text())
        rows = read_jsonl(directory / 'records.jsonl')
        responses = read_jsonl(directory / 'responses.jsonl')
        world = _replay_world(directory, 1, entry['run_id'])
        calls = collections.defaultdict(list)
        for response in responses:
            calls[response['question_id']].append(response)
        for group in calls.values():
            group.sort(key=lambda r: r['call'])
        records = []
        for row in rows:
            qid = row['question_id']
            m = measure(world['questions'][qid], world['truth'][qid], world['proofs'][qid],
                        world['facts'], row['answer'], row['evidence'],
                        None if row['outcome'] == 'ok' else row['outcome'])
            records.append({'row': row, 'measured': m, 'calls': calls.get(qid, [])})
        runs[(entry['world'], entry['arm'])] = {
            'entry': entry, 'directory': directory, 'result': result,
            'records': records, 'responses': responses, 'world': world}
    return runs


def verify(experiment, home, runs, plan):
    checks = {}
    replay = {}
    for (world, arm), run in sorted(runs.items()):
        lines, code = replay_frontier(run['entry']['run_id'], base=home)
        replay[run['entry']['run_id']] = {'world': world, 'arm': arm, 'exit_code': code,
                                          'match': lines[-1]}
    checks['replay_all_match'] = all(r['match'] == 'MATCH yes' for r in replay.values())
    frozen = {arm: sha256(experiment / name) for arm, name in CONFIGS.items()}
    frozen_sources = {arm: json.loads((experiment / name).read_text())['source_hashes']
                      for arm, name in CONFIGS.items()}
    pairs = []
    for w in plan['worlds']:
        a, b = runs.get((w['world'], 'A')), runs.get((w['world'], 'B'))
        pair = {'world': w['world'], 'seed': w['seed'],
                'runs': {'A': a and a['entry']['run_id'], 'B': b and b['entry']['run_id']}}
        if a and b:
            ha, hb = a['result']['worlds'][0]['hashes'], b['result']['worlds'][0]['hashes']
            files = {}
            for rel in ('public/questions.json', 'private/answers.json',
                        'private/supporting-facts.json', 'private/world.json'):
                files[rel] = sha256(a['directory'] / 'worlds/1' / rel) == sha256(
                    b['directory'] / 'worlds/1' / rel)
            files['corpus/'] = tree_hash(a['directory'] / 'worlds/1/corpus') == tree_hash(
                b['directory'] / 'worlds/1/corpus')
            key = lambda run: [(r['row']['question_id'], r['row']['trial']) for r in run['records']]
            pair.update(
                seeds_match=a['result']['worlds'][0]['seed'] == b['result']['worlds'][0]['seed'] == w['seed'],
                hashes_equal_between_arms=ha == hb,
                hashes_equal_preregistered=ha == w['hashes'],
                archived_files_identical=files,
                question_trial_ids_identical=key(a) == key(b),
                question_count={'A': len(a['records']), 'B': len(b['records']),
                                'preregistered': w['questions']},
                budget_exceeded={'A': a['result']['candidates'][0]['outcomes']['budget_exceeded'],
                                 'B': b['result']['candidates'][0]['outcomes']['budget_exceeded']})
        pairs.append(pair)
    checks['pairs'] = pairs
    checks['all_pairs_complete'] = all(p['runs']['A'] and p['runs']['B'] for p in pairs)
    checks['all_hashes_identical'] = all(
        p.get('hashes_equal_between_arms') and p.get('hashes_equal_preregistered')
        and all(p.get('archived_files_identical', {}).values())
        and p.get('question_trial_ids_identical') and p.get('seeds_match') for p in pairs)
    checks['no_budget_exhaustion'] = all(
        p.get('budget_exceeded') == {'A': 0, 'B': 0} for p in pairs)
    per_run = []
    for (world, arm), run in sorted(runs.items()):
        r = run['result']
        per_run.append({
            'run_id': r['run_id'], 'world': world, 'arm': arm,
            'dataset_role': r['dataset_role'], 'live': r['live'], 'model': r['model'],
            'provider': r['provider'], 'retrieval_mode': r['retrieval_mode'],
            'code_revision': r['code_revision'], 'config_sha256': r.get('config_sha256'),
            'config_matches_frozen_file': r.get('config_sha256') == frozen[arm],
            'source_hashes_match_frozen': r['source_hashes'] == frozen_sources[arm],
            'broker': r['broker'],
            'response_models': sorted({c['response']['model'] for c in run['responses']
                                       if c.get('response')})})
    checks['runs'] = per_run
    checks['single_code_revision'] = len({p['code_revision'] for p in per_run}) == 1
    checks['configs_match_frozen'] = all(p['config_matches_frozen_file'] for p in per_run)
    checks['source_hashes_match_frozen'] = all(p['source_hashes_match_frozen'] for p in per_run)
    checks['frozen_source_hashes_identical_between_arms'] = frozen_sources['A'] == frozen_sources['B']
    checks['broker_isolation_established'] = all(
        p['broker'] == {'backend': 'landlock', 'established': True, 'fail_closed': True}
        for p in per_run)
    settings = {arm: json.loads((experiment / name).read_text())['settings']
                for arm, name in CONFIGS.items()}
    checks['settings_differ_only_in'] = sorted(k for k in settings['A']
                                               if settings['A'][k] != settings['B'][k])
    checks['frozen_config_sha256'] = frozen
    # Recomputed metrics agree with what each run recorded.
    checks['recomputed_metrics_match_recorded'] = all(
        _close(aggregate([x['measured'] for x in run['records']])['metrics'],
               run['result']['candidates'][0]['metrics']) for run in runs.values())
    checks['recomputed_correct_match_recorded'] = all(
        bool(x['measured']['correct']) == bool(x['row']['correct'])
        for run in runs.values() for x in run['records'])
    return {'replay': replay, 'checks': checks}


def _close(a, b):
    for key in a:
        if (a[key] is None) != (b.get(key) is None):
            return False
        if a[key] is not None and abs(a[key] - b[key]) > 1e-12:
            return False
    return True


def searches(record):
    """Per executed search: query, number of new lines shown, whether it matched."""
    out = []
    calls = record['calls']
    for index, call in enumerate(calls):
        text = (call.get('response') or {}).get('text')
        request = parse_search_request(text) if text is not None else None
        if request is None:
            continue
        if index + 1 < len(calls):
            shown = calls[index + 1]['request']['messages'][-1]['content']
            new_lines = 0 if shown.startswith('The search matched no lines.') else \
                len(shown.split('\n\n')[0].splitlines()) - 1
            out.append({'query': request['query'], 'new_lines': new_lines, 'executed': True})
        else:
            # The record ended on this request: refused by the tool limit, or
            # executed and then stopped (context/budget) before another call.
            out.append({'query': request['query'], 'new_lines': None,
                        'executed': record['row']['outcome'] in ('context_exceeded',
                                                                 'budget_exceeded')})
    return out


def attribution(record):
    """Coarse failure class from outcome, answerability, path and answer."""
    row, m = record['row'], record['measured']
    if m['correct']:
        return 'correct'
    if row['outcome'] == 'malformed':
        return 'format:malformed:' + malformed_kind(row['raw_text'])
    if row['outcome'] != 'ok':
        return 'execution:' + row['outcome']
    if not m['available']:
        return 'hallucination:answered_unanswerable'
    abstained = row['answer']['status'] == 'abstain'
    if m['complete_path_recall'] != 1:
        return ('retrieval:incomplete_path_abstained' if abstained
                else 'retrieval:incomplete_path_wrong_answer')
    if abstained:
        return 'reasoning:complete_path_abstained'
    if canonical(row['answer']['value']).startswith(canonical(m['expected'])):
        # Post hoc: the expected value plus a qualifier ("X on the planet Y").
        return 'format:non_atomic_answer_starting_with_expected'
    return 'reasoning:complete_path_wrong_answer'


def malformed_kind(text):
    text = text or ''
    if parse_search_request(text.split('\n')[0]) is not None:
        return 'search_request_then_prose'
    tail = text[text.rfind('{'):] if '{' in text else ''
    if parse_answer(tail) is not None:
        return 'prose_then_valid_answer_' + parse_answer(tail)['status']
    return 'other'


def arm_summary(records):
    measured = [r['measured'] for r in records]
    rows = [r['row'] for r in records]
    summary = aggregate(measured)
    answerable = [m for m in measured if m['available']]
    unanswerable = [m for m in measured if not m['available']]
    correct = sum(bool(m['correct']) for m in measured)
    calls = [len(r['calls']) for r in records]
    summary.update({
        'records': len(records),
        'answerable': len(answerable), 'unanswerable': len(unanswerable),
        'factual_correct': sum(bool(m['correct']) for m in answerable),
        'factual_wilson95': wilson(sum(bool(m['correct']) for m in answerable), len(answerable)),
        'abstention_correct': sum(bool(m['correct']) for m in unanswerable),
        'overall_correct': correct, 'overall_accuracy': correct / len(measured),
        'overall_wilson95': wilson(correct, len(measured)),
        'outcomes': dict(collections.Counter(r['outcome'] for r in rows)),
        'attribution': dict(collections.Counter(attribution(r) for r in records)),
        'scorer_failure_class': dict(collections.Counter(
            str(m['failure_class']) for m in measured)),
        'malformed_kinds': dict(collections.Counter(
            malformed_kind(r['row']['raw_text']) for r in records
            if r['row']['outcome'] == 'malformed')),
        'post_hoc_lenient_factual': {
            'note': 'NOT the scoring contract: also credits an answer whose canonical form '
                    'starts with the expected value',
            'correct': sum(bool(r['measured']['correct'])
                           or attribution(r) == 'format:non_atomic_answer_starting_with_expected'
                           for r in records if r['measured']['available']),
            'of': len(answerable)},
        'latency_ms': {k: distribution([r[k + '_latency_ms'] for r in rows])
                       for k in ('retrieval', 'model', 'end_to_end')},
        'usage': {'inference_calls': sum(calls),
                  'calls_per_question': distribution(calls),
                  'search_calls': sum(r['tool_calls'] for r in rows),
                  'input_tokens': sum(r['input_tokens'] for r in rows),
                  'output_tokens': sum(r['output_tokens'] for r in rows),
                  'input_tokens_per_question': distribution([r['input_tokens'] for r in rows]),
                  'output_tokens_per_question': distribution([r['output_tokens'] for r in rows]),
                  'cost_usd': sum(r['cost_usd'] for r in rows),
                  'cost_usd_per_question': sum(r['cost_usd'] for r in rows) / len(rows)},
        'search_depth': dict(sorted(collections.Counter(r['tool_calls'] for r in rows).items())),
    })
    by_depth = {}
    for depth in sorted({r['tool_calls'] for r in rows}):
        group = [r for r in records if r['row']['tool_calls'] == depth]
        by_depth[str(depth)] = {
            'records': len(group),
            'overall_accuracy': sum(bool(r['measured']['correct']) for r in group) / len(group),
            'categories': dict(collections.Counter(r['row']['category'] for r in group))}
    summary['by_search_depth'] = by_depth
    cross = collections.Counter()
    for m in answerable:
        cross['path_%s_correct_%s' % ('complete' if m['complete_path_recall'] == 1 else 'incomplete',
                                      bool(m['correct']))] += 1
    summary['path_vs_correct_answerable'] = dict(sorted(cross.items()))
    summary['by_category'] = {}
    for category in CATEGORIES:
        group = [r for r in records if r['row']['category'] == category]
        agg = aggregate([r['measured'] for r in group])
        agg['records'] = len(group)
        agg['correct'] = sum(bool(r['measured']['correct']) for r in group)
        agg['accuracy'] = agg['correct'] / len(group) if group else None
        summary['by_category'][category] = agg
    all_searches = [s for r in records for s in searches(r) if s['executed']]
    summary['searches'] = {
        'executed': len(all_searches),
        'zero_new_lines': sum(s['new_lines'] == 0 for s in all_searches),
        'records_with_zero_hit_search': sum(any(s['executed'] and s['new_lines'] == 0
                                                for s in searches(r)) for r in records),
        'new_lines_per_search': distribution([s['new_lines'] for s in all_searches
                                              if s['new_lines'] is not None]),
        'query_words': distribution([len(s['query'].split()) for s in all_searches]),
    }
    return summary


def paired(runs, plan):
    a = {(w, r['row']['question_id']): r for (w, arm), run in runs.items() if arm == 'A'
         for r in run['records']}
    b = {(w, r['row']['question_id']): r for (w, arm), run in runs.items() if arm == 'B'
         for r in run['records']}
    keys = sorted(set(a) & set(b))
    out = {'pairs': len(keys), 'unpaired': len(set(a) ^ set(b))}
    for label, subset in (('overall', keys),
                          ('answerable', [k for k in keys if a[k]['measured']['available']]),
                          ('unanswerable', [k for k in keys if not a[k]['measured']['available']])):
        table = collections.Counter((bool(a[k]['measured']['correct']),
                                     bool(b[k]['measured']['correct'])) for k in subset)
        rescued, lost = table[(False, True)], table[(True, False)]
        out[label] = {'n': len(subset), 'both_correct': table[(True, True)],
                      'both_wrong': table[(False, False)], 'rescued_by_B': rescued,
                      'lost_by_B': lost, 'net': rescued - lost,
                      'difference_B_minus_A': (rescued - lost) / len(subset) if subset else None,
                      'mcnemar_exact_p': mcnemar(rescued, lost)}
    out['by_category'] = {}
    for category in CATEGORIES:
        subset = [k for k in keys if a[k]['row']['category'] == category]
        table = collections.Counter((bool(a[k]['measured']['correct']),
                                     bool(b[k]['measured']['correct'])) for k in subset)
        out['by_category'][category] = {
            'n': len(subset), 'A_correct': table[(True, True)] + table[(True, False)],
            'B_correct': table[(True, True)] + table[(False, True)],
            'rescued_by_B': table[(False, True)], 'lost_by_B': table[(True, False)],
            'mcnemar_exact_p': mcnemar(table[(False, True)], table[(True, False)])}
    detail = lambda k, r: {'world': k[0], 'question_id': k[1], 'category': r['row']['category'],
                           'question': r['row']['question'], 'as_of': r['row']['as_of'],
                           'expected': r['row']['expected']}
    describe = lambda r: {'outcome': r['row']['outcome'], 'answer': r['row']['answer'],
                          'raw_text': r['row']['raw_text'] if r['row']['outcome'] != 'ok' else None,
                          'searches': r['row']['tool_calls'],
                          'complete_path': r['measured']['complete_path_recall'],
                          'evidence_recall': r['measured']['evidence_recall'],
                          'attribution': attribution(r)}
    out['rescued_questions'] = [dict(detail(k, a[k]), A=describe(a[k]), B=describe(b[k]))
                                for k in keys if not a[k]['measured']['correct']
                                and b[k]['measured']['correct']]
    out['lost_questions'] = [dict(detail(k, a[k]), A=describe(a[k]), B=describe(b[k]))
                             for k in keys if a[k]['measured']['correct']
                             and not b[k]['measured']['correct']]
    out['both_wrong_questions'] = [dict(detail(k, a[k]), A=describe(a[k]), B=describe(b[k]))
                                   for k in keys if not a[k]['measured']['correct']
                                   and not b[k]['measured']['correct']]
    # World-level paired differences: the laboratory's world-cluster bootstrap.
    worlds = {}
    for w in plan['worlds']:
        ra, rb = runs.get((w['world'], 'A')), runs.get((w['world'], 'B'))
        if not (ra and rb):
            continue
        ma, mb = (aggregate([x['measured'] for x in r['records']])['metrics'] for r in (ra, rb))
        oa, ob = (sum(bool(x['measured']['correct']) for x in r['records']) / len(r['records'])
                  for r in (ra, rb))
        ua, ub = (r['result']['candidates'][0] for r in (ra, rb))
        worlds[w['world']] = {'seed': w['seed'],
                              'A': dict(ma, overall_accuracy=oa, cost_usd=ua['cost_usd'],
                                        calls=ua['calls'], tool_calls=ua['tool_calls']),
                              'B': dict(mb, overall_accuracy=ob, cost_usd=ub['cost_usd'],
                                        calls=ub['calls'], tool_calls=ub['tool_calls'])}
    out['by_world'] = worlds
    bootstrap = {}
    for metric in METRICS + ('overall_accuracy',):
        per_a = [worlds[w]['A'][metric] for w in worlds if worlds[w]['A'][metric] is not None]
        per_b = [worlds[w]['B'][metric] for w in worlds if worlds[w]['B'][metric] is not None]
        deltas = [worlds[w]['B'][metric] - worlds[w]['A'][metric] for w in worlds
                  if worlds[w]['A'][metric] is not None and worlds[w]['B'][metric] is not None]
        bootstrap[metric] = {
            'A': dict(interval(per_a), stdev=statistics.pstdev(per_a) if per_a else None,
                      min=min(per_a, default=None), max=max(per_a, default=None)),
            'B': dict(interval(per_b), stdev=statistics.pstdev(per_b) if per_b else None,
                      min=min(per_b, default=None), max=max(per_b, default=None)),
            'B_minus_A': dict(interval(deltas), per_world=deltas,
                              worlds_B_better=sum(d > 0 for d in deltas),
                              worlds_equal=sum(d == 0 for d in deltas),
                              worlds_A_better=sum(d < 0 for d in deltas))}
    out['world_bootstrap'] = {
        'method': 'ivik.evaluation.uncertainty.interval: percentile bootstrap over worlds',
        'replicates': 5000, 'seed': 20261202, 'worlds': len(worlds),
        'caveat': 'five worlds: the percentile bootstrap understates uncertainty at this n',
        'metrics': bootstrap}
    return out


def marginal(summary_a, summary_b, pairs):
    ua, ub = summary_a['usage'], summary_b['usage']
    n = summary_a['records']
    d_acc = summary_b['overall_accuracy'] - summary_a['overall_accuracy']
    d_fact = (summary_b['metrics']['factual_answer_accuracy']
              - summary_a['metrics']['factual_answer_accuracy'])
    d_calls = (ub['inference_calls'] - ua['inference_calls']) / n
    d_cost = (ub['cost_usd'] - ua['cost_usd']) / n
    d_sec = (summary_b['latency_ms']['end_to_end']['mean']
             - summary_a['latency_ms']['end_to_end']['mean']) / 1000
    net = pairs['overall']['net']
    per = lambda x, y: x / y if y else None
    return {
        'delta_overall_accuracy': d_acc, 'delta_factual_accuracy': d_fact,
        'extra_calls_per_question': d_calls, 'extra_cost_usd_per_question': d_cost,
        'extra_end_to_end_seconds_per_question': d_sec,
        'overall_accuracy_points_per_extra_call': per(100 * d_acc, d_calls),
        'overall_accuracy_points_per_extra_dollar_per_question': per(100 * d_acc, d_cost),
        'overall_accuracy_points_per_extra_second': per(100 * d_acc, d_sec),
        'net_correct_answers': net,
        'extra_calls_per_net_correct_answer': per(d_calls * n, net),
        'extra_dollars_per_net_correct_answer': per(d_cost * n, net),
        'extra_seconds_per_net_correct_answer': per(d_sec * n, net)}


def traces(runs):
    """Deterministically chosen traces: the first record (world, question order) per kind."""
    b = {(w, r['row']['question_id']): r for (w, arm), run in sorted(runs.items())
         if arm == 'B' for r in run['records']}
    a = {(w, r['row']['question_id']): r for (w, arm), run in sorted(runs.items())
         if arm == 'A' for r in run['records']}
    kinds = collections.OrderedDict([
        ('multihop_success_multi_search', lambda k: b[k]['row']['category'] == 'multihop'
         and b[k]['measured']['correct'] and b[k]['row']['tool_calls'] >= 2),
        ('rescued_by_active_recall', lambda k: b[k]['measured']['correct']
         and not a[k]['measured']['correct']),
        ('lost_by_active_recall', lambda k: a[k]['measured']['correct']
         and not b[k]['measured']['correct']),
        ('active_failure_with_zero_hit_search', lambda k: not b[k]['measured']['correct']
         and any(s['new_lines'] == 0 for s in searches(b[k]) if s['executed'])),
        ('active_reasoning_failure_complete_path', lambda k: attribution(b[k]).startswith('reasoning')),
        ('active_non_atomic_answer', lambda k: attribution(b[k])
         == 'format:non_atomic_answer_starting_with_expected'),
        ('active_malformed', lambda k: b[k]['row']['outcome'] == 'malformed'),
        ('active_tool_limit', lambda k: b[k]['row']['outcome'] == 'tool_limit'),
        ('active_hallucination', lambda k: attribution(b[k]).startswith('hallucination')),
        ('passive_malformed', lambda k: a[k]['row']['outcome'] == 'malformed'),
    ])
    out = {}
    for kind, test in kinds.items():
        matches = [k for k in sorted(b) if k in a and test(k)]
        if not matches:
            out[kind] = {'count': 0}
            continue
        k = matches[0]
        out[kind] = {'count': len(matches), 'world': k[0], 'question_id': k[1],
                     'category': b[k]['row']['category'], 'question': b[k]['row']['question'],
                     'as_of': b[k]['row']['as_of'], 'expected': b[k]['row']['expected'],
                     'A': _trace(a[k]), 'B': _trace(b[k])}
    return out


def _trace(record):
    steps = []
    for call in record['calls']:
        last = call['request']['messages'][-1]['content']
        text = (call.get('response') or {}).get('text')
        steps.append({'call': call['call'], 'shown_to_model': last,
                      'model_reply': text, 'input_tokens': call['input_tokens'],
                      'output_tokens': call['output_tokens'],
                      'latency_ms': round(call['latency_ms'], 1)})
    return {'outcome': record['row']['outcome'], 'answer': record['row']['answer'],
            'correct': bool(record['measured']['correct']),
            'complete_path': record['measured']['complete_path_recall'],
            'evidence_recall': record['measured']['evidence_recall'],
            'evidence_precision': record['measured']['evidence_precision'],
            'attribution': attribution(record), 'steps': steps}


def main(experiment, home):
    experiment, home = Path(experiment).resolve(), Path(home).resolve()
    plan = json.loads((experiment / 'seeds.json').read_text())
    runs = load(experiment, home)
    verification = verify(experiment, home, runs, plan)
    summaries = {arm: arm_summary([r for (w, a), run in sorted(runs.items()) if a == arm
                                   for r in run['records']]) for arm in ARMS}
    pairs = paired(runs, plan)
    result = {'experiment': 'IVIK Experiment 003 - Active Recall',
              'design': 'preregistered paired pilot (development-role worlds)',
              'arms': ARMS, 'summary': summaries, 'paired': pairs,
              'marginal': marginal(summaries['A'], summaries['B'], pairs),
              'spend_usd': {'preflight': json.loads((experiment / 'preflight.json').read_text())['cost_usd'],
                            'runs': sum(s['usage']['cost_usd'] for s in summaries.values())},
              'reference_experiment_002': {
                  'run': 'fr-0002', 'note': 'historical reference only; different worlds',
                  'llm-sqlite-fts': {'factual_answer_accuracy': 0.625, 'abstention_accuracy': 1.0,
                                     'evidence_recall': 0.71875, 'complete_path_recall': 0.625,
                                     'avg_end_to_end_latency_ms': 893.105782084729,
                                     'cost_usd': 0.064698, 'questions': 58}}}
    result['post_hoc_search_diagnostics'] = search_diagnostics(runs)
    result['spend_usd']['total'] = result['spend_usd']['preflight'] + result['spend_usd']['runs']
    for name, data in (('verification.json', verification),
                       ('paired-comparison.json', result), ('traces.json', traces(runs))):
        (experiment / name).write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')
    checks = verification['checks']
    for key in ('replay_all_match', 'all_pairs_complete', 'all_hashes_identical',
                'no_budget_exhaustion', 'single_code_revision', 'configs_match_frozen',
                'source_hashes_match_frozen', 'frozen_source_hashes_identical_between_arms',
                'broker_isolation_established', 'recomputed_metrics_match_recorded',
                'recomputed_correct_match_recorded', 'settings_differ_only_in'):
        print('CHECK %s %s' % (key, checks[key]))



def search_diagnostics(runs):
    """Post hoc: re-execute every logged Arm-B query offline against its archived corpus.

    Uses the sqlite-fts candidate in-process (no provider, no network) to count
    raw phrase matches with the record's as_of, so an empty result can be told
    apart from a result whose lines had all been shown already.
    """
    by_words, by_category = collections.defaultdict(collections.Counter), \
        collections.defaultdict(collections.Counter)
    raw_zero, duplicate_only, examples = 0, 0, collections.defaultdict(list)
    for (world, arm), run in sorted(runs.items()):
        if arm != 'B':
            continue
        with tempfile.TemporaryDirectory() as work:
            index = SqliteFtsCandidate()
            index.ingest(str(run['directory'] / 'worlds/1/corpus'), {'work_dir': work})
            try:
                for record in run['records']:
                    as_of, category = record['row']['as_of'], record['row']['category']
                    for item in searches(record):
                        if not item['executed']:
                            continue
                        hits = index.search(item['query'], as_of)
                        words = len(item['query'].split())
                        bucket = str(words) if words < 4 else '4+'
                        by_words[bucket]['searches'] += 1
                        by_words[bucket]['no_raw_match'] += not hits
                        by_category[category]['searches'] += 1
                        by_category[category]['no_raw_match'] += not hits
                        raw_zero += not hits
                        duplicate_only += bool(hits) and item['new_lines'] == 0
                        if not hits and len(examples[bucket]) < 5:
                            examples[bucket].append(item['query'])
            finally:
                index.close()
    return {'note': 'post hoc; sqlite-fts search is an exact-phrase FTS5 match',
            'by_query_words': dict(sorted(by_words.items())),
            'by_category': dict(by_category), 'no_raw_match': raw_zero,
            'all_lines_already_shown': duplicate_only,
            'examples_no_match': dict(examples)}


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
