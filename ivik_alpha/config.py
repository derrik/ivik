"""Configuration: defaults, overridden by a JSON file, then environment.

File: ``$IVIK_ALPHA_CONFIG`` or ``~/.config/ivik-alpha/config.json``.
Environment overrides: ``IVIK_ALPHA_<KEY>`` (upper case), e.g.
``IVIK_ALPHA_PORT=8097``, ``IVIK_ALPHA_DATA_DIR=/tmp/demo``.
"""

import json
import os

HOME = os.path.expanduser("~")
DEFAULTS = {
    "host": "127.0.0.1",
    "port": 8097,
    "data_dir": os.path.join(HOME, ".local", "share", "ivik-alpha", "data"),
    "token_file": os.path.join(HOME, ".config", "ivik-alpha", "token"),
    "model_dir": os.path.join(HOME, ".local", "share", "ivik", "exp0066",
                              "models", "qwen3-4b-instruct-2507"),
    "threads": 4,
    "max_memories_per_query": 6,
    "max_new_tokens": 96,
    "request_timeout_s": 120,
    "max_waiting_queries": 4,
    "load_reader": True,
    "load_neural": True,
    "c2_path": os.path.join(HOME, ".local", "share", "ivik", "exp0067",
                            "joint.pt"),
    "artifact_cache_mib": 1024,
    "compile_pause_s": 0.05,
    "otel_enabled": True,
    "otel_endpoint": "http://localhost:4318",
    "otel_metric_interval_s": 15,
    "otel_instance": "weaver",
}
INT_KEYS = {"port", "threads", "max_memories_per_query", "max_new_tokens",
            "request_timeout_s", "max_waiting_queries", "artifact_cache_mib"}
FLOAT_KEYS = {"compile_pause_s", "otel_metric_interval_s"}
BOOL_KEYS = {"load_reader", "load_neural", "otel_enabled"}


def config_path():
    return os.environ.get("IVIK_ALPHA_CONFIG",
                          os.path.join(HOME, ".config", "ivik-alpha",
                                       "config.json"))


def load(overrides=None):
    cfg = dict(DEFAULTS)
    path = config_path()
    if os.path.isfile(path):
        with open(path) as h:
            cfg.update(json.load(h))
    for k in DEFAULTS:
        v = os.environ.get("IVIK_ALPHA_" + k.upper())
        if v is None:
            continue
        if k in INT_KEYS:
            v = int(v)
        elif k in FLOAT_KEYS:
            v = float(v)
        elif k in BOOL_KEYS:
            v = v.lower() in ("1", "true", "yes", "on")
        cfg[k] = v
    cfg.update(overrides or {})
    cfg["db_path"] = os.path.join(cfg["data_dir"], "store.db")
    cfg["pid_file"] = os.path.join(cfg["data_dir"], "service.pid")
    return cfg


def read_token(cfg, create=False):
    """The bearer token shared by the CLI and callers (file mode 0600)."""
    path = cfg["token_file"]
    if not os.path.isfile(path):
        if not create:
            return None
        import secrets
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as h:
            h.write(secrets.token_urlsafe(32))
    with open(path) as h:
        return h.read().strip()
