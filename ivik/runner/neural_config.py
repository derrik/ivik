"""Digest-addressed frozen configurations for the 006 neural-memory modes.

``freeze-retrieval --neural-memory`` writes ``$IVIK_HOME/neural-memory/
configs/<digest>.json``, where ``<digest>`` is the lowercase SHA-256 of the
exact file bytes.  The file is UTF-8 JSON with sorted keys, a trailing LF,
schema ``ivik.neural-memory-config/v1`` and no timestamps or host paths, so
the same code and inputs freeze to the same digest under any IVIK_HOME.

The config records the profile, the preregistered protocol settings, a code
fingerprint (the SHA-256 of every ``*.py`` under :mod:`ivik`) and the model
identities (empty on the cpu profile).  ``read_config(digest)`` is the only
way runs load a frozen config; it verifies the digest against the bytes, the
schema and the profile, and fails closed on anything else.
"""

import hashlib
import json
import os
import re

from ivik.retrieval.registry import model_dir  # noqa: F401 (re-exported API)
from ivik.runner.measurement import source_hashes

SCHEMA = "ivik.neural-memory-config/v1"
PROFILES = ("cpu", "weaver")
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")


class NeuralConfigError(Exception):
    """Mode error: printed as ``error: <message>`` with exit code 2."""


def home(environ=None):
    """The persistent root: ``$IVIK_HOME`` or ``./.ivik_home``."""
    environ = os.environ if environ is None else environ
    return environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")


def state_dir(environ=None):
    """``$IVIK_HOME/neural-memory``: configs, traces, cache and reports."""
    return os.path.join(home(environ), "neural-memory")


def configs_dir(environ=None):
    """``$IVIK_HOME/neural-memory/configs``."""
    return os.path.join(state_dir(environ), "configs")


def replies_dir(environ=None):
    """``$IVIK_HOME/neural-memory/replies``: the replayable reply cache.

    Weaver caches every exact local-model request/reply pair here, so a
    study replays offline and can be re-scored without new calls.
    """
    return os.path.join(state_dir(environ), "replies")


def protocol_settings():
    """The preregistered protocol settings, frozen into every config.

    These are the constants the study is judged by (see docs/experiment-006.md).
    They contain no evaluation seeds: frozen runs draw their own seeds from
    system entropy at run time, development runs take explicit seeds on the
    command line.
    """
    return {
        "world": {"size": 5, "mutations": 4, "publication": "matched"},
        "arms": {
            "cpu": ["raw-bm25", "connected-deterministic", "sparse-edit",
                    "neural-memory", "hybrid-memory"],
            "weaver": ["raw-bm25", "connected-deterministic", "sparse-edit",
                       "neural-memory", "hybrid-memory", "raw-bge",
                       "connected-local-llm"],
        },
        "phases": ["before", "after_update", "after_delete"],
        "probe_strata": ["factual", "composition", "historical", "current",
                         "unrelated_stable", "never_supported"],
        "seed_ranges": {
            "development": {"count": [1, 5], "range": [0, 2147483647],
                            "distinct": True, "source": "explicit"},
            "frozen": {"count": [1, 10], "range": [6, 2147483647],
                       "distinct": True, "source": "system entropy",
                       "wording": "held-out Chronicle families"},
        },
        "fresh_worlds": {"min": 1, "max": 10},
        "max_hops": 2,
        "evidence_token_budget": 256,
        "bootstrap_replicates": 5000,
        "bootstrap_seed": 20261206,
        "confidence_interval": 0.95,
        "encoder": {"algorithm": "frozen-nonlinear-text-encoder",
                    "seed": 66, "dim": 64, "gate_confidence": 0.55,
                    "gate_margin": 0.25,
                    "gradient_steps": 0},
        "reserved_development_seeds": list(range(6)),
        "contrasts": {"candidates": ["neural-memory", "hybrid-memory"],
                      "baselines": ["raw-bm25", "connected-deterministic", "sparse-edit"]},
        "snapshots": {"before": "documents published before the event",
                      "after_update": "before plus the selected event document",
                      "after_delete": "after_update minus the selected event document"},
        "worker": {"timeout_seconds": 300, "isolated": True},
    }


def code_fingerprint():
    """SHA-256 of every implementation file, keyed by repo-relative path."""
    return {"sources": source_hashes()}


