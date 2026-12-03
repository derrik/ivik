"""Multi-seed study (``run-multiseed``).

A single world is one sample: any accuracy measured on it carries generation
noise.  ``run-multiseed`` repeats the same experiment over at least five
distinct seeds — each seed an independent, fully registered ``run-experiment``
(own world, corpus and benchmark) — and aggregates per candidate:

* ``mean_accuracy`` / ``stdev_accuracy`` over the per-seed accuracies
  (``stdev`` is the population standard deviation, the seeds studied are the
  whole sample under report, not an estimate of a larger one);
* ``per_category``: mean/stdev/min/max accuracy for each of the six
  benchmark categories across seeds;
* ``per_seed_accuracy``: the per-seed accuracies themselves, so no variation
  is hidden behind a mean;
* ``latency_ms``: min/p50/p95/max over *every* answered question of every
  seed (percentiles by nearest rank over the pooled sorted samples);
* ``failures``: total execution failures across all seeds.

Per seed the report records ``world_hash``, ``benchmark_hash``,
``requested_questions`` and ``unique_questions``, which is what makes the
study auditable: two repetitions with the same seeds must show identical
hashes.  The report lives at ``$IVIK_HOME/multiseed/ms-NNNN/report.json``;
the study itself is not a run and is not registered in ``registry.jsonl``,
but the individual runs are.
"""

import json
import math
import os
import re
import statistics

from ivik import registry
from ivik.benchmark import CATEGORIES

from .experiment import parse_candidates, run_experiment

#: Minimum number of distinct seeds a study must use.
MIN_SEEDS = 5

DEFAULT_CANDIDATES = "none,grep,sqlite-fts"


class MultiseedError(ValueError):
    pass


def parse_seeds(text):
    """Distinct seeds from a comma separated list; at least ``MIN_SEEDS`` of them.

    Fewer than five distinct integers (duplicates counted once) is an error,
    so ``1,2,3,3,4`` is rejected even though it holds five tokens.
    """
    seeds = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            value = int(token)
        except ValueError:
            raise MultiseedError("invalid seed: %s" % token) from None
        if value not in seeds:
            seeds.append(value)
    if len(seeds) < MIN_SEEDS:
        raise MultiseedError("at least %d distinct seeds required" % MIN_SEEDS)
    return seeds


def next_multiseed_id(base):
    """``ms-0001``, ``ms-0002``... over ``<base>/multiseed``."""
    root = os.path.join(base, "multiseed")
    top = 0
    if os.path.isdir(root):
        for entry in os.listdir(root):
            match = re.fullmatch(r"ms-(\d{4,})", entry)
            if match:
                top = max(top, int(match.group(1)))
    return "ms-%04d" % (top + 1)


def multiseed_dir(base, multiseed_id):
    return os.path.join(base, "multiseed", multiseed_id)


def pstddev(values):
    """Population standard deviation (0.0 for a single value)."""
    return statistics.pstdev(values) if len(values) > 1 else 0.0


def percentile(sorted_values, fraction):
    """Nearest-rank percentile of a pre-sorted list (0.0 for an empty one)."""
    if not sorted_values:
        return 0.0
    rank = max(1, min(len(sorted_values), math.ceil(fraction * len(sorted_values))))
    return sorted_values[rank - 1]


def _stats(values):
    return {"mean": (sum(values) / len(values)) if values else 0.0,
            "stdev": pstddev(values),
            "min": min(values) if values else 0.0,
            "max": max(values) if values else 0.0}


def candidate_report(name, seed_results):
    """Aggregate one candidate's per-seed ``result.json`` candidate blocks."""
    ok = [r for r in seed_results if r["status"] == "ok"]
    per_seed_accuracy = [r["accuracy"] for r in ok]
    per_category = {}
    for category in CATEGORIES:
        per_category[category] = _stats([r["accuracy_by_category"][category]
                                         for r in ok
                                         if r["accuracy_by_category"].get(category) is not None])
    latencies = sorted(latency
                       for r in ok
                       for answer in r.get("answers", [])
                       for latency in [answer["latency_ms"]])
    return {
        "name": name,
        "status": "ok" if ok else "skipped",
        "mean_accuracy": (sum(per_seed_accuracy) / len(per_seed_accuracy))
                         if per_seed_accuracy else 0.0,
        "stdev_accuracy": pstddev(per_seed_accuracy),
        "per_category": per_category,
        "per_seed_accuracy": per_seed_accuracy,
        "latency_ms": {
            "min": latencies[0] if latencies else 0.0,
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
            "max": latencies[-1] if latencies else 0.0,
        },
        "failures": sum(r["failures"] for r in ok),
    }


