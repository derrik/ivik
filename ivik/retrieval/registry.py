"""Controller-side registry of the ten retrievers and their availability.

Trusted metadata only: this module never imports candidate implementations
(the worker loads those) and only uses the standard library. Each retriever
has an architecture (``exact-phrase``, ``bm25``, ``dense`` or ``hybrid``) and
an embedding model key (``-`` when it uses no embedding).

Availability reasons (first that applies, per the specification):
``model artifacts missing: <key>``, ``model artifacts do not match manifest:
<key>``, ``optional dependency missing: <module>``. The full model runtime is
a later task; here a model-backed retriever is available only when its
fetched artifacts exist and match their recorded manifest and the inference
dependency is importable.
"""

import hashlib
import importlib.util
import json
import os

INFERENCE_DEPENDENCIES = ("torch",)


class RetrieverSpec:
    __slots__ = ("name", "architecture", "model")

    def __init__(self, name, architecture, model):
        self.name = name
        self.architecture = architecture
        self.model = model


#: The ten retrievers, in reporting order.
RETRIEVERS = (
    RetrieverSpec("sqlite-fts", "exact-phrase", "-"),
    RetrieverSpec("sqlite-bm25", "bm25", "-"),
    RetrieverSpec("dense-hash", "dense", "hash"),
    RetrieverSpec("dense-minilm", "dense", "minilm"),
    RetrieverSpec("dense-bge-small", "dense", "bge-small"),
    RetrieverSpec("dense-qwen3-0.6b", "dense", "qwen3-0.6b"),
    RetrieverSpec("hybrid-hash", "hybrid", "hash"),
    RetrieverSpec("hybrid-minilm", "hybrid", "minilm"),
    RetrieverSpec("hybrid-bge-small", "hybrid", "bge-small"),
    RetrieverSpec("hybrid-qwen3-0.6b", "hybrid", "qwen3-0.6b"),
)

#: The seventeen explorer retrievers (Experiment 005), in reporting order.
#: They are listed by ``list-retrievers --all`` and accepted by search and
#: study commands, but never by plain ``list-retrievers`` (which keeps the
#: original ten lines) and never through ``RETRIEVER_NAMES``.
EXPLORERS = tuple(
    [RetrieverSpec("gated-hash", "gated", "hash")]
    + [RetrieverSpec("explore-hash-h%d" % h, "exploration", "hash")
       for h in (1, 2, 3, 4)]
    + [RetrieverSpec("adjacency-h%d" % h, "adjacency", "-")
       for h in (1, 2, 3, 4)]
    + [RetrieverSpec("graph-h%d" % h, "graph", "-")
       for h in (1, 2, 3, 4)]
    + [RetrieverSpec("hybrid-graph-hash-h%d" % h, "hybrid-graph", "hash")
       for h in (1, 2, 3, 4)]
)

BY_NAME = {spec.name: spec for spec in list(RETRIEVERS) + list(EXPLORERS)}
RETRIEVER_NAMES = tuple(spec.name for spec in RETRIEVERS)
EXPLORER_NAMES = tuple(spec.name for spec in EXPLORERS)


#: Pathfinder components (Experiment 005E), in listing order. A pathfinder
#: name is '<pool>+<ranker>+<selector>'.
POOLS = tuple(
    RetrieverSpec("%s-h%d" % (prefix, h), architecture, model)
    for prefix, architecture, model in (
        ("explore-hash", "exploration", "hash"),
        ("adjacency", "adjacency", "-"),
        ("graph", "graph", "-"),
        ("hybrid-graph-hash", "hybrid-graph", "hash"),
        ("graph-id", "graph-id", "-"))
    for h in (1, 2, 3, 4))
#: (ranker, embedding model key)
RANKERS = (("hop", "-"), ("bm25", "-"), ("hash", "hash"),
           ("minilm", "minilm"), ("hop-bm25", "-"))
SELECTORS = ("top", "mmr", "path", "adaptive")


def parse_pathfinder(name):
    """(pool, ranker, selector) of a pathfinder name, else None."""
    parts = str(name).split("+")
    if len(parts) != 3:
        return None
    pool, ranker, selector = parts
    if pool not in {spec.name for spec in POOLS} \
            or ranker not in dict(RANKERS) or selector not in SELECTORS:
        return None
    return pool, ranker, selector


def model_key(name):
    """Optional model a retriever or pathfinder needs, else None."""
    parts = parse_pathfinder(name)
    if parts is not None:
        model = dict(RANKERS)[parts[1]]
    else:
        spec = BY_NAME.get(name)
        model = "-" if spec is None else spec.model
    return None if model in ("-", "hash") else model


def is_retriever(name):
    """True for the ten retrievers, every explorer and every pathfinder."""
    return name in BY_NAME or parse_pathfinder(name) is not None


def model_dir(environ=None):
    """Directory holding fetched model artifacts ($IVIK_MODEL_DIR)."""
    environ = os.environ if environ is None else environ
    explicit = environ.get("IVIK_MODEL_DIR")
    if explicit:
        return explicit
    home = environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")
    return os.path.join(home, "models")


def verify_model_artifacts(model_key, environ=None):
    """None when <model_dir>/<key> holds files matching its manifest, else a reason."""
    directory = os.path.join(model_dir(environ), model_key)
    manifest_path = os.path.join(directory, "manifest.json")
    if not os.path.isfile(manifest_path):
        return "model artifacts missing: %s" % model_key
    try:
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        files = manifest["files"]
        if not isinstance(files, dict) or not files:
            raise ValueError("empty files")
        for name, digest in files.items():
            path = os.path.join(directory, "files", name)
            if not os.path.isfile(path):
                return "model artifacts missing: %s" % model_key
            with open(path, "rb") as handle:
                actual = hashlib.sha256(handle.read()).hexdigest()
            if actual != digest:
                return "model artifacts do not match manifest: %s" % model_key
    except (OSError, ValueError, KeyError, TypeError):
        return "model artifacts do not match manifest: %s" % model_key
    for module in INFERENCE_DEPENDENCIES:
        if importlib.util.find_spec(module) is None:
            return "optional dependency missing: %s" % module
    return None


def unavailable_reason(name, environ=None):
    """None when ``name`` can run now, else the documented reason string.

    Names that are not registered retrievers (e.g. ``grep``, ``none``,
    ``oracle``) are not this registry's business and report no reason.
    """
    key = model_key(name)
    if key is None:
        return None
    return verify_model_artifacts(key, environ)
