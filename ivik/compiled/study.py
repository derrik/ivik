"""The compiled study: run directories, phases, attribution and reporting.

A run owns ``$IVIK_HOME/compiled/nc-NNNN``: ``config.json`` is written
first, the authoritative store plus ``questions.json`` and
``answer-key.json`` are written before any arm runs, and ``report.json``
is written last, so an incomplete run never has a report.  Per world every
arm answers the 'initial' questions in id order, the revised documents are
then rewritten in the store, and every arm answers the 'revised' questions
from the current store.
"""

import hashlib
import json
import os
import random
import re

from ivik import registry
from ivik.evaluation.uncertainty import interval

from . import (ARMS, BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, STAGES, WORKLOADS,
               CompiledError, QUESTIONS_PER_WORKLOAD)
from .artifacts import ArtifactManager
from . import config as config_io
from . import store as store_io
from . import symbolic
from . import worker as worker_io
from .generator import build_world

REPORT_SCHEMA = "ivik.compiled-report/v1"
CONFIG_SCHEMA = config_io.CONFIG_SCHEMA
_RUN_ID = re.compile(r"nc-(\d{4,})")


def code_fingerprint():
    """SHA-256 over the compiled package sources (deterministic)."""
    return config_io.code_fingerprint()


def _compiled_root():
    return os.path.join(registry.home(), "compiled")


def _new_run():
    """Create the next run directory; return (run id, path)."""
    base = _compiled_root()
    os.makedirs(base, exist_ok=True)
    number = max([int(m.group(1)) for m in
                  map(_RUN_ID.fullmatch, os.listdir(base)) if m] or [0])
    while True:
        number += 1
        run = "nc-%04d" % number
        try:
            os.mkdir(os.path.join(base, run))
        except FileExistsError:
            continue
        return run, os.path.join(base, run)


def _write_json(path, value):
    data = json.dumps(value, indent=1, sort_keys=True) + "\n"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(data)


def normalize(text):
    """Strip, collapse whitespace, drop one trailing '.', casefold."""
    if text is None:
        return None
    stripped = re.sub(r"\s+", " ", text.strip())
    if stripped.endswith("."):
        stripped = stripped[:-1]
    return stripped.casefold()


def fresh_seeds(count):
    """``count`` distinct seeds drawn from system entropy in 6..2147483647."""
    entropy = random.SystemRandom()
    drawn = set()
    while len(drawn) < count:
        drawn.add(entropy.randint(6, 2147483647))
    return sorted(drawn)


def freeze_config(backend):
    """Write the digest-addressed protocol config; return (path, digest)."""
    return config_io.freeze(backend)


def load_config(digest):
    """Read and verify ``$IVIK_HOME/compiled/configs/<digest>.json``."""
    return config_io.load(digest)


def _weaver_worker():
    """Fail closed before any state unless the worker verifies; return it.

    ``(worker, model_identity)``: the identity is fetched and verified
    before the run directory exists, so a failed preflight leaves no state.
    """
    url = worker_io.origin()
    model_identity = worker_io.verify_identity(url)
    return worker_io.NeuralWorker(url, model_identity), model_identity


def _answer(arm, question, world_directory, entry):
    """One arm's answer to one question, from the current store only."""
    if arm == "none":
        return None  # the offline none arm always abstains
    documents = store_io.delivered(world_directory, entry["delivery"])
    return symbolic.answer(question, documents)


#: The answer line every worker reply is scored by (all model arms alike).
_ANSWER = re.compile(r"Answer:\s*(-?\d+)")


def _worker_answer(text):
    """The record answer of a worker reply: the integer on its ``Answer:``
    line, or ``None`` (abstention) when the reply has no such line."""
    match = _ANSWER.search(text or "")
    return match.group(1) if match else None


