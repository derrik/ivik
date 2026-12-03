"""Versioned strict evaluation, with all private grading outside the worker."""

import hashlib
import json
import os
from pathlib import Path
import sys
import time

from ivik import registry
from ivik.benchmark import CATEGORIES, build_benchmark, dump_json
from ivik.candidate_specs import CANDIDATES
from ivik.evaluation import accuracy, accuracy_by_category, avg_latency_ms
from ivik.evaluation.strict import adapt_answer, aggregate, contract_error, score_answer
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation.facts import FactIndex, validate_paths
from ivik.world import dump_world, generate_world

from .process import CandidateProcess, WorkerError


def source_hashes():
    root = Path(__file__).resolve().parents[1]
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*.py'))}


def measure(question, truth, proof, fact_index, raw, evidence, error=None):
    answer = adapt_answer(raw)
    bad_contract = contract_error(answer)
    available = truth['available']
    correct = error is None and score_answer(truth['expected'], available, answer)
    retrieval = fact_index.retrieval_metrics(proof['path'], question['as_of'], evidence, available)
    if error:
        failure = 'execution'
    elif correct:
        failure = None
    elif not available:
        failure = 'hallucination'
    elif evidence is None:
        failure = 'unclassified'
    elif retrieval['complete_path_recall'] != 1:
        failure = 'retrieval'
    else:
        failure = 'extraction'
    return {
        'id': question['id'], 'category': question['category'],
        'question': question['question'], 'as_of': question['as_of'],
        'raw_answer': raw, 'answer': answer, 'expected': truth['expected'],
        'available': available, 'correct': correct, 'error': error,
        'contract_error': bad_contract, 'evidence': evidence, **retrieval,
        'factual_answer_accuracy': float(correct) if available else None,
        'abstention_accuracy': float(correct) if not available else None,
        'answerability_accuracy': float(error is None and bad_contract is None
                                       and (answer['status'] == 'answer') == available),
        'failure_class': failure,
    }


def evaluate(name, questions, truth, proofs, documents, corpus_dir):
    facts = FactIndex(documents)
    records = []
    worker = None
    failure = None
    started = time.perf_counter()
    security = {'backend': 'landlock-seccomp', 'established': False, 'fail_closed': True}
    cls = CANDIDATES[name]
    try:
        try:
            worker = CandidateProcess(name)
            security = dict(worker.security, established=True)
            worker.ingest(corpus_dir, {})
        except (OSError, WorkerError) as exc:
            failure = 'worker/ingest failed: %s' % exc
        ingestion = time.perf_counter() - started
        for q in questions:
            raw, evidence, error = None, None, failure
            start = time.perf_counter()
            if not error:
                try:
                    raw = worker.answer(q)
                    evidence = worker.last_evidence_refs()
                    if evidence is not None and not isinstance(evidence, list):
                        raise WorkerError('evidence must be a list or null')
                except (WorkerError, OSError, KeyError, TypeError) as exc:
                    error = str(exc)
                    evidence = None
            if error and cls.instrumented:
                evidence = []  # failed retrieval earns zero recall, never exclusion
            latency = (time.perf_counter() - start) * 1000
            record = measure(q, truth[q['id']], proofs[q['id']], facts,
                             raw, evidence, error)
            record['latency_ms'] = latency
            records.append(record)
        try:
            storage = worker.storage_bytes() if worker and not failure else 0
        except (WorkerError, OSError):
            storage = 0
    finally:
        if worker:
            worker.close()
    return {
        'name': name, 'version': cls.version, 'model': cls.model,
        'role': cls.role, 'competitive': cls.competitive, 'status': 'ok',
        'accuracy': accuracy(records), 'accuracy_by_category': accuracy_by_category(records),
        **aggregate(records),
        'metrics_by_category': {c: aggregate([r for r in records if r['category'] == c]) for c in CATEGORIES},
        'ingestion_seconds': ingestion, 'avg_query_latency_ms': avg_latency_ms(records),
        'storage_bytes': storage, 'tokens': None,
        'failures': sum(r['error'] is not None for r in records),
        'contract_failures': sum(r['contract_error'] is not None for r in records),
        'security': security, 'answers': records,
    }


