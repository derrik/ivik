"""Control candidate: always answers 'unknown'."""

from .base import Candidate


class NoneCandidate(Candidate):
    name = "none"
    role = "control"
    #: Instrumented with (by definition) no evidence at all.
    instrumented = True
    #: Participates in lifecycle experiments as the control: it holds no
    #: documents, so corpus updates change nothing and it must fail every
    #: question about the changed fact.
    supports_lifecycle = True

    def answer(self, question):
        return "unknown"

    def last_evidence(self):
        return []

    def add_document(self, name, text=None):
        """The control keeps no index: an added document is not retrievable."""

    def remove_document(self, name):
        """Nothing to remove; the control never retrieved the document anyway."""
