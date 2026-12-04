"""Retrieval-only tournament (``run-retrieval``), no LLM anywhere.

Every candidate sees the *same* V3 worlds, corpora, questions and line
granularity: for each seed one world is built (the same world building and
hashes as the frontier study), each candidate is ingested once per world in
its own isolated worker, and each question text is queried exactly once at
the maximum requested depth. All depth and token-budget metrics are computed
in the trusted controller from that single ranked result, using the same V3
evidence metrics (``FactIndex.retrieval_metrics``) as the answer experiments:

* depth ``k``  -> the first ``k`` hits of the ranked list;
* budget ``b`` -> the longest prefix whose total tokens (whitespace words of
  the line texts) fit within ``b``.

``recall`` / ``precision`` / ``path_recall`` are means over answerable
questions; ``unanswerable_empty`` is the fraction of unanswerable questions
with zero retrieved lines at that depth. Everything except the latency
fields is deterministic for a fixed set of seeds, so a repeated tournament
in a fresh ``$IVIK_HOME`` reproduces the ranked lists, DEPTH and BUDGET
lines and the bootstrap intervals exactly (the bootstrap seed is fixed in
``ivik.evaluation.uncertainty``).

Explorer candidates (Experiment 005) are accepted in ``--candidates`` and
report per-question exploration or gate measurements: after a candidate's
COST line, ``EXPLORE <c> steps_mean=<x> entities_mean=<x>`` (means over all
questions) or, for ``gated-hash``, ``GATE gated-hash
answerable_supported=<x> unanswerable_absent=<x>``; the same counts are
stored per world and pooled in the report.

The report lives at ``$IVIK_HOME/retrieval/rt-NNNN/report.json``; the study
is not a run and is not registered in ``registry.jsonl``.
"""

import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import time

from ivik import registry
from ivik.benchmark import CATEGORIES
from ivik.candidate_specs import CANDIDATES
from ivik.evaluation.uncertainty import interval
from ivik.render import write_corpus
from ivik.retrieval.registry import BY_NAME as RETRIEVERS_BY_NAME
from ivik.retrieval.registry import model_dir

from .frontier import build_world
from .measurement import source_hashes
from .multiseed import percentile
from .process import CandidateProcess

#: Defaults for ``run-retrieval``.
DEFAULT_CANDIDATES = "sqlite-fts,sqlite-bm25,dense-hash,hybrid-hash"
DEFAULT_DEPTHS = "1,3,5,8,16"
DEFAULT_TOKEN_BUDGETS = "32,64,128,256"
DEFAULT_BOOTSTRAP_REPLICATES = 5000

#: Metrics compared pair-wise across worlds (one value per world).
PAIR_METRICS = ("recall", "precision", "path_recall")


class RetrievalError(ValueError):
    pass


def parse_candidate_names(text):
    """Retriever names in list order; every name must be a known retriever."""
    if isinstance(text, (list, tuple)):
        text = ",".join(str(value) for value in text)
    names = [token.strip() for token in (text or "").split(",") if token.strip()]
    if not names:
        raise RetrievalError("at least one candidate is required")
    for name in names:
        # Pathfinder names are not accepted by studies yet.
        if name not in RETRIEVERS_BY_NAME:
            raise RetrievalError("unknown candidate: %s" % name)
    if len(names) != len(set(names)):
        raise RetrievalError("candidate names must be unique")
    return names


def parse_seeds(text):
    """Distinct integer seeds; a repeated seed is an error."""
    seeds = []
    for token in (text or "").split(","):
        token = token.strip()
        try:
            value = int(token)
        except ValueError:
            raise RetrievalError("invalid seed: %s" % token) from None
        seeds.append(value)
    if not seeds:
        raise RetrievalError("at least one seed is required")
    if len(seeds) != len(set(seeds)):
        raise RetrievalError("seeds must be distinct")
    return seeds


def parse_positive_ints(text, message):
    """Comma separated positive integers (depths, token budgets)."""
    if isinstance(text, (list, tuple)):
        text = ",".join(str(value) for value in text)
    values = []
    for token in (text or "").split(","):
        token = token.strip()
        try:
            value = int(token)
        except ValueError:
            raise RetrievalError(message) from None
        if value < 1:
            raise RetrievalError(message)
        values.append(value)
    if not values:
        raise RetrievalError(message)
    return values


