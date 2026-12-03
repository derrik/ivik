"""Trusted registry of embedding models: pinned metadata, status and fetching.

Four embedding models are registered (``hash``, ``minilm``, ``bge-small``,
``qwen3-0.6b``). ``hash`` is the standard-library reference embedding and
needs no artifacts; the other three are optional local models whose pinned
configuration (Hugging Face repo, revision, dimension, pooling, L2
normalisation, maximum sequence length, precision and query instruction) is
recorded here. Revisions are pinned to full 40-hex commit ids when they could
be verified against the Hugging Face API (``resolve_commit``); when the hub
could not be reached they are recorded as ``unpinned`` and hub downloads
refuse to run, while local fetches (``fetch-model --source``) still work.

This module is controller-side trusted metadata: standard library only, it
never imports torch/transformers and never executes candidate code.

Artifacts layout under ``$IVIK_MODEL_DIR/<key>/``::

    files/<name>      every registered file, copied or downloaded verbatim
    manifest.json     {"model", "repo", "revision", "source", "files":
                       {name: sha256}}

Query instructions (documents are always embedded unprefixed):

    bge-small:  'Represent this sentence for searching relevant passages: '
    qwen3-0.6b: 'Instruct: Given a question about a fictional setting,
                 retrieve corpus lines that answer it\\nQuery:'
"""

import hashlib
import json
import os
import re
import shutil
import urllib.error
import urllib.request

from ivik.retrieval.registry import model_dir

#: Registration (and reporting) order of the embedding models.
MODEL_ORDER = ("hash", "minilm", "bge-small", "qwen3-0.6b")

#: Query instructions applied to queries only; documents are unprefixed.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
QWEN_QUERY_PREFIX = ("Instruct: Given a question about a fictional setting, "
                     "retrieve corpus lines that answer it\nQuery:")

_REVISION_RE = re.compile(r"[0-9a-f]{40}")


class ModelError(Exception):
    """User-facing model registry/acquisition error (rendered by the CLI)."""


class ModelSpec:
    """Pinned metadata for one embedding model."""

    __slots__ = ("key", "repo", "revision", "dim", "pooling", "normalize",
                 "query_prefix", "max_seq", "precision_cpu", "precision_gpu",
                 "files", "builtin")

    def __init__(self, key, repo, revision, dim, pooling, query_prefix,
                 max_seq, precision_cpu, precision_gpu, files, builtin=False):
        self.key = key
        self.repo = repo
        self.revision = revision
        self.dim = dim
        self.pooling = pooling
        self.normalize = "l2"
        self.query_prefix = query_prefix
        self.max_seq = max_seq
        self.precision_cpu = precision_cpu
        self.precision_gpu = precision_gpu
        self.files = tuple(files)
        self.builtin = builtin


