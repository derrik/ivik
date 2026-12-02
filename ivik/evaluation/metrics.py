"""Aggregate metrics over scored answers."""

from .scorer import CATEGORIES


def accuracy(records):
    return sum(1 for r in records if r["correct"]) / len(records) if records else 0.0


def accuracy_by_category(records):
    return {c: accuracy([r for r in records if r["category"] == c]) for c in CATEGORIES}


def avg_latency_ms(records):
    return sum(r["latency_ms"] for r in records) / len(records) if records else 0.0