def next_retrieval_id(base):
    """``rt-0001``, ``rt-0002``... over ``<base>/retrieval``."""
    root = os.path.join(base, "retrieval")
    top = 0
    if os.path.isdir(root):
        for entry in os.listdir(root):
            match = re.fullmatch(r"rt-(\d{4,})", entry)
            if match:
                top = max(top, int(match.group(1)))
    return "rt-%04d" % (top + 1)


def _mean(values):
    """Mean over non-None values; None when nothing is eligible."""
    eligible = [value for value in values if value is not None]
    return sum(eligible) / len(eligible) if eligible else None


def _fmt(value):
    return "n/a" if value is None else "%.3f" % value


def _exploration_row(available, trailer):
    """One question's explorer trailer, reduced to countable measurements."""
    if trailer.get("kind") == "gate":
        return {"kind": "gate", "available": bool(available),
                "verdict": trailer.get("verdict")}
    return {"kind": "explore", "steps": int(trailer.get("steps", 0)),
            "entities": int(trailer.get("entities", 0))}


def _exploration_block(rows):
    """World-level exploration/gate measurements, or None for non-explorers."""
    if not rows:
        return None
    if rows[0]["kind"] == "gate":
        answerable = [row for row in rows if row["available"]]
        unanswerable = [row for row in rows if not row["available"]]
        return {"kind": "gate", "questions": len(rows),
                "answerable": len(answerable),
                "supported": sum(1 for row in answerable
                                 if row["verdict"] == "supported"),
                "unanswerable": len(unanswerable),
                "absent": sum(1 for row in unanswerable
                              if row["verdict"] == "absent")}
    return {"kind": "explore", "questions": len(rows),
            "steps_total": sum(row["steps"] for row in rows),
            "entities_total": sum(row["entities"] for row in rows)}


def _exploration_summary(blocks):
    """Pool world-level exploration blocks; None when no explorer ran."""
    rows = [block["exploration"] for block in blocks
            if block.get("exploration") is not None]
    if not rows:
        return None
    if rows[0]["kind"] == "gate":
        answerable = sum(row["answerable"] for row in rows)
        unanswerable = sum(row["unanswerable"] for row in rows)
        return {"kind": "gate",
                "questions": sum(row["questions"] for row in rows),
                "answerable": answerable,
                "supported": sum(row["supported"] for row in rows),
                "unanswerable": unanswerable,
                "absent": sum(row["absent"] for row in rows),
                "answerable_supported": (sum(row["supported"] for row in rows)
                                         / answerable if answerable else None),
                "unanswerable_absent": (sum(row["absent"] for row in rows)
                                        / unanswerable if unanswerable else None)}
    questions = sum(row["questions"] for row in rows)
    return {"kind": "explore", "questions": questions,
            "steps_total": sum(row["steps_total"] for row in rows),
            "entities_total": sum(row["entities_total"] for row in rows),
            "steps_mean": (sum(row["steps_total"] for row in rows) / questions
                           if questions else None),
            "entities_mean": (sum(row["entities_total"] for row in rows)
                              / questions if questions else None)}


def _exploration_line(name, exploration):
    """The EXPLORE/GATE line printed after a candidate's COST line."""
    if exploration["kind"] == "gate":
        return "GATE %s answerable_supported=%s unanswerable_absent=%s" % (
            name, _fmt(exploration.get("answerable_supported")),
            _fmt(exploration.get("unanswerable_absent")))
    return "EXPLORE %s steps_mean=%s entities_mean=%s" % (
        name, _fmt(exploration.get("steps_mean")),
        _fmt(exploration.get("entities_mean")))


def budget_prefix_length(ranked, token_counts, budget):
    """Longest prefix of ``ranked`` whose token sum fits the budget.

    Tokens are whitespace words of the line texts; accumulation stops at the
    first line that would not fit, so the prefix is always contiguous.
    """
    total = 0
    count = 0
    for tokens in token_counts:
        if total + tokens > budget:
            break
        total += tokens
        count += 1
    return count


def _refs(ranked, count):
    return [{"document": entry["document"], "line": entry["line"]}
            for entry in ranked[:count]]


