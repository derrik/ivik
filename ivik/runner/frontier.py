"""End-to-end frontier-LLM evaluation on V3 worlds.

The controller owns worlds, ground truth and scoring. Models are reached only
through the isolated broker, with instructions, settings, the question text,
as_of and permitted document text.
"""

import hashlib
import json
import math
from pathlib import Path
import re
import time

from ivik import registry
from ivik.benchmark import build_benchmark, dump_json
from ivik.evaluation.strict import aggregate
from ivik.llm.client import Broker, BrokerError
from ivik.llm.mock import DEFAULT_MODEL, validate_script
from ivik.llm.parsing import parse_answer
from ivik.llm.prompt import SYSTEM_PROMPT, user_message
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation.facts import FactIndex, validate_paths
from ivik.world import dump_world, generate_world

from .experiment import code_revision
from .measurement import measure, source_hashes

MODES = {'llm-none': 'closed-book', 'llm-corpus': 'full-corpus'}
OUTCOMES = ('ok', 'malformed', 'refusal', 'timeout', 'provider_error',
            'context_exceeded', 'budget_exceeded', 'tool_limit', 'retrieval_error')
LATENCIES = ('retrieval', 'model', 'end_to_end')


class FrontierError(ValueError):
    pass


def parse_candidates(text):
    names = [n.strip() for n in text.split(',') if n.strip()]
    for name in names:
        if name not in MODES:
            raise FrontierError('unknown candidate: %s' % name)
    if not names:
        raise FrontierError('no candidates given')
    if len(names) != len(set(names)):
        raise FrontierError('candidate names must be unique')
    return names


def load_mock_script(path):
    try:
        with open(path, 'rb') as handle:
            return validate_script(json.loads(handle.read().decode('utf-8')))
    except (OSError, ValueError, RecursionError) as exc:
        raise FrontierError('invalid mock script') from exc


def _check_settings(config):
    if config['trials'] < 1:
        raise FrontierError('--trials must be at least 1')
    if config['max_output_tokens'] < 1:
        raise FrontierError('--max-output-tokens must be at least 1')
    if config['max_context_chars'] < 0:
        raise FrontierError('--max-context-chars must not be negative')
    if not (math.isfinite(config['timeout']) and config['timeout'] > 0):
        raise FrontierError('--timeout must be positive')
    for key in ('temperature', 'input_price_per_mtok', 'output_price_per_mtok'):
        value = config[key]
        if value is not None and not (math.isfinite(value) and value >= 0):
            raise FrontierError('--%s must be a non-negative number' % key.replace('_', '-'))


def permitted_documents(documents, as_of):
    """Text of every document dated ``Year <= as_of``; undated ones are excluded."""
    texts = []
    for name in sorted(documents):
        match = re.search(r'^Year: (\d+)$', documents[name], re.M)
        if match and int(match[1]) <= as_of:
            texts.append(documents[name])
    return '\n'.join(texts)


def build_world(seed, size, mutations, per_category):
    world = generate_world(seed, size, mutations)
    documents = get_renderer('template').render(world)
    questions, answers, _ = build_benchmark(world, per_category, 3)
    issues, proofs = validate_paths(world, questions, answers, documents)
    if issues:
        raise FrontierError('independent validation failed: ' + '; '.join(issues))
    files = {'private/world.json': dump_world(world),
             'private/answers.json': dump_json(answers),
             'private/supporting-facts.json': dump_json(proofs),
             'public/questions.json': dump_json(questions)}
    return {'seed': seed, 'documents': documents, 'questions': questions,
            'truth': {a['id']: a for a in answers}, 'proofs': proofs,
            'facts': FactIndex(documents), 'files': files,
            'hashes': {'world': hashlib.sha256(files['private/world.json']).hexdigest(),
                       'corpus': corpus_hash(documents),
                       'benchmark': hashlib.sha256(files['public/questions.json']).hexdigest()}}


def _write_world(directory, world):
    for name, data in world['files'].items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    write_corpus(world['documents'], directory / 'corpus')


def _allocate(base):
    root = Path(base) / 'frontier'
    root.mkdir(parents=True, exist_ok=True)
    number = max((int(m[1]) for m in (re.fullmatch(r'fr-(\d{4,})', p.name)
                                      for p in root.iterdir()) if m), default=0)
    while True:
        number += 1
        run_id = 'fr-%04d' % number
        try:
            (root / run_id).mkdir()
            return run_id, root / run_id
        except FileExistsError:
            continue


def _cost(config, input_tokens, output_tokens):
    prices = config['input_price_per_mtok'], config['output_price_per_mtok']
    if None in prices or input_tokens is None or output_tokens is None:
        return None
    return (input_tokens * prices[0] + output_tokens * prices[1]) / 1e6