def build_report(multiseed_id, benchmark_version, seeds, run_records,
                 params):
    """The ``report.json`` document for one multi-seed study."""
    per_seed = [{
        "seed": seed,
        "run_id": result["run_id"],
        "world_hash": result["hashes"]["world"],
        "benchmark_hash": result["hashes"]["benchmark"],
        "requested_questions": result["requested_questions"],
        "unique_questions": result["unique_questions"],
    } for seed, result in zip(seeds, run_records)]

    candidates = {}
    for name in params["candidate_names"]:
        blocks = [next(c for c in result["candidates"] if c["name"] == name)
                  for result in run_records]
        candidates[name] = candidate_report(name, blocks)

    requested_total = sum(s["requested_questions"] for s in per_seed)
    unique_total = sum(s["unique_questions"] for s in per_seed)
    return {
        "multiseed_id": multiseed_id,
        "benchmark_version": benchmark_version,
        "size": params["size"],
        "mutations": params["mutations"],
        "per_category": params["per_category"],
        "seeds": list(seeds),
        "runs": [result["run_id"] for result in run_records],
        "per_seed": per_seed,
        "candidates": candidates,
        "per_candidate": candidates,
        "requested_questions": requested_total,
        "unique_questions": unique_total,
    }


def run_multiseed(seeds_text, size, mutations, per_category, candidates_text,
                  benchmark_version=2, base=None, environ=None,
                  dataset_role='development', fresh_worlds=None, repetitions=5000):
    """Run one experiment per seed and aggregate; returns (id, report, path, lines)."""
    if benchmark_version == 3:
        from .study import run_study
        return run_study(seeds_text, size, mutations, per_category, candidates_text,
                         base, dataset_role, fresh_worlds, repetitions)
    if fresh_worlds is not None or dataset_role != 'development':
        raise MultiseedError('fresh evaluation studies require benchmark version 3')
    if seeds_text is None:
        raise MultiseedError('--seeds is required for historical studies')
    seeds = parse_seeds(seeds_text)
    names = parse_candidates(candidates_text, False)
    base = base or registry.home()

    run_records = []
    for seed in seeds:
        # Each seed is an independent run-experiment, registered as usual.
        run_id, results, path = run_experiment(
            seed, size, mutations, per_category, list(names), False,
            base=base, environ=environ, benchmark_version=benchmark_version)
        with open(path, encoding="utf-8") as handle:
            run_records.append(json.load(handle))

    multiseed_id = next_multiseed_id(base)
    directory = multiseed_dir(base, multiseed_id)
    os.makedirs(directory)
    report = build_report(multiseed_id, benchmark_version, seeds, run_records,
                          {"size": size, "mutations": mutations,
                           "per_category": per_category,
                           "candidate_names": names})
    path = os.path.join(directory, "report.json")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(report, sort_keys=True) + "\n")
    return multiseed_id, report, path, multiseed_lines(report, path)


def multiseed_lines(report, path):
    """Stdout of ``run-multiseed``."""
    lines = ["MULTISEED %s seeds=%d" % (report["multiseed_id"],
                                        len(report["seeds"]))]
    for name in report["candidates"]:
        cand = report["candidates"][name]
        if cand["status"] != "ok":
            lines.append("CANDIDATE %s skipped" % name)
            continue
        lines.append("CANDIDATE %s mean=%.3f stdev=%.3f failures=%d"
                     % (name, cand["mean_accuracy"], cand["stdev_accuracy"],
                        cand["failures"]))
    lines.append("UNIQUE %d/%d" % (report["unique_questions"],
                                   report["requested_questions"]))
    lines.append("REPORT %s" % path)
    return lines
