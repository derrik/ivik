"""The digest-addressed frozen protocol configuration of 006.4.

Freezing writes one canonical JSON document under
``$IVIK_HOME/compiled/configs/<digest>.json`` where ``<digest>`` is the
SHA-256 of the file's own bytes: identical inputs and code always produce
the same document, hence the same digest.  The document records the backend,
the workload and arm orders, the bootstrap settings and a fingerprint of the
code that determines a run's results (the compiled package and the reused
modules it draws on); it holds no timestamps and no host paths, so the same
code freezes to the same digest everywhere.  Loading verifies the digest,
the schema and the recorded fingerprint, refusing changed inputs.
"""

import hashlib
import json
import os
import re

import ivik
from ivik import registry

from . import (ARMS, BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, WORKLOADS,
               CompiledError, arms_for)

CONFIG_SCHEMA = "ivik.compiled-config/v1"
BACKENDS = ("offline", "weaver")
DIGEST = re.compile(r"[0-9a-f]{64}")

#: The sources that determine a run's results: the whole compiled package
#: plus the reused modules whose behaviour it relies on.
_FINGERPRINTED = ("compiled", "evaluation/uncertainty.py", "registry")


def code_fingerprint():
    """SHA-256 over the compiled package sources and reused modules."""
    root = os.path.dirname(os.path.abspath(ivik.__file__))
    names = []
    for entry in _FINGERPRINTED:
        if entry.endswith(".py"):
            names.append(entry)
        else:
            names.extend("%s/%s" % (entry, name)
                         for name in os.listdir(os.path.join(root, entry))
                         if name.endswith(".py"))
    digest = hashlib.sha256()
    for name in sorted(names):
        with open(os.path.join(root, name), "rb") as handle:
            data = handle.read()
        digest.update(("%s\0%d\0" % (name, len(data))).encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()


def build_config(backend):
    """The canonical document for ``backend``; no timestamps or host paths."""
    arms_for(backend)  # rejects an unknown backend
    return {
        "schema": CONFIG_SCHEMA,
        "backend": backend,
        "workloads": list(WORKLOADS),
        "arms": list(ARMS[backend]),
        "bootstrap": {"replicates": BOOTSTRAP_REPLICATES,
                      "seed": BOOTSTRAP_SEED},
        "code_fingerprint": code_fingerprint(),
    }


def serialize(config):
    """UTF-8 JSON with sorted keys and a trailing newline."""
    return (json.dumps(config, indent=1, sort_keys=True) + "\n").encode("utf-8")


def config_path(digest):
    return os.path.join(registry.home(), "compiled", "configs",
                        digest + ".json")


def freeze(backend):
    """Write the config for ``backend``; return ``(path, digest)``."""
    payload = serialize(build_config(backend))
    digest = hashlib.sha256(payload).hexdigest()
    path = config_path(digest)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, "rb") as handle:
            if handle.read() != payload:
                raise CompiledError("invalid compiled config: %s" % digest)
        return path, digest
    with open(path, "xb") as handle:
        handle.write(payload)
    return path, digest


def load(digest):
    """Read and verify ``$IVIK_HOME/compiled/configs/<digest>.json``.

    Every refusal is a :class:`CompiledError` carrying the user-facing
    message: an unreadable, malformed or tampered document is invalid, a
    changed code fingerprint means the frozen inputs changed.
    """
    path = config_path(digest)
    try:
        with open(path, "rb") as handle:
            payload = handle.read()
    except FileNotFoundError:
        raise CompiledError("compiled config not found: %s" % digest)
    except OSError:
        raise CompiledError("cannot access compiled state")
    if hashlib.sha256(payload).hexdigest() != digest:
        raise CompiledError("invalid compiled config: %s" % digest)
    try:
        config = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise CompiledError("invalid compiled config: %s" % digest)
    if not isinstance(config, dict) or config.get("schema") != CONFIG_SCHEMA:
        raise CompiledError("invalid compiled config: %s" % digest)
    if config.get("backend") not in BACKENDS:
        raise CompiledError("invalid compiled config: %s" % digest)
    recorded = config.get("code_fingerprint")
    if not isinstance(recorded, str) or not DIGEST.fullmatch(recorded):
        raise CompiledError("invalid compiled config: %s" % digest)
    if recorded != code_fingerprint():
        raise CompiledError("frozen compiled inputs changed")
    return config
