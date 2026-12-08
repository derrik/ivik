"""The authoritative run store: ``store/<seed>/<document>`` files.

Conventional storage stays authoritative: every arm reads knowledge only
from the store, a mid-run revision rewrites the store file in place, and
compiled artifacts are keyed by the SHA-256 of the document's current bytes.
"""

import hashlib
import os


def world_dir(run_directory, seed):
    return os.path.join(run_directory, "store", str(seed))


def document_path(world_directory, name):
    return os.path.join(world_directory, name)


def write_documents(world_directory, documents):
    """Write every document (its current version) into the store."""
    os.makedirs(world_directory, exist_ok=True)
    for name in sorted(documents):
        path = document_path(world_directory, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(documents[name].rstrip("\n") + "\n")


def revise_document(world_directory, name, text):
    """Rewrite one document in the store with its revised version."""
    path = document_path(world_directory, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.rstrip("\n") + "\n")


def read_document(world_directory, name):
    with open(document_path(world_directory, name), encoding="utf-8") as h:
        return h.read()


def delivered(world_directory, names):
    """The current store text of each delivered document, in order."""
    return {name: read_document(world_directory, name) for name in names}


def document_sha256(world_directory, name):
    """SHA-256 of the document's current bytes (the artifact cache key)."""
    with open(document_path(world_directory, name), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()