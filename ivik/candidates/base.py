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
    #: True when the corpus can be changed document by document (lifecycle).
    supports_lifecycle = False

    def __init__(self):
        self.tokens = None

    @classmethod
    def unavailable(cls, environ):
        """Return a reason string if the candidate cannot run, else None."""
        return None

    def ingest(self, corpus_dir, config):
        """Prepare the candidate from the corpus directory."""

    def add_document(self, name, text=None):
        """Add one document to the index without re-ingesting the corpus.

        ``name`` is the document file name (``<id>.md``) and ``text`` its
        content; when ``text`` is ``None``, ``name`` is read as a file path.
        Only candidates with ``supports_lifecycle`` implement this.
        """
        raise NotImplementedError("candidate does not support lifecycle: %s"
                                  % self.name)

    def remove_document(self, name):
        """Remove one document from the index without re-ingesting the corpus."""
        raise NotImplementedError("candidate does not support lifecycle: %s"
                                  % self.name)

    def search(self, term, as_of):
        """Return corpus lines matching ``term``, as (year, doc, lineno, text).

        Only retrieval candidates implement this; the frontier runner uses it
        to serve an iterative search request. Lines newer than ``as_of`` are
        never returned.
        """
        raise NotImplementedError("candidate does not support search: %s"
                                  % self.name)

    def answer(self, question):
        """Return a legacy string or an atomic-v1 structured answer.

        Structured answers contain exactly ``status`` (answer/abstain) and
        ``value`` (a single factual value, or null for abstention). Evidence is
        returned separately. The runner never extracts an answer from prose.
        """
        raise NotImplementedError

    def storage_bytes(self):
        return 0

    def close(self):
        """Release what the candidate holds open (an index file, a handle).

        Called by the runner once a candidate has finished answering, so that
        a long session does not accumulate open resources.  Candidates with no
        resources have nothing to do.
        """

    def last_evidence(self):
        """Corpus lines behind the last answer, or None when not instrumented."""
        return None

    def last_evidence_refs(self):
        """Exact {document: basename, line: 1-based integer} citations, or None."""
        return None
