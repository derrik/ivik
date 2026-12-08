"""Run the application suite: pre-registration, attribution, diagnosis.

A run owns ``$IVIK_HOME/applied/ap-NNNN``: ``config.json`` is written before
anything else, ``questions.json`` and ``answer-key.json`` are written before
any arm runs, and ``report.json`` last, so an incomplete run never has a
report.  Every incorrect answer gets exactly one stage (retrieval, else
generalization, else consumption, else reasoning); each workload is
classified from the retrieval and consumption gaps; one workload is named as
the candidate for a text-versus-neural-interface comparison.
"""

import hashlib
import json
import os
import random
import re
import sqlite3
import tempfile

import ivik
from ivik import registry
from ivik.evaluation.uncertainty import interval
from ivik.render.base import write_corpus

from . import ARMS, WORKLOADS, ApplicationError
from .arms import ARM_CLASSES, words
from .generator import build_world
from .reader import normalize, read

REPORT_SCHEMA = "ivik.application-report/v1"
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20261208
AS_OF = 10 ** 9           #: every document is in effect (Year: 0)
_COMPARED = ("bm25", "dense-hash", "hybrid", "iterative", "pack",
             "full-context")
_RUN_ID = re.compile(r"ap-(\d{4,})")
_FINGERPRINTED = ("application", "candidates/base.py", "candidates/bm25.py",
                  "candidates/common.py", "candidates/dense.py",
                  "candidates/hybrid.py", "evaluation/uncertainty.py",
                  "render/base.py", "workloads/arms.py")


def code_fingerprint():
    """sha256 over the sources that determine a run's results."""
    root = os.path.dirname(os.path.abspath(ivik.__file__))
    names = []
    for entry in _FINGERPRINTED:
        if entry.endswith(".py"):
            names.append(entry)
        else:
            names.extend("%s/%s" % (entry, name)
                         for name in os.listdir(os.path.join(root, entry))
                         if name.endswith(".py"))
    digest = hashlib.sha256()
    for name in sorted(names):
        with open(os.path.join(root, name), "rb") as handle:
            data = handle.read()
        digest.update(("%s\0%d\0" % (name, len(data))).encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()


def _new_run():
    """Create the next run directory; return (run id, path)."""
    base = os.path.join(registry.home(), "applied")
    os.makedirs(base, exist_ok=True)
    number = max([int(m.group(1)) for m in
                  map(_RUN_ID.fullmatch, os.listdir(base)) if m] or [0])
    while True:
        number += 1
        run = "ap-%04d" % number
        try:
            os.mkdir(os.path.join(base, run))
        except FileExistsError:
            continue
        return run, os.path.join(base, run)


def _write_json(path, value):
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1, sort_keys=True)
        handle.write("\n")


def _sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def stage_of(question, delivered, answer):
    """The one stage of an incorrect answer: the first that applies."""
    gold = {(ref["document"], ref["line"]) for ref in question["gold"]}
    if not gold <= delivered:
        return "retrieval"
    if question["workload"] == "induction":
        return "generalization"
    if answer is None:
        return "consumption"
    return "reasoning"


def _record(seed, name, arm, question, model=None):
    gold = ([[ref["document"], ref["line"]] for ref in question["gold"]]
            if name == "gold-evidence" else None)
    evidence = arm.deliver(question["question"], AS_OF, gold=gold)
    if model is not None:
        # --reader local: every question, none arm included, is one call.
        answer, (prompt, completion) = model(
            question["question"], [line[3] for line in evidence])
    elif name == "none":
        answer, prompt, completion = None, None, None
    else:
        answer = read(question["question"], [line[3] for line in evidence])
        prompt = completion = None
    correct = answer is not None and normalize(answer) == normalize(
        question["expected"])
    stage = None if correct else stage_of(
        question, {(line[1], line[2]) for line in evidence}, answer)
    return {"seed": seed, "workload": question["workload"],
            "question_id": question["id"], "arm": name,
            "expected": question["expected"], "answer": answer,
            "correct": correct, "stage": stage,
            "evidence_lines": len(evidence),
            "evidence_words": sum(words(line[3]) for line in evidence),
            "prompt_tokens": prompt, "completion_tokens": completion,
            "prior_answer": question["prior_answer"]}


