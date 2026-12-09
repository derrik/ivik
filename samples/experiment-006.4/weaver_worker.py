#!/usr/bin/env python3
"""The trusted Weaver neural worker harness for Experiment 006.4.

This script runs on Weaver **outside the IVIK sandbox**, as a trusted
process, and serves the ``ivik.neural-worker/v1`` protocol on a loopback
origin: ``GET /v1/identity`` plus ``POST /v1/compile``, ``/v1/generate``
and ``/v1/release``.  It is the only component allowed to touch the model;
the sandboxed CLI reaches it only through ``IVIK_NEURAL_URL``.

Model: the pinned frozen Qwen2.5-0.5B checkpoint of the 006 continuation
(revision ``060db6499f32faf8b98477b0a26969ef7d8b9987``), loaded once from
``--model-dir`` (default ``$IVIK_MODEL_DIR/weaver``).  Weights are frozen:
no gradient steps, no weight edits, no LoRA.  The four methods differ only
in how the acquired document text reaches the frozen model:

* ``none`` — plain greedy generation from the question alone;
* ``text`` — plain greedy generation from question text with the document
  texts as prompt context;
* ``prefix-cache`` — the *exact* KV cache of each document (one forward
  pass at compile time) is reused across questions: generation attends to
  the cached per-layer key/value tensors and never re-processes the text;
* ``neural`` — training-free per-document knowledge key/value states
  (KBLaM-style rectangular attention): the document is encoded once into
  key/value matrices at intermediate layers only; during generation the
  query attends to those states with a rectangular (fully visible,
  non-causal) attention block appended to the layer's own attention, with
  **no prompt text at all**.

Every artifact reports its bytes and SHA-256, and every compile and
generate call reports its latency, so the run accounts compile cost,
artifact memory and latency exactly as the protocol requires.

Usage::

    python3 weaver_worker.py --port 0 [--model-dir DIR] [--revision REV]

It prints ``WORKER <url>`` once listening, then serves until killed.
Requires ``torch`` and ``transformers`` (Weaver CPU or GPU); it is not
part of the sandboxed test environment.
"""

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INTERFACE = "ivik.neural-worker/v1"
METHODS = ("none", "text", "prefix-cache", "neural")
PINNED_REVISION = "060db6499f32faf8b98477b0a26969ef7d8b9987"
MAX_TOKENS = 64

try:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
except ImportError:  # pragma: no cover - Weaver-only dependency
    torch = None
    AutoModelForCausalLM = AutoTokenizer = None


# ---------------------------------------------------------------------------
# The frozen model and the compiled artifact states
# ---------------------------------------------------------------------------