def _weaver_identities(environ=None):
    """Identity of the pinned BGE artifact and the served local model.

    Raises ``NeuralConfigError('weaver profile unavailable')`` when either
    prerequisite is missing, so freeze writes nothing in that case.
    """
    try:
        # v1 is a wiring rehearsal, not a scientific BGE/reader comparison.
        # Real measurements use the separately versioned memory_weaver runner.
        environ = os.environ if environ is None else environ
        if environ.get("IVIK_ALLOW_NEURAL_REHEARSAL") != "1":
            raise NeuralConfigError("weaver profile unavailable")
        from ivik.retrieval.models import BY_KEY, model_status
        if model_status("bge-small", environ) != "verified":
            raise NeuralConfigError("weaver profile unavailable")
        url = environ.get("IVIK_LOCAL_LLM_URL")
        from ivik.llm.http_provider import loopback
        if not url or not loopback(url):
            raise NeuralConfigError("weaver profile unavailable")
        from ivik.acquisition.clients import local_identity
        identity = local_identity(url)
        pinned = _pinned_local_model()
        if pinned and identity.get("model_file") != pinned.get("model_file"):
            raise NeuralConfigError("weaver profile unavailable")
    except NeuralConfigError:
        raise
    except Exception:
        raise NeuralConfigError("weaver profile unavailable")
    from ivik.retrieval.models import BY_KEY
    spec = BY_KEY["bge-small"]
    return {"bge": {"key": spec.key, "repo": spec.repo,
                    "revision": spec.revision, "dim": spec.dim},
            "local_llm": {key: identity.get(key) for key in
                          ("server", "build", "model_file", "model_bytes",
                           "n_ctx")}}


def _pinned_local_model():
    """The 005G.2 pinned local model identity, when the file is present."""
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))),
        "samples", "experiment-005", "005g", "llm",
        "frozen-heldout-local.json")
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)["local_model"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def model_identities(profile, environ=None):
    """Model identities recorded in a config: empty on cpu."""
    if profile == "cpu":
        return {}
    return _weaver_identities(environ)


def config_bytes(payload):
    """The canonical UTF-8 bytes of a config payload."""
    return (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")


def freeze(profile="cpu", environ=None):
    """Freeze a config; returns ``(path, digest)``. Writes no worlds, no seeds."""
    if profile not in PROFILES:
        raise NeuralConfigError("--profile must be cpu or weaver")
    payload = {"schema": SCHEMA, "profile": profile,
               "protocol": protocol_settings(),
               "code_fingerprint": code_fingerprint(),
               "models": model_identities(profile, environ)}
    data = config_bytes(payload)
    digest = hashlib.sha256(data).hexdigest()
    directory = configs_dir(environ)
    path = os.path.join(directory, digest + ".json")
    os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path, digest


def config_path(digest, environ=None):
    """``$IVIK_HOME/neural-memory/configs/<digest>.json``."""
    if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest):
        raise NeuralConfigError("--config must be a SHA-256 digest")
    return os.path.join(configs_dir(environ), digest + ".json")


def read_config(digest, environ=None):
    """Read the config named by ``digest``, failing closed on any mismatch."""
    path = config_path(digest, environ)
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except FileNotFoundError:
        raise NeuralConfigError("neural memory config not found: %s" % digest)
    except OSError:
        raise NeuralConfigError("invalid neural memory config: %s" % digest)
    if hashlib.sha256(data).hexdigest() != digest:
        raise NeuralConfigError("invalid neural memory config: %s" % digest)
    try:
        config = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise NeuralConfigError("invalid neural memory config: %s" % digest)
    if (not isinstance(config, dict)
            or config.get("schema") != SCHEMA
            or config.get("profile") not in PROFILES
            or not isinstance(config.get("protocol"), dict)
            or not isinstance(config.get("code_fingerprint"), dict)
            or not isinstance(config.get("models"), dict)):
        raise NeuralConfigError("invalid neural memory config: %s" % digest)
    return config


def verify_inputs(config, environ=None):
    """Refuse to run when code or model identities changed since the freeze."""
    if config.get("code_fingerprint") != code_fingerprint():
        raise NeuralConfigError("frozen neural memory inputs changed")
    if model_identities(config["profile"], environ) != config.get("models"):
        raise NeuralConfigError("frozen neural memory inputs changed")