def evaluate_candidate(name, world, corpus_dir, depths, budgets):
    """One candidate over one world: ingest once, one query per question.

    Returns ``(block, question_rows)`` where ``block`` holds the world-level
    depth/budget metrics and cost, and ``question_rows`` the per-question
    ranked results for the report.
    """
    facts = world["facts"]
    truth = world["truth"]
    proofs = world["proofs"]
    max_depth = max(depths)
    depth_acc = {k: {"recall": [], "precision": [], "path_recall": [],
                     "unanswerable_empty": []} for k in depths}
    budget_acc = {b: {"recall": [], "precision": [], "path_recall": [],
                      "mean_lines": []} for b in budgets}
    category_acc = {c: {k: {"recall": [], "precision": [], "path_recall": []}
                        for k in depths} for c in CATEGORIES}
    question_rows = []
    exploration_rows = []
    warm_latencies = []
    cold_ms = None
    storage_bytes = 0
    worker = None
    try:
        worker = CandidateProcess(name)
        started = time.perf_counter()
        worker.ingest(corpus_dir, {})
        ingest_ms = (time.perf_counter() - started) * 1000.0
        for question in world["questions"]:
            started = time.perf_counter()
            hits = worker.search(question["question"], question["as_of"],
                                 depth=max_depth)
            latency = (time.perf_counter() - started) * 1000.0
            if cold_ms is None:
                cold_ms = latency  # first query per world and candidate
            else:
                warm_latencies.append(latency)
            hits = hits[:max_depth]
            ranked = [{"document": hit["document"], "line": hit["line"],
                       "score": hit.get("score")} for hit in hits]
            token_counts = [len(hit["text"].split()) for hit in hits]
            available = truth[question["id"]]["available"]
            # Explorer candidates report per-search measurements (hops/steps/
            # entities or the gate verdict); non-explorers report nothing.
            trailer = worker.last_trailer()
            if isinstance(trailer, dict) and trailer.get("kind") in ("explore",
                                                                      "gate"):
                exploration_rows.append(_exploration_row(available, trailer))
            path = proofs[question["id"]]["path"]
            for k in depths:
                metrics = facts.retrieval_metrics(path, question["as_of"],
                                                  _refs(ranked, k), available)
                accumulator = depth_acc[k]
                if available:
                    accumulator["recall"].append(metrics["evidence_recall"])
                    accumulator["precision"].append(metrics["evidence_precision"])
                    accumulator["path_recall"].append(metrics["complete_path_recall"])
                    if question["category"] in category_acc:
                        category = category_acc[question["category"]][k]
                        category["recall"].append(metrics["evidence_recall"])
                        category["precision"].append(metrics["evidence_precision"])
                        category["path_recall"].append(metrics["complete_path_recall"])
                else:
                    accumulator["unanswerable_empty"].append(
                        1.0 if not ranked[:k] else 0.0)
            for budget in budgets:
                prefix = budget_prefix_length(ranked, token_counts, budget)
                metrics = facts.retrieval_metrics(path, question["as_of"],
                                                  _refs(ranked, prefix), available)
                accumulator = budget_acc[budget]
                if available:
                    accumulator["recall"].append(metrics["evidence_recall"])
                    accumulator["precision"].append(metrics["evidence_precision"])
                    accumulator["path_recall"].append(metrics["complete_path_recall"])
                    accumulator["mean_lines"].append(float(prefix))
            question_rows.append({
                "seed": world["seed"], "candidate": name,
                "question_id": question["id"], "question": question["question"],
                "as_of": question["as_of"], "category": question["category"],
                "available": available, "ranked": ranked})
        try:
            storage_bytes = worker.storage_bytes()
        except Exception:
            storage_bytes = 0
    finally:
        if worker is not None:
            worker.close()
    block = {
        "name": name, "seed": world["seed"], "status": "ok",
        "depths": {str(k): {metric: _mean(values)
                            for metric, values in depth_acc[k].items()}
                   for k in depths},
        "budgets": {str(b): {metric: _mean(values)
                             for metric, values in budget_acc[b].items()}
                    for b in budgets},
        "per_category": {c: {metric: {str(k): _mean(category_acc[c][k][metric])
                                      for k in depths}
                             for metric in PAIR_METRICS}
                         for c in CATEGORIES},
        "cost": {"ingest_ms": ingest_ms,
                 "cold_ms": cold_ms if cold_ms is not None else 0.0,
                 "warm_latencies_ms": warm_latencies,
                 "storage_bytes": storage_bytes},
    }
    exploration = _exploration_block(exploration_rows)
    if exploration is not None:
        block["exploration"] = exploration
    return block, question_rows


