"""End-to-end frontier-LLM evaluation on V3 worlds.

The controller owns worlds, ground truth and scoring. Models are reached only
through the isolated broker, with instructions, settings, the question text,
as_of and permitted document text. Retrieval candidates use the existing
grep/sqlite-fts workers; every citation they return is checked against the
permitted corpus (``Year <= as_of``) and only those lines are sent.
"""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

from ivik import registry
from ivik.benchmark import build_benchmark, dump_json
from ivik.candidates.common import is_content_line
from ivik.evaluation.strict import aggregate
from ivik.llm.client import Broker, BrokerError
from ivik.llm.http_provider import ENDPOINTS, LIVE_PROVIDERS, validate_endpoint
from ivik.llm.base import ProviderError
from ivik.llm.mock import DEFAULT_MODEL, validate_script
from ivik.llm.parsing import parse_answer, parse_search_request
from ivik.llm.prompt import (SYSTEM_PROMPT, retrieved_message, search_offer_message,
                             user_message)
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation.facts import FactIndex, validate_paths
from ivik.world import dump_world, generate_world

from .experiment import code_revision
from .measurement import measure, source_hashes
from .process import CandidateProcess, WorkerError

#: Labels of the candidates that never retrieve.
MODES = {'llm-none': 'closed-book', 'llm-corpus': 'full-corpus'}
#: Retrieval candidates and the offline worker that serves them.
RETRIEVAL_WORKERS = {'llm-grep': 'grep', 'llm-sqlite-fts': 'sqlite-fts'}
RETRIEVAL_MODES = ('one-shot', 'iterative')
DEFAULT_CANDIDATES = {'one-shot': 'llm-none,llm-corpus,llm-grep,llm-sqlite-fts',
                      'iterative': 'llm-grep,llm-sqlite-fts'}
OUTCOMES = ('ok', 'malformed', 'refusal', 'timeout', 'provider_error',
            'context_exceeded', 'budget_exceeded', 'tool_limit', 'retrieval_error')
LATENCIES = ('retrieval', 'model', 'end_to_end')
#: Printed instead of running, when a live run has no credential.
UNEXECUTED = 'LIVE unexecuted: IVIK_LLM_API_KEY not set'


class FrontierError(ValueError):
    pass


class Budget:
    """The run-wide call and cost limit, applied before a call is made.

    A call is skipped when the call count has reached ``max_calls`` or when the
    reservation for it does not fit in what is left of ``max_cost_usd``. A
    reservation is the worst case for the request: its prompt bytes at the
    input price plus ``max_output_tokens`` at the output price.
    """

    def __init__(self, config):
        self.max_calls = config['max_calls']
        self.max_cost = config['max_cost_usd']
        self.prices = (config['input_price_per_mtok'], config['output_price_per_mtok'])
        self.max_output_tokens = config['max_output_tokens']
        self.calls = 0
        self.spent = 0.0

    def reservation(self, request):
        """Worst-case cost of ``request``, or None when cost is not tracked."""
        if self.max_cost is None or None in self.prices:
            return None
        text = request['system'] + ''.join(str(m.get('content', ''))
                                           for m in request['messages'])
        return ((len(text.encode('utf-8', 'surrogatepass')) * self.prices[0]
                 + self.max_output_tokens * self.prices[1]) / 1e6)

    def check(self, request):
        """``(allowed, reservation)`` for the call about to be made."""
        reservation = self.reservation(request)
        if self.max_calls is not None and self.calls >= self.max_calls:
            return False, reservation
        if reservation is not None and self.spent + reservation > self.max_cost:
            return False, reservation
        return True, reservation

    def record(self, cost_usd, reservation):
        """Account for a call that was actually made."""
        self.calls += 1
        self.spent += cost_usd if cost_usd is not None else (reservation or 0.0)


def candidate_mode(name, retrieval_mode):
    """Record label: closed-book / full-corpus, else the retrieval mode."""
    return MODES.get(name, retrieval_mode)


