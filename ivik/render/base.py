"""Renderer interface: turns a world into a Markdown corpus."""

import hashlib
import os


class RenderError(ValueError):
    """Raised when rendering cannot proceed."""


class Renderer:
    """Base class for renderers.

    ``render(world)`` returns a dict mapping file name (``<id>.md``) to the
    document text.  Each document starts with ``# <title>`` and a
    ``Year: <int>`` line, followed by natural-language sentences that refer to
    entities only by name, never by id.
    """

    name = "base"

    def render(self, world):
        raise NotImplementedError


def corpus_hash(documents):
    """sha256 over sorted file names and their bytes."""
    digest = hashlib.sha256()
    for name in sorted(documents):
        digest.update(name.encode("utf-8"))
        digest.update(documents[name].encode("utf-8"))
    return digest.hexdigest()


def write_corpus(documents, out_dir):
    """Write documents to ``out_dir`` (removing stale .md files)."""
    os.makedirs(out_dir, exist_ok=True)
    for entry in os.listdir(out_dir):
        if entry.endswith(".md") and entry not in documents:
            os.remove(os.path.join(out_dir, entry))
    for name in sorted(documents):
        with open(os.path.join(out_dir, name), "wb") as handle:
            handle.write(documents[name].encode("utf-8"))
    return corpus_hash(documents)