# Revisions are the Hugging Face commit ids returned by the hub API
# (resolve_commit) on 2026-12-03, each checked to contain every listed file.
# They were 'unpinned' before then because the authoring environment could
# not reach the hub. Never invent a commit id: 'unpinned' is the honest value
# for a revision that has not been verified.
_MODELS = (
    ModelSpec(
        key="hash",
        repo="-", revision="-", dim=256, pooling="hashing",
        query_prefix=None, max_seq=None,
        precision_cpu="fp32", precision_gpu="fp32",
        files=(), builtin=True,
    ),
    ModelSpec(
        key="minilm",
        repo="sentence-transformers/all-MiniLM-L6-v2",
        revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41", dim=384, pooling="mean",
        query_prefix=None, max_seq=256,  # sentence_bert_config.json max_seq_length
        precision_cpu="fp32", precision_gpu="fp16",
        files=(
            "1_Pooling/config.json",
            "config.json",
            "config_sentence_transformers.json",
            "model.safetensors",
            "modules.json",
            "sentence_bert_config.json",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.txt",
        ),
    ),
    ModelSpec(
        key="bge-small",
        repo="BAAI/bge-small-en-v1.5",
        revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", dim=384, pooling="cls",
        query_prefix=BGE_QUERY_PREFIX, max_seq=512,
        precision_cpu="fp32", precision_gpu="fp16",
        files=(
            "1_Pooling/config.json",
            "config.json",
            "config_sentence_transformers.json",
            "model.safetensors",
            "modules.json",
            "sentence_bert_config.json",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.txt",
        ),
    ),
    ModelSpec(
        key="qwen3-0.6b",
        repo="Qwen/Qwen3-Embedding-0.6B",
        revision="97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3", dim=1024, pooling="last-token",
        query_prefix=QWEN_QUERY_PREFIX, max_seq=32768,
        precision_cpu="fp32", precision_gpu="bf16",
        files=(
            "1_Pooling/config.json",
            "config.json",
            "config_sentence_transformers.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors",
            "modules.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ),
    ),
)

BY_KEY = {spec.key: spec for spec in _MODELS}


def is_model(key):
    return key in BY_KEY


def model_spec(key):
    spec = BY_KEY.get(key)
    if spec is None:
        raise ModelError("unknown model: %s" % key)
    return spec


def resolve_commit(key, timeout=15):
    """Verify/obtain the pinned revision of ``key`` from the Hugging Face API.

    Returns the 40-hex commit id on success or None when the hub cannot be
    reached or answers unexpectedly; the registry keeps 'unpinned' in that
    case instead of an unverified id.
    """
    spec = BY_KEY.get(key)
    if spec is None or spec.builtin:
        return None
    url = "https://huggingface.co/api/models/%s" % spec.repo
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    sha = payload.get("sha") if isinstance(payload, dict) else None
    if isinstance(sha, str) and _REVISION_RE.fullmatch(sha):
        return sha
    return None


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_status(key, environ=None):
    """'builtin' | 'missing' | 'verified' | 'mismatch' for artifact presence."""
    spec = model_spec(key)
    if spec.builtin:
        return "builtin"
    directory = os.path.join(model_dir(environ), key)
    manifest_path = os.path.join(directory, "manifest.json")
    if not os.path.isfile(manifest_path):
        return "missing"
    try:
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        files = manifest["files"]
        if not isinstance(files, dict) or not files:
            raise ValueError("empty files")
    except (OSError, ValueError, KeyError, TypeError):
        return "mismatch"
    for name, digest in files.items():
        path = os.path.join(directory, "files", name)
        if not os.path.isfile(path):
            return "missing"
        try:
            actual = _sha256_file(path)
        except OSError:
            return "missing"
        if actual != digest:
            return "mismatch"
    return "verified"


def model_line(spec, environ=None):
    """The 'MODEL ...' reporting line for one registered model."""
    files = ",".join(spec.files) if spec.files else "-"
    return ("MODEL %s repo=%s revision=%s dim=%d pooling=%s normalize=%s "
            "query_prefix=%s files=%s status=%s"
            % (spec.key, spec.repo, spec.revision, spec.dim, spec.pooling,
               spec.normalize, "yes" if spec.query_prefix else "no", files,
               model_status(spec.key, environ)))


def listing(environ=None):
    """The four MODEL lines, in registration order."""
    return [model_line(BY_KEY[key], environ) for key in MODEL_ORDER]


def _discard(path):
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _download(url, dst, timeout):
    """Download one artifact; returns its sha256. Raises ModelError."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = response.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ModelError("cannot fetch model: %s" % exc)
    try:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as handle:
            handle.write(data)
    except OSError as exc:
        raise ModelError("cannot fetch model: %s" % exc)
    return hashlib.sha256(data).hexdigest()


def fetch_model(key, source=None, environ=None, timeout=60):
    """Acquire the artifacts of one model and write its sha256 manifest.

    With ``source`` every registered file is copied from that local directory
    (offline); each listed file must exist there before anything is written.
    Without it the files are downloaded from
    ``https://huggingface.co/<repo>/resolve/<revision>/<file>`` into a staged
    directory and only then moved into place; a hub fetch requires a pinned
    40-hex revision. Files land in ``$IVIK_MODEL_DIR/<key>/files/`` and
    ``manifest.json`` is written beside them. Returns
    ``(stdout_line, manifest_sha256, file_count)``. Any failure is raised as
    ModelError and no manifest is written.
    """
    spec = model_spec(key)
    if spec.builtin:
        raise ModelError("model needs no artifacts: %s" % key)
    directory = os.path.join(model_dir(environ), key)
    files_dir = os.path.join(directory, "files")
    manifest_path = os.path.join(directory, "manifest.json")
    hashes = []
    if source:
        # Check every listed file first: nothing is copied or written when a
        # registered file is absent from the source directory.
        for name in spec.files:
            if not os.path.isfile(os.path.join(source, name)):
                raise ModelError("source missing file: %s" % name)
        try:
            os.makedirs(files_dir, exist_ok=True)
            for name in spec.files:
                dst = os.path.join(files_dir, name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(source, name), dst)
                hashes.append((name, _sha256_file(dst)))
        except OSError as exc:
            raise ModelError("cannot fetch model: %s" % exc)
        origin = "local"
    else:
        if not _REVISION_RE.fullmatch(spec.revision or ""):
            raise ModelError("model revision not pinned: %s" % key)
        staged = files_dir + ".staged"
        _discard(staged)
        try:
            for name in spec.files:
                url = ("https://huggingface.co/%s/resolve/%s/%s"
                       % (spec.repo, spec.revision, name))
                _download(url, os.path.join(staged, name), timeout)
            for name in spec.files:
                staged_path = os.path.join(staged, name)
                dst = os.path.join(files_dir, name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(staged_path, dst)
                hashes.append((name, _sha256_file(dst)))
        finally:
            _discard(staged)
        origin = "hub"
    manifest = {
        "model": spec.key,
        "repo": spec.repo,
        "revision": spec.revision,
        "source": origin,
        "files": {name: digest for name, digest in hashes},
    }
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        with open(manifest_path, "wb") as handle:
            handle.write(payload)
    except OSError as exc:
        raise ModelError("cannot fetch model: %s" % exc)
    digest = hashlib.sha256(payload).hexdigest()
    return ("FETCHED %s files=%d manifest=%s" % (spec.key, len(hashes), digest),
            digest, len(hashes))
