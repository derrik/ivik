"""Orchestrates world -> corpus -> benchmark -> candidates -> scoring -> registry."""

import hashlib
import os
import subprocess
import sys
import time

from ivik import registry
from ivik.benchmark import dump_json, generate_benchmark
from ivik.candidates import CANDIDATES
from ivik.evaluation import accuracy, accuracy_by_category, avg_latency_ms, is_correct
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.validation import OracleCandidate
from ivik.world import dump_world, generate_world

DEFAULT_CANDIDATES = "none,grep,sqlite-fts"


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


def code_revision():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                             text=True, timeout=10, check=False)
        rev = out.stdout.strip()
        return rev if out.returncode == 0 and rev else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def _evaluate(cand, questions, truth, corpus_dir, config):
    records = []
    ingest_error = None
    start = time.perf_counter()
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
            try:
                ans = cand.answer(dict(q))
                if not isinstance(ans, str):
                    ans = str(ans)
            except Exception as exc:
                ans, err = "", "%s: %s" % (type(exc).__name__, exc)
        latency = (time.perf_counter() - began) * 1000.0
        ok = err is None and is_correct(truth[q["id"]]["expected"], ans)
        records.append({"id": q["id"], "category": q["category"], "answer": ans,
                        "correct": ok, "latency_ms": latency, "error": err})
    return {
        "name": cand.name, "version": cand.version, "model": cand.model,
        "role": cand.role, "competitive": cand.competitive, "status": "ok",
        "accuracy": accuracy(records),
        "accuracy_by_category": accuracy_by_category(records),
        "ingestion_seconds": ingestion,
        "avg_query_latency_ms": avg_latency_ms(records),
        "storage_bytes": 0 if ingest_error else cand.storage_bytes(),
        "tokens": cand.tokens if cand.reports_tokens else None,
        "failures": sum(1 for r in records if r["error"] is not None),
        "answers": [{k: r[k] for k in ("id", "category", "answer", "correct",
                                       "latency_ms", "error")} for r in records],
    }


def _skipped(cls, reason):
    from ivik.evaluation import CATEGORIES
    return {"name": cls.name, "version": cls.version, "model": None, "role": cls.role,
            "competitive": cls.competitive, "status": "skipped", "reason": reason,
            "accuracy": None, "accuracy_by_category": {c: None for c in CATEGORIES},
            "ingestion_seconds": 0.0, "avg_query_latency_ms": 0.0, "storage_bytes": 0,
            "tokens": None, "failures": 0, "answers": []}


def run_experiment(seed, size, mutations, per_category, names, include_oracle,
                   base=None, environ=None):
    environ = os.environ if environ is None else environ
    base = base or registry.home()
    world = generate_world(seed, size, mutations)
    renderer = get_renderer("template")
    documents = renderer.render(world)
    questions, answers = generate_benchmark(world, per_category)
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
    config = {"seed": seed, "size": size, "mutations": mutations,
              "per_category": per_category,
              "work_dir": os.path.join(rdir, "work")}

    results = []
    for name in names:
        cls = CANDIDATES[name]
        reason = cls.unavailable(environ)
        if reason:
            results.append(_skipped(cls, reason))
            continue
        cand = cls(environ) if name == "llm" else cls()
        results.append(_evaluate(cand, questions, truth, corpus_dir, dict(config)))
    if include_oracle:
        oracle = OracleCandidate(os.path.join(rdir, "private", "answers.json"))
        results.append(_evaluate(oracle, questions, truth, corpus_dir, dict(config)))

    ranked = sorted((r for r in results if r["status"] == "ok" and r["competitive"]),
                    key=lambda r: (-r["accuracy"], r["name"]))
    result = {
        "run_id": run_id, "seed": seed, "size": size, "mutations": mutations,
        "per_category": per_category, "code_revision": code_revision(),
        "python_version": sys.version.split()[0],
        "hashes": {"world": hashlib.sha256(world_bytes).hexdigest(),
                   "corpus": corpus_hash(documents),
                   "benchmark": hashlib.sha256(q_bytes).hexdigest()},
        "ranking": [r["name"] for r in ranked],
        "candidates": results,
    }
    path = registry.record_result(base, run_id, result)
    return run_id, results, path
