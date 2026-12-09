"""The neural worker client for ``--backend weaver`` (006.4).

The worker is a loopback HTTP service (``IVIK_NEURAL_URL``) speaking a small
JSON protocol: ``GET /v1/identity``, ``POST /v1/compile``, ``POST
/v1/generate`` and ``POST /v1/release``.  Everything here fails closed:

* an unset, non-loopback or unreachable ``IVIK_NEURAL_URL`` (or a broken
  identity answer) raises ``neural worker unavailable``;
* an identity that does not match the pinned interface, methods or
  ``IVIK_NEURAL_SHA256`` raises ``neural worker identity unverified``;
* a reply naming a different model raises ``neural worker identity
  changed``;
* an HTTP error, a timeout or a missing/mistyped field raises ``neural
  worker call failed``.

The loopback check is the one from :mod:`ivik.llm.http_provider` and no
proxy settings are ever applied to worker traffic.
"""

import json
import os
import re
import socket
import urllib.error
import urllib.request

from ivik.llm.http_provider import loopback

from . import CompiledError

#: Every worker call waits at most this long.
TIMEOUT = 300.0

#: The interface string the worker must report.
INTERFACE = "ivik.neural-worker/v1"

#: The methods the worker must support.
REQUIRED_METHODS = ("none", "text", "prefix-cache", "neural")

_SHA256 = re.compile(r"[0-9a-f]{64}")


def _unavailable():
    raise CompiledError("neural worker unavailable")


def _unverified():
    raise CompiledError("neural worker identity unverified")


def _changed():
    raise CompiledError("neural worker identity changed")


def _failed():
    raise CompiledError("neural worker call failed")


def origin():
    """The configured worker origin, or ``neural worker unavailable``.

    ``IVIK_NEURAL_URL`` must be set and name a loopback host (the shared
    check from :func:`ivik.llm.http_provider.loopback`).
    """
    url = os.environ.get("IVIK_NEURAL_URL")
    if not isinstance(url, str) or not url or not loopback(url):
        _unavailable()
    return url.rstrip("/")


def _opener():
    # Worker traffic goes straight to the loopback endpoint: proxies, if
    # configured in the environment, must not apply.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get(url):
    """One GET returning parsed JSON; any failure is 'unavailable'."""
    try:
        with _opener().open(urllib.request.Request(url), timeout=TIMEOUT) as r:
            raw = r.read()
    except Exception:
        _unavailable()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        _unavailable()
    if not isinstance(data, dict):
        _unavailable()
    return data


def verify_identity(url):
    """Fetch and verify ``GET <url>/v1/identity``.

    Returns the model identity recorded in ``config.json`` and
    ``report.json``: ``{model, model_sha256, sha256_verified, identity}``.
    """
    data = _get(url + "/v1/identity")
    model = data.get("model")
    sha = data.get("model_sha256")
    if not isinstance(model, str) or not model:
        _unverified()
    if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
        _unverified()
    if data.get("interface") != INTERFACE:
        _unverified()
    methods = data.get("methods")
    if (not isinstance(methods, list)
            or not all(method in methods for method in REQUIRED_METHODS)):
        _unverified()
    expected = os.environ.get("IVIK_NEURAL_SHA256")
    if expected is not None and expected != sha:
        _unverified()
    return {"model": model, "model_sha256": sha,
            "sha256_verified": expected is not None, "identity": data}


def _string(data, name):
    value = data.get(name)
    if not isinstance(value, str):
        _failed()
    return value


def _number(data, name):
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _failed()
    return value


class NeuralWorker:
    """The JSON POST client for ``/v1/compile``, ``/v1/generate`` and
    ``/v1/release``; never retries, fails closed on every defect."""

    def __init__(self, url, identity):
        self.url = url.rstrip("/")
        self.model = identity["model"]
        self.identity = identity

    def _post(self, path, payload):
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.url + path, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "Accept": "application/json"})
        try:
            with _opener().open(request, timeout=TIMEOUT) as response:
                raw = response.read()
        except urllib.error.HTTPError:
            _failed()
        except (socket.timeout, TimeoutError, urllib.error.URLError,
                OSError):
            _failed()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            _failed()
        if not isinstance(data, dict):
            _failed()
        if data.get("model") != self.model:
            _changed()
        return data

    def compile(self, method, document, text):
        """``POST /v1/compile``; returns the compiled artifact description."""
        data = self._post("/v1/compile", {
            "model": self.model, "method": method,
            "document": document, "text": text})
        return {"artifact": _string(data, "artifact"),
                "artifact_sha256": _string(data, "artifact_sha256"),
                "bytes": _number(data, "bytes"),
                "compile_ms": _number(data, "compile_ms")}

    def generate(self, method, question, context, artifacts):
        """``POST /v1/generate``; returns text and reported usage."""
        data = self._post("/v1/generate", {
            "model": self.model, "method": method, "question": question,
            "context": context, "artifacts": list(artifacts),
            "max_tokens": 64, "temperature": 0, "seed": 0})
        return {"text": _string(data, "text"),
                "prompt_tokens": _number(data, "prompt_tokens"),
                "completion_tokens": _number(data, "completion_tokens"),
                "latency_ms": _number(data, "latency_ms")}

    def release(self, artifact):
        """``POST /v1/release``; the artifact must not be used afterwards.

        The reply only has to name the same model (a changed model fails
        closed in :meth:`_post`); no further field is required.
        """
        self._post("/v1/release", {"model": self.model, "artifact": artifact})