"""006.6 knowledge engine: Qwen3 on CUDA, with text, prefix-cache and
modular per-document KV delivery through one prompt layout.

The layout comes from ``screen.Layout``:

    [header][doc 1]...[doc n][question + generation prompt]

Every arm feeds the frozen backbone the same token ids at the same
positions. Arms differ only in how the knowledge part's KV is produced:

- ``text``: one full prefill, with nothing cached;
- ``prefix``: the KV of ``header + docs`` encoded in one pass, keyed by
  the exact bundle. It is reusable only for an identical bundle.
- ``modular``: the header is encoded once. Each document is encoded once,
  alone, after the header (positions H..). Its keys are re-rotated to
  the document's offset in the bundle and concatenated. Documents never
  attend to each other. Any subset in any order reuses the same
  per-document artifacts.

Learned interfaces (``interfaces.py``) plug in at the per-document
encoding and assembly steps. The backbone's weights are never modified;
``parameter_digest`` is checked by every run.
"""

import hashlib
import os
import sys
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, DynamicCache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from screen import SYSTEM, Layout, answer  # noqa: E402,F401


def rotate_half(x):
    half = x.shape[-1] // 2
    return torch.cat((-x[..., half:], x[..., :half]), dim=-1)


class Engine:
    def __init__(self, model_dir, device="cuda"):
        self.model_dir = model_dir
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_dir, dtype=torch.bfloat16, device_map=device)
        self.model.eval()
        for p in self.model.parameters():
            p.requires_grad_(False)
        self.device = torch.device(device)
        self.layout = Layout(self.tok)
        self.inv_freq = self.model.model.rotary_emb.inv_freq.float().to(
            self.device)
        self.n_layers = self.model.config.num_hidden_layers
        self._header = None

    # -- integrity -------------------------------------------------------
    def parameter_digest(self):
        h = hashlib.sha256()
        for name, p in sorted(self.model.state_dict().items()):
            h.update(name.encode())
            h.update(p.detach().contiguous().view(torch.uint8).cpu()
                     .numpy().tobytes())
        return h.hexdigest()

    # -- token layout ----------------------------------------------------
    def bundle_ids(self, docs):
        ids = list(self.layout.header_ids)
        spans = []
        for d in docs:
            d_ids = self.layout.doc_ids(d)
            spans.append((len(ids), len(d_ids)))
            ids += d_ids
        return ids, spans

    # -- KV primitives ---------------------------------------------------
    @torch.no_grad()
    def encode(self, ids, start=0, past=None, embeds=None):
        """Per-layer ``(k, v)`` of the new tokens at positions start.."""
        n = len(ids) if embeds is None else embeds.shape[1]
        cache = self.cache(past)
        pos = torch.arange(start, start + n, device=self.device)[None]
        # The base model only: the KV is all that is kept, so no logits.
        if embeds is None:
            self.model.model(input_ids=torch.tensor([ids],
                                                    device=self.device),
                             position_ids=pos, past_key_values=cache,
                             use_cache=True)
        else:
            self.model.model(inputs_embeds=embeds, position_ids=pos,
                             past_key_values=cache, use_cache=True)
        return [(layer.keys[:, :, -n:], layer.values[:, :, -n:])
                for layer in cache.layers]

    def cache(self, past):
        """A fresh cache holding ``past``. ``DynamicCache`` copies the
        tensors on construction (``torch.cat``) and never mutates them,
        so stored artifacts stay intact without an extra clone."""
        if not past:
            return DynamicCache(config=self.model.config)
        return DynamicCache(ddp_cache_data=[(k, v) for k, v in past])

    def rotate(self, k, delta):
        """Re-rotate post-RoPE keys by ``delta`` positions (fp32 math)."""
        if delta == 0:
            return k
        freqs = float(delta) * self.inv_freq
        emb = torch.cat((freqs, freqs), dim=-1)
        kf = k.float()
        return (kf * emb.cos() + rotate_half(kf) * emb.sin()).to(k.dtype)

    @staticmethod
    def concat(parts):
        return [(torch.cat([p[i][0] for p in parts], dim=2),
                 torch.cat([p[i][1] for p in parts], dim=2))
                for i in range(len(parts[0]))]

    @staticmethod
    def nbytes(kv):
        return sum(k.numel() * k.element_size() + v.numel() *
                   v.element_size() for k, v in kv)

    # -- artifacts -------------------------------------------------------
    def header_kv(self):
        if self._header is None:
            self._header = self.encode(self.layout.header_ids)
        return self._header

    def compile_prefix(self, docs):
        ids, _ = self.bundle_ids(docs)
        return self.encode(ids)

    def compile_doc(self, doc):
        """One document's KV, encoded alone after the header at H.."""
        H = len(self.layout.header_ids)
        return self.encode(self.layout.doc_ids(doc), start=H,
                           past=self.header_kv())

    def assemble(self, doc_kvs):
        """Header KV plus per-document KVs re-rotated to bundle offsets."""
        H = len(self.layout.header_ids)
        return self.assemble_at([(kv, H) for kv in doc_kvs])

    def assemble_at(self, artifacts):
        """Header KV plus ``(kv, start)`` artifacts, each re-rotated from
        its encoded position ``start`` to its offset in the bundle.

        Batched: one rotation per layer over all artifacts, with a
        per-position delta. The fp32 math per element is the same as
        ``rotate`` (``delta * inv_freq``, cos/sin, then bf16), so the
        result equals per-artifact rotation and concatenation.
        """
        H = len(self.layout.header_ids)
        header = self.header_kv()
        if not artifacts:
            return header
        deltas, offset = [], H
        for kv, start in artifacts:
            n = kv[0][0].shape[2]
            deltas.append(torch.full((n,), float(offset - start)))
            offset += n
        delta = torch.cat(deltas).to(self.device)
        freqs = delta[:, None] * self.inv_freq[None, :]
        emb = torch.cat((freqs, freqs), dim=-1)
        cos, sin = emb.cos(), emb.sin()
        out = []
        for i, (hk, hv) in enumerate(header):
            k = torch.cat([kv[i][0] for kv, _ in artifacts], dim=2)
            v = torch.cat([kv[i][1] for kv, _ in artifacts], dim=2)
            kf = k.float()
            k = (kf * cos + rotate_half(kf) * sin).to(k.dtype)
            out.append((torch.cat([hk, k], dim=2), torch.cat([hv, v], dim=2)))
        return out

    # -- generation ------------------------------------------------------
    @torch.no_grad()
    def generate(self, ids, past=None, max_new=768):
        """Greedy reply to ``ids``; ``past`` covers a prefix of ``ids``.

        Returns ``(text, ttft_s, total_s, new_tokens)``.
        """
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        cache = self.cache(past)
        P = cache.get_seq_length()
        x = torch.tensor([ids[P:]], device=self.device)
        pos = torch.arange(P, len(ids), device=self.device)[None]
        out = self.model(input_ids=x, position_ids=pos,
                         past_key_values=cache, use_cache=True)
        token = int(out.logits[0, -1].argmax())
        torch.cuda.synchronize()
        ttft = time.perf_counter() - t0
        new = [token]
        eos = set(self.model.generation_config.eos_token_id
                  if isinstance(self.model.generation_config.eos_token_id,
                                list)
                  else [self.model.generation_config.eos_token_id])
        p = len(ids)
        while token not in eos and len(new) < max_new:
            out = self.model(input_ids=torch.tensor([[token]],
                                                    device=self.device),
                             position_ids=torch.tensor([[p]],
                                                       device=self.device),
                             past_key_values=cache, use_cache=True)
            token = int(out.logits[0, -1].argmax())
            new.append(token)
            p += 1
        torch.cuda.synchronize()
        total = time.perf_counter() - t0
        return (self.tok.decode(new, skip_special_tokens=True), ttft, total,
                len(new))
