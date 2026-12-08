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
from . import store as store_io
from . import symbolic
from .generator import build_world

REPORT_SCHEMA = "ivik.compiled-report/v1"
CONFIG_SCHEMA = "ivik.compiled-config/v1"
_RUN_ID = re.compile(r"nc-(\d{4,})")


def code_fingerprint():
    """SHA-256 over the compiled package sources (deterministic)."""
    import ivik.compiled
    directory = os.path.dirname(ivik.compiled.__file__)
    digest = hashlib.sha256()
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(directory, name), "rb") as handle:
            digest.update(name.encode("utf-8"))
            digest.update(b"\0")
            digest.update(handle.read())
    return digest.hexdigest()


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
    from . import arms_for
    arms_for(backend)  # rejects an unknown backend
    config = {"schema": CONFIG_SCHEMA, "backend": backend,
              "workloads": list(WORKLOADS), "arms": list(ARMS[backend]),
              "bootstrap": {"replicates": BOOTSTRAP_REPLICATES,
                            "seed": BOOTSTRAP_SEED},
              "code_fingerprint": code_fingerprint()}
    data = json.dumps(config, indent=1, sort_keys=True) + "\n"
    digest = hashlib.sha256(data.encode("utf-8")).hexdigest()
    directory = os.path.join(_compiled_root(), "configs")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, digest + ".json")
    if not os.path.isfile(path):
        with open(path, "x", encoding="utf-8") as handle:
            handle.write(data)
    return path, digest


def load_config(digest):
    """Read and verify ``$IVIK_HOME/compiled/configs/<digest>.json``."""
    path = os.path.join(_compiled_root(), "configs", digest + ".json")
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        raise CompiledError("compiled config not found: %s" % digest)
    if hashlib.sha256(data).hexdigest() != digest:
        raise CompiledError("invalid compiled config: %s" % digest)
    try:
        config = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise CompiledError("invalid compiled config: %s" % digest)
    if not isinstance(config, dict) or config.get("schema") != CONFIG_SCHEMA:
        raise CompiledError("invalid compiled config: %s" % digest)
    if config.get("code_fingerprint") != code_fingerprint():
        raise CompiledError("frozen compiled inputs changed")
    return config


def _weaver_preflight():
    """Fail closed before any state when the neural worker is unreachable."""
    raise CompiledError("neural worker unavailable")


def _answer(arm, question, world_directory, entry):
    """One arm's answer to one question, from the current store only."""
    if arm == "none":
        return None  # the offline none arm always abstains
    documents = store_io.delivered(world_directory, entry["delivery"])
    return symbolic.answer(question, documents)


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


def _run_world(directory, seed, world, arms):
    store_io.write_documents(os.path.join(directory, "store", str(seed)),
                             world["documents"])
    world_directory = os.path.join(directory, "store", str(seed))
    questions = sorted(world["questions"], key=lambda q: q["question_id"])
    keys = {entry["question_id"]: entry
            for entry in world["answer_key"]}
    records = {arm: [] for arm in arms}
    for arm in arms:
        for question in questions:
            if question["phase"] != "initial":
                continue
            entry = keys[question["question_id"]]
            answer = _answer(arm, question["question"], world_directory,
                             entry)
            correct = normalize(answer) == normalize(entry["expected"])
            records[arm].append({
                "seed": seed, "question_id": question["question_id"],
                "workload": question["workload"], "phase": question["phase"],
                "arm": arm, "expected": entry["expected"],
                "answer": answer, "correct": correct,
                "stage": None if correct else _stage(entry["expected"],
                                                     answer, entry),
                "artifacts": [], "prompt_tokens": None,
                "completion_tokens": None, "latency_ms": None})
    # The mid-run revision: the store is rewritten, not bypassed.
    for name in sorted(world["revisions"]):
        store_io.revise_document(world_directory, name,
                                 world["revisions"][name])
    for arm in arms:
        for question in questions:
            if question["phase"] != "revised":
                continue
            entry = keys[question["question_id"]]
            answer = _answer(arm, question["question"], world_directory,
                             entry)
            correct = normalize(answer) == normalize(entry["expected"])
            records[arm].append({
                "seed": seed, "question_id": question["question_id"],
                "workload": question["workload"], "phase": question["phase"],
                "arm": arm, "expected": entry["expected"],
                "answer": answer, "correct": correct,
                "stage": None if correct else _stage(entry["expected"],
                                                     answer, entry),
                "artifacts": [], "prompt_tokens": None,
                "completion_tokens": None, "latency_ms": None})
    return records


def _correct_counts(records):
    counts = {arm: dict.fromkeys(WORKLOADS, 0) for arm in ARMS["offline"]}
    for record in records:
        counts[record["arm"]][record["workload"]] += int(record["correct"])
    return counts


def _summary(records, arms, worlds):
    """The ARM/FAILURES/COST lines in arm order."""
    counts = {arm: dict.fromkeys(WORKLOADS, 0) for arm in arms}
    for record in records:
        counts[record["arm"]][record["workload"]] += int(record["correct"])
    lines = []
    for arm in arms:
        total = QUESTIONS_PER_WORKLOAD * worlds
        lines.append("ARM %s %s overall=%.3f" % (
            arm, " ".join("%s=%.3f" % (workload,
                                       counts[arm][workload] / total)
                          for workload in WORKLOADS),
            sum(counts[arm].values()) / (total * len(WORKLOADS))))
        stages = [r["stage"] for r in records if r["arm"] == arm]
        lines.append("FAILURES %s correct=%d %s" % (
            arm, stages.count(None), " ".join(
                "%s=%d" % (stage, stages.count(stage)) for stage in STAGES)))
        lines.append("COST %s compiles=0 invalidated=0 compile_ms=0.000 "
                     "peak_artifact_bytes=0 prompt_tokens=- completion_tokens=- "
                     "latency_ms=-" % arm)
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


def _run(seeds, backend, protocol, digest, heldout):
    """One compiled run: config first, store and key before arms, report last."""
    if backend == "weaver":
        _weaver_preflight()  # fails closed before any state (T3 completes it)
    arms = list(ARMS[backend])
    run, directory = _new_run()
    _write_json(os.path.join(directory, "config.json"), {
        "mode": protocol, "seeds": seeds, "backend": backend,
        "input_config_digest": digest,
        "code_fingerprint": code_fingerprint(), "model_identity": None})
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
        world_records = _run_world(directory, seed, world, arms)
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
    _write_json(report + ".tmp", {
        "schema": REPORT_SCHEMA, "run": run, "protocol": protocol,
        "backend": backend, "seeds": seeds, "arms": arms,
        "workloads": list(WORKLOADS), "questions_sha256": questions_sha,
        "answer_key_sha256": key_sha, "model_identity": None,
        "records": records, "artifacts": [],
        "intervals": _intervals(records, arms, seeds), "comparison": None})
    os.replace(report + ".tmp", report)
    header = ("COMPILED %s protocol=%s backend=%s worlds=%d questions=%d"
              % (run, protocol, backend, len(seeds), len(records) // len(arms)))
    return ([header] + world_lines + _summary(records, arms, len(seeds))
            + ["REPORT %s" % report])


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