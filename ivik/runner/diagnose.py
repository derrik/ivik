"""Retrieval diagnosis (``diagnose-retrieval``).

``grep`` and ``sqlite-fts`` share their whole answering logic
(:func:`ivik.candidates.common.compose_answer`); they differ only in how they
locate lines mentioning a term.  ``diagnose-retrieval`` runs both over one
benchmark as a *normal* registered :func:`ivik.runner.experiment.run_experiment`
and attributes every wrong answer of each candidate to a failure class from
its traces: how many failures are the retriever's fault (the expected value
was never retrieved), how many are the composer's fault (it was retrieved but
not extracted), plus hallucinations, execution errors and unclassified cases.

Because the two candidates see the same questions, the diagnosis also reports
how often their retrieved evidence and their composed answers are identical:
where evidence and answers agree, the two implementations cannot explain a
performance difference, which isolates the shared code as the common cause of
extraction failures.

Stdout::

    DIAGNOSE seed=<s> questions=<n>
    CANDIDATE grep retrieval=<a> extraction=<b> hallucination=<c> execution=<d> unclassified=<e>
    CANDIDATE sqlite-fts retrieval=<a> extraction=<b> hallucination=<c> execution=<d> unclassified=<e>
    EVIDENCE_IDENTICAL <k>/<n>
    ANSWER_IDENTICAL <k>/<n>
    SHARED ivik.candidates.common.compose_answer
    RUN <run id>
"""

import json
import os

from ivik import registry

from .experiment import run_experiment

#: The two candidates under diagnosis, in reporting order.
DIAGNOSE_CANDIDATES = ("grep", "sqlite-fts")

#: Failure classes counted per candidate (see ``classify_failure``).
FAILURE_CLASSES = ("retrieval", "extraction", "hallucination", "execution",
                   "unclassified")

#: The answer-composition routine both baselines share.
SHARED_LOGIC = "ivik.candidates.common.compose_answer"


class DiagnoseError(ValueError):
    pass


def load_traces(run_dir):
    """Read ``traces.jsonl`` of a recorded run."""
    path = os.path.join(run_dir, "traces.jsonl")
    if not os.path.isfile(path):
        raise DiagnoseError("traces not found: %s" % path)
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def failure_counts(traces):
    """Counts of each failure class over one candidate's traces.

    The counts sum to the number of incorrect answers: every wrong answer has
    exactly one ``failure_class`` and every correct one has ``None``.
    """
    counts = {name: 0 for name in FAILURE_CLASSES}
    for trace in traces:
        failure_class = trace.get("failure_class")
        if failure_class is not None:
            if failure_class not in counts:
                raise DiagnoseError("unknown failure class: %s" % failure_class)
            counts[failure_class] += 1
    return counts


def identical(by_id_a, by_id_b, field):
    """How many questions both candidates report the same ``field`` for."""
    return sum(1 for qid in by_id_a
               if qid in by_id_b and by_id_a[qid].get(field) == by_id_b[qid].get(field))


def run_diagnose(seed, size, mutations, per_category, benchmark_version=1,
                 base=None, environ=None):
    """Diagnose grep and sqlite-fts on one benchmark; returns (run_id, record, lines).

    The measurement is a normal ``run-experiment`` (candidates ``grep`` and
    ``sqlite-fts``), so the run is registered and listed by ``list-runs``; the
    diagnosis itself is computed from its ``traces.jsonl``.
    """
    run_id, results, result_path = run_experiment(
        seed, size, mutations, per_category, list(DIAGNOSE_CANDIDATES), False,
        base=base, environ=environ, benchmark_version=benchmark_version)
    base = base or registry.home()
    traces = load_traces(registry.run_dir(base, run_id))

    by_candidate = {}
    for name in DIAGNOSE_CANDIDATES:
        by_candidate[name] = {t["id"]: t for t in traces
                              if t["candidate"] == name}
        if not by_candidate[name]:
            raise DiagnoseError("candidate %s has no traces in run %s"
                                % (name, run_id))
    question_ids = sorted({t["id"] for t in traces})
    n = len(question_ids)

    grep_traces = by_candidate["grep"]
    fts_traces = by_candidate["sqlite-fts"]
    evidence_identical = identical(grep_traces, fts_traces, "evidence")
    answer_identical = identical(grep_traces, fts_traces, "answer")

    counts = {name: failure_counts(list(by_candidate[name].values()))
              for name in DIAGNOSE_CANDIDATES}

    record = {
        "run_id": run_id,
        "seed": seed,
        "questions": n,
        "benchmark_version": benchmark_version,
        "shared_logic": SHARED_LOGIC,
        "candidates": {name: dict(counts[name]) for name in DIAGNOSE_CANDIDATES},
        "evidence_identical": evidence_identical,
        "answer_identical": answer_identical,
    }

    lines = ["DIAGNOSE seed=%d questions=%d" % (seed, n)]
    for name in DIAGNOSE_CANDIDATES:
        lines.append("CANDIDATE %s retrieval=%d extraction=%d hallucination=%d "
                     "execution=%d unclassified=%d"
                     % (name, counts[name]["retrieval"],
                        counts[name]["extraction"],
                        counts[name]["hallucination"],
                        counts[name]["execution"],
                        counts[name]["unclassified"]))
    lines.append("EVIDENCE_IDENTICAL %d/%d" % (evidence_identical, n))
    lines.append("ANSWER_IDENTICAL %d/%d" % (answer_identical, n))
    lines.append("SHARED %s" % SHARED_LOGIC)
    lines.append("RUN %s" % run_id)
    return run_id, record, lines
