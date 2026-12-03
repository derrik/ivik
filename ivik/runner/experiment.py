"""Orchestrates world -> corpus -> benchmark -> candidates -> scoring -> registry.

While a candidate runs (ingest and answer) the runner enforces isolation with
:mod:`ivik.runner.isolation`: attempts to read the run's ``private/`` directory
or the evaluator code are blocked and counted per candidate.  Every answered
question is recorded in ``traces.jsonl`` with its evidence and failure class.
"""

import hashlib
import json
import os
import subprocess
import sys
import time

from ivik import registry
from ivik.benchmark import CATEGORIES, build_benchmark, dump_json
from ivik.candidate_specs import CANDIDATES
from ivik.evaluation import (accuracy, accuracy_by_category, avg_latency_ms,
                             is_correct, normalize)
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation import OracleCandidate
from ivik.world import dump_world, generate_world

from . import isolation

DEFAULT_CANDIDATES = "none,grep,sqlite-fts"
BENCHMARK_VERSIONS = (1, 2, 3)


class RunnerError(ValueError):
    pass


def parse_candidates(text, include_oracle):
    names = [n.strip() for n in text.split(",") if n.strip()]
    for name in names:
        if name == "oracle":
            raise RunnerError("oracle requires --include-oracle")
        if name not in CANDIDATES:
            raise RunnerError("unknown candidate: %s" % name)
    if not names:
        raise RunnerError("no candidates given")
    return names


def check_benchmark_version(version):
    if version not in BENCHMARK_VERSIONS:
        raise RunnerError("benchmark version must be 1, 2 or 3")
    return version


def code_revision():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                             text=True, check=False)
        rev = out.stdout.strip()
        return rev if out.returncode == 0 and rev else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def classify_failure(category, expected, answer, evidence, error=None):
    """Why an answer was wrong: execution, hallucination, retrieval, extraction.

    ``None`` for a correct answer; ``execution`` when the candidate raised;
    ``hallucination`` when an unanswerable question was answered anyway;
    otherwise ``retrieval`` (the expected value is not in the evidence the
    candidate used) or ``extraction`` (it is in the evidence but was not read
    out correctly).  ``unclassified`` when the candidate reports no evidence.
    """
    if error is None and is_correct(expected, answer):
        return None
    if error is not None:
        return "execution"
    if category == "unanswerable":
        return "hallucination"
    if evidence is None:
        return "unclassified"
    joined = normalize(" ".join(evidence))
    return "retrieval" if normalize(expected) not in joined else "extraction"


def make_trace(run_id, name, question, truth_entry, answer, correct, latency_ms,
               error, evidence):
    """One ``traces.jsonl`` record."""
    category = question["category"]
    expected = truth_entry["expected"]
    return {
        "run_id": run_id,
        "candidate": name,
        "id": question["id"],
        "category": category,
        "question": question["question"],
        "as_of": question["as_of"],
        "evidence": evidence,
        "answer": answer,
        "expected": expected,
        "correct": correct,
        "latency_ms": latency_ms,
        "error": error,
        "failure_class": classify_failure(category, expected, answer, evidence,
                                          error),
    }


def _evaluate(cand, questions, truth, corpus_dir, config, guard=None):
    """Run one candidate over the benchmark, isolated by ``guard`` (None = exempt)."""
    records = []
    traces = []
    ingest_error = None
    start = time.perf_counter()
    with isolation.enforcing(guard):
        try:
            cand.ingest(corpus_dir, config)
        except Exception as exc:  # candidate failure must not stop the run
            ingest_error = "ingest failed: %s: %s" % (type(exc).__name__, exc)
    ingestion = time.perf_counter() - start
    for q in questions:
        ans, err = "", None
        began = time.perf_counter()
        if ingest_error:
            err = ingest_error
        else:
            with isolation.enforcing(guard):
                try:
                    ans = cand.answer(dict(q))
                    if not isinstance(ans, str):
                        ans = str(ans)
                except Exception as exc:
                    ans, err = "", "%s: %s" % (type(exc).__name__, exc)
        latency = (time.perf_counter() - began) * 1000.0
        evidence = cand.last_evidence() if cand.instrumented else None
        ok = err is None and is_correct(truth[q["id"]]["expected"], ans)
        records.append({"id": q["id"], "category": q["category"], "answer": ans,
                        "correct": ok, "latency_ms": latency, "error": err})
        traces.append(make_trace(config.get("run_id"), cand.name, q,
                                 truth[q["id"]], ans, ok, latency, err, evidence))
    try:
        storage = 0 if ingest_error else cand.storage_bytes()
    finally:
        cand.close()  # release the isolated process and its disposable index
    return {
        "name": cand.name, "version": cand.version, "model": cand.model,
        "role": cand.role, "competitive": cand.competitive, "status": "ok",
        "accuracy": accuracy(records),
        "accuracy_by_category": accuracy_by_category(records),
        "ingestion_seconds": ingestion,
        "avg_query_latency_ms": avg_latency_ms(records),
        "storage_bytes": storage,
        "tokens": cand.tokens if cand.reports_tokens else None,
        "failures": sum(1 for r in records if r["error"] is not None),
        "isolation_violations": (guard.blocked if guard is not None else 0) + getattr(cand, 'blocked', 0),
        "security": getattr(cand, 'security', {'backend': 'controller-oracle', 'exempt': True}),
        "answers": [{k: r[k] for k in ("id", "category", "answer", "correct",
                                       "latency_ms", "error")} for r in records],
    }, traces


