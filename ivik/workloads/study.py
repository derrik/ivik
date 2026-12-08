"""Run the workload suite: attribution, ranking, report and stdout lines.

A run owns ``$IVIK_HOME/beyond-facts/bf-NNNN``; ``config.json`` is written
before any world is built and ``report.json`` last, so an incomplete run never
has a report.
"""

import hashlib
import json
import os
import re
import sqlite3
import tempfile

import ivik
from ivik import registry
from ivik.evaluation.uncertainty import interval
from ivik.render.base import write_corpus

from . import ARMS, QUESTIONS_PER_WORKLOAD, WORKLOADS, WorkloadError
from .arms import ARM_CLASSES, read, words
from .generator import build_world

REPORT_SCHEMA = "ivik.beyond-facts-report/v1"
STAGES = ("acquisition", "storage", "retrieval", "consumption", "reasoning")
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20261208
_COMPARED = ("bm25", "dense-hash", "connected", "full-context")
_RUN_ID = re.compile(r"bf-(\d{4,})")
_FINGERPRINTED = (
    "workloads", "candidates/base.py", "candidates/bm25.py",
    "candidates/common.py", "candidates/dense.py", "candidates/explore.py",
    "candidates/graph.py", "candidates/lexicon.py", "evaluation/uncertainty.py",
    "knowledge", "render/base.py", "render/template.py", "world/generator.py")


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
    base = os.path.join(registry.home(), "beyond-facts")
    os.makedirs(base, exist_ok=True)
    number = max([int(m.group(1)) for m in
                  map(_RUN_ID.fullmatch, os.listdir(base)) if m] or [0])
    while True:
        number += 1
        run = "bf-%04d" % number
        try:
            os.mkdir(os.path.join(base, run))
        except FileExistsError:
            continue
        return run, os.path.join(base, run)


def _write_json(path, value):
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1, sort_keys=True)
        handle.write("\n")


def attribute(gold, ingested, indexed, delivered, answer):
    """The failure stage of an incorrect answer: the first that applies."""
    if not gold <= ingested:
        return "acquisition"
    if not gold <= indexed:
        return "storage"
    if not gold <= delivered:
        return "retrieval"
    return "consumption" if answer is None else "reasoning"


def evaluate_world(world):
    """One record per arm per question for a built workload world."""
    records = []
    with tempfile.TemporaryDirectory() as scratch:
        corpus = os.path.join(scratch, "corpus")
        write_corpus(world["documents"], corpus)
        for name in ARMS:
            arm = ARM_CLASSES[name](corpus, os.path.join(scratch, "work"))
            try:
                for question in world["questions"]:
                    records.append(_record(world["seed"], name, arm, question))
            finally:
                arm.close()
    return records


def _record(seed, name, arm, question):
    text, as_of = question["question"], question["as_of"]
    gold = {tuple(ref) for ref in question["gold"]}
    evidence = arm.deliver(
        text, as_of,
        gold=question["gold"] if name == "gold-evidence" else None)
    answer = None if name == "none" else read(text, as_of, evidence)
    correct = answer == question["expected"]
    stage = None
    if not correct:
        stage = attribute(gold, arm.ingested(), arm.indexed(as_of),
                          {(line[1], line[2]) for line in evidence}, answer)
    return {"seed": seed, "workload": question["workload"],
            "question_id": question["id"], "arm": name,
            "expected": question["expected"], "answer": answer,
            "correct": correct, "stage": stage,
            "evidence_lines": len(evidence),
            "evidence_tokens": sum(words(line[3]) for line in evidence),
            "prior_answer": question["prior_answer"],
            "distractors": question["distractors"]}


def _correct_counts(records):
    counts = {arm: dict.fromkeys(WORKLOADS, 0) for arm in ARMS}
    for record in records:
        counts[record["arm"]][record["workload"]] += record["correct"]
    return counts