def parse_candidates(text, retrieval_mode='one-shot'):
    names = [n.strip() for n in text.split(',') if n.strip()]
    for name in names:
        if name not in MODES and name not in RETRIEVAL_WORKERS:
            raise FrontierError('unknown candidate: %s' % name)
    if not names:
        raise FrontierError('no candidates given')
    if len(names) != len(set(names)):
        raise FrontierError('candidate names must be unique')
    if retrieval_mode not in RETRIEVAL_MODES:
        raise FrontierError('--retrieval-mode must be one-shot or iterative')
    if retrieval_mode == 'iterative' and any(n not in RETRIEVAL_WORKERS for n in names):
        raise FrontierError('iterative mode supports only llm-grep,llm-sqlite-fts')
    return names


def load_mock_script(path):
    try:
        with open(path, 'rb') as handle:
            return validate_script(json.loads(handle.read().decode('utf-8')))
    except (OSError, ValueError, RecursionError) as exc:
        raise FrontierError('invalid mock script') from exc


def _check_settings(config):  # noqa: C901 - one place for every option check
    if config['trials'] < 1:
        raise FrontierError('--trials must be at least 1')
    if config['max_output_tokens'] < 1:
        raise FrontierError('--max-output-tokens must be at least 1')
    if config['max_context_chars'] < 0:
        raise FrontierError('--max-context-chars must not be negative')
    if config['max_tool_calls'] < 0:
        raise FrontierError('--max-tool-calls must not be negative')
    for key in ('temperature', 'input_price_per_mtok', 'output_price_per_mtok'):
        value = config[key]
        if value is not None and not (math.isfinite(value) and value >= 0):
            raise FrontierError('--%s must be a non-negative number' % key.replace('_', '-'))
    if not (math.isfinite(config['timeout']) and config['timeout'] > 0):
        raise FrontierError('--timeout must be positive')
    if config['max_calls'] is not None and config['max_calls'] < 0:
        raise FrontierError('--max-calls must not be negative')
    if config['max_cost_usd'] is not None:
        if not (math.isfinite(config['max_cost_usd']) and config['max_cost_usd'] >= 0):
            raise FrontierError('--max-cost-usd must be a non-negative number')
        if None in (config['input_price_per_mtok'], config['output_price_per_mtok']):
            raise FrontierError('cost limit requires --input-price-per-mtok '
                                'and --output-price-per-mtok')


def _check_live(config):
    """A live run is opt-in, cost-limited, named and reaches a safe endpoint."""
    if config['provider'] == 'mock':
        return
    if not config['live']:
        raise FrontierError('live providers require --live')
    if not (config['max_cost_usd'] is not None and config['max_cost_usd'] > 0):
        raise FrontierError('live runs require --max-cost-usd')
    if not config['model']:
        raise FrontierError('model required')
    try:
        validate_endpoint(config['endpoint'])
    except ProviderError as exc:
        raise FrontierError(str(exc))


def permitted_documents(documents, as_of):
    """Text of every document dated ``Year <= as_of``; undated ones are excluded."""
    texts = []
    for name in sorted(documents):
        match = re.search(r'^Year: (\d+)$', documents[name], re.M)
        if match and int(match[1]) <= as_of:
            texts.append(documents[name])
    return '\n'.join(texts)


class PermittedLines:
    """Index of the corpus lines a model may be shown.

    A line is permitted when its document declares ``Year <= as_of`` and the
    line itself carries content (titles and year headers do not).
    """

    def __init__(self, documents):
        self.years, self.lines = {}, {}
        for name, text in documents.items():
            match = re.search(r'^Year: (\d+)$', text, re.M)
            self.years[name] = int(match[1]) if match else None
            self.lines[name] = text.splitlines()

    def resolve(self, document, line, as_of):
        """(document, line, text) when that citation is permitted, else None."""
        if type(line) is not int:
            return None
        name = document if isinstance(document, str) else None
        if name is None or name not in self.lines:
            return None
        year, lines = self.years[name], self.lines[name]
        if year is None or year > as_of or not 1 <= line <= len(lines):
            return None
        text = lines[line - 1]
        return (name, line, text) if is_content_line(text) else None


