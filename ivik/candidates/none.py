"""Control candidate: always answers 'unknown'."""

from .base import Candidate


class NoneCandidate(Candidate):
    name = "none"
    role = "control"
    #: Instrumented with (by definition) no evidence at all.
    instrumented = True

    def answer(self, question):
        return "unknown"

    def last_evidence(self):
        return []
