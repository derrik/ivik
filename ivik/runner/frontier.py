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
import random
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
from ivik.llm.parsing import (ANSWER_SCHEMA, ITERATIVE_SCHEMA, RESPONSE_FORMATS,
                               parse_answer, parse_search_request)
from ivik.llm.prompt import (SYSTEM_PROMPT, retrieved_message, search_offer_message,
                             search_semantics, user_message)
from ivik.retrieval import registry as retrieval_registry
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation.facts import FactIndex, validate_paths
from ivik.world import dump_world, generate_world

from .experiment import code_revision
from .measurement import measure, source_hashes
from .process import CandidateProcess, WorkerError

#: Labels of the candidates that never retrieve.
MODES = {'llm-none': 'closed-book', 'llm-corpus': 'full-corpus'}
#: Retrieval candidates and the offline worker that serves them: ``llm-grep``
#: and ``llm-sqlite-fts`` unchanged, plus ``llm-<retriever>`` for every other
#: retriever in the registry (Experiment 004) and ``llm-<explorer>`` for every
#: explorer (Experiment 005, one-shot only).
RETRIEVAL_WORKERS = {'llm-grep': 'grep'}
RETRIEVAL_WORKERS.update({'llm-%s' % name: name
                          for name in retrieval_registry.RETRIEVER_NAMES
                          + retrieval_registry.EXPLORER_NAMES})
#: Workers whose evidence volume is capped by --retrieval-depth: every new
#: retriever and every explorer (one-shot top-K for the question text and per
#: search). ``grep`` and ``sqlite-fts`` keep their historical, uncapped-by-depth
#: behaviour.
DEPTH_WORKERS = frozenset(
    worker for worker in set(RETRIEVAL_WORKERS.values())
    if retrieval_registry.is_retriever(worker) and worker != 'sqlite-fts')
RETRIEVAL_MODES = ('one-shot', 'iterative')
DEFAULT_CANDIDATES = {'one-shot': 'llm-none,llm-corpus,llm-grep,llm-sqlite-fts',
                      'iterative': 'llm-grep,llm-sqlite-fts'}
OUTCOMES = ('ok', 'malformed', 'refusal', 'timeout', 'provider_error',
            'context_exceeded', 'budget_exceeded', 'tool_limit', 'retrieval_error')
LATENCIES = ('retrieval', 'model', 'end_to_end')
#: The run-frontier settings a frozen configuration fixes, with their defaults.
DEFAULT_SETTINGS = {
    'size': 5, 'mutations': 4, 'per_category': 5, 'candidates': None,
    'retrieval_mode': 'one-shot', 'trials': 1, 'provider': 'mock', 'model': None,
    'temperature': None, 'max_output_tokens': 256, 'timeout': 60.0,
    'max_context_chars': 200000, 'max_tool_calls': 3, 'max_calls': None,
    'max_cost_usd': None, 'input_price_per_mtok': None,
    'output_price_per_mtok': None,
    'retrieval_depth': 8, 'search_description': 'literal',
    # Experiment 005C: 'json-schema' sends the answer contract as a provider
    # output schema; 'free' (default) leaves every request byte-identical to
    # earlier experiments.
    'response_format': 'free',
}
#: ``result.json`` keys under which each artifact's sha256 is recorded.
ARTIFACT_HASHES = (('responses.jsonl', 'responses_sha256'),
                   ('records.jsonl', 'records_sha256'))
#: Outcomes that skip the provider call, so the record has no response line.
CALL_FREE_OUTCOMES = ('context_exceeded', 'budget_exceeded', 'retrieval_error')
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


def retrieval_worker(name):
    """The offline worker behind a retrieval candidate, else None.

    Pathfinders ('llm-<pool>+<ranker>+<selector>', Experiment 005E) are composed
    names and therefore not entries of ``RETRIEVAL_WORKERS``.
    """
    if name in RETRIEVAL_WORKERS:
        return RETRIEVAL_WORKERS[name]
    if (name.startswith('llm-')
            and retrieval_registry.parse_pathfinder(name[4:]) is not None):
        return name[4:]
    return None


