"""006.6 learned knowledge interfaces: a LoRA *compiler* for a frozen reader.

The backbone is used twice:
- as a **reader**, which answers questions: unmodified, every LoRA
  disabled;
- as a **compiler**, which encodes one document into KV artifacts: the
  same weights plus rank-r LoRA deltas on q/k/v/o, enabled only during
  compilation.

The LoRA deltas are forward hooks held in a separate module, so the
backbone's ``state_dict`` and parameter digest are untouched.

Kinds:
- ``modular``: the document is compiled alone after the shared header,
  and the KV of all its tokens is kept. Assembly is re-rotation and
  concatenation, as in ``Engine.assemble``.
- ``compressed``: *m* learned memory embeddings are appended after the
  document, and only their KV is kept, giving *m* slots per document.
  Assembly places each document's slots consecutively after the header.

A kind with ``rank=0`` has no LoRA. Compressed with rank 0 is pure
memory-token tuning.
"""

import hashlib
import io
import json

import torch
from torch import nn

TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj")


class LoRA(nn.Module):
    def __init__(self, model, rank, alpha=None):
        super().__init__()
        self.rank = rank
        self.scale = (alpha or 2 * rank) / max(rank, 1)
        self.enabled = False
        self.down = nn.ParameterDict()
        self.up = nn.ParameterDict()
        self.handles = []
        if rank == 0:
            return
        for name, module in model.named_modules():
            leaf = name.rsplit(".", 1)[-1]
            if leaf not in TARGETS or not isinstance(module, nn.Linear):
                continue
            key = name.replace(".", "_")
            dev = module.weight.device
            self.down[key] = nn.Parameter(torch.randn(
                rank, module.in_features, device=dev) / module.in_features
                ** 0.5)
            self.up[key] = nn.Parameter(torch.zeros(
                module.out_features, rank, device=dev))
            self.handles.append(module.register_forward_hook(
                self._hook(key)))

    def _hook(self, key):
        def hook(module, inputs, output):
            if not self.enabled:
                return output
            x = inputs[0]
            delta = (x.float() @ self.down[key].t()) @ self.up[key].t()
            return output + (self.scale * delta).to(output.dtype)
        return hook

    def remove(self):
        for h in self.handles:
            h.remove()