def evidence_lines(items, permitted, as_of):
    """Permitted ``(document, line, text)`` tuples from citations or search hits."""
    lines, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        found = permitted.resolve(item.get('document'), item.get('line'), as_of)
        if found is None or (found[0], found[1]) in seen:
            continue
        seen.add((found[0], found[1]))
        lines.append(found)
    return lines


def _evidence_text(lines):
    return '\n'.join(text for _name, _number, text in lines)


def _citations(lines):
    return [{'document': name, 'line': number} for name, number, _text in lines]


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


def _ask(broker, config, messages, budget=None):
    """One provider call; returns ``(recorded call, kind, text)``.

    ``kind`` is 'text' when the model answered, otherwise the outcome to record.
    A call the budget refuses is not made at all: ``call`` is None then.
    """
    request = {'model': config['model'], 'system': config['system_prompt'],
               # A copy: the conversation keeps growing, each call records its own.
               'messages': [dict(message) for message in messages],
               'max_output_tokens': config['max_output_tokens'],
               'temperature': config['temperature']}
    reservation = None
    if budget is not None:
        allowed, reservation = budget.check(request)
        if not allowed:
            return None, 'budget_exceeded', None
    reply = broker.call(request, config['timeout'])
    response = reply['response']
    usage = response or {}
    tokens = usage.get('input_tokens'), usage.get('output_tokens')
    call = {'request': request,
            'response': None if response is None else {
                k: response.get(k) for k in ('text', 'stop_reason', 'model', 'raw', 'metadata')},
            'error': reply['error'], 'latency_ms': reply['latency_ms'],
            'input_tokens': tokens[0], 'output_tokens': tokens[1],
            'cost_usd': _cost(config, *tokens)}
    if budget is not None:
        # Usage when the provider reported it, the reservation otherwise.
        budget.record(call['cost_usd'], reservation)
    if response is None:
        return call, reply['outcome'], None
    text = response.get('text')
    if response.get('refusal'):
        return call, 'refusal', text
    return call, 'text', text


def _result(outcome, answer=None, text=None, calls=(), evidence=None,
            retrieval_ms=0.0, tool_calls=0):
    return {'outcome': outcome, 'answer': answer, 'text': text, 'calls': list(calls),
            'evidence': evidence, 'retrieval_ms': retrieval_ms, 'tool_calls': tool_calls}


def _answer_once(broker, config, content, budget=None):
    """A single-shot record: one call, the answer contract decides."""
    call, kind, text = _ask(broker, config, [{'role': 'user', 'content': content}],
                            budget)
    if kind != 'text':
        return _result(kind, calls=[] if call is None else [call])
    answer = parse_answer(text)
    return _result('ok' if answer else 'malformed', answer, text, [call])


def _record_closed_book(broker, config, world, question, budget=None):
    return _answer_once(broker, config,
                        user_message(question['question'], question['as_of']), budget)


def _record_corpus(broker, config, world, question, budget=None):
    documents = permitted_documents(world['documents'], question['as_of'])
    if len(documents) > config['max_context_chars']:
        return _result('context_exceeded')
    return _answer_once(broker, config,
                        user_message(question['question'], question['as_of'], documents),
                        budget)


def _record_one_shot(broker, config, worker, permitted, question, budget=None):
    """Retrieve with the worker, show the model those lines, ask once."""
    as_of = question['as_of']
    started = time.perf_counter()
    try:
        worker.answer({'question': question['question'], 'as_of': as_of})
        refs = worker.last_evidence_refs()
    except (WorkerError, OSError) as exc:
        return _result('retrieval_error', evidence=[], retrieval_ms=_ms(started))
    retrieval_ms = _ms(started)
    lines = evidence_lines(refs, permitted, as_of)
    if len(_evidence_text(lines)) > config['max_context_chars']:
        return _result('context_exceeded', evidence=_citations(lines),
                       retrieval_ms=retrieval_ms)
    content = user_message(question['question'], as_of,
                           _evidence_text(lines) if lines else None)
    record = _answer_once(broker, config, content, budget)
    record['evidence'] = _citations(lines)
    record['retrieval_ms'] = retrieval_ms
    return record