def run_validity_experiment(seed, size, mutations, per_category, names,
                            include_oracle, base=None, dataset_role='development',
                            study_id=None):
    from .experiment import (RunnerError, _skipped, _write, code_revision,
                             write_traces)
    if dataset_role not in ('development', 'evaluation'):
        raise RunnerError('dataset role must be development or evaluation')
    if dataset_role == 'evaluation' and study_id is None:
        raise RunnerError('evaluation data require run-multiseed --fresh-worlds')
    if len(names) != len(set(names)):
        raise RunnerError('candidate names must be unique')
    if any(name in ('llm', 'probe') for name in names):
        raise RunnerError('v3 supports offline candidates none,grep,sqlite-fts; use OS boundary tests for probes')
    base = base or registry.home()
    if dataset_role == 'evaluation':
        try:
            plan = json.loads((Path(base) / 'multiseed' / study_id / 'plan.json').read_text())
        except (OSError, ValueError) as exc:
            raise RunnerError('evaluation requires an existing frozen study plan') from exc
        if (plan.get('dataset_role') != 'evaluation' or seed not in plan.get('seeds', [])
                or plan.get('source_hashes') != source_hashes()
                or plan.get('candidate_names') != names
                or any(plan.get(k) != v for k, v in {'size': size, 'mutations': mutations, 'per_category': per_category}.items())):
            raise RunnerError('evaluation run does not match its frozen study plan')
        if any(r.get('study_id') == study_id and r.get('seed') == seed for r in registry.list_runs(base)):
            raise RunnerError('evaluation worlds cannot be reused; replay as development data')
    world = generate_world(seed, size, mutations)
    documents = get_renderer('template').render(world)
    questions, answers, manifest = build_benchmark(world, per_category, 3)
    issues, proofs = validate_paths(world, questions, answers, documents)
    if issues:
        raise RunnerError('independent validation failed: ' + '; '.join(issues))
    run_id = registry.next_run_id(base)
    directory = Path(registry.run_dir(base, run_id))
    directory.mkdir(parents=True)
    files = {'private/world.json': dump_world(world),
             'private/answers.json': dump_json(answers),
             'private/supporting-facts.json': dump_json(proofs),
             'public/questions.json': dump_json(questions),
             'manifest.json': dump_json(manifest)}
    for filename, data in files.items():
        _write(str(directory / filename), data)
    corpus_dir = directory / 'corpus'
    write_corpus(documents, corpus_dir)
    truth = {a['id']: a for a in answers}
    frozen_sources = source_hashes()
    results = []
    for name in names:
        reason = CANDIDATES[name].unavailable(os.environ)
        if reason:
            results.append(_skipped(CANDIDATES[name], reason))
        else:
            results.append(evaluate(name, questions, truth, proofs, documents, corpus_dir))
    if include_oracle:
        # Validation-only reference, in the controller; never transport truth
        # into an ordinary candidate's process or rank oracle retrieval.
        facts = FactIndex(documents)
        records = [dict(measure(q, truth[q['id']], proofs[q['id']], facts,
                               truth[q['id']]['expected'], None), latency_ms=0.0)
                   for q in questions]
        results.append({'name': 'oracle', 'version': '1', 'model': None,
                        'role': 'validation', 'competitive': False, 'status': 'ok',
                        'accuracy': accuracy(records), 'accuracy_by_category': accuracy_by_category(records),
                        **aggregate(records), 'ingestion_seconds': 0.0,
                        'avg_query_latency_ms': 0.0, 'storage_bytes': 0, 'tokens': None,
                        'failures': 0, 'contract_failures': 0, 'answers': records,
                        'security': {'backend': 'controller-oracle', 'exempt': True}})
    traces = [dict(record, run_id=run_id, candidate=c['name'])
              for c in results for record in c['answers']]
    write_traces(str(directory / 'traces.jsonl'), traces)
    record = {
        'run_id': run_id, 'seed': seed, 'size': size, 'mutations': mutations,
        'per_category': per_category, 'benchmark_version': 3, 'measurement_version': 2,
        'answer_contract': 'atomic-v1', 'code_revision': code_revision(),
        'source_hashes': frozen_sources, 'source_unchanged': frozen_sources == source_hashes(),
        'python_version': sys.version.split()[0], 'dataset_role': dataset_role,
        'study_id': study_id, 'unpublished_at_execution': dataset_role == 'evaluation',
        'requested_questions': manifest['requested_total'],
        'unique_questions': manifest['unique_total'],
        'hashes': {'world': hashlib.sha256(files['private/world.json']).hexdigest(),
                   'corpus': corpus_hash(documents),
                   'benchmark': hashlib.sha256(files['public/questions.json']).hexdigest(),
                   'answer_key': hashlib.sha256(files['private/answers.json']).hexdigest()},
        'validation': {'method': 'fact-path-v1', 'issues': issues},
        'ranking_metric': 'factual_answer_accuracy',
        'ranking': [c['name'] for c in sorted((c for c in results
                                              if c['status'] == 'ok' and c['competitive']),
                    key=lambda c: (-(c['metrics']['factual_answer_accuracy'] or 0), c['name']))],
        'candidates': results,
    }
    path = registry.record_result(base, run_id, record)
    return run_id, results, path
