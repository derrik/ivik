"""Experiment 006.2: Beyond Facts workload baselines."""

WORKLOADS = ("declarative", "procedural", "conceptual", "implicit",
             "counter-parametric", "disambiguation", "distractor")
ARMS = ("none", "bm25", "dense-hash", "connected", "full-context",
        "gold-evidence")
QUESTIONS_PER_WORKLOAD = 6


class WorkloadError(Exception):
    """User-facing error of the --workloads mode."""