def _record_iterative(broker, config, worker, permitted, question, budget=None):
    """The model asks for searches; each executed search is one tool call."""
    as_of = question['as_of']
    messages = [{'role': 'user',
                 'content': search_offer_message(question['question'], as_of)}]
    calls, shown, seen = [], [], set()
    tool_calls, retrieval_ms = 0, 0.0
    while True:
        call, kind, text = _ask(broker, config, messages, budget)
        if call is not None:
            calls.append(call)
        if kind != 'text':
            return _result(kind, calls=calls, evidence=_citations(shown),
                           retrieval_ms=retrieval_ms, tool_calls=tool_calls)
        request = parse_search_request(text)
        if request is None:
            answer = parse_answer(text)
            return _result('ok' if answer else 'malformed', answer, text, calls,
                           _citations(shown), retrieval_ms, tool_calls)
        if tool_calls >= config['max_tool_calls']:
            return _result('tool_limit', calls=calls, evidence=_citations(shown),
                           retrieval_ms=retrieval_ms, tool_calls=tool_calls)
        started = time.perf_counter()
        try:
            hits = worker.search(request['query'], as_of)
        except (WorkerError, OSError, TypeError, ValueError):
            return _result('retrieval_error', calls=calls, evidence=_citations(shown),
                           retrieval_ms=retrieval_ms, tool_calls=tool_calls)
        retrieval_ms += _ms(started)
        tool_calls += 1
        fresh = [line for line in evidence_lines(hits, permitted, as_of)
                 if (line[0], line[1]) not in seen]
        seen.update((line[0], line[1]) for line in fresh)
        shown.extend(fresh)
        messages.append({'role': 'assistant', 'content': text})
        if len(_evidence_text(shown)) > config['max_context_chars']:
            return _result('context_exceeded', calls=calls, evidence=_citations(shown),
                           retrieval_ms=retrieval_ms, tool_calls=tool_calls)
        messages.append({'role': 'user', 'content': retrieved_message(fresh)})


def _ms(started):
    return (time.perf_counter() - started) * 1000