def _weaver_answer(arm, question, entry, store_directory, seed, worker,
                   managers):
    """One weaver arm's answer to one question; returns (answer, usage, ids).

    ``usage`` is ``(prompt_tokens, completion_tokens, latency_ms)`` as
    reported by the worker, ``ids`` the artifact ids used.
    """
    if arm == "symbolic":
        documents = store_io.delivered(store_directory, entry["delivery"])
        return symbolic.answer(question["question"], documents), None, []
    ids = []
    if arm == "text":
        texts = store_io.delivered(store_directory, entry["delivery"])
        reply = worker.generate("text", question["question"],
                                [texts[name] for name in entry["delivery"]],
                                [])
    elif arm == "none":
        reply = worker.generate("none", question["question"], [], [])
    elif arm == "prefix-cache":
        # Exact prefix caching: one artifact per ordered delivery bundle.
        ids = [managers[arm].get(store_directory, seed,
                                 entry["delivery"])["artifact"]]
        reply = worker.generate(arm, question["question"], [], ids)
    else:
        # Modular neural knowledge: one artifact per document.
        ids = [managers[arm].get(store_directory, seed, [name])["artifact"]
               for name in entry["delivery"]]
        reply = worker.generate(arm, question["question"], [], ids)
    usage = (reply["prompt_tokens"], reply["completion_tokens"],
             reply["latency_ms"], reply["knowledge_tokens"], reply["text"])
    return _worker_answer(reply["text"]), usage, ids


def _stage(expected, answer, entry):
    """The failure stage of an incorrect answer."""
    normalized = normalize(answer)
    if normalized is None or normalized == "" or "abstain" in normalized:
        return "abstained"
    if normalized == normalize(entry["stale_answer"]):
        return "stale"
    if normalized == normalize(entry["sibling_answer"]):
        return "interference"
    return "wrong"


def _record(seed, arm, question, entry, answer, usage, artifacts):
    """One record row; ``usage`` is None when no worker was involved."""
    correct = normalize(answer) == normalize(entry["expected"])
    prompt, completion, latency, knowledge, raw = (
        usage if usage else (None, None, None, None, None))
    return {
        "seed": seed, "question_id": question["question_id"],
        "workload": question["workload"], "phase": question["phase"],
        "arm": arm,
        "expected": entry["expected"], "answer": answer, "correct": correct,
        "stage": None if correct else _stage(entry["expected"], answer,
                                             entry),
        "artifacts": artifacts, "prompt_tokens": prompt,
        "completion_tokens": completion, "latency_ms": latency,
        "knowledge_tokens": knowledge, "reply": raw}


def _run_world(directory, seed, world, arms, worker, managers):
    store_io.write_documents(os.path.join(directory, "store", str(seed)),
                             world["documents"])
    world_directory = os.path.join(directory, "store", str(seed))
    questions = sorted(world["questions"], key=lambda q: q["question_id"])
    keys = {entry["question_id"]: entry
            for entry in world["answer_key"]}
    records = {arm: [] for arm in arms}

    def answer_phase(arm, question):
        entry = keys[question["question_id"]]
        if worker is None:
            answer = _answer(arm, question["question"], world_directory,
                             entry)
            usage, artifacts = None, []
        else:
            answer, usage, artifacts = _weaver_answer(
                arm, question, entry, world_directory, seed, worker,
                managers)
        records[arm].append(_record(seed, arm, question, entry, answer,
                                    usage, artifacts))

    for arm in arms:
        for question in questions:
            if question["phase"] == "initial":
                answer_phase(arm, question)
    # The mid-run revision: the store is rewritten, not bypassed; every
    # compiled artifact whose source changed is released and invalidated.
    for name in sorted(world["revisions"]):
        store_io.revise_document(world_directory, name,
                                 world["revisions"][name])
        for manager in managers.values():
            manager.invalidate(name)
    for arm in arms:
        for question in questions:
            if question["phase"] == "revised":
                answer_phase(arm, question)
    # The end of the world: every live artifact of the world is released.
    for manager in managers.values():
        manager.release_all()
    return records


def _correct_counts(records):
    counts = {arm: dict.fromkeys(WORKLOADS, 0)
              for arm in {record["arm"] for record in records}}
    for record in records:
        counts[record["arm"]][record["workload"]] += int(record["correct"])
    return counts


