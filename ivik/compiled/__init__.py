"""Experiment 006.4: compiled-knowledge suite with an authoritative store.

The ``run-retrieval --compiled`` mode generates seeded worlds whose
knowledge lives in a per-run document store (``store/<seed>/``), pre-registers
questions and an answer key, and runs the arms against the current store.
Compiled artifacts (neural/prefix-cache) are disposable and keyed by the
source hash; the store stays authoritative.
"""

#: The six workloads, in question and report order.
WORKLOADS = ("rule-application", "procedural-execution", "composition",
             "revision", "conflict", "induction")

#: Questions per workload per world.
QUESTIONS_PER_WORKLOAD = 6

#: Arms per backend, in run order.
ARMS = {"offline": ("none", "symbolic"),
        "weaver": ("none", "text", "prefix-cache", "neural", "symbolic")}

#: Failure stages of an incorrect answer, in attribution order.
STAGES = ("abstained", "stale", "interference", "wrong")

#: World-cluster bootstrap settings pinned by the protocol.
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20261208


class CompiledError(Exception):
    """User-facing error of the --compiled mode (printed as 'error: <msg>')."""


def arms_for(backend):
    """The arm order of a backend; unknown backends are rejected."""
    try:
        return ARMS[backend]
    except KeyError:
        raise CompiledError("--backend must be offline or weaver")