def _depth_capped(worker):
    """True when --retrieval-depth caps this worker's evidence."""
    return (worker in DEPTH_WORKERS
            or retrieval_registry.parse_pathfinder(worker) is not None)


def candidate_mode(name, retrieval_mode):
    """Record label: closed-book / full-corpus, else the retrieval mode."""
    return MODES.get(name, retrieval_mode)


def parse_candidates(text, retrieval_mode='one-shot'):
    names = [n.strip() for n in text.split(',') if n.strip()]
    for name in names:
        if name not in MODES and retrieval_worker(name) is None:
            raise FrontierError('unknown candidate: %s' % name)
    if not names:
        raise FrontierError('no candidates given')
    if len(names) != len(set(names)):
        raise FrontierError('candidate names must be unique')
    if retrieval_mode not in RETRIEVAL_MODES:
        raise FrontierError('--retrieval-mode must be one-shot or iterative')
    if retrieval_mode == 'iterative' and any(retrieval_worker(n) is None for n in names):
        raise FrontierError('iterative mode supports only retrieval candidates')
    if retrieval_mode == 'iterative':
        for name in names:
            worker = retrieval_worker(name)
            if (worker in retrieval_registry.EXPLORER_NAMES
                    or retrieval_registry.parse_pathfinder(worker) is not None):
                raise FrontierError('exploration candidates support only '
                                    'one-shot mode: %s' % name)
    return names


def _check_available(names):
    """Refuse retrieval candidates whose retriever cannot run now, before any call."""
    for name in names:
        worker = retrieval_worker(name)
        if worker is None:
            continue
        reason = retrieval_registry.unavailable_reason(worker)
        if reason:
            raise FrontierError('candidate unavailable: %s: %s' % (name, reason))


def _candidate_names(candidates, retrieval_mode):
    """Parse a candidate list: the mode default, option text or a frozen list."""
    if candidates is None:
        candidates = DEFAULT_CANDIDATES[retrieval_mode]
    if isinstance(candidates, list):
        if not all(isinstance(name, str) for name in candidates):
            raise FrontierError('candidate names must be strings')
        candidates = ','.join(candidates)
    if not isinstance(candidates, str):
        raise FrontierError('candidate names must be strings')
    return parse_candidates(candidates, retrieval_mode)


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
    depth = config['retrieval_depth']
    if type(depth) is not int or depth < 1:
        raise FrontierError('--retrieval-depth must be at least 1')
    if config['search_description'] not in ('literal', 'accurate'):
        raise FrontierError('--search-description must be literal or accurate')
    if config['response_format'] not in RESPONSE_FORMATS:
        raise FrontierError('--response-format must be free or json-schema')
    if config['response_format'] != 'free' and config['provider'] == 'openai-chat':
        raise FrontierError('--response-format json-schema is supported only '
                            'for anthropic-messages and mock')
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


