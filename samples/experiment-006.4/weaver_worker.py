#!/usr/bin/env python3
"""The trusted Weaver neural worker for Experiment 006.4 (revision 2).

Runs on Weaver **outside the IVIK sandbox** and serves
``ivik.neural-worker/v2`` on a loopback origin:

* ``GET  /v1/identity`` - model, file and parameter digests, template and
  configuration;
* ``GET  /v1/audit`` - parameter digest recomputed now, memory, live
  artifacts;
* ``POST /v1/compile`` - compile one artifact from an ordered list of
  documents;
* ``POST /v1/generate``;
* ``POST /v1/release``.

**Model.** The pinned frozen Qwen2.5-0.5B checkpoint of the 006
continuation (revision ``060db6499f32faf8b98477b0a26969ef7d8b9987``). The
worker refuses to start unless ``model.safetensors``, ``config.json`` and
``tokenizer.json`` match the archived SHA-256 digests. It runs float32 on
CPU. Parameters are frozen and digested at start-up, and ``/v1/audit``
recomputes the digest so that a run can prove the backbone unchanged.

**One attention path for every method.** The model is loaded with a
registered attention implementation (``ivik_kv``): eager attention with a
causal mask over the live tokens. When knowledge states are installed for
a layer, they are *prepended* to that layer's own keys and values and are
fully visible to every live query. The softmax is one joint softmax over
knowledge and live tokens (no separate normalization, no blending scale).
Keys carry RoPE. Grouped-query heads are expanded as in the stock model.

**Prompt layout, identical for all methods.**

    [knowledge: document chunks in delivery order] [scaffold] [question]

* A document chunk is ``text.rstrip("\\n") + "\\n\\n"``, tokenized on its
  own.
* The scaffold is a fixed worked example of an unrelated rule
  (``pack=demo``). It shows the answer format and carries no world
  knowledge.
* Generation stops after the ``Answer:`` line.

The methods differ only in how the knowledge reaches the model:

* ``none`` - no knowledge; live tokens start at position 0.
* ``text`` - knowledge token ids are processed together with the prompt,
  every question.
* ``prefix-cache`` - exact prefix caching. One artifact holds the KV cache
  of the *ordered delivery bundle* at **all** layers, from one forward pass
  over exactly the token ids the text method would process. Questions
  reuse it, and only the prompt is processed. Up to floating-point
  rounding it is the text method.
* ``neural`` - modular knowledge states, injected at intermediate layers.
  One artifact per document holds the per-layer KV of the document
  encoded **on its own** (positions 0..L-1; no attention to other
  documents or to the question).
  - At generation the delivered documents are concatenated in delivery
    order. Each document's keys are re-rotated by its offset (RoPE is a
    rotation, so R(p+o) = R(o)R(p)).
  - The states are installed only at the injection layers.
  - The prompt starts at position = total knowledge length.
  - No knowledge text enters the prompt, and layers outside the injection
    range see no knowledge.
  - ``--neural-layers all`` gives the all-layer modular control. With one
    document it equals ``prefix-cache`` exactly; the dev pilot checks this.

Usage::

    python3 weaver_worker.py --port 8090 --model-dir DIR [--neural-layers 8-15]
"""

import argparse
import hashlib
import json
import os
import platform
import re
import resource
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INTERFACE = "ivik.neural-worker/v2"
METHODS = ("none", "text", "prefix-cache", "neural")
PINNED_REVISION = "060db6499f32faf8b98477b0a26969ef7d8b9987"
MODEL_NAME = "qwen2.5-0.5b@060db6499f32"
#: Archived digests of the 006 continuation checkpoint
#: (samples/experiment-006/continuation/lm-poc/config.json).
PINNED_FILES = {
    "model.safetensors":
        "88c142557820ccad55bb59756bfcfcf891de9cc6202816bd346445188a0ed342",
    "config.json":
        "479dcf0c5286339e41ad3992cd08ae88a467c4187587936248e2b7c96283484b",
    "tokenizer.json":
        "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
}
MAX_NEW_TOKENS = 48
SCAFFOLD = ("RULE pack=demo: result = (input * 4) + 9\n\n"
            "Question: Apply the stated rule where pack=demo to input=12.\n"
            "Work: 12 * 4 = 48; 48 + 9 = 57\n"
            "Answer: 57\n\n")
QUESTION = "Question: {question}\nWork:"
_ANSWER_LINE = re.compile(r"Answer:[^\n]*\n")