def _summarise(world_blocks, depths, budgets, repetitions):
    """Tournament-level aggregation of equal-weight world blocks."""
    def per_world(metric, kind, key):
        return [block[kind][str(key)][metric] for block in world_blocks]

    depths_summary = {
        str(k): {metric: _mean(per_world(metric, "depths", k))
                 for metric in ("recall", "precision", "path_recall",
                                "unanswerable_empty")}
        for k in depths}
    budgets_summary = {
        str(b): {metric: _mean(per_world(metric, "budgets", b))
                 for metric in ("recall", "precision", "path_recall",
                                "mean_lines")}
        for b in budgets}
    per_category = {}
    for category in CATEGORIES:
        per_category[category] = {
            metric: {str(k): _mean([block["per_category"][category][metric][str(k)]
                                    for block in world_blocks])
                     for k in depths}
            for metric in PAIR_METRICS}
    summary = {("%s@%d" % (metric, k)):
               interval([value for value in
                         (block["depths"][str(k)][metric]
                          for block in world_blocks) if value is not None],
                        repetitions)
               for metric in PAIR_METRICS for k in depths}
    cost = {
        "ingest_ms": _mean([block["cost"]["ingest_ms"] for block in world_blocks]),
        "cold_ms": _mean([block["cost"]["cold_ms"] for block in world_blocks]),
        "storage_bytes": sum(block["cost"]["storage_bytes"] for block in world_blocks),
    }
    warm = sorted(latency for block in world_blocks
                  for latency in block["cost"]["warm_latencies_ms"])
    cost["warm_p50_ms"] = percentile(warm, 0.50)
    cost["warm_p95_ms"] = percentile(warm, 0.95)
    summary_block = {"status": "ok", "depths": depths_summary,
                     "budgets": budgets_summary, "per_category": per_category,
                     "summary": summary, "cost": cost}
    exploration = _exploration_summary(world_blocks)
    if exploration is not None:
        summary_block["exploration"] = exploration
    return summary_block


def paired_comparisons(blocks_by_candidate, order, depths, repetitions):
    """Paired percentile bootstrap over worlds for every candidate pair."""
    comparisons = []
    for first, second in itertools.combinations(order, 2):
        for metric in PAIR_METRICS:
            for k in depths:
                key = "%s@%d" % (metric, k)
                deltas = []
                for seed, block_first in blocks_by_candidate[first].items():
                    block_second = blocks_by_candidate[second].get(seed)
                    if block_second is None:
                        continue
                    a = block_first["depths"][str(k)][metric]
                    b = block_second["depths"][str(k)][metric]
                    if a is not None and b is not None:
                        deltas.append(a - b)
                if len(deltas) < 2:
                    continue  # an interval needs at least two worlds
                result = interval(deltas, repetitions)
                comparisons.append({
                    "first": first, "second": second, "metric": key,
                    "direction": "first minus second",
                    "estimate": result["estimate"], "ci95": result["ci95"],
                    "worlds": result["worlds"]})
    return {
        "method": "paired percentile bootstrap over worlds",
        "estimand": "equal-weight mean of world-level question-macro metrics",
        "confidence_level": 0.95,
        "replicates": repetitions,
        "independent_unit": "world",
        "comparisons": comparisons,
    }


#: The run-retrieval settings a frozen configuration fixes.
FROZEN_SETTING_KEYS = ("size", "mutations", "per_category", "candidates",
                       "depths", "token_budgets", "bootstrap_replicates")


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_keys(names):
    """Model keys (in candidate order, deduplicated) a candidate list needs."""
    keys = []
    for name in names:
        model = RETRIEVERS_BY_NAME[name].model
        if model != "-" and model != "hash" and model not in keys:
            keys.append(model)
    return keys