def evaluate_world(world, model=None):
    """One record per arm per question for one built world."""
    records = []
    with tempfile.TemporaryDirectory() as scratch:
        corpus = os.path.join(scratch, "corpus")
        write_corpus(world["documents"], corpus)
        for name in ARMS:
            arm = ARM_CLASSES[name](corpus, os.path.join(scratch, "work"))
            try:
                for question in world["questions"]:
                    records.append(_record(world["seed"], name, arm,
                                           question, model=model))
            finally:
                arm.close()
    return records


def _counts(records):
    counts = {arm: dict.fromkeys(WORKLOADS, 0) for arm in ARMS}
    for record in records:
        counts[record["arm"]][record["workload"]] += record["correct"]
    return counts


def intervals(records, seeds):
    """95% world-cluster percentile bootstrap per arm and workload."""
    per_world = {seed: _counts([r for r in records if r["seed"] == seed])
                 for seed in seeds}
    result = {}
    for arm in ARMS:
        result[arm] = {}
        for workload in WORKLOADS:
            values = [per_world[s][arm][workload] / 6 for s in seeds]
            rate = sum(per_world[s][arm][workload] for s in seeds) / (6 * len(seeds))
            # One world has no between-world variation: low = high = rate.
            ci = interval(values, BOOTSTRAP_REPLICATES,
                          BOOTSTRAP_SEED)["ci95"] or [rate, rate]
            # Widening by the point estimate absorbs floating-point rounding.
            result[arm][workload] = {"low": min(ci[0], rate),
                                     "high": max(ci[1], rate)}
    return result


def _pick(workloads, key):
    """The workload with the strictly largest key; ties keep workload order."""
    chosen = None
    for workload in workloads:
        if chosen is None or key(workload) > key(chosen):
            chosen = workload
    return chosen


def summary_lines(records, worlds, worlds_built):
    """ARM/FAILURES/COST triples, DIAGNOSIS lines and the CANDIDATE line."""
    counts = _counts(records)
    total = 6 * worlds
    lines = []
    for arm in ARMS:
        lines.append("ARM %s %s" % (arm, " ".join(
            "%s=%.3f" % (workload, counts[arm][workload] / total)
            for workload in WORKLOADS)))
        stages = [r["stage"] for r in records if r["arm"] == arm]
        lines.append("FAILURES %s correct=%d %s" % (
            arm, stages.count(None), " ".join(
                "%s=%d" % (stage, stages.count(stage))
                for stage in ("retrieval", "consumption", "reasoning",
                              "generalization"))))
        arm_records = [r for r in records if r["arm"] == arm]
        tokens = [(r["prompt_tokens"], r["completion_tokens"])
                  for r in arm_records]
        counted = tokens and tokens[0][0] is not None
        lines.append("COST %s evidence_words=%d %s" % (
            arm, sum(r["evidence_words"] for r in arm_records),
            "prompt_tokens=%d completion_tokens=%d" % (
                sum(t[0] for t in tokens), sum(t[1] for t in tokens))
            if counted else "prompt_tokens=- completion_tokens=-"))
    # Gold-line repetition statistics from the answer keys.
    pack_words, repeat = {}, {}
    for workload in WORKLOADS:
        total_words, seen = 0, {}
        asked = 0
        for world in worlds_built:
            for question in world["questions"]:
                if question["workload"] != workload:
                    continue
                asked += 1
                for ref in question["gold"]:
                    total_words += words(ref["text"])
                    seen[(world["seed"], ref["document"], ref["line"])] = \
                        words(ref["text"])
        distinct = sum(seen.values())
        pack_words[workload] = total_words / asked if asked else 0.0
        repeat[workload] = (total_words / distinct) if distinct else 1.0
    classifications = {}
    diagnosis = []
    for workload in WORKLOADS:
        best_arm = max(_COMPARED, key=lambda arm: counts[arm][workload])
        best = counts[best_arm][workload] / total
        gold = counts["gold-evidence"][workload] / total
        retrieval_gap = gold - best
        consumption_gap = 1 - gold
        if round(consumption_gap, 6) >= 0.100:
            klass = "consumption-limited"
        elif round(retrieval_gap, 6) >= 0.100:
            klass = "retrieval-limited"
        else:
            klass = "solved"
        classifications[workload] = (klass, consumption_gap)
        diagnosis.append("DIAGNOSIS %s class=%s best_arm=%s best=%.3f "
                         "gold=%.3f retrieval_gap=%.3f consumption_gap=%.3f "
                         "pack_words=%.3f repeat_factor=%.3f" % (
                             workload, klass, best_arm, best, gold,
                             retrieval_gap, consumption_gap,
                             pack_words[workload], repeat[workload]))
    lines.extend(diagnosis)
    # Candidate: largest consumption gap; else largest pack among solved.
    candidate = None
    for klass, key in (("consumption-limited",
                        lambda w: classifications[w][1]),
                       ("solved", lambda w: pack_words[w])):
        group = [w for w in WORKLOADS if classifications[w][0] == klass]
        if group:
            candidate = _pick(group, key)
            break
    if candidate is None:
        lines.append("CANDIDATE none")
    else:
        lines.append("CANDIDATE %s class=%s" % (candidate,
                                                classifications[candidate][0]))
    return lines


