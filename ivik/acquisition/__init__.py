"""Experiment 005G.2: LLM-assisted knowledge acquisition study.

This package is separate from :mod:`ivik.knowledge` on purpose: the frozen
005G.1 configuration hashes every ``ivik/knowledge/*.py`` source, so new
acquisition code lives here and the archived deterministic study stays
reproducible byte for byte.
"""


class AcquisitionError(Exception):
    """User-facing error (printed as 'error: <msg>', exit 2)."""
