"""Candidate adapter interface.

A candidate sees only the corpus directory, the public questions
(id, category, question, as_of) and a public config dict.
"""


class Candidate:
    name = "base"
    role = "baseline"
    version = "1"
    model = None
    competitive = True
    reports_tokens = False
    #: True when the candidate records which corpus lines it used.
    instrumented = False

    def __init__(self):
        self.tokens = None

    @classmethod
    def unavailable(cls, environ):
        """Return a reason string if the candidate cannot run, else None."""
        return None

    def ingest(self, corpus_dir, config):
        """Prepare the candidate from the corpus directory."""

    def answer(self, question):
        """Return an answer string for a public question dict."""
        raise NotImplementedError

    def storage_bytes(self):
        return 0

    def last_evidence(self):
        """Corpus lines behind the last answer, or None when not instrumented."""
        return None