def _summary(name, mode, records, ingestion, storage, config):
    measured = [r['measured'] for r in records]
    priced = None not in (config['input_price_per_mtok'], config['output_price_per_mtok'])
    result = {'name': name, 'mode': mode, 'ingestion_seconds': ingestion,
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
                 candidates=None, retrieval_mode='one-shot', trials=1,
                 provider='mock', model=None,
                 temperature=None, max_output_tokens=256, timeout=60.0,
                 max_context_chars=200000, max_tool_calls=3, max_calls=None,
                 max_cost_usd=None,
                 input_price_per_mtok=None,
                 output_price_per_mtok=None, mock_script=None, live=False, base=None):
    """Run the evaluation, write its artifacts and return the stdout lines."""
    if retrieval_mode not in RETRIEVAL_MODES:
        raise FrontierError('--retrieval-mode must be one-shot or iterative')
    if candidates is None:
        candidates = DEFAULT_CANDIDATES[retrieval_mode]
    names = parse_candidates(candidates, retrieval_mode)
    if mock_script is not None and provider != 'mock':
        raise FrontierError('invalid mock script')
    if provider != 'mock' and provider not in LIVE_PROVIDERS:
        raise FrontierError('unknown provider: %s' % provider)
    # A mock run is never live: no credential is used and no network is reached.
    live = bool(live) and provider != 'mock'
    model = model or (DEFAULT_MODEL if provider == 'mock'
                      else os.environ.get('IVIK_LLM_MODEL'))
    script = None if mock_script is None else load_mock_script(mock_script)
    config = {
        'seed': seed, 'size': size, 'mutations': mutations, 'per_category': per_category,
        'candidates': names, 'retrieval_mode': retrieval_mode, 'trials': trials,
        'provider': provider, 'model': DEFAULT_MODEL if model is None else model,
        'temperature': temperature, 'max_output_tokens': max_output_tokens,
        'timeout': timeout, 'max_context_chars': max_context_chars,
        'max_tool_calls': max_tool_calls,
        'max_calls': max_calls, 'max_cost_usd': max_cost_usd,
        'input_price_per_mtok': input_price_per_mtok,
        'output_price_per_mtok': output_price_per_mtok,
        'mock_script': mock_script, 'live': live, 'system_prompt': SYSTEM_PROMPT,
    }
    _check_settings(config)
    if provider != 'mock':
        config['model'] = model
        # IVIK_LLM_URL overrides the endpoint; it is checked before anything runs.
        config['endpoint'] = os.environ.get('IVIK_LLM_URL') or ENDPOINTS[provider]
        _check_live(config)
    base = Path(base or registry.home()).resolve()
    package = Path(__file__).resolve().parents[1]
    credential = os.environ.get('IVIK_LLM_API_KEY') or ''
    if provider != 'mock' and not credential:
        # The last check, so a live run that cannot run writes nothing at all.
        return [UNEXECUTED], 3
    worlds = [build_world(seed, size, mutations, per_category)]
    sources = source_hashes()
    try:
        # Established before anything is written: no broker, no run.
        broker = Broker(provider, script, forbidden=[
            base, package / 'evaluation', package / 'validation'],
            api_key=credential if provider != 'mock' else None,
            endpoint=config.get('endpoint'))
        with broker:
            run_id, directory = _allocate(base)
            summaries, rows = _execute(broker, config, names, worlds, directory,
                                       Budget(config))
            security = broker.security
    except BrokerError as exc:
        raise FrontierError(str(exc)) from exc
    recorded = {key: value for key, value in config.items() if key != 'endpoint'}
    result = {
        'run_id': run_id, 'dataset_role': 'development', 'provider': provider,
        'model': config['model'], 'live': live,
        'retrieval_mode': config['retrieval_mode'], 'config': recorded,
        'worlds': [{'seed': w['seed'], 'hashes': w['hashes']} for w in worlds],
        'candidates': summaries, 'broker': security,
        'reproducibility': {'dataset': 'deterministic',
                            'model_responses': 'deterministic' if provider == 'mock' else 'stochastic'},
        'code_revision': code_revision(), 'source_hashes': sources,
    }
    path = directory / 'result.json'
    path.write_text(json.dumps(result, sort_keys=True) + '\n', encoding='utf-8')
    lines = ['FRONTIER %s role=development provider=%s model=%s mode=%s live=%s'
             % (run_id, provider, config['model'], config['retrieval_mode'],
                'yes' if live else 'no')]
    lines += ['WORLD seed=%d questions=%d' % (w['seed'], len(w['questions'])) for w in worlds]
    for summary in summaries:
        lines += candidate_lines(summary, rows, trials)
    lines.append('RESULT %s' % path)
    return lines


def _open_workers(names, corpus_dir):
    """Start and ingest one offline worker per retrieval candidate (per world)."""
    workers, errors, ingestion, storage = {}, {}, {}, {}
    for name in names:
        if name not in RETRIEVAL_WORKERS:
            continue
        started = time.perf_counter()
        try:
            worker = CandidateProcess(RETRIEVAL_WORKERS[name])
            worker.ingest(str(corpus_dir), {})
            workers[name] = worker
            try:
                storage[name] = worker.storage_bytes()
            except (WorkerError, OSError):
                storage[name] = 0
        except (WorkerError, OSError) as exc:
            errors[name] = str(exc)
        ingestion[name] = _ms(started) / 1000
    return workers, errors, ingestion, storage


