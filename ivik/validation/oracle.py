"""Oracle candidate: answers from the private answers file (validation only)."""

import json
import os

from ivik.candidates.base import Candidate


class OracleCandidate(Candidate):
    name = "oracle"
    role = "validation"
    competitive = False

    def __init__(self, answers_path):
        super().__init__()
        with open(answers_path, encoding="utf-8") as handle:
            self._expected = {a["id"]: a["expected"] for a in json.load(handle)}

    def answer(self, question):
        return self._expected[question["id"]]
