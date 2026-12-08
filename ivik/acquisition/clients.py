"""Model clients for extraction and reading, behind a content-addressed cache.

Every request is canonicalised to JSON and hashed; the reply (text, token
usage, latency, model identity) is stored under that hash before it is used.
A study run therefore replays exactly from its cache, and a held-out run can
be audited call by call. Three backends:

- ``local``: an OpenAI-compatible llama.cpp server on this machine
  (``IVIK_LOCAL_LLM_URL``), greedy decoding, thinking disabled, JSON-schema
  constrained output. Free.
- ``anthropic``: paid calls through the isolated :mod:`ivik.llm` broker with
  a per-call worst-case reservation against a cost cap and a cumulative
  ledger. Requires ``--live`` and ``IVIK_LLM_API_KEY``; the key reaches only
  the broker.
- ``mock``: deterministic offline replies for tests.
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from ivik.acquisition import AcquisitionError

LOCAL_TIMEOUT = 900
PAID_TIMEOUT = 180
#: Waits before re-trying a paid call that failed in transport or at the
#: provider (rate limit, overload). Each attempt is reserved separately.
PAID_RETRY_WAITS = (10, 30, 90)


def request_key(request):
    data = json.dumps(request, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


class ReplyCache:
    """``<root>/<role>/<key[:2]>/<key>.json`` holding request and reply."""

    def __init__(self, root):
        self.root = root

    def _path(self, role, k):
        return os.path.join(self.root, role, k[:2], k + ".json")

    def get(self, role, request):
        path = self._path(role, request_key(request))
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            entry = json.load(handle)
        return entry["reply"]

    def put(self, role, request, reply):
        k = request_key(request)
        path = self._path(role, k)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"key": k, "role": role, "request": request,
                       "reply": reply}, handle, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, path)
        return k


# ---------------------------------------------------------------- local

def local_url(environ=None):
    environ = os.environ if environ is None else environ
    url = environ.get("IVIK_LOCAL_LLM_URL")
    if not url:
        raise AcquisitionError("IVIK_LOCAL_LLM_URL is not set")
    return url


def local_identity(url):
    """Model identity reported by the llama.cpp server (/props)."""
    base = url.split("/v1/")[0]
    try:
        with urllib.request.urlopen(base + "/props", timeout=10) as reply:
            props = json.loads(reply.read().decode("utf-8"))
    except (OSError, ValueError):
        raise AcquisitionError("local model unreachable: %s" % url)
    path = props.get("model_path") or ""
    size = None
    try:
        size = os.path.getsize(path)
    except OSError:
        pass
    return {"server": "llama.cpp", "build": props.get("build_info"),
            "model_path": path, "model_bytes": size,
            "model_file": os.path.basename(path),
            "n_ctx": (props.get("default_generation_settings") or {}).get("n_ctx"),
            "slots": props.get("total_slots")}


class LocalClient:
    backend = "local"

    def __init__(self, url, model_file, timeout=None):
        self.url = url
        self.model = model_file
        self.timeout = LOCAL_TIMEOUT if timeout is None else timeout

    def request(self, system, user, schema, max_tokens):
        """The canonical request (also the cache key material)."""
        return {"backend": self.backend, "model": self.model,
                "system": system, "user": user, "schema": schema,
                "max_tokens": max_tokens, "temperature": 0, "seed": 0}

    def call(self, request):
        body = {
            "model": request["model"],
            "messages": [{"role": "system", "content": request["system"]},
                         {"role": "user", "content": request["user"]}],
            "temperature": 0, "seed": 0, "max_tokens": request["max_tokens"],
            "cache_prompt": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "reply", "schema": request["schema"]}},
        }
        http = urllib.request.Request(
            self.url, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json"})
        began = time.perf_counter()
        try:
            with urllib.request.urlopen(http, timeout=self.timeout) as reply:
                raw = reply.read()
            outcome = "ok"
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            outcome = "http_error_%d" % exc.code
        except (urllib.error.URLError, OSError) as exc:
            raise AcquisitionError("local model unreachable: %s (%s)"
                                   % (self.url, exc))
        latency = (time.perf_counter() - began) * 1000.0
        text = usage = finish = None
        data = {}
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
            choice = data["choices"][0]
            text = choice["message"]["content"]
            finish = choice.get("finish_reason")
            usage = data.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError):
            if outcome == "ok":
                outcome = "bad_response"
        usage = usage or {}
        return {"outcome": outcome, "text": text if isinstance(text, str) else None,
                "finish_reason": finish,
                "input_tokens": usage.get("prompt_tokens"),
                "output_tokens": usage.get("completion_tokens"),
                "latency_ms": round(latency, 1), "cost_usd": 0.0,
                "model": self.model,
                "served_model": data.get("model") if isinstance(data, dict) else None,
                "server_timings": data.get("timings") if isinstance(data, dict) else None}


# ---------------------------------------------------------------- mock

class MockClient:
    """Offline replies from a function ``(request) -> text``."""
    backend = "mock"

    def __init__(self, reply_fn, model="mock"):
        self.reply_fn = reply_fn
        self.model = model

    def request(self, system, user, schema, max_tokens):
        return {"backend": self.backend, "model": self.model, "system": system,
                "user": user, "schema": schema, "max_tokens": max_tokens,
                "temperature": 0, "seed": 0}

    def call(self, request):
        text = self.reply_fn(request)
        return {"outcome": "ok", "text": text, "finish_reason": "stop",
                "input_tokens": len((request["system"] + request["user"]).split()),
                "output_tokens": len((text or "").split()), "latency_ms": 0.0,
                "cost_usd": 0.0, "model": self.model}


# ---------------------------------------------------------------- paid

class PaidLedger:
    """Cumulative paid spend for 005G.2 across runs: ``ledger.json``."""

    def __init__(self, path, ceiling):
        self.path = path
        self.ceiling = ceiling
        self.data = {"spent_usd": 0.0, "calls": 0, "entries": []}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                self.data = json.load(handle)

    @property
    def spent(self):
        return self.data["spent_usd"]

    def fits(self, reservation):
        return self.spent + reservation <= self.ceiling + 1e-12

    def record(self, label, cost):
        self.data["spent_usd"] = round(self.spent + cost, 6)
        self.data["calls"] += 1
        entries = self.data["entries"]
        if entries and entries[-1]["label"] == label:
            entries[-1]["calls"] += 1
            entries[-1]["spent_usd"] = round(entries[-1]["spent_usd"] + cost, 6)
        else:
            entries.append({"label": label, "calls": 1,
                            "spent_usd": round(cost, 6)})
        tmp = self.path + ".tmp"
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, self.path)


class AnthropicClient:
    """Paid Messages API calls through the credential-isolating broker."""
    backend = "anthropic"

    def __init__(self, model, prices, stage_cap, ledger, label,
                 environ=None, broker=None):
        environ = os.environ if environ is None else environ
        self.model = model
        self.prices = prices
        self.stage_cap = stage_cap
        self.ledger = ledger
        self.label = label
        self.spent = 0.0
        if broker is None:
            key = environ.get("IVIK_LLM_API_KEY")
            if not key:
                raise AcquisitionError("IVIK_LLM_API_KEY is not set")
            from ivik.llm.client import Broker
            from ivik.llm.http_provider import ENDPOINTS
            broker = Broker("anthropic-messages", api_key=key,
                            endpoint=environ.get("IVIK_LLM_URL")
                            or ENDPOINTS["anthropic-messages"])
        self.broker = broker

    def request(self, system, user, schema, max_tokens):
        return {"backend": self.backend, "model": self.model, "system": system,
                "user": user, "schema": schema, "max_tokens": max_tokens,
                "temperature": 0}

    def reservation(self, request):
        size = len((request["system"] + request["user"]).encode("utf-8"))
        return (size * self.prices[0]
                + request["max_tokens"] * self.prices[1]) / 1e6

    def call(self, request, waits=PAID_RETRY_WAITS, sleep=time.sleep):
        reply = self._call_once(request)
        for wait in waits:
            if reply["outcome"] not in ("provider_error", "timeout"):
                break
            sleep(wait)
            reply = self._call_once(request)
        return reply

    def _call_once(self, request):
        reservation = self.reservation(request)
        if self.spent + reservation > self.stage_cap + 1e-12 \
                or not self.ledger.fits(reservation):
            return {"outcome": "budget_refused", "text": None,
                    "input_tokens": None, "output_tokens": None,
                    "latency_ms": 0.0, "cost_usd": 0.0, "model": self.model,
                    "uncached": True}
        reply = self.broker.call({
            "model": request["model"], "system": request["system"],
            "messages": [{"role": "user", "content": request["user"]}],
            "max_output_tokens": request["max_tokens"],
            "temperature": request["temperature"],
            "output_schema": request["schema"]}, PAID_TIMEOUT)
        response = reply.get("response") or {}
        tin, tout = response.get("input_tokens"), response.get("output_tokens")
        outcome = reply.get("outcome") or "ok"
        if tin is not None and tout is not None:
            cost = (tin * self.prices[0] + tout * self.prices[1]) / 1e6
        elif response or outcome == "timeout":
            # Usage unknown but the call may have been billed: count the
            # worst case.
            cost = reservation
        else:
            # Rejected by the provider before generation (rate limit,
            # overload, bad request): not billed.
            cost = 0.0
        self.spent += cost
        self.ledger.record(self.label, cost)
        if response.get("refusal"):
            outcome = "refusal"
        return {"outcome": outcome if response else (outcome or "error"),
                "text": response.get("text") if isinstance(
                    response.get("text"), str) else None,
                "input_tokens": tin, "output_tokens": tout,
                "latency_ms": reply.get("latency_ms"), "cost_usd": round(cost, 8),
                "finish_reason": response.get("stop_reason"),
                "error": reply.get("error"),
                "model": response.get("model") or self.model}

    def close(self):
        self.broker.close()


def cached_call(cache, role, client, request):
    """Reply for ``request``: from the cache, else live (then cached).

    Returns ``(reply, cached)``. Only completed replies (``ok`` or
    ``refusal``) are stored; a transport failure or a refused paid call is
    returned but not cached, so a resumed run makes the call again.
    """
    found = cache.get(role, request)
    if found is not None:
        return found, True
    reply = client.call(request)
    if reply.get("outcome") in ("ok", "refusal"):
        cache.put(role, request, reply)
    return reply, False
