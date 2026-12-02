"""Evaluator: scoring and metrics, independent of candidates."""

from .metrics import accuracy, accuracy_by_category, avg_latency_ms
from .scorer import CATEGORIES, is_correct, normalize

__all__ = ["CATEGORIES", "accuracy", "accuracy_by_category", "avg_latency_ms",
           "is_correct", "normalize"]