def _model_lock(model_key, environ=None):
    """Freezable state of one model: pinned revision plus manifest and file hashes.

    ``manifest_sha256`` is the hash of ``manifest.json`` itself and ``files``
    the sha256 of every file the manifest records (a file that cannot be read
    or is absent is recorded as None). A model whose artifacts are not
    installed yet is locked as ``{manifest_sha256: None, files: None}``.
    """
    from ivik.retrieval.models import model_spec
    spec = model_spec(model_key)
    directory = os.path.join(model_dir(environ), model_key)
    manifest_path = os.path.join(directory, "manifest.json")
    try:
        with open(manifest_path, "rb") as handle:
            data = handle.read()
        manifest = json.loads(data.decode("utf-8"))
        files = manifest["files"]
        if not isinstance(files, dict) or not files:
            raise ValueError("empty files")
    except (OSError, ValueError, KeyError, TypeError):
        return {"revision": spec.revision, "manifest_sha256": None,
                "files": None}
    locked_files = {}
    for name in files:
        try:
            locked_files[name] = _sha256_file(os.path.join(directory, "files", name))
        except OSError:
            locked_files[name] = None
    return {"revision": spec.revision,
            "manifest_sha256": hashlib.sha256(data).hexdigest(),
            "files": locked_files}


def model_locks(names, environ=None):
    """The frozen artifact state of every model-backed candidate in ``names``."""
    return {key: _model_lock(key, environ) for key in _model_keys(names)}


def _check_model_locks(locks, environ=None):
    """Refuse to run when any recorded model artifact state differs now."""
    if not isinstance(locks, dict):
        raise RetrievalError("invalid configuration: missing model state")
    for key, recorded in locks.items():
        if _model_lock(key, environ) != recorded:
            raise RetrievalError("model artifacts changed since configuration "
                                 "was frozen")


def freeze_retrieval(out, size=5, mutations=4, per_category=5,
                     candidates=DEFAULT_CANDIDATES, depths=DEFAULT_DEPTHS,
                     token_budgets=DEFAULT_TOKEN_BUDGETS,
                     bootstrap_replicates=DEFAULT_BOOTSTRAP_REPLICATES):
    """Write a frozen ``run-retrieval`` configuration; runs no worlds, no worker.

    The file records the settings (by option name with ``_`` for ``-``), the
    source hashes of this implementation and the manifest/file state of every
    model the candidates need, so a later ``run-retrieval --config`` can prove
    the settings are exactly these and nothing has changed since the freeze.
    """
    names = parse_candidate_names(candidates)
    for label, value in (("--size", size), ("--mutations", mutations),
                         ("--per-category", per_category)):
        try:
            if int(value) < 1:
                raise ValueError
        except (TypeError, ValueError):
            raise RetrievalError("%s must be a positive integer" % label) from None
    depth_list = parse_positive_ints(depths, "depths must be positive integers")
    budget_list = parse_positive_ints(token_budgets,
                                      "token budgets must be positive integers")
    try:
        repetitions = int(bootstrap_replicates)
    except (TypeError, ValueError):
        raise RetrievalError("bootstrap replicates must be an integer") from None
    if repetitions < 100:
        raise RetrievalError("at least 100 bootstrap replicates required")
    settings = {"size": int(size), "mutations": int(mutations),
                "per_category": int(per_category), "candidates": names,
                "depths": depth_list, "token_budgets": budget_list,
                "bootstrap_replicates": repetitions}
    payload = {"settings": settings, "source_hashes": source_hashes(),
               "models": model_locks(names)}
    data = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    path = Path(out)
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return ["FROZEN %s" % hashlib.sha256(data).hexdigest()]


def load_configuration(path):
    """Read a freeze-retrieval file: settings, source hashes, model state, hash."""
    try:
        data = Path(path).read_bytes()
        config = json.loads(data.decode("utf-8"))
    except OSError as exc:
        raise RetrievalError("cannot read configuration: %s" % path) from exc
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise RetrievalError("invalid configuration: %s" % exc) from None
    if not isinstance(config, dict):
        raise RetrievalError("invalid configuration: %s" % path)
    settings = config.get("settings")
    hashes = config.get("source_hashes")
    models = config.get("models")
    if (not isinstance(settings, dict) or not isinstance(hashes, dict)
            or not isinstance(models, dict)
            or any(key not in FROZEN_SETTING_KEYS for key in settings)
            or any(not isinstance(value, str) for value in hashes.values())):
        raise RetrievalError("invalid configuration: %s" % path)
    return {"settings": settings, "source_hashes": hashes, "models": models,
            "sha256": hashlib.sha256(data).hexdigest()}