try:
    import torch
    from transformers import (AttentionInterface, AutoModelForCausalLM,
                              AutoTokenizer, DynamicCache)
    from transformers.models.qwen2.modeling_qwen2 import (
        apply_rotary_pos_emb, repeat_kv)
except ImportError:  # pragma: no cover - Weaver-only dependency
    torch = None


# ---------------------------------------------------------------------------
# The single attention path
# ---------------------------------------------------------------------------

class _Injection(threading.local):
    """Per-call attention state: knowledge to prepend, or KV to capture."""

    def __init__(self):
        self.knowledge = None  # {layer: (keys, values)} post-RoPE
        self.capture = None    # {layer: (keys, values)} filled during a pass


_STATE = _Injection()


def ivik_attention(module, query, key, value, attention_mask, scaling,
                   dropout=0.0, **kwargs):
    """Eager attention; knowledge KV (if installed) joins one softmax."""
    layer = module.layer_idx
    if _STATE.capture is not None:
        # Compile pass: the live keys (post-RoPE) and values of every layer.
        _STATE.capture[layer] = (key.detach().clone(), value.detach().clone())
    q_len, k_len = query.shape[2], key.shape[2]
    own_mask = torch.full((q_len, k_len), float("-inf"), dtype=query.dtype,
                          device=query.device).triu(k_len - q_len + 1)
    knowledge = (_STATE.knowledge or {}).get(layer)
    if knowledge is not None:
        k_keys, k_values = knowledge
        key = torch.cat([k_keys, key], dim=2)
        value = torch.cat([k_values, value], dim=2)
        visible = torch.zeros((q_len, k_keys.shape[2]), dtype=query.dtype,
                              device=query.device)
        own_mask = torch.cat([visible, own_mask], dim=1)
    key = repeat_kv(key, module.num_key_value_groups)
    value = repeat_kv(value, module.num_key_value_groups)
    weights = torch.matmul(query, key.transpose(2, 3)) * scaling + own_mask
    weights = torch.softmax(weights, dim=-1, dtype=torch.float32).to(
        query.dtype)
    output = torch.matmul(weights, value).transpose(1, 2).contiguous()
    return output, None


# ---------------------------------------------------------------------------
# The frozen model
# ---------------------------------------------------------------------------

def _sha_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_layers(text, n_layers):
    if text == "all":
        return list(range(n_layers))
    first, last = (int(x) for x in text.split("-"))
    if not 0 <= first <= last < n_layers:
        raise SystemExit("--neural-layers out of range")
    return list(range(first, last + 1))


