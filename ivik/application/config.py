"""The digest-addressed frozen protocol configuration of the application suite.

Freezing writes one canonical JSON document under
``$IVIK_HOME/applied/configs/<digest>.json`` where ``<digest>`` is the
SHA-256 of the file's own bytes: identical inputs and code always produce the
same document, hence the same digest.  The document records the reader, the
workload and arm orders, the evidence budgets, the bootstrap settings and a
fingerprint of the code that determines a run's results, so a frozen run can
refuse inputs whose code has changed.
"""

import hashlib
import json
import os
import re

from ivik import registry

from . import ARMS, WORKLOADS, ApplicationError
from .study import (BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, code_fingerprint)

CONFIG_SCHEMA = "ivik.application-config/v1"
#: Words of evidence each arm may be delivered (none delivers nothing,
#: gold-evidence exactly the gold lines, uncapped).
BUDGETS = {"none": 0, "bm25": 256, "dense-hash": 256, "hybrid": 256,
           "iterative": 256, "pack": 256, "full-context": 4096,
           "gold-evidence": -1}
READERS = ("deterministic", "local")
DIGEST = re.compile(r"[0-9a-f]{64}")


def build_config(reader):
    """The canonical document for ``reader``; no timestamps or host paths."""
    return {
        "schema": CONFIG_SCHEMA,
        "reader": reader,
        "workloads": list(WORKLOADS),
        "arms": list(ARMS),
        "budgets": BUDGETS,
        "bootstrap": {"replicates": BOOTSTRAP_REPLICATES,
                      "seed": BOOTSTRAP_SEED},
        "code_fingerprint": code_fingerprint(),
    }


def serialize(config):
    """UTF-8 JSON with sorted keys and a trailing newline."""
    return (json.dumps(config, indent=1, sort_keys=True) + "\n").encode("utf-8")


def config_path(digest):
    return os.path.join(registry.home(), "applied", "configs",
                        digest + ".json")


def freeze(reader):
    """Write the config for ``reader``; return ``(path, digest)``."""
    if reader not in READERS:
        raise ApplicationError("--reader must be deterministic or local")
    payload = serialize(build_config(reader))
    digest = hashlib.sha256(payload).hexdigest()
    path = config_path(digest)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, "rb") as handle:
            if handle.read() != payload:
                raise ApplicationError("cannot access application state")
        return path, digest
    with open(path, "xb") as handle:
        handle.write(payload)
    return path, digest


def load(digest):
    """Read and verify ``$IVIK_HOME/applied/configs/<digest>.json``.

    Returns ``(config, digest)``.  Every refusal is an
    :class:`ApplicationError` carrying the user-facing message.
    """
    path = config_path(digest)
    try:
        with open(path, "rb") as handle:
            payload = handle.read()
    except FileNotFoundError:
        raise ApplicationError("application config not found: %s" % digest)
    except OSError:
        raise ApplicationError("cannot access application state")
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ApplicationError("invalid application config: %s" % digest)
    try:
        config = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ApplicationError("invalid application config: %s" % digest)
    if not isinstance(config, dict):
        raise ApplicationError("invalid application config: %s" % digest)
    if config.get("schema") != CONFIG_SCHEMA:
        raise ApplicationError("invalid application config: %s" % digest)
    if config.get("reader") not in READERS:
        raise ApplicationError("invalid application config: %s" % digest)
    recorded = config.get("code_fingerprint")
    if (not isinstance(recorded, str) or not DIGEST.fullmatch(recorded)):
        raise ApplicationError("invalid application config: %s" % digest)
    if recorded != code_fingerprint():
        raise ApplicationError("frozen application inputs changed")
    return config, digest