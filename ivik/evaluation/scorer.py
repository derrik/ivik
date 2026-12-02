"""Independent scoring of raw answers."""

import re

CATEGORIES = ["direct", "paraphrase", "reverse", "multihop", "correction", "unanswerable"]


def normalize(text):
    text = re.sub(r"[^a-z0-9]+", " ", str(text).lower())
    return " ".join(text.split())


def is_correct(expected, answer):
    exp, ans = normalize(expected), normalize(answer)
    if exp == "unknown":
        return "unknown" in ans or "do not know" in ans
    return bool(exp) and exp in ans