class Engine:
    """The pinned checkpoint, loaded once, never modified."""

    def __init__(self, model_dir, neural_layers="8-15", threads=8):
        if torch is None:
            raise SystemExit("torch and transformers are required on Weaver")
        files = {name: _sha_file(os.path.join(model_dir, name))
                 for name in PINNED_FILES}
        for name, sha in PINNED_FILES.items():
            if files[name] != sha:
                raise SystemExit("checkpoint file %s does not match the "
                                 "pinned digest" % name)
        torch.set_num_threads(threads)
        AttentionInterface.register("ivik_kv", ivik_attention)
        self.model_dir = model_dir
        self.files = files
        self.threads = threads
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_dir, dtype=torch.float32, attn_implementation="ivik_kv")
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.n_layers = self.model.config.num_hidden_layers
        self.neural_layers_text = neural_layers
        self.neural_layers = parse_layers(neural_layers, self.n_layers)
        self.parameter_sha256 = self.parameter_digest()
        self.scaffold_ids = self.ids(SCAFFOLD)

    def parameter_digest(self):
        digest = hashlib.sha256()
        for name, tensor in sorted(self.model.state_dict().items()):
            digest.update(name.encode("utf-8"))
            digest.update(tensor.detach().contiguous().cpu().numpy()
                          .tobytes())
        return digest.hexdigest()

    def ids(self, text):
        return self.tokenizer(text, add_special_tokens=False).input_ids

    def chunk_ids(self, text):
        return self.ids(text.rstrip("\n") + "\n\n")

    def prompt_ids(self, question):
        return self.scaffold_ids + self.ids(QUESTION.format(
            question=question))

    # -- knowledge states --------------------------------------------------
    @torch.no_grad()
    def capture(self, ids):
        """Per-layer post-RoPE keys and values of ``ids`` at 0..L-1."""
        _STATE.capture, _STATE.knowledge = {}, None
        try:
            tensor = torch.tensor([ids])
            self.model(input_ids=tensor,
                       position_ids=torch.arange(len(ids))[None],
                       use_cache=False)
            captured = _STATE.capture
        finally:
            _STATE.capture = None
        return [captured[i] for i in range(self.n_layers)]

    def rotate(self, keys, offset):
        """Move post-RoPE keys by ``offset`` positions (R(p+o)=R(o)R(p))."""
        if offset == 0:
            return keys
        positions = torch.full((1, keys.shape[2]), offset, dtype=torch.long)
        cos, sin = self.model.model.rotary_emb(keys, positions)
        rotated, _ = apply_rotary_pos_emb(keys, keys, cos, sin)
        return rotated

    # -- decoding ----------------------------------------------------------
    @torch.no_grad()
    def greedy(self, prompt, knowledge=None, start=0):
        """Greedy decoding of ``prompt`` ids at positions start..; returns
        (text, completion tokens)."""
        _STATE.knowledge = knowledge
        try:
            cache = DynamicCache()
            ids = torch.tensor([prompt])
            position = start
            generated = []
            text = ""
            for _ in range(MAX_NEW_TOKENS):
                positions = torch.arange(position, position + ids.shape[1])
                out = self.model(input_ids=ids, position_ids=positions[None],
                                 past_key_values=cache, use_cache=True)
                cache = out.past_key_values
                position += ids.shape[1]
                token = int(out.logits[0, -1].argmax())
                if token == self.tokenizer.eos_token_id:
                    break
                generated.append(token)
                text = self.tokenizer.decode(generated)
                if _ANSWER_LINE.search(text) or "\n\n" in text:
                    break
                ids = torch.tensor([[token]])
        finally:
            _STATE.knowledge = None
        return text, len(generated)


# ---------------------------------------------------------------------------
# Artifacts and the worker
# ---------------------------------------------------------------------------

class Artifact:
    def __init__(self, method, documents, ids, layers):
        self.method = method
        self.documents = documents
        self.ids = ids
        self.layers = layers  # [(keys, values)] for all layers

    def stored_layers(self, neural_layers):
        if self.method == "prefix-cache":
            return list(range(len(self.layers)))
        return neural_layers

    def tensors(self, neural_layers):
        for index in self.stored_layers(neural_layers):
            yield self.layers[index]

    def bytes(self, neural_layers):
        return sum(k.numel() * k.element_size() + v.numel() * v.element_size()
                   for k, v in self.tensors(neural_layers))

    def sha256(self, neural_layers):
        digest = hashlib.sha256()
        for k, v in self.tensors(neural_layers):
            digest.update(k.numpy().tobytes())
            digest.update(v.numpy().tobytes())
        return digest.hexdigest()


