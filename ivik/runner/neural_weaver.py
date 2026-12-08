"""Historical Weaver rehearsal: trusted loopback mediation.

Real Experiment 006B measurements live in ``memory_weaver.py``. This v1
path requires explicit IVIK_ALLOW_NEURAL_REHEARSAL=1 and never claims to
execute BGE. It remains available solely to reproduce wiring rehearsals.

The historical arm names ``raw-bge`` and ``connected-local-llm`` are retained
only for rehearsal compatibility. This is controller-side trusted code:

- :func:`preflight` fails closed with ``weaver profile unavailable`` when
  the pinned BGE artifact is not installed (registry-verified) or no
  loopback endpoint serves the pinned local model.
- :class:`Mediator` is the only path to the local model: it verifies the
  endpoint is loopback-only, bounds every request at 300 seconds, and
  caches exact replies (request hash -> reply) under
  ``$IVIK_HOME/neural-memory/replies`` so a study replays offline. Candidate
  workers get no sockets; they reach the model only through a reverse
  channel to this mediator (:mod:`ivik.runner.worker` bridge).
- The candidate's ``BgeStyleEmbedder`` is always a hash projection, even
  when torch is installed. It never executes the pinned BGE artifact.
"""

import os
import time

from ivik.runner import neural_config
from ivik.runner.neural_config import NeuralConfigError

#: The two arms the Weaver profile appends (005G.2 retrieval/acquisition).
WEAVER_ARMS = ("raw-bge", "connected-local-llm")

#: The one message printed when a Weaver prerequisite is missing.
UNAVAILABLE = "weaver profile unavailable"
#: Bound on a single local-model request (the specification allows at most 300 s).
REQUEST_TIMEOUT = 300
#: 005G.2 greedy reader settings.
READ_MAX_TOKENS = 256


def preflight(environ=None):
    """Verify Weaver prerequisites; raise ``NeuralConfigError`` otherwise.

    Returns the pinned model identities (BGE artifact plus served local
    model), which are also what the frozen config records.
    """
    try:
        return neural_config.model_identities("weaver", environ)
    except NeuralConfigError:
        raise


class _WeaverClient:
    """The 005G.2 local client shape, bounded to ``REQUEST_TIMEOUT``.

    Reuses :class:`ivik.acquisition.clients.LocalClient` wire format and
    reply shape, but never waits longer than 300 seconds for one request.
    """

    backend = "local"

    def __init__(self, url, model):
        self.url = url
        self.model = model

    def request(self, role, system, user, schema, max_tokens):
        """The canonical request (also the cache-key material)."""
        return {"backend": self.backend, "model": self.model, "role": role,
                "system": system, "user": user, "schema": schema,
                "max_tokens": max_tokens, "temperature": 0, "seed": 0}

    def call(self, request):
        from ivik.acquisition.clients import LocalClient
        return LocalClient(self.url, self.model, timeout=REQUEST_TIMEOUT).call(request)


class Mediator:
    """Trusted loopback-only mediation of every local-model call.

    One instance per run, shared by both Weaver arms and all worlds, so the
    reader is common and exact replies are cached once.
    """

    ROLES = ("extract", "read")

    def __init__(self, environ=None):
        environ = os.environ if environ is None else environ
        from ivik.llm.http_provider import loopback
        url = environ.get("IVIK_LOCAL_LLM_URL")
        if not url or not loopback(url):
            raise NeuralConfigError(UNAVAILABLE)
        identities = preflight(environ)
        model = (environ.get("IVIK_LOCAL_LLM_MODEL")
                 or (identities.get("local_llm") or {}).get("model_file")
                 or "local")
        from ivik.acquisition.clients import ReplyCache
        self.url = url
        self.model = model
        self.identities = identities
        self.cache = ReplyCache(neural_config.replies_dir(environ))
        self.client = _WeaverClient(url, model)
        self.stats = {role: self._new_stats() for role in self.ROLES}

    @staticmethod
    def _new_stats():
        return {"calls_live": 0, "calls_cached": 0, "calls_failed": 0,
                "input_tokens": 0, "output_tokens": 0, "latency_ms": 0.0,
                "cost_usd": 0.0, "wall_ms": 0.0,
                "cached_original_latency_ms": 0.0,
                "replayed_input_tokens": 0, "replayed_output_tokens": 0}

    def __call__(self, request):
        """Worker bridge entry point: one cached, bounded local-model call."""
        role = request.get("role") if request.get("role") in self.stats else "read"
        from ivik.acquisition import AcquisitionError
        from ivik.acquisition.clients import cached_call
        stats = self.stats[role]
        began = time.perf_counter()
        try:
            reply, cached = cached_call(self.cache, role, self.client, request)
        except (AcquisitionError, OSError):
            stats["calls_failed"] += 1
            return {"outcome": "unreachable", "text": None, "cost_usd": 0.0,
                    "model": self.model}
        stats["calls_cached" if cached else "calls_live"] += 1
        stats["wall_ms"] += (time.perf_counter() - began) * 1000
        stats["cached_original_latency_ms" if cached else "latency_ms"] += float(reply.get("latency_ms") or 0.0)
        stats["replayed_input_tokens" if cached else "input_tokens"] += reply.get("input_tokens") or 0
        stats["replayed_output_tokens" if cached else "output_tokens"] += reply.get("output_tokens") or 0
        if not cached:
            stats["cost_usd"] += float(reply.get("cost_usd") or 0.0)
        return reply

    def entries(self):
        """Number of cached request/reply entries retained on disk."""
        total = 0
        for _root, _dirs, files in os.walk(self.cache.root):
            total += sum(1 for name in files if name.endswith(".json"))
        return total

    def costs(self):
        """Per-role call, token and latency accounting (zero paid cost)."""
        return {role: dict(self.stats[role]) for role in self.ROLES}