def _total(items, key):
    return sum(item[key] or 0 for item in items)


def _ask(broker, config, system, content):
    """One provider call; returns (request, broker reply)."""
    request = {'model': config['model'], 'system': system,
               'messages': [{'role': 'user', 'content': content}],
               'max_output_tokens': config['max_output_tokens'],
               'temperature': config['temperature']}
    return request, broker.call(request, config['timeout'])


def _answer_question(broker, config, name, world, question):
    """Return (outcome, answer, raw_text, calls) for one record."""
    documents = None
    if name == 'llm-corpus':
        documents = permitted_documents(world['documents'], question['as_of'])
        if len(documents) > config['max_context_chars']:
            return 'context_exceeded', None, None, []
    content = user_message(question['question'], question['as_of'], documents)
    request, reply = _ask(broker, config, config['system_prompt'], content)
    response = reply['response']
    usage = response or {}
    tokens = usage.get('input_tokens'), usage.get('output_tokens')
    call = {'request': request,
            'response': None if response is None else {
                k: response.get(k) for k in ('text', 'stop_reason', 'model', 'raw', 'metadata')},
            'error': reply['error'], 'latency_ms': reply['latency_ms'],
            'input_tokens': tokens[0], 'output_tokens': tokens[1],
            'cost_usd': _cost(config, *tokens)}
    if response is None:
        return reply['outcome'], None, None, [call]
    text = response.get('text')
    if response.get('refusal'):
        return 'refusal', None, text, [call]
    answer = parse_answer(text)
    return ('ok' if answer else 'malformed'), answer, text, [call]


def _summary(name, records, ingestion, storage, config):
    measured = [r['measured'] for r in records]
    priced = None not in (config['input_price_per_mtok'], config['output_price_per_mtok'])
    result = {'name': name, 'mode': MODES[name], 'ingestion_seconds': ingestion,
              'storage_bytes': storage}
    for kind in LATENCIES:
        key = kind + '_latency_ms'
        result['avg_' + key] = _total([r['row'] for r in records], key) / len(records) if records else 0.0
    rows = [r['row'] for r in records]
    result.update(
        calls=sum(r['calls'] for r in records), tool_calls=_total(rows, 'tool_calls'),
        input_tokens=_total(rows, 'input_tokens'), output_tokens=_total(rows, 'output_tokens'),
        cost_usd=_total(rows, 'cost_usd') if priced else None,
        outcomes={o: sum(r['outcome'] == o for r in rows) for o in OUTCOMES},
        metrics=aggregate(measured)['metrics'])
    return result


def _number(value, digits=3):
    return 'n/a' if value is None else '%.*f' % (digits, value)


def candidate_lines(candidate, records, trials):
    """CANDIDATE, OUTCOMES and USAGE lines; ``records`` are records.jsonl rows."""
    name, metrics = candidate['name'], candidate['metrics']
    mine = [r for r in records if r['candidate'] == name]
    accuracy = sum(r['correct'] for r in mine) / len(mine) if mine else None
    return [
        'CANDIDATE %s mode=%s trials=%d responses=%d accuracy=%s factual=%s abstention=%s '
        'evidence_recall=%s evidence_precision=%s path_recall=%s failures=%d'
        % (name, candidate['mode'], trials, len(mine), _number(accuracy),
           _number(metrics['factual_answer_accuracy']), _number(metrics['abstention_accuracy']),
           _number(metrics['evidence_recall']), _number(metrics['evidence_precision']),
           _number(metrics['complete_path_recall']),
           sum(r['outcome'] != 'ok' for r in mine)),
        'OUTCOMES %s %s' % (name, ' '.join('%s=%d' % (o, candidate['outcomes'][o]) for o in OUTCOMES)),
        'USAGE %s calls=%d tool_calls=%d input_tokens=%d output_tokens=%d cost_usd=%s'
        % (name, candidate['calls'], candidate['tool_calls'], candidate['input_tokens'],
           candidate['output_tokens'], _number(candidate['cost_usd'], 6)),
    ]