class Worker:
    def __init__(self, engine):
        self.engine = engine
        self.artifacts = {}
        self.counter = 0
        self.lock = threading.Lock()  # one model call at a time

    def identity(self):
        engine = self.engine
        import transformers
        return {
            "model": MODEL_NAME, "model_sha256": engine.files[
                "model.safetensors"],
            "files_sha256": engine.files, "revision": PINNED_REVISION,
            "interface": INTERFACE, "methods": list(METHODS),
            "parameter_sha256": engine.parameter_sha256,
            "neural_layers": engine.neural_layers,
            "neural_layers_spec": engine.neural_layers_text,
            "n_layers": engine.n_layers,
            "scaffold_sha256": hashlib.sha256(
                (SCAFFOLD + "|" + QUESTION).encode()).hexdigest(),
            "max_new_tokens": MAX_NEW_TOKENS, "dtype": "float32",
            "device": "cpu", "threads": engine.threads,
            "worker_sha256": _sha_file(os.path.abspath(__file__)),
            "torch": torch.__version__, "transformers":
                transformers.__version__, "python": platform.python_version()}

    def audit(self):
        with self.lock:
            live = sum(a.bytes(self.engine.neural_layers)
                       for a in self.artifacts.values())
            return {"model": MODEL_NAME,
                    "parameter_sha256": self.engine.parameter_digest(),
                    "parameter_sha256_at_start":
                        self.engine.parameter_sha256,
                    "live_artifacts": len(self.artifacts),
                    "live_artifact_bytes": live,
                    "peak_rss_bytes": resource.getrusage(
                        resource.RUSAGE_SELF).ru_maxrss * 1024}

    def compile(self, method, documents):
        if method not in ("prefix-cache", "neural"):
            raise ValueError("method does not compile")
        if method == "neural" and len(documents) != 1:
            raise ValueError("neural artifacts hold one document")
        engine = self.engine
        with self.lock:
            started = time.perf_counter()
            ids = []
            for item in documents:
                ids += engine.chunk_ids(item["text"])
            layers = engine.capture(ids)
            elapsed = (time.perf_counter() - started) * 1000.0
            artifact = Artifact(method, [d["document"] for d in documents],
                                ids, layers)
            self.counter += 1
            name = "compiled-%06d" % self.counter
            self.artifacts[name] = artifact
            return {"artifact": name,
                    "artifact_sha256": artifact.sha256(engine.neural_layers),
                    "bytes": artifact.bytes(engine.neural_layers),
                    "tokens": len(ids), "compile_ms": elapsed}

    def release(self, name):
        with self.lock:
            if self.artifacts.pop(name, None) is None:
                raise KeyError(name)

    def knowledge(self, method, names, layers=None):
        """(knowledge dict, total knowledge tokens) for compiled methods."""
        engine = self.engine
        artifacts = [self.artifacts[name] for name in names]
        if method == "prefix-cache":
            if len(artifacts) != 1:
                raise ValueError("prefix-cache uses one bundle artifact")
            bundle = artifacts[0]
            return ({i: bundle.layers[i] for i in range(engine.n_layers)},
                    len(bundle.ids))
        layers = engine.neural_layers if layers is None else layers
        offsets, total = [], 0
        for artifact in artifacts:
            offsets.append(total)
            total += len(artifact.ids)
        knowledge = {}
        for index in layers:
            keys = [engine.rotate(a.layers[index][0], o)
                    for a, o in zip(artifacts, offsets)]
            values = [a.layers[index][1] for a in artifacts]
            knowledge[index] = (torch.cat(keys, dim=2),
                                torch.cat(values, dim=2))
        return knowledge, total

    def generate(self, method, question, context_documents, names,
                 layers=None):
        engine = self.engine
        prompt = engine.prompt_ids(question)
        with self.lock:
            started = time.perf_counter()
            if method == "none":
                text, completion = engine.greedy(prompt)
                processed, external, ext_layers = len(prompt), 0, 0
            elif method == "text":
                ids = []
                for document in context_documents:
                    ids += engine.chunk_ids(document)
                text, completion = engine.greedy(ids + prompt)
                processed, external, ext_layers = len(ids) + len(prompt), 0, 0
            else:
                knowledge, total = self.knowledge(method, names, layers)
                text, completion = engine.greedy(prompt, knowledge,
                                                 start=total)
                processed, external = len(prompt), total
                ext_layers = len(knowledge)
            elapsed = (time.perf_counter() - started) * 1000.0
        return {"text": text, "prompt_tokens": processed,
                "completion_tokens": completion, "latency_ms": elapsed,
                "knowledge_tokens": external, "knowledge_layers": ext_layers}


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

    def do_GET(self):
        worker = self.server.worker
        if self.path == "/v1/identity":
            self._send(200, self.server.identity)
        elif self.path == "/v1/audit":
            self._send(200, worker.audit())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        worker = self.server.worker
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            self._send(400, {"error": "bad request"})
            return
        if body.get("model") != MODEL_NAME:
            self._send(200, {"error": "unknown model"})
            return
        try:
            if self.path == "/v1/compile":
                reply = worker.compile(body["method"], body["documents"])
            elif self.path == "/v1/generate":
                reply = worker.generate(body["method"], body["question"],
                                        body.get("context_documents", []),
                                        body.get("artifacts", []))
            elif self.path == "/v1/release":
                worker.release(body["artifact"])
                reply = {"artifact": body["artifact"]}
            else:
                self._send(404, {"error": "not found"})
                return
        except (KeyError, ValueError, TypeError) as exc:
            self._send(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
            return
        self._send(200, dict(reply, model=MODEL_NAME))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--neural-layers", default="8-15",
                        help="injection layers: 'all' or 'first-last' "
                             "(default 8-15, the middle third of 24)")
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    worker = Worker(Engine(args.model_dir, args.neural_layers, args.threads))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    server.worker = worker
    server.identity = worker.identity()
    host, port = server.server_address[:2]
    print("WORKER http://%s:%d" % (host, port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
