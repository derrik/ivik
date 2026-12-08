"""The Weaver local reader: loopback OpenAI-compatible inference (``--reader local``).

Every call carries exactly the evidence lines, the question text and the
as-of year to the endpoint at ``IVIK_LOCAL_LLM_URL`` with greedy decoding
(temperature 0, seed 0).  The exact request and reply are cached under the
run directory keyed by the request (which includes the model name and the
decoding settings), so a completed call is never made twice and a study
replays from its cache.  A failed call is a failed run, never an abstention:
:func:`LocalReader.answer` raises :class:`~ivik.workloads.WorkloadError`.

The module reuses the 006 loopback checks (:func:`ivik.llm.http_provider.loopback`
for the URL shape and :func:`ivik.llm.http_provider.OpenAIChatProvider` for
the wire format) and fails closed with ``local reader unavailable`` in the
preflight, before any report (indeed before any run state) is written.
"""

import os
import urllib.error
import urllib.parse
import urllib.request

from ivik.acquisition.clients import ReplyCache
from ivik.llm.http_provider import OpenAIChatProvider, loopback

from . import WorkloadError

#: The one message printed when the local reader is not usable.
UNAVAILABLE = "local reader unavailable"
#: Bound on a single local-model request (the 005G.2/006 shape).
REQUEST_TIMEOUT = 300
#: Probe timeout for the preflight connectivity check.
PROBE_TIMEOUT = 5
#: Endpoints probed to confirm the endpoint answers; any HTTP reply
#: (including an error status) means something is listening.
_PROBE_PATHS = ("/props", "/v1/models", "/models", "/")


def _origin(url):
    """``scheme://host:port`` of ``url`` (loopback URLs always carry a port)."""
    parts = urllib.parse.urlsplit(url)
    port = parts.port
    host = parts.hostname or ""
    if host.count(":") == 1:  # bare IPv6 literal
        host = "[%s]" % host
    return "%s://%s:%d" % (parts.scheme, host, port)


def _opener():
    # Loopback endpoints are reached directly: proxy settings must not apply.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _answering(url):
    """True when an HTTP server answers on the endpoint's origin.

    Any HTTP response counts, error statuses included: the probe only tells
    whether something is listening, not whether it will serve the model.
    """
    origin = _origin(url)
    for path in _PROBE_PATHS:
        request = urllib.request.Request(origin + path, method="GET")
        try:
            with _opener().open(request, timeout=PROBE_TIMEOUT) as reply:
                reply.read(1)
                return True
        except urllib.error.HTTPError:
            return True  # a server answered, however wrongly
        except (urllib.error.URLError, OSError):
            continue
    return False


def preflight(environ=None):
    """Verify the local endpoint; raise ``WorkloadError(UNAVAILABLE)`` otherwise.

    Fails closed when ``IVIK_LOCAL_LLM_URL`` is unset, is not an
    ``http://127.0.0.1``, ``http://localhost`` or ``http://[::1]`` endpoint,
    or does not answer.  Returns the URL on success.
    """
    environ = os.environ if environ is None else environ
    url = environ.get("IVIK_LOCAL_LLM_URL")
    if not url or not loopback(url) or not _answering(url):
        raise WorkloadError(UNAVAILABLE)
    return url


def model_name(environ=None):
    """The model request name recorded with ``--reader local``."""
    environ = os.environ if environ is None else environ
    return environ.get("IVIK_LOCAL_LLM_MODEL") or "local"


_SYSTEM = (
    "You answer questions about a fictional universe from evidence lines. "
    "Each evidence line is dated. Use only evidence lines dated on or before "
    "the as-of year; the latest statement in effect wins. Answer with the "
    "value asked for and nothing else. If the evidence does not contain the "
    "answer, reply exactly ABSTAIN.")


def _user_prompt(question, as_of, evidence):
    lines = ["Evidence:"]
    for year, _document, number, text in evidence:
        lines.append("(%d) %s" % (year, text))
    lines.append("")
    lines.append("As-of year: %d" % as_of)
    lines.append("Question: %s" % question)
    lines.append("Answer:")
    return "\n".join(lines)


class LocalReader:
    """The ``--reader local`` reader: one cached greedy call per question."""

    def __init__(self, url, cache_root, model=None):
        self.url = url
        self.model = model if model is not None else model_name()
        self.cache = ReplyCache(cache_root)
        self.provider = OpenAIChatProvider(api_key="local", endpoint=url)
        self.calls = {"live": 0, "cached": 0, "failed": 0}

    def request(self, question, as_of, evidence):
        """The canonical request: model name and decoding settings included."""
        return {"backend": "local", "model": self.model,
                "system": _SYSTEM,
                "messages": [{"role": "user",
                              "content": _user_prompt(question, as_of,
                                                      evidence)}],
                "temperature": 0, "seed": 0, "top_p": 1,
                "max_tokens": 256, "max_output_tokens": 256}

    def _call(self, request):
        reply = self.cache.get("read", request)
        if reply is not None:
            self.calls["cached"] += 1
            return reply
        self.calls["live"] += 1
        try:
            reply = self.provider.complete(request, REQUEST_TIMEOUT)
        except Exception:
            self.calls["failed"] += 1
            raise WorkloadError("local reader call failed") from None
        self.cache.put("read", request, reply)
        return reply

    def answer(self, question, as_of, evidence):
        """The answer text, or None on abstention.  Never an error answer."""
        reply = self._call(self.request(question, as_of, evidence))
        text = reply.get("text")
        if reply.get("refusal") or text is None:
            return None
        text = text.strip()
        if not text or text.upper().startswith("ABSTAIN"):
            return None
        return text