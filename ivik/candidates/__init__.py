"""Interchangeable candidate adapters."""

from .base import Candidate
from .grep import GrepCandidate
from .llm import LlmCandidate
from .none import NoneCandidate
from .sqlite_fts import SqliteFtsCandidate

CANDIDATES = {
    "none": NoneCandidate,
    "grep": GrepCandidate,
    "sqlite-fts": SqliteFtsCandidate,
    "llm": LlmCandidate,
}
# (name, role) as listed by list-candidates; oracle lives in ivik.validation.
LISTING = [("none", "control"), ("grep", "baseline"), ("sqlite-fts", "baseline"),
           ("llm", "optional"), ("oracle", "validation")]

__all__ = ["CANDIDATES", "Candidate", "GrepCandidate", "LISTING", "LlmCandidate",
           "NoneCandidate", "SqliteFtsCandidate"]