def fresh_seeds(count):
    """``count`` distinct seeds drawn from system entropy in 6..2147483647."""
    entropy = random.SystemRandom()
    drawn = set()
    while len(drawn) < count:
        drawn.add(entropy.randint(6, 2147483647))
    return sorted(drawn)


def run_development(seeds, reader):
    """Run the development protocol; return the stdout lines."""
    return _run(seeds, reader, "development", None)


def run_frozen(seeds, reader, digest):
    """Run a frozen config on held-out worlds; return the stdout lines."""
    return _run(seeds, reader, "frozen", digest)


def _run(seeds, reader, protocol, digest):
    """One application run: config.json first, report.json last."""
    identity = None
    if reader == "local":
        from . import local_reader
        # Fails closed before any run state exists.
        identity = local_reader.preflight()
    run, directory = _new_run()
    config = {"mode": protocol, "seeds": seeds, "reader": reader,
              "input_config_digest": digest,
              "code_fingerprint": code_fingerprint(),
              "model_identity": identity}
    _write_json(os.path.join(directory, "config.json"), config)
    model = None
    if reader == "local":
        from . import local_reader
        model = local_reader.Reader(directory, identity)
    worlds_built = [build_world(seed, heldout=protocol == "frozen")
                    for seed in seeds]
    # Pre-registration: questions (without answers) and the answer key are
    # both on disk before any arm runs.
    questions_path = os.path.join(directory, "questions.json")
    key_path = os.path.join(directory, "answer-key.json")
    _write_json(questions_path, [
        {"seed": world["seed"], "question_id": question["id"],
         "workload": question["workload"], "question": question["question"]}
        for world in worlds_built for question in world["questions"]])
    _write_json(key_path, [
        {"seed": world["seed"], "question_id": question["id"],
         "expected": question["expected"], "gold": question["gold"],
         "prior_answer": question["prior_answer"]}
        for world in worlds_built for question in world["questions"]])
    records, world_lines = [], []
    try:
        for world in worlds_built:
            records.extend(evaluate_world(world, model=model))
            world_lines.append(
                "WORLD %d questions=%d corpus_hash=%s benchmark_hash=%s" % (
                    world["seed"], len(world["questions"]),
                    world["corpus_hash"], world["benchmark_hash"]))
    except sqlite3.Error:
        raise ApplicationError("cannot access application state")
    report = os.path.join(directory, "report.json")
    _write_json(report + ".tmp", {
        "schema": REPORT_SCHEMA, "run": run, "protocol": protocol,
        "reader": reader, "seeds": seeds, "arms": list(ARMS),
        "workloads": list(WORKLOADS),
        "questions_sha256": _sha256(questions_path),
        "answer_key_sha256": _sha256(key_path),
        "records": records,
        "intervals": intervals(records, seeds)})
    os.replace(report + ".tmp", report)
    header = ("APPLICATION %s protocol=%s reader=%s worlds=%d questions=%d"
              % (run, protocol, reader, len(seeds), len(records) // len(ARMS)))
    return ([header] + world_lines
            + summary_lines(records, len(seeds), worlds_built)
            + ["REPORT %s" % report])