def run_retrieval(seeds=None, config=None, fresh_worlds=None, size=5,
                  mutations=4, per_category=5, candidates=DEFAULT_CANDIDATES,
                  depths=DEFAULT_DEPTHS, token_budgets=DEFAULT_TOKEN_BUDGETS,
                  bootstrap_replicates=DEFAULT_BOOTSTRAP_REPLICATES, base=None):
    """Run the tournament; returns ``(study_id, report, path, lines)``."""
    names = parse_candidate_names(candidates)
    config_sha256 = None
    if config is not None:
        if fresh_worlds is None:
            raise RetrievalError("--config requires --fresh-worlds")
        if seeds is not None:
            raise RetrievalError("settings are fixed by --config")
        frozen = load_configuration(config)
        role = "evaluation"
        if not isinstance(fresh_worlds, int) or not 1 <= fresh_worlds <= 100:
            raise RetrievalError("--fresh-worlds must be between 1 and 100")
        # Both checks run before anything is written: a stale configuration
        # leaves no partial study behind.
        if frozen["source_hashes"] != source_hashes():
            raise RetrievalError("implementation changed since configuration "
                                 "was frozen")
        _check_model_locks(frozen["models"])
        config_sha256 = frozen["sha256"]
        settings = frozen["settings"]
        size = settings.get("size", size)
        mutations = settings.get("mutations", mutations)
        per_category = settings.get("per_category", per_category)
        candidates = settings.get("candidates", candidates)
        depths = settings.get("depths", depths)
        token_budgets = settings.get("token_budgets", token_budgets)
        bootstrap_replicates = settings.get("bootstrap_replicates",
                                            bootstrap_replicates)
        names = parse_candidate_names(candidates)
        seed_list = []
        while len(seed_list) < fresh_worlds:
            value = secrets.randbits(63)
            if value not in seed_list:
                seed_list.append(value)
    else:
        if fresh_worlds is not None:
            raise RetrievalError("--fresh-worlds requires --config")
        if seeds is None:
            raise RetrievalError("--seeds or --config is required")
        role = "development"
        seed_list = parse_seeds(seeds)
    depth_list = parse_positive_ints(
        depths, "depths must be positive integers")
    budget_list = parse_positive_ints(
        token_budgets, "token budgets must be positive integers")
    try:
        repetitions = int(bootstrap_replicates)
    except (TypeError, ValueError):
        raise RetrievalError("bootstrap replicates must be an integer") from None
    if repetitions < 100:
        raise RetrievalError("at least 100 bootstrap replicates required")

    base = base or registry.home()
    study_id = next_retrieval_id(base)
    directory = Path(base) / "retrieval" / study_id
    directory.mkdir(parents=True)

    worlds = []
    for seed in seed_list:
        world = build_world(seed, size, mutations, per_category)
        corpus_dir = directory / "worlds" / ("seed-%d" % seed) / "corpus"
        write_corpus(world["documents"], corpus_dir)
        worlds.append((world, corpus_dir))

    skipped = []
    blocks_by_candidate = {}
    question_rows = []
    for name in names:
        reason = CANDIDATES[name].unavailable(os.environ)
        if reason:
            skipped.append({"name": name, "reason": reason})
            continue
        per_candidate = {}
        for world, corpus_dir in worlds:
            block, rows = evaluate_candidate(name, world, str(corpus_dir),
                                             depth_list, budget_list)
            per_candidate[world["seed"]] = block
            question_rows.extend(rows)
        blocks_by_candidate[name] = per_candidate

    candidate_blocks = {}
    for name in names:
        if name in blocks_by_candidate:
            blocks = list(blocks_by_candidate[name].values())
            candidate_blocks[name] = _summarise(blocks, depth_list, budget_list,
                                                repetitions)
        else:
            reason = next(s["reason"] for s in skipped if s["name"] == name)
            candidate_blocks[name] = {"status": "skipped", "reason": reason}

    report = {
        "retrieval_id": study_id,
        "role": role,
        "benchmark_version": 3,
        "size": size,
        "mutations": mutations,
        "per_category": per_category,
        "seeds": list(seed_list),
        "depths": depth_list,
        "token_budgets": budget_list,
        "bootstrap_replicates": repetitions,
        "candidate_names": list(names),
        "config_sha256": config_sha256,
        "total_questions": sum(len(world["questions"]) for world, _ in worlds),
        "worlds": [{
            "seed": world["seed"],
            "questions": len(world["questions"]),
            "world_hash": world["hashes"]["world"],
            "corpus_hash": world["hashes"]["corpus"],
            "benchmark_hash": world["hashes"]["benchmark"],
            "candidates": {name: _world_candidate_block(
                blocks_by_candidate[name][world["seed"]]
            ) for name in names if name in blocks_by_candidate}
        } for world, _ in worlds],
        "per_world": None,  # aliased to "worlds" below, like run-multiseed
        "candidates": candidate_blocks,
        "per_candidate": None,  # aliased to "candidates", like run-multiseed
        "skipped": skipped,
        "questions": question_rows,
        "paired": paired_comparisons(
            blocks_by_candidate, [name for name in names
                                  if name in blocks_by_candidate],
            depth_list, repetitions),
    }
    report["per_world"] = report["worlds"]
    report["per_candidate"] = report["candidates"]
    report["paired"]["paired_comparisons"] = report["paired"]["comparisons"]
    path = directory / "report.json"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(report, sort_keys=True) + "\n")
    return study_id, report, str(path), retrieval_lines(report, str(path))