def _skipped(cls, reason):
    from ivik.evaluation import CATEGORIES as EVAL_CATEGORIES
    return {"name": cls.name, "version": cls.version, "model": None, "role": cls.role,
            "competitive": cls.competitive, "status": "skipped", "reason": reason,
            "accuracy": None, "accuracy_by_category": {c: None for c in EVAL_CATEGORIES},
            "ingestion_seconds": 0.0, "avg_query_latency_ms": 0.0, "storage_bytes": 0,
            "tokens": None, "failures": 0, "isolation_violations": 0, "answers": [],
            "security": {"established": False}}


def write_traces(path, traces):
    """Write ``traces.jsonl``: one JSON object per line."""
    with open(path, "w", encoding="utf-8") as handle:
        for trace in traces:
            handle.write(json.dumps(trace) + "\n")
    return path


def run_experiment(seed, size, mutations, per_category, names, include_oracle,
                   base=None, environ=None, benchmark_version=1,
                   dataset_role='development', study_id=None):
    check_benchmark_version(benchmark_version)
    if benchmark_version == 3:
        from .measurement import run_validity_experiment
        return run_validity_experiment(seed, size, mutations, per_category, names,
                                       include_oracle, base, dataset_role, study_id)
    if dataset_role != 'development':
        raise RunnerError('fresh evaluation studies require benchmark version 3')
    isolation.install()
    environ = os.environ if environ is None else environ
    base = base or registry.home()
    world = generate_world(seed, size, mutations)
    renderer = get_renderer("template")
    documents = renderer.render(world)
    questions, answers, manifest = build_benchmark(world, per_category,
                                                   benchmark_version)
    run_id = registry.next_run_id(base)
    rdir = registry.run_dir(base, run_id)
    os.makedirs(rdir)
    world_bytes = dump_world(world)
    q_bytes = dump_json(questions)
    _write(os.path.join(rdir, "private", "world.json"), world_bytes)
    _write(os.path.join(rdir, "private", "answers.json"), dump_json(answers))
    _write(os.path.join(rdir, "public", "questions.json"), q_bytes)
    corpus_dir = os.path.join(rdir, "corpus")
    write_corpus(documents, corpus_dir)
    truth = {a["id"]: a for a in answers}
    roots = isolation.guarded_roots(rdir)
    config = {"seed": seed, "size": size, "mutations": mutations,
              "per_category": per_category, "run_id": run_id,
              "benchmark_version": benchmark_version,
              "work_dir": os.path.join(rdir, "work")}

    results = []
    traces = []
    for name in names:
        from .process import CandidateProcess, WorkerError
        cls = CANDIDATES[name]
        reason = cls.unavailable(environ)
        if name == 'llm' and not reason:
            reason = 'network candidate unsupported by offline OS isolation'
        if reason:
            results.append(_skipped(cls, reason))
            continue
        try:
            cand = CandidateProcess(name)
        except (WorkerError, OSError) as exc:
            raise RunnerError('OS isolated candidate failed: %s' % exc) from exc
        # A fresh guard per candidate attributes blocked attempts precisely.
        result, cand_traces = _evaluate(cand, questions, truth, corpus_dir,
                                        dict(config),
                                        isolation.IsolationGuard(roots))
        results.append(result)
        traces.extend(cand_traces)
    if include_oracle:
        # The oracle is the validation reference and is exempt from isolation.
        oracle = OracleCandidate(os.path.join(rdir, "private", "answers.json"))
        result, cand_traces = _evaluate(oracle, questions, truth, corpus_dir,
                                        dict(config), guard=None)
        results.append(result)
        traces.extend(cand_traces)
    write_traces(os.path.join(rdir, "traces.jsonl"), traces)

    ranked = sorted((r for r in results if r["status"] == "ok" and r["competitive"]),
                    key=lambda r: (-r["accuracy"], r["name"]))
    result = {
        "run_id": run_id, "seed": seed, "size": size, "mutations": mutations,
        "per_category": per_category, "code_revision": code_revision(),
        "python_version": sys.version.split()[0],
        "benchmark_version": benchmark_version,
        "measurement_version": 1,
        "dataset_role": "development",
        "requested_questions": len(CATEGORIES) * per_category,
        "unique_questions": manifest["unique_total"],
        "hashes": {"world": hashlib.sha256(world_bytes).hexdigest(),
                   "corpus": corpus_hash(documents),
                   "benchmark": hashlib.sha256(q_bytes).hexdigest()},
        "ranking": [r["name"] for r in ranked],
        "candidates": results,
    }
    path = registry.record_result(base, run_id, result)
    return run_id, results, path