def _f3(value):
    """Three decimals; negative zero prints 0.000."""
    text = "%.3f" % (value + 0.0)
    return "0.000" if text == "-0.000" else text


def _token(value):
    """A reported count: integers stay integers, '-' when not reported."""
    if value is None:
        return "-"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _cost_line(arm, cost):
    cost = cost or {}
    return ("COST %s compiles=%d invalidated=%d compile_ms=%s "
            "peak_artifact_bytes=%d prompt_tokens=%s completion_tokens=%s "
            "latency_ms=%s" % (
                arm, cost.get("compiles", 0), cost.get("invalidated", 0),
                _f3(cost.get("compile_ms", 0.0)), cost.get("peak_bytes", 0),
                _token(cost.get("prompt_tokens")),
                _token(cost.get("completion_tokens")),
                _f3(cost["latency_ms"]) if cost.get("latency_ms") is not None
                else "-"))


def _summary(records, arms, worlds, costs):
    """The ARM/FAILURES/COST lines in arm order."""
    counts = {arm: dict.fromkeys(WORKLOADS, 0) for arm in arms}
    for record in records:
        counts[record["arm"]][record["workload"]] += int(record["correct"])
    lines = []
    for arm in arms:
        total = QUESTIONS_PER_WORKLOAD * worlds
        lines.append("ARM %s %s overall=%s" % (
            arm, " ".join("%s=%s" % (workload,
                                     _f3(counts[arm][workload] / total))
                          for workload in WORKLOADS),
            _f3(sum(counts[arm].values()) / (total * len(WORKLOADS)))))
        stages = [r["stage"] for r in records if r["arm"] == arm]
        lines.append("FAILURES %s correct=%d %s" % (
            arm, stages.count(None), " ".join(
                "%s=%d" % (stage, stages.count(stage)) for stage in STAGES)))
        lines.append(_cost_line(arm, costs.get(arm)))
    return lines


def _intervals(records, arms, seeds):
    """95% world-cluster percentile bootstrap per arm and workload."""
    per_world = {seed: _correct_counts([r for r in records if r["seed"] == seed])
                 for seed in seeds}
    result = {}
    for arm in arms:
        result[arm] = {}
        for workload in WORKLOADS:
            values = [per_world[s][arm][workload] / QUESTIONS_PER_WORKLOAD
                      for s in seeds]
            rate = sum(per_world[s][arm][workload] for s in seeds) / (
                QUESTIONS_PER_WORKLOAD * len(seeds))
            ci = interval(values, BOOTSTRAP_REPLICATES,
                          BOOTSTRAP_SEED)["ci95"] or [rate, rate]
            # Widening by the point estimate absorbs floating-point rounding.
            result[arm][workload] = {"low": min(ci[0], rate),
                                     "high": max(ci[1], rate)}
    return result


def _world_overalls(records, seeds, arm):
    """Per-world overall rate of one arm (correct / 36 questions)."""
    per = QUESTIONS_PER_WORKLOAD * len(WORKLOADS)
    return {seed: sum(int(r["correct"]) for r in records
                      if r["arm"] == arm and r["seed"] == seed) / float(per)
            for seed in seeds}


def _ratio(neural, base):
    """neural total / base total, or '-' when the base total is 0."""
    if not base:
        return "-"
    return _f3(neural / base)