def _world_candidate_block(block):
    """One candidate's per-world report entry (warm latencies stay out)."""
    entry = {
        "status": "ok",
        "depths": block["depths"],
        "budgets": block["budgets"],
        "per_category": block["per_category"],
        "cost": {key: value for key, value in block["cost"].items()
                 if key != "warm_latencies_ms"},
    }
    if block.get("exploration") is not None:
        entry["exploration"] = block["exploration"]
    return entry


def retrieval_lines(report, path):
    """Stdout of ``run-retrieval``."""
    lines = ["RETRIEVAL %s role=%s worlds=%d questions=%d"
             % (report["retrieval_id"], report["role"], len(report["seeds"]),
                report["total_questions"])]
    for world in report["worlds"]:
        lines.append("WORLD seed=%d questions=%d world_hash=%s corpus_hash=%s "
                     "benchmark_hash=%s"
                     % (world["seed"], world["questions"], world["world_hash"],
                        world["corpus_hash"], world["benchmark_hash"]))
    for name in report["candidate_names"]:
        block = report["candidates"][name]
        if block["status"] != "ok":
            lines.append("SKIPPED %s %s" % (name, block["reason"]))
            continue
        for k in report["depths"]:
            metrics = block["depths"][str(k)]
            lines.append("DEPTH %s k=%d recall=%s precision=%s path_recall=%s "
                         "unanswerable_empty=%s"
                         % (name, k, _fmt(metrics["recall"]),
                            _fmt(metrics["precision"]),
                            _fmt(metrics["path_recall"]),
                            _fmt(metrics["unanswerable_empty"])))
        for budget in report["token_budgets"]:
            metrics = block["budgets"][str(budget)]
            lines.append("BUDGET %s tokens=%d recall=%s precision=%s "
                         "path_recall=%s mean_lines=%s"
                         % (name, budget, _fmt(metrics["recall"]),
                            _fmt(metrics["precision"]),
                            _fmt(metrics["path_recall"]),
                            _fmt(metrics["mean_lines"])))
        cost = block["cost"]
        lines.append("COST %s ingest_ms=%.3f cold_ms=%.3f warm_p50_ms=%.3f "
                     "warm_p95_ms=%.3f storage_bytes=%d"
                     % (name, cost["ingest_ms"], cost["cold_ms"],
                        cost["warm_p50_ms"], cost["warm_p95_ms"],
                        cost["storage_bytes"]))
        # Explorer candidates report exploration or gate measurements right
        # after their own COST line; other candidates print nothing extra.
        exploration = block.get("exploration")
        if exploration is not None:
            lines.append(_exploration_line(name, exploration))
    lines.append("REPORT %s" % path)
    return lines