def freeze_frontier(out, size=5, mutations=4, per_category=5, candidates=None,
                    retrieval_mode='one-shot', trials=1, provider='mock', model=None,
                    temperature=None, max_output_tokens=256, timeout=60.0,
                    max_context_chars=200000, max_tool_calls=3, max_calls=None,
                    max_cost_usd=None, input_price_per_mtok=None,
                    output_price_per_mtok=None, retrieval_depth=8,
                    search_description='literal', response_format='free'):
    """Write a frozen run-frontier configuration; calls no provider, needs no key.

    The file records the settings (by option name with ``_`` for ``-``), the one
    system prompt and the source hashes of this implementation, so a later run
    can prove the settings are exactly these and nothing has changed since.
    """
    settings = dict(DEFAULT_SETTINGS)
    settings.update({'size': size, 'mutations': mutations,
                     'per_category': per_category, 'candidates': candidates,
                     'retrieval_mode': retrieval_mode, 'trials': trials,
                     'provider': provider, 'model': model,
                     'temperature': temperature,
                     'max_output_tokens': max_output_tokens, 'timeout': timeout,
                     'max_context_chars': max_context_chars,
                     'max_tool_calls': max_tool_calls, 'max_calls': max_calls,
                     'max_cost_usd': max_cost_usd,
                     'input_price_per_mtok': input_price_per_mtok,
                     'output_price_per_mtok': output_price_per_mtok,
                     'retrieval_depth': retrieval_depth,
                     'search_description': search_description,
                     'response_format': response_format})
    if settings['retrieval_mode'] not in RETRIEVAL_MODES:
        raise FrontierError('--retrieval-mode must be one-shot or iterative')
    if settings['provider'] != 'mock' and settings['provider'] not in LIVE_PROVIDERS:
        raise FrontierError('unknown provider: %s' % settings['provider'])
    settings['candidates'] = _candidate_names(settings['candidates'],
                                              settings['retrieval_mode'])
    _check_available(settings['candidates'])
    _check_settings(settings)
    payload = {'settings': settings, 'system_prompt': SYSTEM_PROMPT,
               'source_hashes': source_hashes()}
    data = (json.dumps(payload, sort_keys=True, indent=2) + '\n').encode('utf-8')
    path = Path(out)
    if path.parent != Path(''):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return ['FROZEN %s' % hashlib.sha256(data).hexdigest()]


