"""The digest-addressed frozen protocol configuration of the workload suite.

Freezing writes one canonical JSON document under
``$IVIK_HOME/beyond-facts/configs/<digest>.json`` where ``<digest>`` is the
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

import ivik
from ivik import registry

from . import ARMS, QUESTIONS_PER_WORKLOAD, WORKLOADS, WorkloadError

CONFIG_SCHEMA = "ivik.beyond-facts-config/v1"
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20261208
WORLD_SIZE, WORLD_MUTATIONS = 5, 4
# Words of evidence each arm may be delivered (none delivers nothing,
# gold-evidence exactly the gold lines).
BUDGETS = {"none": 0, "bm25": 256, "dense-hash": 256, "connected": 256,
           "full-context": 4096, "gold-evidence": -1}
READERS = ("deterministic", "local")
DIGEST = re.compile(r"[0-9a-f]{64}")
_FINGERPRINTED = (
    "workloads", "candidates/base.py", "candidates/bm25.py",
    "candidates/common.py", "candidates/dense.py", "candidates/explore.py",
    "candidates/graph.py", "candidates/lexicon.py", "evaluation/uncertainty.py",
    "knowledge", "render/base.py", "render/template.py", "world/generator.py")


def code_fingerprint():
    """sha256 over the sources that determine a run's results."""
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


def build_config(reader):
    """The canonical document for ``reader``; no timestamps or host paths."""
    return {
        "schema": CONFIG_SCHEMA,
        "reader": reader,
        "workloads": list(WORKLOADS),
        "arms": list(ARMS),
        "questions_per_workload": QUESTIONS_PER_WORKLOAD,
        "world_size": WORLD_SIZE,
        "world_mutations": WORLD_MUTATIONS,
        "budgets": BUDGETS,
        "bootstrap": {"replicates": BOOTSTRAP_REPLICATES,
                      "seed": BOOTSTRAP_SEED},
        "held_out": True,
        "code_fingerprint": code_fingerprint(),
    }


def serialize(config):
    """UTF-8 JSON with sorted keys and a trailing newline."""
    return (json.dumps(config, indent=1, sort_keys=True) + "\n").encode("utf-8")


def config_path(digest):
    return os.path.join(registry.home(), "beyond-facts", "configs",
                        digest + ".json")


def freeze(reader):
    """Write the config for ``reader``; return ``(path, digest)``."""
    if reader not in READERS:
        raise WorkloadError("--reader must be deterministic or local")
    payload = serialize(build_config(reader))
    digest = hashlib.sha256(payload).hexdigest()
    path = config_path(digest)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, "rb") as handle:
            if handle.read() != payload:
                raise WorkloadError("cannot access workload state")
        return path, digest
    with open(path, "xb") as handle:
        handle.write(payload)
    return path, digest


def load(digest):
    """Read and verify ``$IVIK_HOME/beyond-facts/configs/<digest>.json``.

    Returns ``(config, digest)``.  Every refusal is a :class:`WorkloadError`
    carrying the user-facing message.
    """
    path = config_path(digest)
    try:
        with open(path, "rb") as handle:
            payload = handle.read()
    except FileNotFoundError:
        raise WorkloadError("workload config not found: %s" % digest)
    except OSError:
        raise WorkloadError("cannot access workload state")
    if hashlib.sha256(payload).hexdigest() != digest:
        raise WorkloadError("invalid workload config: %s" % digest)
    try:
        config = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise WorkloadError("invalid workload config: %s" % digest)
    if not isinstance(config, dict):
        raise WorkloadError("invalid workload config: %s" % digest)
    if config.get("schema") != CONFIG_SCHEMA:
        raise WorkloadError("invalid workload config: %s" % digest)
    if config.get("reader") not in READERS:
        raise WorkloadError("invalid workload config: %s" % digest)
    recorded = config.get("code_fingerprint")
    if (not isinstance(recorded, str) or not DIGEST.fullmatch(recorded)):
        raise WorkloadError("invalid workload config: %s" % digest)
    if recorded != code_fingerprint():
        raise WorkloadError("frozen workload inputs changed")
    return config, digest