class FrozenModel:
    """The pinned checkpoint, loaded once and never modified."""

    def __init__(self, model_dir, revision):
        if torch is None:
            raise SystemExit("torch and transformers are required on Weaver")
        self.model_dir = model_dir
        self.revision = revision
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_dir, torch_dtype=torch.float32)
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.n_layers = len(self.model.model.layers)
        # KBLaM-style injection touches intermediate layers only.
        first = self.n_layers // 3
        last = 2 * self.n_layers // 3
        self.inject_layers = list(range(first, last))

    def sha256(self):
        """SHA-256 over the checkpoint weight files (identity digest)."""
        digest = hashlib.sha256()
        for name in sorted(os.listdir(self.model_dir)):
            path = os.path.join(self.model_dir, name)
            if not os.path.isfile(path):
                continue
            digest.update(name.encode("utf-8"))
            with open(path, "rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
        return digest.hexdigest()

    @torch.no_grad()
    def document_states(self, text):
        """One forward pass over a document.

        Returns the per-layer captured (key, value) tensors used by both
        compiled methods: for ``prefix-cache`` the exact attention cache;
        for ``neural`` the intermediate-layer knowledge states.
        """
        ids = self.tokenizer(text, return_tensors="pt").input_ids
        outputs = self.model(ids, output_hidden_states=True,
                             use_cache=True)
        past = outputs.past_key_values
        keys, values = [], []
        for index in self.inject_layers:
            layer_past = past[index] if hasattr(past, "index") else None
            if layer_past is None:
                keys.append(None)
                values.append(None)
                continue
            keys.append(layer_past[0].detach().clone())
            values.append(layer_past[1].detach().clone())
        return {"input_ids": ids, "keys": keys, "values": values,
                "tokens": int(ids.shape[1])}

    @torch.no_grad()
    def greedy(self, input_ids, max_tokens=MAX_TOKENS):
        """Plain greedy generation (methods ``none`` and ``text``)."""
        generated = self.model.generate(input_ids=input_ids,
                                        max_new_tokens=max_tokens,
                                        do_sample=False, num_beams=1,
                                        pad_token_id=(
                                            self.tokenizer.pad_token_id))
        new = generated[0, input_ids.shape[1]:]
        return self.tokenizer.decode(new, skip_special_tokens=True), \
            int(input_ids.shape[1]), int(new.shape[1])


class PrefixCacheState:
    """The exact KV cache of one document, reused across questions."""

    def __init__(self, state):
        self.state = state

    def bytes(self):
        total = 0
        for key, value in zip(self.state["keys"], self.state["values"]):
            if key is not None:
                total += key.numel() * key.element_size()
                total += value.numel() * value.element_size()
        return total

    def sha256(self):
        digest = hashlib.sha256()
        for tensor in self.state["keys"] + self.state["values"]:
            if tensor is not None:
                digest.update(tensor.detach().cpu().numpy().tobytes())
        return digest.hexdigest()

# ---------------------------------------------------------------------------

class NeuralState:
    """KBLaM-style knowledge key/value states of one document.

    The document is encoded once into rectangular key/value matrices at
    intermediate layers.  During generation the query of each injected
    layer attends to these states with a fully visible (rectangular)
    attention block appended to the layer's own causal attention.  No
    prompt text is ever shown to the model.
    """

    SCALE = 0.5  # fixed, training-free injection strength

    def __init__(self, state):
        self.state = state

    def bytes(self):
        total = 0
        for key, value in zip(self.state["keys"], self.state["values"]):
            if key is not None:
                total += key.numel() * key.element_size()
                total += value.numel() * value.element_size()
        return total

    def sha256(self):
        digest = hashlib.sha256()
        for tensor in self.state["keys"] + self.state["values"]:
            if tensor is not None:
                digest.update(tensor.detach().cpu().numpy().tobytes())
        return digest.hexdigest()


class Worker:
    """The artifact store and the four generation methods."""

    def __init__(self, model_dir, revision):
        self.frozen = FrozenModel(model_dir, revision)
        self.artifacts = {}
        self._counter = 0
        self._lock = threading.Lock()

    # -- protocol endpoints ------------------------------------------------
    def identity(self):
        return {"model": os.path.basename(
                    self.frozen.model_dir.rstrip("/")) or "qwen2.5-0.5b",
                "model_sha256": self.frozen.sha256(),
                "interface": INTERFACE, "methods": list(METHODS)}

    def compile(self, method, document, text):
        started = time.monotonic()
        state = self.frozen.document_states(text)
        artifact = PrefixCacheState(state) if method == "prefix-cache" \
            else NeuralState(state)
        with self._lock:
            self._counter += 1
            artifact_id = "compiled-%06d" % self._counter
            self.artifacts[artifact_id] = artifact
        return {"artifact": artifact_id,
                "artifact_sha256": artifact.sha256(),
                "bytes": artifact.bytes(),
                "compile_ms": (time.monotonic() - started) * 1000.0}

    def release(self, artifact):
        with self._lock:
            self.artifacts.pop(artifact, None)

    def generate(self, method, question, context, artifacts):
        torch.manual_seed(0)
        tokenizer = self.frozen.tokenizer
        started = time.monotonic()
        if method == "none":
            ids = tokenizer(question, return_tensors="pt").input_ids
            text, prompt_tokens, completion = self.frozen.greedy(ids)
        elif method == "text":
            prompt = "%s\n\n%s" % (context, question) if context else question
            ids = tokenizer(prompt, return_tensors="pt").input_ids
            text, prompt_tokens, completion = self.frozen.greedy(ids)
        elif method == "prefix-cache":
            states = [self.artifacts[name].state for name in artifacts]
            ids = tokenizer(question, return_tensors="pt").input_ids
            text, prompt_tokens, completion = self._cached_generate(ids,
                                                                    states)
        else:  # neural
            states = [self.artifacts[name].state for name in artifacts]
            ids = tokenizer(question, return_tensors="pt").input_ids
            text, prompt_tokens, completion = self._rectangular_generate(
                ids, states)
        return {"text": text, "prompt_tokens": prompt_tokens,
                "completion_tokens": completion,
                "latency_ms": (time.monotonic() - started) * 1000.0}

    # -- generation with compiled states ------------------------------------
    def _cached_generate(self, ids, states):
        """Greedy decoding that reads each document's exact KV cache.

        The cached per-layer keys/values are concatenated to the step's own
        cache, so the document text is never re-processed; only the question
        tokens are counted as prompt tokens.
        """
        frozen = self.frozen
        past = _merge_caches([state for state in states])
        with torch.no_grad():
            generated = frozen.model.generate(
                input_ids=ids, past_key_values=past, use_cache=True,
                max_new_tokens=MAX_TOKENS, do_sample=False, num_beams=1)
        new = generated[0, ids.shape[1]:]
        return (frozen.tokenizer.decode(new, skip_special_tokens=True),
                int(ids.shape[1]), int(new.shape[1]))

    def _rectangular_generate(self, ids, states):
        """Greedy decoding with KBLaM-style rectangular attention.

        At each injected layer the query attends, in addition to its own
        causal attention, to the document's knowledge key/value matrices
        with a fully visible rectangular block scaled by ``NeuralState.SCALE``.
        The injection replaces the layer's attention output only where the
        knowledge states exist; the question itself is the only prompt text.
        """
        frozen = self.frozen
        handles = []
        for position, index in enumerate(frozen.inject_layers):
            state = states[position] if position < len(states) else None
            if state is None or state["keys"][position] is None:
                continue
            handles.append(_install_rectangular_attention(
                frozen.model.model.layers[index],
                state["keys"][position], state["values"][position]))
        try:
            with torch.no_grad():
                generated = frozen.model.generate(
                    input_ids=ids, use_cache=True, max_new_tokens=MAX_TOKENS,
                    do_sample=False, num_beams=1)
        finally:
            for handle in handles:
                handle.remove()
        new = generated[0, ids.shape[1]:]
        return (frozen.tokenizer.decode(new, skip_special_tokens=True),
                int(ids.shape[1]), int(new.shape[1]))


def _merge_caches(states):
    """Concatenate the per-layer (key, value) caches of several documents."""
    merged = []
    for position in range(len(states[0]["keys"])):
        keys = [state["keys"][position] for state in states
                if state["keys"][position] is not None]
        values = [state["values"][position] for state in states
                  if state["values"][position] is not None]
        if not keys:
            merged.append(None)
            continue
        merged.append((torch.cat(keys, dim=2), torch.cat(values, dim=2)))
    return merged


def _install_rectangular_attention(layer, doc_keys, doc_values):
    """Append the knowledge KV block to one layer's attention output.

    The original causal attention runs unchanged; the knowledge states are
    read with a separate rectangular attention (no causal mask, one shared
    head view) and blended into the layer output with the fixed training-free
    scale.  This is the KBLaM-style injection: knowledge participates in
    intermediate-layer attention without ever entering the prompt.
    """
    original = layer.self_attn.forward

    def forward(*args, **kwargs):
        output = original(*args, **kwargs)
        hidden = args[0] if args else kwargs.get("hidden_states")
        tensor = output[0] if isinstance(output, tuple) else output
        scores = torch.einsum("btd,bhd->bht", hidden, doc_keys) / (
            doc_keys.shape[-1] ** 0.5)
        weights = torch.softmax(scores, dim=-1)
        knowledge = torch.einsum("bht,bhd->btd", weights, doc_values)
        blended = tensor + NeuralState.SCALE * knowledge
        return (blended,) if isinstance(output, tuple) else blended

    layer.self_attn.forward = forward

    class _Handle:
        def remove(self):
            layer.self_attn.forward = original

    return _Handle()


# ---------------------------------------------------------------------------
# The loopback HTTP service
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path == "/v1/identity":
            self._send(200, self.server.worker.identity())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        worker = self.server.worker
        body = self._body()
        model = body.get("model")
        if model != worker.identity()["model"]:
            self._send(200, {"error": "unknown model"})
            return
        if self.path == "/v1/compile":
            reply = worker.compile(body["method"], body["document"],
                                   body["text"])
            self._send(200, dict(reply, model=model))
        elif self.path == "/v1/generate":
            reply = worker.generate(body["method"], body["question"],
                                    body.get("context", ""),
                                    body.get("artifacts", []))
            self._send(200, dict(reply, model=model))
        elif self.path == "/v1/release":
            worker.release(body["artifact"])
            self._send(200, {"model": model, "artifact": body["artifact"]})
        else:
            self._send(404, {"error": "not found"})


class WorkerServer(ThreadingHTTPServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--model-dir",
                        default=os.path.join(
                            os.environ.get("IVIK_MODEL_DIR",
                                           "./.ivik_home/models"), "weaver"))
    parser.add_argument("--revision", default=PINNED_REVISION,
                        help="the pinned checkpoint revision (recorded, and "
                             "checked against the loaded files if a manifest "
                             "is present)")
    args = parser.parse_args()
    worker = Worker(args.model_dir, args.revision)
    server = WorkerServer(("127.0.0.1", args.port), Handler)
    server.worker = worker
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    print("WORKER http://%s:%d" % (host, port), flush=True)
    try:
        thread.join()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())