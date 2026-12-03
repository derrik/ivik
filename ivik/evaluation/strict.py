"""Measurement version 2: atomic answers, never substring credit.

The wire answer is exactly {status: answer|abstain, value: str|null}.
Evidence is a separate channel and cannot earn answer credit.
"""

import unicodedata


def canonical(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def adapt_answer(raw):
    """Lossless legacy transport adapter, with no answer extraction.

    Existing baselines return passages. Those passages remain the answer value
    and fail atomic scoring. This deliberately does not improve the candidates.
    """
    if isinstance(raw, str):
        if canonical(raw) == "unknown":
            return {"status": "abstain", "value": None}
        return {"status": "answer", "value": raw}
    return raw


def contract_error(answer):
    if not isinstance(answer, dict) or set(answer) != {"status", "value"}:
        return "answer must contain exactly status and value"
    if answer["status"] == "abstain":
        return None if answer["value"] is None else "abstention must have null value"
    if answer["status"] != "answer":
        return "unknown answer status"
    if not isinstance(answer["value"], str) or not answer["value"].strip():
        return "answer value must be a nonempty string"
    return None


def score_answer(expected, available, answer):
    if contract_error(answer):
        return False
    if not available:
        return answer["status"] == "abstain"
    return (answer["status"] == "answer"
            and canonical(answer["value"]) == canonical(expected))


METRICS = ("evidence_recall", "evidence_precision", "factual_answer_accuracy",
           "abstention_accuracy", "answerability_accuracy", "complete_path_recall")


def aggregate(records):
    """Question-macro metrics within a world, with explicit eligible counts."""
    metrics, counts = {}, {}
    for name in METRICS:
        values = [r[name] for r in records if r.get(name) is not None]
        metrics[name] = sum(values) / len(values) if values else None
        counts[name] = len(values)
    return {"metrics": metrics, "metric_counts": counts}