def load_frozen_config(path):
    """Read a freeze-frontier file: its settings, prompt, source hashes and bytes hash."""
    try:
        data = Path(path).read_bytes()
        payload = json.loads(data.decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise FrontierError('invalid config') from exc
    if not isinstance(payload, dict):
        raise FrontierError('invalid config')
    settings = payload.get('settings')
    hashes = payload.get('source_hashes')
    system_prompt = payload.get('system_prompt')
    if (not isinstance(settings, dict) or not isinstance(hashes, dict)
            or not isinstance(system_prompt, str)
            or any(key not in DEFAULT_SETTINGS for key in settings)
            or any(not isinstance(value, str) for value in hashes.values())):
        raise FrontierError('invalid config')
    return {'settings': settings, 'source_hashes': hashes,
            'system_prompt': system_prompt,
            'sha256': hashlib.sha256(data).hexdigest()}


def _entropy_seeds(count):
    """``count`` distinct seeds drawn from system entropy, in draw order."""
    entropy = random.SystemRandom()
    seeds = []
    while len(seeds) < count:
        seed = entropy.randrange(1, 2 ** 61)
        if seed not in seeds:
            seeds.append(seed)
    return seeds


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
    if config.get('response_format', 'free') == 'json-schema':
        request['output_schema'] = (ITERATIVE_SCHEMA
                                    if config['retrieval_mode'] == 'iterative'
                                    else ANSWER_SCHEMA)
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


def _semantics_architecture(worker):
    """The search-semantics architecture key of one retrieval worker."""
    if worker == 'grep':
        return 'grep'
    if worker == 'sqlite-fts':
        return 'exact-phrase'
    return retrieval_registry.BY_NAME[worker].architecture


def _record_iterative(broker, config, name, worker, permitted, question, budget=None):
    """The model asks for searches; each executed search is one tool call."""
    as_of = question['as_of']
    semantics = None
    if config.get('search_description') == 'accurate':
        semantics = search_semantics(
            _semantics_architecture(retrieval_worker(name)),
            config['retrieval_depth'])
    messages = [{'role': 'user',
                 'content': search_offer_message(question['question'], as_of,
                                                 config['max_tool_calls'],
                                                 semantics=semantics)}]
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
            depth = (config['retrieval_depth']
                     if _depth_capped(retrieval_worker(name)) else None)
            hits = worker.search(request['query'], as_of, depth=depth)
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
        messages.append({'role': 'user', 'content': retrieved_message(
            fresh, config['max_tool_calls'] - tool_calls)})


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


def run_frontier(seed=None, size=5, mutations=4, per_category=5,
                 candidates=None, retrieval_mode='one-shot', trials=1,
                 provider='mock', model=None,
                 temperature=None, max_output_tokens=256, timeout=60.0,
                 max_context_chars=200000, max_tool_calls=3, max_calls=None,
                 max_cost_usd=None,
                 input_price_per_mtok=None,
                 output_price_per_mtok=None, retrieval_depth=8,
                 search_description='literal', response_format='free',
                 mock_script=None, live=False, base=None,
                 config=None, fresh_worlds=None):
    """Run the evaluation, write its artifacts and return the stdout lines.

    ``config`` is a freeze-frontier file: every setting comes from it and only
    ``seed``, ``fresh_worlds``, ``mock_script`` and ``live`` may accompany it.
    ``--fresh-worlds`` draws its seeds from system entropy (role=evaluation);
    an explicit ``--seed`` is development data.
    """
    settings = dict(DEFAULT_SETTINGS)
    settings.update({'size': size, 'mutations': mutations,
                     'per_category': per_category, 'candidates': candidates,
                     'retrieval_mode': retrieval_mode, 'trials': trials,
                     'provider': provider, 'model': model,
                     'temperature': temperature,
                     'max_output_tokens': max_output_tokens, 'timeout': timeout,
                     'max_context_chars': max_context_chars,
                     'max_tool_calls': max_tool_calls, 'max_calls': max_calls,
                     'max_cost_usd': max_cost_usd,
                     'input_price_per_mtok': input_price_per_mtok,
                     'output_price_per_mtok': output_price_per_mtok,
                     'retrieval_depth': retrieval_depth,
                     'search_description': search_description,
                     'response_format': response_format})
    system_prompt = SYSTEM_PROMPT
    config_sha256 = None
    if fresh_worlds is not None and config is None:
        raise FrontierError('--fresh-worlds requires --config')
    if config is not None:
        frozen = load_frozen_config(config)
        if frozen['source_hashes'] != source_hashes():
            raise FrontierError('implementation changed since configuration '
                                'was frozen')
        settings.update(frozen['settings'])
        system_prompt = frozen['system_prompt']
        config_sha256 = frozen['sha256']
    if fresh_worlds is not None:
        if type(fresh_worlds) is not int or not 1 <= fresh_worlds <= 20:
            raise FrontierError('--fresh-worlds must be 1..20')
        if seed is not None:
            raise FrontierError('--seed and --fresh-worlds cannot be combined')
    elif seed is None:
        raise FrontierError('one of --seed or --config is required')
    retrieval_mode = settings['retrieval_mode']
    if retrieval_mode not in RETRIEVAL_MODES:
        raise FrontierError('--retrieval-mode must be one-shot or iterative')
    names = _candidate_names(settings['candidates'], retrieval_mode)
    # Unavailable retrievers are refused before any world, broker or call.
    _check_available(names)
    provider = settings['provider']
    if mock_script is not None and provider != 'mock':
        raise FrontierError('invalid mock script')
    if provider != 'mock' and provider not in LIVE_PROVIDERS:
        raise FrontierError('unknown provider: %s' % provider)
    # A mock run is never live: no credential is used and no network is reached.
    live = bool(live) and provider != 'mock'
    model = settings['model'] or (DEFAULT_MODEL if provider == 'mock'
                                  else os.environ.get('IVIK_LLM_MODEL'))
    script = None if mock_script is None else load_mock_script(mock_script)
    config = dict(settings)
    config.update({
        'seed': seed, 'candidates': names, 'provider': provider,
        'model': DEFAULT_MODEL if model is None else model,
        'mock_script': mock_script, 'live': live, 'system_prompt': system_prompt,
    })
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
    if fresh_worlds is not None:
        role = 'evaluation'
        seeds = _entropy_seeds(fresh_worlds)
    else:
        role = 'development'
        seeds = [seed]
    worlds = [build_world(s, settings['size'], settings['mutations'],
                          settings['per_category']) for s in seeds]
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
        'run_id': run_id, 'dataset_role': role, 'provider': provider,
        'model': config['model'], 'live': live,
        'retrieval_mode': config['retrieval_mode'], 'config': recorded,
        'worlds': [{'seed': w['seed'], 'hashes': w['hashes']} for w in worlds],
        'candidates': summaries, 'broker': security,
        'reproducibility': {'dataset': 'deterministic',
                            'model_responses': 'deterministic' if provider == 'mock' else 'stochastic'},
        'code_revision': code_revision(), 'source_hashes': sources,
    }
    if config_sha256 is not None:
        result['config_sha256'] = config_sha256
    for filename, key in ARTIFACT_HASHES:
        result[key] = hashlib.sha256((directory / filename).read_bytes()).hexdigest()
    path = directory / 'result.json'
    path.write_text(json.dumps(result, sort_keys=True) + '\n', encoding='utf-8')
    lines = ['FRONTIER %s role=%s provider=%s model=%s mode=%s live=%s'
             % (run_id, role, provider, config['model'], config['retrieval_mode'],
                'yes' if live else 'no')]
    lines += ['WORLD seed=%d questions=%d' % (w['seed'], len(w['questions'])) for w in worlds]
    for summary in summaries:
        lines += candidate_lines(summary, rows, config['trials'])
    lines.append('RESULT %s' % path)
    return lines