def _execute(broker, config, names, worlds, directory, budget):
    """Call order: world, candidate, trial, question. Appends artifacts as it goes."""
    collected = {name: [] for name in names}
    ingestion = {name: 0.0 for name in names}
    storage = {name: 0 for name in names}
    mode_of = lambda name: candidate_mode(name, config['retrieval_mode'])
    rows = []
    with open(directory / 'responses.jsonl', 'w', encoding='utf-8') as responses, \
            open(directory / 'records.jsonl', 'w', encoding='utf-8') as records:
        for number, world in enumerate(worlds, 1):
            world_dir = directory / 'worlds' / str(number)
            _write_world(world_dir, world)
            permitted = PermittedLines(world['documents'])
            workers, worker_errors, worker_ingestion, worker_storage = _open_workers(
                names, world_dir / 'corpus')
            try:
                for name in names:
                    if name == 'llm-corpus':
                        started = time.perf_counter()
                        storage[name] += sum(len(t.encode()) for t in world['documents'].values())
                        ingestion[name] += time.perf_counter() - started
                    elif name in RETRIEVAL_WORKERS:
                        ingestion[name] += worker_ingestion.get(name, 0.0)
                        storage[name] += worker_storage.get(name, 0)
                    for trial in range(1, config['trials'] + 1):
                        for question in world['questions']:
                            common = {'world': number, 'candidate': name,
                                      'mode': mode_of(name), 'trial': trial,
                                      'question_id': question['id']}
                            started = time.perf_counter()
                            record = _run_one(broker, config, name, workers.get(name),
                                              permitted, world, question, budget)
                            elapsed = _ms(started)
                            calls = record['calls']
                            for index, call in enumerate(calls, 1):
                                responses.write(json.dumps(dict(common, call=index, **call)) + '\n')
                            measured = measure(
                                question, world['truth'][question['id']],
                                world['proofs'][question['id']], world['facts'],
                                record['answer'], record['evidence'],
                                None if record['outcome'] == 'ok' else record['outcome'])
                            priced = None not in (config['input_price_per_mtok'],
                                                  config['output_price_per_mtok'])
                            row = dict(
                                common, category=question['category'],
                                question=question['question'], as_of=question['as_of'],
                                outcome=record['outcome'], answer=record['answer'],
                                raw_text=record['text'], evidence=record['evidence'],
                                expected=measured['expected'], correct=measured['correct'],
                                retrieval_latency_ms=record['retrieval_ms'],
                                model_latency_ms=sum(c['latency_ms'] for c in calls),
                                end_to_end_latency_ms=elapsed,
                                input_tokens=_total(calls, 'input_tokens'),
                                output_tokens=_total(calls, 'output_tokens'),
                                tool_calls=record['tool_calls'],
                                cost_usd=_total(calls, 'cost_usd') if priced else None)
                            records.write(json.dumps(row) + '\n')
                            rows.append(row)
                            collected[name].append(
                                {'row': row, 'measured': measured, 'calls': len(calls)})
            finally:
                for worker in workers.values():
                    worker.close()
    count = len(worlds)
    return [_summary(name, mode_of(name), collected[name], ingestion[name] / count,
                     storage[name] // count, config) for name in names], rows


def _run_one(broker, config, name, worker, permitted, world, question, budget=None):
    """One record: closed-book, full-corpus, one-shot or iterative retrieval."""
    if name in RETRIEVAL_WORKERS and worker is None:
        return _result('retrieval_error', evidence=[])
    if name == 'llm-corpus':
        return _record_corpus(broker, config, world, question, budget)
    if name not in RETRIEVAL_WORKERS:
        return _record_closed_book(broker, config, world, question, budget)
    if config['retrieval_mode'] == 'iterative':
        return _record_iterative(broker, config, worker, permitted, question, budget)
    return _record_one_shot(broker, config, worker, permitted, question, budget)
