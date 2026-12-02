"""Control candidate: always answers 'unknown'."""

from .base import Candidate


class NoneCandidate(Candidate):
    name = "none"
    role = "control"

    def answer(self, question):
        return "unknown"