def run_frontier(seed, size=5, mutations=4, per_category=5,
                 candidates='llm-none,llm-corpus', trials=1, provider='mock', model=None,
                 temperature=None, max_output_tokens=256, timeout=60.0,
                 max_context_chars=200000, input_price_per_mtok=None,
                 output_price_per_mtok=None, mock_script=None, base=None):
    """Run the evaluation, write its artifacts and return the stdout lines."""
    names = parse_candidates(candidates)
    if mock_script is not None and provider != 'mock':
        raise FrontierError('invalid mock script')
    if provider != 'mock':
        raise FrontierError('provider not supported yet: %s' % provider)
    script = None if mock_script is None else load_mock_script(mock_script)
    config = {
        'seed': seed, 'size': size, 'mutations': mutations, 'per_category': per_category,
        'candidates': names, 'retrieval_mode': 'one-shot', 'trials': trials,
        'provider': provider, 'model': DEFAULT_MODEL if model is None else model,
        'temperature': temperature, 'max_output_tokens': max_output_tokens,
        'timeout': timeout, 'max_context_chars': max_context_chars, 'max_tool_calls': 3,
        'max_calls': None, 'max_cost_usd': None,
        'input_price_per_mtok': input_price_per_mtok,
        'output_price_per_mtok': output_price_per_mtok,
        'mock_script': mock_script, 'live': False, 'system_prompt': SYSTEM_PROMPT,
    }
    _check_settings(config)
    base = Path(base or registry.home()).resolve()
    package = Path(__file__).resolve().parents[1]
    worlds = [build_world(seed, size, mutations, per_category)]
    sources = source_hashes()
    try:
        # Established before anything is written: no broker, no run.
        broker = Broker(provider, script, forbidden=[
            base, package / 'evaluation', package / 'validation'])
        with broker:
            run_id, directory = _allocate(base)
            summaries, rows = _execute(broker, config, names, worlds, directory)
            security = broker.security
    except BrokerError as exc:
        raise FrontierError(str(exc)) from exc
    result = {
        'run_id': run_id, 'dataset_role': 'development', 'provider': provider,
        'model': config['model'], 'live': False,
        'retrieval_mode': config['retrieval_mode'], 'config': config,
        'worlds': [{'seed': w['seed'], 'hashes': w['hashes']} for w in worlds],
        'candidates': summaries, 'broker': security,
        'reproducibility': {'dataset': 'deterministic',
                            'model_responses': 'deterministic' if provider == 'mock' else 'stochastic'},
        'code_revision': code_revision(), 'source_hashes': sources,
    }
    path = directory / 'result.json'
    path.write_text(json.dumps(result, sort_keys=True) + '\n', encoding='utf-8')
    lines = ['FRONTIER %s role=development provider=%s model=%s mode=%s live=no'
             % (run_id, provider, config['model'], config['retrieval_mode'])]
    lines += ['WORLD seed=%d questions=%d' % (w['seed'], len(w['questions'])) for w in worlds]
    for summary in summaries:
        lines += candidate_lines(summary, rows, trials)
    lines.append('RESULT %s' % path)
    return lines


def _execute(broker, config, names, worlds, directory):
    """Call order: world, candidate, trial, question. Appends artifacts as it goes."""
    collected = {name: [] for name in names}
    ingestion = {name: 0.0 for name in names}
    storage = {name: 0 for name in names}
    rows = []
    with open(directory / 'responses.jsonl', 'w', encoding='utf-8') as responses, \
            open(directory / 'records.jsonl', 'w', encoding='utf-8') as records:
        for number, world in enumerate(worlds, 1):
            _write_world(directory / 'worlds' / str(number), world)
            for name in names:
                if name == 'llm-corpus':
                    started = time.perf_counter()
                    storage[name] += sum(len(t.encode()) for t in world['documents'].values())
                    ingestion[name] += time.perf_counter() - started
                for trial in range(1, config['trials'] + 1):
                    for question in world['questions']:
                        common = {'world': number, 'candidate': name, 'mode': MODES[name],
                                  'trial': trial, 'question_id': question['id']}
                        started = time.perf_counter()
                        outcome, answer, text, calls = _answer_question(
                            broker, config, name, world, question)
                        elapsed = (time.perf_counter() - started) * 1000
                        for index, call in enumerate(calls, 1):
                            responses.write(json.dumps(dict(common, call=index, **call)) + '\n')
                        measured = measure(
                            question, world['truth'][question['id']],
                            world['proofs'][question['id']], world['facts'], answer, None,
                            None if outcome == 'ok' else outcome)
                        priced = None not in (config['input_price_per_mtok'],
                                              config['output_price_per_mtok'])
                        row = dict(
                            common, category=question['category'], question=question['question'],
                            as_of=question['as_of'], outcome=outcome, answer=answer,
                            raw_text=text, evidence=None, expected=measured['expected'],
                            correct=measured['correct'], retrieval_latency_ms=0.0,
                            model_latency_ms=sum(c['latency_ms'] for c in calls),
                            end_to_end_latency_ms=elapsed,
                            input_tokens=_total(calls, 'input_tokens'),
                            output_tokens=_total(calls, 'output_tokens'), tool_calls=0,
                            cost_usd=_total(calls, 'cost_usd') if priced else None)
                        records.write(json.dumps(row) + '\n')
                        rows.append(row)
                        collected[name].append(
                            {'row': row, 'measured': measured, 'calls': len(calls)})
    count = len(worlds)
    return [_summary(name, collected[name], ingestion[name] / count,
                     storage[name] // count, config) for name in names], rows
