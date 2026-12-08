"""The local reader: Weaver through a loopback OpenAI-compatible endpoint.

``--reader local`` serves every question of every arm (the ``none`` arm
included, with empty evidence) to the endpoint at ``IVIK_LOCAL_LLM_URL``:
one greedy POST per question (temperature 0, seed 0, max_tokens 256) in
OpenAI chat format, with the served model name in the request body.  The
exact request and reply are cached under the run directory keyed by the
full request (served model, model-file digest and decoding settings
included), so a completed call is never made twice and cached replies
keep their server-reported usage.

Everything fails closed, before or during the run, with exactly one
message on stderr:

- ``local reader unavailable`` -- ``IVIK_LOCAL_LLM_URL`` unset, not a
  loopback endpoint, or not answering (checked before any run state);
- ``local model identity unverified`` -- ``/v1/models`` does not name a
  single served model, ``IVIK_LOCAL_LLM_MODEL`` is not among the served
  ids, or ``IVIK_LOCAL_LLM_SHA256`` does not match the SHA-256 of the
  ``/props`` ``model_path`` file;
- ``local model identity changed`` -- a reply's ``model`` differs from
  the served model;
- ``local reader token usage missing`` -- a reply lacks integer
  ``usage.prompt_tokens``/``usage.completion_tokens``;
- ``local reader call failed`` -- HTTP error, timeout or malformed reply.

The loopback check reuses :func:`ivik.llm.http_provider.loopback`; the
reply cache reuses :class:`ivik.acquisition.clients.ReplyCache`.
"""

import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from ivik.acquisition.clients import ReplyCache
from ivik.llm.http_provider import loopback

from . import ApplicationError

#: The one message printed when the local endpoint is not usable.
UNAVAILABLE = "local reader unavailable"
#: Printed when the served model (or its file digest) cannot be verified.
UNVERIFIED = "local model identity unverified"
#: Printed when a reply names a different model than the served one.
IDENTITY_CHANGED = "local model identity changed"
#: Printed when a reply carries no integer token usage.
USAGE_MISSING = "local reader token usage missing"
#: Printed when a call cannot be completed at all.
CALL_FAILED = "local reader call failed"

#: Bound on a single model request or identity probe (seconds).
TIMEOUT = 300
#: Decoding settings of every request: greedy, fixed seed, bounded output.
MAX_TOKENS = 256

_SYSTEM = (
    "You answer questions from evidence lines. Use only the evidence "
    "lines given with the question. Answer with the value asked for and "
    "nothing else. If the evidence does not contain the answer, reply "
    "exactly ABSTAIN.")


