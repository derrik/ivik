"""Experiment 006.3: applying acquired knowledge beyond retrieval.

The application suite keeps knowledge use fixed per workload and asks the
reader to *apply* it: unfamiliar rules, procedural execution, a synthetic
language, a simulated grid, counter-parametric constants and induction from
examples only.
"""

WORKLOADS = ("rule-application", "procedural-execution", "synthetic-language",
             "simulation", "counter-parametric", "induction")
ARMS = ("none", "bm25", "dense-hash", "hybrid", "iterative", "pack",
        "full-context", "gold-evidence")
#: Questions per workload per world (two confusable packs, three each).
QUESTIONS_PER_WORKLOAD = 6


class ApplicationError(Exception):
    """User-facing error of the --application mode."""