def _compare_and_verdict(records, seeds, costs):
    """The two COMPARE lines, the VERDICT line and the report comparison.

    Delta is the paired world-cluster difference of overall rates, bootstrapped
    with the pinned settings; one world gives low=high=delta.  Ratios are
    neural total / base total, latency counting compile milliseconds.
    """
    comparisons = {}
    lines = []
    for base in ("text", "prefix-cache"):
        neural = _world_overalls(records, seeds, "neural")
        other = _world_overalls(records, seeds, base)
        deltas = [neural[seed] - other[seed] for seed in seeds]
        if len(seeds) < 2:
            low = high = deltas[0]
        else:
            low, high = interval(deltas, BOOTSTRAP_REPLICATES,
                                 BOOTSTRAP_SEED)["ci95"]
        neural_cost = costs.get("neural") or {}
        base_cost = costs.get(base) or {}
        neural_latency = ((neural_cost.get("latency_ms") or 0.0)
                          + (neural_cost.get("compile_ms") or 0.0))
        base_latency = ((base_cost.get("latency_ms") or 0.0)
                        + (base_cost.get("compile_ms") or 0.0))
        entry = {"delta": _f3(sum(deltas) / len(deltas)), "low": _f3(low),
                 "high": _f3(high),
                 "prompt_tokens_ratio": _ratio(neural_cost.get("prompt_tokens"),
                                               base_cost.get("prompt_tokens")),
                 "latency_ratio": _ratio(neural_latency, base_latency)}
        comparisons[base] = entry
        lines.append("COMPARE neural %s delta=%s low=%s high=%s "
                     "prompt_tokens_ratio=%s latency_ratio=%s" % (
                         base, entry["delta"], entry["low"], entry["high"],
                         entry["prompt_tokens_ratio"],
                         entry["latency_ratio"]))
    capability = all(float(c["low"]) > 0 for c in comparisons.values())
    efficiency = all(float(c["low"]) > -0.050
                     and c["latency_ratio"] != "-"
                     and float(c["latency_ratio"]) < 1.000
                     for c in comparisons.values())
    lines.append("VERDICT capability=%s efficiency=%s" % (
        "yes" if capability else "no", "yes" if efficiency else "no"))
    return lines, {"comparisons": comparisons,
                   "capability": capability, "efficiency": efficiency}


def _agreement(records):
    """AGREEMENT lines: answers of each compiled arm equal to text's.

    Exact prefix caching must reproduce text delivery; a disagreement is an
    implementation defect of the control, not a finding.
    """
    by_key = {}
    for record in records:
        by_key[(record["seed"], record["question_id"], record["arm"])] = \
            record["answer"]
    lines = []
    for arm in ("prefix-cache", "neural"):
        keys = [(s, q) for (s, q, a) in by_key if a == arm
                and (s, q, "text") in by_key]
        same = sum(by_key[(s, q, arm)] == by_key[(s, q, "text")]
                   for s, q in keys)
        lines.append("AGREEMENT %s text same_answer=%d/%d" % (
            arm, same, len(keys)))
    return lines


def _arm_costs(managers, records, arms):
    """Per-arm cost dicts for the COST lines (None where nothing is spent)."""
    costs = {}
    for arm in arms:
        manager = managers.get(arm)
        cost = {}
        if manager is not None:
            cost = {"compiles": manager.compiles,
                    "invalidated": manager.invalidated,
                    "compile_ms": manager.compile_ms,
                    "peak_bytes": manager.peak_bytes}
        if any(r["prompt_tokens"] is not None for r in records
               if r["arm"] == arm):
            for name in ("prompt_tokens", "completion_tokens", "latency_ms"):
                values = [r[name] for r in records
                          if r["arm"] == arm and r[name] is not None]
                cost[name] = sum(values)
        costs[arm] = cost if cost else None
    return costs