def _origin(url):
    """``scheme://host[:port]`` of a chat-completions URL."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if host.count(":") == 1:  # bare IPv6 literal
        host = "[%s]" % host
    port = parts.port
    return "%s://%s%s" % (parts.scheme, host,
                          ":%d" % port if port is not None else "")


def _opener():
    # A loopback endpoint is reached directly: proxies must not apply.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get_json(url):
    request = urllib.request.Request(url, method="GET")
    with _opener().open(request, timeout=TIMEOUT) as reply:
        return json.loads(reply.read().decode("utf-8"))


def _file_sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def preflight(environ=None):
    """Verify endpoint and model identity before any run state is written.

    Returns the ``model_identity`` object recorded in ``config.json``:
    ``{"served_model", "model_path", "model_sha256", "sha256_verified"}``.
    Every refusal is an :class:`ApplicationError` with the user-facing
    message; nothing is written when one is raised.
    """
    environ = os.environ if environ is None else environ
    url = environ.get("IVIK_LOCAL_LLM_URL")
    try:
        scheme = urllib.parse.urlsplit(url or "").scheme
    except ValueError:
        scheme = ""
    if not url or scheme not in ("http", "https") or not loopback(url):
        raise ApplicationError(UNAVAILABLE)
    origin = _origin(url)
    try:
        data = _get_json(origin + "/v1/models")
    except Exception:
        raise ApplicationError(UNAVAILABLE) from None
    ids = [item.get("id") for item in data.get("data", [])] \
        if isinstance(data, dict) and isinstance(data.get("data"), list) \
        else []
    ids = [model for model in ids if isinstance(model, str)]
    wanted = environ.get("IVIK_LOCAL_LLM_MODEL")
    if wanted:
        if wanted not in ids:
            raise ApplicationError(UNVERIFIED)
        served = wanted
    elif len(ids) == 1:
        served = ids[0]
    else:
        raise ApplicationError(UNVERIFIED)
    path = digest = None
    verified = False
    expected = environ.get("IVIK_LOCAL_LLM_SHA256")
    if expected:
        try:
            props = _get_json(origin + "/props")
            path = props.get("model_path") \
                if isinstance(props, dict) else None
        except Exception:
            path = None
        if not isinstance(path, str) or not path:
            raise ApplicationError(UNVERIFIED)
        try:
            digest = _file_sha256(path)
        except OSError:
            raise ApplicationError(UNVERIFIED) from None
        if digest != expected:
            raise ApplicationError(UNVERIFIED)
        verified = True
    return {"served_model": served, "model_path": path,
            "model_sha256": digest, "sha256_verified": verified}


def _prompt(question, evidence):
    lines = ["Evidence:"]
    lines.extend("- %s" % text for text in evidence)
    if not evidence:
        lines.append("(none)")
    lines.append("")
    lines.append("Question: %s" % question)
    lines.append("Answer:")
    return "\n".join(lines)


class Reader:
    """The ``--reader local`` reader: one cached greedy call per question.

    :func:`__call__` returns ``(answer, (prompt_tokens, completion_tokens))``;
    ``answer`` is ``None`` on abstention (reply text ``ABSTAIN`` in any
    case, or empty).  Cached replies keep their usage.  Every failure is
    an :class:`ApplicationError` carrying the exact user-facing message.
    """

    def __init__(self, run_dir, identity, url=None):
        self.url = url if url is not None \
            else os.environ.get("IVIK_LOCAL_LLM_URL")
        self.identity = identity
        self.cache = ReplyCache(os.path.join(run_dir, "cache"))
        self.calls = {"live": 0, "cached": 0}

    def request(self, question, evidence):
        """The canonical request: model identity and decoding settings in."""
        return {"backend": "local",
                "model": self.identity["served_model"],
                "model_sha256": self.identity["model_sha256"],
                "system": _SYSTEM,
                "messages": [{"role": "user",
                              "content": _prompt(question, evidence)}],
                "temperature": 0, "seed": 0, "max_tokens": MAX_TOKENS}

    def _post(self, request):
        payload = {"model": request["model"],
                   "messages": [{"role": "system",
                                 "content": request["system"]}]
                   + request["messages"],
                   "temperature": request["temperature"],
                   "seed": request["seed"],
                   "max_tokens": request["max_tokens"]}
        try:
            post = urllib.request.Request(
                self.url, data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json",
                         "Accept": "application/json"},
                method="POST")
            with _opener().open(post, timeout=TIMEOUT) as reply:
                raw = reply.read()
        except Exception:
            raise ApplicationError(CALL_FAILED) from None
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApplicationError(CALL_FAILED) from None
        if not isinstance(data, dict):
            raise ApplicationError(CALL_FAILED)
        return data

    def reply(self, question, evidence):
        """The validated raw reply for one question, from cache or live."""
        request = self.request(question, evidence)
        reply = self.cache.get("read", request)
        if reply is None:
            reply = self._post(request)
            self.cache.put("read", request, reply)
            self.calls["live"] += 1
        else:
            self.calls["cached"] += 1
        if reply.get("model") != self.identity["served_model"]:
            raise ApplicationError(IDENTITY_CHANGED)
        usage = reply.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if type(prompt) is not int or type(completion) is not int:
            raise ApplicationError(USAGE_MISSING)
        choices = reply.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") \
            if isinstance(choice, dict) else None
        text = message.get("content") \
            if isinstance(message, dict) else None
        if not isinstance(text, str):
            raise ApplicationError(CALL_FAILED)
        return reply, text, prompt, completion

    def __call__(self, question, evidence):
        """``(answer, (prompt_tokens, completion_tokens))`` or refusal."""
        reply, text, prompt, completion = self.reply(question, evidence)
        text = text.strip()
        if not text or text.upper() == "ABSTAIN":
            return None, (prompt, completion)
        return text, (prompt, completion)