def intervals(records, seeds):
    """95% world-cluster percentile bootstrap per arm and workload."""
    per_world = {seed: _correct_counts([r for r in records
                                        if r["seed"] == seed])
                 for seed in seeds}
    result = {}
    for arm in ARMS:
        result[arm] = {}
        for workload in WORKLOADS:
            values = [per_world[s][arm][workload] / QUESTIONS_PER_WORKLOAD
                      for s in seeds]
            rate = (sum(per_world[s][arm][workload] for s in seeds)
                    / (QUESTIONS_PER_WORKLOAD * len(seeds)))
            # One world has no between-world variation: low = high = rate.
            ci = interval(values, BOOTSTRAP_REPLICATES,
                          BOOTSTRAP_SEED)["ci95"] or [rate, rate]
            # Widening by the point estimate absorbs floating-point rounding.
            result[arm][workload] = {"low": min(ci[0], rate),
                                     "high": max(ci[1], rate)}
    return result


def opportunities(records, worlds):
    """OPPORTUNITY lines: non-declarative workloads with gap >= 0.100."""
    counts = _correct_counts(records)
    total = QUESTIONS_PER_WORKLOAD * worlds
    found = []
    for workload in WORKLOADS[1:]:
        best = max(_COMPARED, key=lambda arm: counts[arm][workload])
        missed = total - counts[best][workload]
        if 10 * missed >= total:
            found.append((missed, workload, best))
    found.sort(key=lambda item: -item[0])  # stable: ties keep workload order
    lines = []
    for rank, (missed, workload, best) in enumerate(found, 1):
        stages = [r["stage"] for r in records
                  if r["arm"] == best and r["workload"] == workload]
        lines.append(
            "OPPORTUNITY %d workload=%s best_arm=%s best=%.3f gold=%.3f "
            "gap=%.3f dominant=%s" % (
                rank, workload, best, counts[best][workload] / total,
                counts["gold-evidence"][workload] / total, missed / total,
                max(STAGES, key=stages.count)))
    return lines or ["OPPORTUNITY none"]


def summary_lines(records, worlds):
    """The ARM/FAILURES pairs followed by the OPPORTUNITY lines."""
    counts = _correct_counts(records)
    lines = []
    for arm in ARMS:
        lines.append("ARM %s %s" % (arm, " ".join(
            "%s=%.3f" % (w, counts[arm][w] / (QUESTIONS_PER_WORKLOAD * worlds))
            for w in WORKLOADS)))
        stages = [r["stage"] for r in records if r["arm"] == arm]
        lines.append("FAILURES %s correct=%d %s" % (
            arm, stages.count(None), " ".join(
                "%s=%d" % (s, stages.count(s)) for s in STAGES)))
    return lines + opportunities(records, worlds)


def run_development(seeds, reader):
    """Run the development protocol; return the stdout lines."""
    if reader != "deterministic":
        raise WorkloadError("local reader unavailable")
    run, directory = _new_run()
    _write_json(os.path.join(directory, "config.json"), {
        "mode": "development", "seeds": seeds, "reader": reader,
        "input_config_digest": None, "code_fingerprint": code_fingerprint()})
    records, world_lines = [], []
    try:
        for seed in seeds:
            world = build_world(seed)
            records.extend(evaluate_world(world))
            world_lines.append(
                "WORLD %d questions=%d corpus_hash=%s benchmark_hash=%s" % (
                    seed, len(world["questions"]), world["corpus_hash"],
                    world["benchmark_hash"]))
    except sqlite3.Error:
        raise WorkloadError("cannot access workload state")
    report = os.path.join(directory, "report.json")
    _write_json(report + ".tmp", {
        "schema": REPORT_SCHEMA, "run": run, "protocol": "development",
        "reader": reader, "seeds": seeds, "arms": list(ARMS),
        "workloads": list(WORKLOADS), "records": records,
        "intervals": intervals(records, seeds)})
    os.replace(report + ".tmp", report)
    header = ("WORKLOADS %s protocol=development reader=%s worlds=%d "
              "questions=%d" % (run, reader, len(seeds),
                                len(records) // len(ARMS)))
    return ([header] + world_lines + summary_lines(records, len(seeds))
            + ["REPORT %s" % report])