class Compiler(nn.Module):
    def __init__(self, engine, kind, rank=16, slots=8):
        super().__init__()
        assert kind in ("modular", "compressed")
        self.e = engine
        self.kind = kind
        self.rank = rank
        self.slots = slots if kind == "compressed" else 0
        self.lora = LoRA(engine.model, rank)
        hidden = engine.model.config.hidden_size
        if self.slots:
            emb = engine.model.get_input_embeddings().weight
            # Initialise memory tokens from real token embeddings
            # (a fixed, seeded draw) at the embedding scale.
            g = torch.Generator().manual_seed(0)
            idx = torch.randint(0, emb.shape[0], (self.slots,), generator=g)
            self.memory = nn.Parameter(emb[idx.to(emb.device)].detach()
                                       .float().clone())
        else:
            self.register_parameter("memory", None)
        self.hidden = hidden

    # -- compilation -----------------------------------------------------
    def compile_doc(self, doc, grad=False):
        """``(kv, start)``: the document's artifact and encoded position."""
        e = self.e
        H = len(e.layout.header_ids)
        ids = e.layout.doc_ids(doc)
        # The shared header KV is built lazily and cached on the engine.
        # Build it here, before the LoRA is switched on, so it is always
        # the frozen backbone's header (006.6 deviation 1: before this
        # line, a process whose first header use was a learned compile
        # cached a header carrying that compiler's LoRA deltas).
        with torch.no_grad():
            e.header_kv()
        ctx = torch.enable_grad() if grad else torch.no_grad()
        with ctx:
            self.lora.enabled = True
            try:
                if self.slots:
                    emb = e.model.get_input_embeddings()(
                        torch.tensor([ids], device=e.device))
                    mem = self.memory.to(emb.dtype)[None]
                    x = torch.cat([emb, mem], dim=1)
                    kv = self._encode(x, H)
                    kv = [(k[:, :, -self.slots:], v[:, :, -self.slots:])
                          for k, v in kv]
                    return kv, H + len(ids)
                x = e.model.get_input_embeddings()(
                    torch.tensor([ids], device=e.device))
                return self._encode(x, H), H
            finally:
                self.lora.enabled = False

    @torch.no_grad()
    def compile_docs(self, docs, batch=16):
        """006.7: batched ``compile_doc`` for the modular kind.

        Documents are sorted by length, right-padded and encoded
        together after the shared header. Causal attention means a real
        token never attends to padding, so each document still sees only
        the header and its own earlier tokens. The result may differ from
        ``compile_doc`` in the last bits (bf16 batch kernels); this is
        measured, not assumed (DEVLOG).
        """
        assert not self.slots, "batched compile is for the modular kind"
        e = self.e
        H = len(e.layout.header_ids)
        header = e.header_kv()          # clean: built before the LoRA is on
        ids = [e.layout.doc_ids(d) for d in docs]
        order = sorted(range(len(docs)), key=lambda i: len(ids[i]))
        pad = e.tok.pad_token_id if e.tok.pad_token_id is not None else 0
        out = [None] * len(docs)
        self.lora.enabled = True
        try:
            for s in range(0, len(order), batch):
                chunk = order[s:s + batch]
                L = max(len(ids[i]) for i in chunk)
                x = torch.full((len(chunk), L), pad, dtype=torch.long)
                for b, i in enumerate(chunk):
                    x[b, :len(ids[i])] = torch.tensor(ids[i])
                emb = e.model.get_input_embeddings()(x.to(e.device))
                past = [(k.expand(len(chunk), -1, -1, -1),
                         v.expand(len(chunk), -1, -1, -1))
                        for k, v in header]
                cache = e.cache(past)
                pos = torch.arange(H, H + L, device=e.device)[None].expand(
                    len(chunk), L)
                e.model.model(inputs_embeds=emb, position_ids=pos,
                              past_key_values=cache, use_cache=True)
                for b, i in enumerate(chunk):
                    n = len(ids[i])
                    out[i] = ([(layer.keys[b:b + 1, :, H:H + n].clone(),
                                layer.values[b:b + 1, :, H:H + n].clone())
                               for layer in cache.layers], H)
                del cache
        finally:
            self.lora.enabled = False
        return out

    def _encode(self, embeds, start):
        e = self.e
        cache = e.cache(e.header_kv())
        n = embeds.shape[1]
        pos = torch.arange(start, start + n, device=e.device)[None]
        e.model.model(inputs_embeds=embeds, position_ids=pos,
                      past_key_values=cache, use_cache=True)
        return [(layer.keys[:, :, -n:], layer.values[:, :, -n:])
                for layer in cache.layers]

    def assemble(self, artifacts):
        return self.e.assemble_at(artifacts)

    # -- persistence -----------------------------------------------------
    def trainable(self):
        params = list(self.lora.parameters())
        if self.memory is not None:
            params.append(self.memory)
        return params

    def parameter_count(self):
        return sum(p.numel() for p in self.trainable())

    def state(self):
        out = {"kind": self.kind, "rank": self.rank, "slots": self.slots,
               "lora": {k: v.detach().cpu() for k, v in
                        self.lora.state_dict().items()}}
        if self.memory is not None:
            out["memory"] = self.memory.detach().cpu()
        return out

    def sha256(self):
        h = hashlib.sha256()
        s = self.state()
        h.update(json.dumps({k: s[k] for k in ("kind", "rank", "slots")},
                            sort_keys=True).encode())
        for k in sorted(s["lora"]):
            h.update(k.encode())
            h.update(s["lora"][k].float().numpy().tobytes())
        if "memory" in s:
            h.update(s["memory"].float().numpy().tobytes())
        return h.hexdigest()

    def save(self, path):
        buf = io.BytesIO()
        torch.save(self.state(), buf)
        with open(path, "wb") as handle:
            handle.write(buf.getvalue())

    def identity(self):
        return {"kind": self.kind, "rank": self.rank, "slots": self.slots,
                "parameters": self.parameter_count(),
                "sha256": self.sha256()}


class Interface:
    """Adapter between a ``Compiler`` and ``evaluate.World``."""

    def __init__(self, compiler, path=None):
        self.c = compiler
        self.path = path

    def compile_doc(self, doc):
        return self.c.compile_doc(doc)

    def assemble(self, artifacts):
        return self.c.assemble(artifacts)

    def identity(self):
        out = self.c.identity()
        if self.path:
            with open(self.path, "rb") as handle:
                out["file_sha256"] = hashlib.sha256(handle.read()).hexdigest()
            out["path"] = self.path
        return out


def load(engine, kind, path):
    """``kind`` is modular|compressed; ``path`` a saved state or 'untrained'
    (optionally 'untrained@slots')."""
    if path.startswith("untrained"):
        slots = int(path.split("@")[1]) if "@" in path else 8
        return Interface(Compiler(engine, kind, rank=0, slots=slots))
    state = torch.load(path, map_location="cpu")
    c = Compiler(engine, state["kind"], rank=state["rank"],
                 slots=state["slots"])
    c.lora.load_state_dict({k: v.to(engine.device) for k, v in
                            state["lora"].items()})
    if state.get("memory") is not None:
        c.memory.data.copy_(state["memory"].to(engine.device))
    return Interface(c, path)