def _open_workers(names, corpus_dir, retrieval_depth=8):
    """Start and ingest one offline worker per retrieval candidate (per world)."""
    workers, errors, ingestion, storage = {}, {}, {}, {}
    for name in names:
        if retrieval_worker(name) is None:
            continue
        started = time.perf_counter()
        try:
            worker = CandidateProcess(retrieval_worker(name))
            # New retrievers: the worker's one-shot top-K is --retrieval-depth.
            ingest_config = ({'top_k': retrieval_depth}
                             if _depth_capped(retrieval_worker(name)) else {})
            worker.ingest(str(corpus_dir), ingest_config)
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
                names, world_dir / 'corpus', config['retrieval_depth'])
            try:
                for name in names:
                    if name == 'llm-corpus':
                        started = time.perf_counter()
                        storage[name] += sum(len(t.encode()) for t in world['documents'].values())
                        ingestion[name] += time.perf_counter() - started
                    elif retrieval_worker(name) is not None:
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
    if retrieval_worker(name) is not None and worker is None:
        return _result('retrieval_error', evidence=[])
    if name == 'llm-corpus':
        return _record_corpus(broker, config, world, question, budget)
    if retrieval_worker(name) is None:
        return _record_closed_book(broker, config, world, question, budget)
    if config['retrieval_mode'] == 'iterative':
        return _record_iterative(broker, config, name, worker, permitted, question,
                                 budget)
    return _record_one_shot(broker, config, worker, permitted, question, budget)


def _read_jsonl(path, run_id):
    try:
        with open(path, 'rb') as handle:
            return [json.loads(line) for line in
                    handle.read().decode('utf-8').splitlines() if line.strip()]
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise FrontierError('unknown run: %s' % run_id) from exc


def _replay_world(directory, number, run_id):
    """Ground truth of one archived world, rebuilt from the run's own files."""
    root = directory / 'worlds' / str(number)
    try:
        questions = json.loads((root / 'public/questions.json')
                               .read_bytes().decode('utf-8'))
        answers = json.loads((root / 'private/answers.json')
                             .read_bytes().decode('utf-8'))
        proofs = json.loads((root / 'private/supporting-facts.json')
                            .read_bytes().decode('utf-8'))
        documents = {}
        for path in sorted((root / 'corpus').iterdir()):
            if path.is_file():
                documents[path.name] = path.read_bytes().decode('utf-8')
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise FrontierError('unknown run: %s' % run_id) from exc
    return {'questions': {q['id']: q for q in questions},
            'truth': {a['id']: a for a in answers}, 'proofs': proofs,
            'facts': FactIndex(documents)}