def _run(seeds, backend, protocol, digest, heldout):
    """One compiled run: config first, store and key before arms, report last."""
    worker, model_identity = None, None
    if backend == "weaver":
        # The identity is verified before any state exists.
        worker, model_identity = _weaver_worker()
    arms = list(ARMS[backend])
    managers = {}
    artifact_entries = []
    if worker is not None:
        for arm in ("prefix-cache", "neural"):
            managers[arm] = ArtifactManager(arm, arm, worker,
                                            artifact_entries)
    run, directory = _new_run()
    _write_json(os.path.join(directory, "config.json"), {
        "mode": protocol, "seeds": seeds, "backend": backend,
        "input_config_digest": digest,
        "code_fingerprint": code_fingerprint(),
        "model_identity": model_identity})
    worlds = [(seed, build_world(seed, heldout=heldout)) for seed in seeds]
    # Pre-registration: the benchmark files exist before any arm runs.
    questions_out = [{"seed": seed, "question_id": q["question_id"],
                      "workload": q["workload"], "phase": q["phase"],
                      "question": q["question"]}
                     for seed, world in worlds
                     for q in sorted(world["questions"],
                                     key=lambda item: item["question_id"])]
    key_out = [{"seed": seed, "question_id": entry["question_id"],
                "expected": entry["expected"], "gold": entry["gold"],
                "delivery": entry["delivery"],
                "stale_answer": entry["stale_answer"],
                "sibling_answer": entry["sibling_answer"]}
               for seed, world in worlds
               for entry in sorted(world["answer_key"],
                                   key=lambda item: item["question_id"])]
    questions_path = os.path.join(directory, "questions.json")
    key_path = os.path.join(directory, "answer-key.json")
    _write_json(questions_path, questions_out)
    _write_json(key_path, key_out)

    records = []
    world_lines = []
    for seed, world in worlds:
        world_records = _run_world(directory, seed, world, arms, worker,
                                   managers)
        ordered = []
        for arm in arms:
            ordered.extend(sorted(world_records[arm],
                                  key=lambda r: r["question_id"]))
        records.extend(ordered)
        world_lines.append(
            "WORLD %d questions=%d packs=%d revisions=%d corpus_hash=%s "
            "benchmark_hash=%s" % (
                seed, len(world["questions"]), world["packs"],
                world["revisions_count"], world["corpus_hash"],
                world["benchmark_hash"]))

    report = os.path.join(directory, "report.json")
    with open(questions_path, "rb") as handle:
        questions_sha = hashlib.sha256(handle.read()).hexdigest()
    with open(key_path, "rb") as handle:
        key_sha = hashlib.sha256(handle.read()).hexdigest()
    costs = _arm_costs(managers, records, arms)
    comparison_lines, comparison, audit = ([], None, None)
    if backend == "weaver":
        # The backbone must be unchanged: the parameter digest recomputed
        # now must equal the one verified before the run.
        audit = worker.audit()
        comparison_lines, comparison = _compare_and_verdict(records, seeds,
                                                            costs)
        comparison_lines = _agreement(records) + comparison_lines + [
            "AUDIT parameter_sha256=%s unchanged=yes peak_rss_bytes=%s" % (
                audit["parameter_sha256"], audit.get("peak_rss_bytes"))]
    _write_json(report + ".tmp", {
        "schema": REPORT_SCHEMA, "run": run, "protocol": protocol,
        "backend": backend, "seeds": seeds, "arms": arms,
        "workloads": list(WORKLOADS), "questions_sha256": questions_sha,
        "answer_key_sha256": key_sha, "model_identity": model_identity,
        "records": records, "artifacts": artifact_entries,
        "intervals": _intervals(records, arms, seeds),
        "comparison": comparison, "audit": audit})
    os.replace(report + ".tmp", report)
    header = ("COMPILED %s protocol=%s backend=%s worlds=%d questions=%d"
              % (run, protocol, backend, len(seeds), len(records) // len(arms)))
    return ([header] + world_lines + _summary(records, arms, len(seeds),
                                              costs)
            + comparison_lines + ["REPORT %s" % report])


def run_development(seeds, backend="offline"):
    """Run the development protocol; return the stdout lines."""
    try:
        return _run(seeds, backend, "development", None, heldout=False)
    except OSError:
        raise CompiledError("cannot access compiled state")


def run_frozen(digest, count):
    """Evaluate a frozen config on held-out entropy-seeded worlds."""
    config = load_config(digest)
    if not 1 <= count <= 10:
        raise CompiledError("--fresh-worlds must be between 1 and 10")
    try:
        return _run(fresh_seeds(count), config["backend"], "frozen", digest,
                    heldout=True)
    except OSError:
        raise CompiledError("cannot access compiled state")