def _replayed_outcome(recorded, calls, retrieval_mode):
    """Outcome and parsed answer recomputed from a record's recorded calls."""
    if not calls:
        # Only outcomes that skip the provider have no response line.
        return (recorded if recorded in CALL_FREE_OUTCOMES else 'malformed'), None
    response = calls[-1].get('response')
    if response is None or recorded == 'refusal':
        # Timeout/provider_error/refusal: the kind of failure cannot be
        # re-derived offline; the recorded outcome is kept, correctness is not.
        return recorded, None
    text = response.get('text')
    if retrieval_mode == 'iterative' and parse_search_request(text) is not None:
        # Ending on a search request means tool limit, or a budget or context
        # stop right after a recorded call: a failure either way.
        return (recorded if recorded in ('tool_limit', 'budget_exceeded',
                                         'context_exceeded') else 'tool_limit'), None
    answer = parse_answer(text)
    return ('ok' if answer else 'malformed'), answer


def replay_frontier(run_id, base=None):
    """Offline re-scoring of a recorded frontier run: no provider, no network, no writes.

    Prints ``REPLAY <id>``, the original CANDIDATE/OUTCOMES/USAGE lines, then
    ``MATCH yes`` when the outcomes and correctness recomputed from the
    recorded responses agree with records.jsonl, else ``MATCH no``.
    """
    if not re.fullmatch(r'fr-\d{4,}', str(run_id)):
        raise FrontierError('unknown run: %s' % run_id)
    directory = Path(base or registry.home()) / 'frontier' / str(run_id)
    if not directory.is_dir():
        raise FrontierError('unknown run: %s' % run_id)
    try:
        result = json.loads((directory / 'result.json').read_bytes().decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise FrontierError('unknown run: %s' % run_id) from exc
    if not isinstance(result, dict):
        raise FrontierError('unknown run: %s' % run_id)
    for filename, key in ARTIFACT_HASHES:
        try:
            actual = hashlib.sha256((directory / filename).read_bytes()).hexdigest()
        except OSError as exc:
            raise FrontierError('recorded artifacts do not match: %s' % filename) from exc
        if result.get(key) != actual:
            raise FrontierError('recorded artifacts do not match: %s' % filename)
    rows = _read_jsonl(directory / 'records.jsonl', run_id)
    responses = _read_jsonl(directory / 'responses.jsonl', run_id)
    calls_by_key = {}
    for entry in responses:
        key = (entry.get('world'), entry.get('candidate'), entry.get('trial'),
               entry.get('question_id'))
        calls_by_key.setdefault(key, []).append(entry)
    for group in calls_by_key.values():
        group.sort(key=lambda entry: entry.get('call', 0))
    mode = result.get('retrieval_mode', 'one-shot')
    worlds = {}
    mismatches = 0
    for row in rows:
        key = (row['world'], row['candidate'], row['trial'], row['question_id'])
        outcome, answer = _replayed_outcome(row['outcome'], calls_by_key.get(key, []), mode)
        world = worlds.setdefault(row['world'], _replay_world(directory, row['world'], run_id))
        measured = measure(world['questions'][row['question_id']],
                           world['truth'][row['question_id']],
                           world['proofs'][row['question_id']], world['facts'],
                           answer, row['evidence'],
                           None if outcome == 'ok' else outcome)
        if outcome != row['outcome'] or bool(measured['correct']) != bool(row['correct']):
            mismatches += 1
    trials = int(result.get('config', {}).get('trials', 1))
    lines = ['REPLAY %s' % result.get('run_id', run_id)]
    for summary in result.get('candidates', []):
        lines += candidate_lines(summary, rows, trials)
    lines.append('MATCH no' if mismatches else 'MATCH yes')
    return lines, 1 if mismatches else 0
