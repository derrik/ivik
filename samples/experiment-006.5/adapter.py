"""006.5: a small learned interface on the 006.4 neural states.

The backbone and the 006.4 worker are unchanged and imported as they are.
For each injected layer, this module adds three things:

* **Key adapter.** A low-rank residual map of the document keys, applied in
  the pre-RoPE frame and rotated to the key's final position:
  ``k' = R(o+p)(raw + B_k A_k raw) = R(o)k + R(o+p) B_k A_k raw``, where
  ``raw = R(-p) k``.
* **Value adapter.** A low-rank residual map of the document values:
  ``v' = v + B_v A_v v``.
* **Knowledge logit bias.** One scalar per layer, added to the attention
  logits of every knowledge key. It is a gate on how much the live tokens
  attend to the knowledge.

``B`` matrices and the bias start at zero, so an untrained adapter is
**bit-identical** to the 006.4 neural method. The keys and values span all
KV heads (2 × 64 = 128 dims), and the rank is 16. At 8 layers that is
8 × (2 × 2 × 128 × 16 + 1) = 65,544 parameters.
"""

import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "experiment-006.4"))

import torch  # noqa: E402
from transformers import AttentionInterface  # noqa: E402
from transformers.models.qwen2.modeling_qwen2 import (  # noqa: E402
    apply_rotary_pos_emb, repeat_kv)

import weaver_worker as ww  # noqa: E402

#: Per-layer knowledge logit bias, installed for one call (layer -> tensor).
BIAS = {}


def adapted_attention(module, query, key, value, attention_mask, scaling,
                      dropout=0.0, **kwargs):
    """006.4's attention path plus an optional knowledge logit bias.

    With no bias installed this computes exactly what
    ``ww.ivik_attention`` computes; it is the same code with one addition.
    """
    layer = module.layer_idx
    if ww._STATE.capture is not None:
        ww._STATE.capture[layer] = (key.detach().clone(),
                                    value.detach().clone())
    q_len, k_len = query.shape[2], key.shape[2]
    own_mask = torch.full((q_len, k_len), float("-inf"), dtype=query.dtype,
                          device=query.device).triu(k_len - q_len + 1)
    knowledge = (ww._STATE.knowledge or {}).get(layer)
    if knowledge is not None:
        k_keys, k_values = knowledge
        key = torch.cat([k_keys, key], dim=2)
        value = torch.cat([k_values, value], dim=2)
        visible = torch.zeros((q_len, k_keys.shape[2]), dtype=query.dtype,
                              device=query.device)
        bias = BIAS.get(layer)
        if bias is not None:
            visible = visible + bias
        own_mask = torch.cat([visible, own_mask], dim=1)
    key = repeat_kv(key, module.num_key_value_groups)
    value = repeat_kv(value, module.num_key_value_groups)
    weights = torch.matmul(query, key.transpose(2, 3)) * scaling + own_mask
    weights = torch.softmax(weights, dim=-1, dtype=torch.float32).to(
        query.dtype)
    output = torch.matmul(weights, value).transpose(1, 2).contiguous()
    return output, None


def install(engine):
    """Route the engine's attention through ``adapted_attention``."""
    AttentionInterface.register("ivik_kv", adapted_attention)
    return engine


class Adapter(torch.nn.Module):
    def __init__(self, layers, rank=16, width=128):
        super().__init__()
        self.layers = list(layers)
        self.rank = rank
        self.width = width
        n = len(self.layers)
        self.key_down = torch.nn.Parameter(torch.randn(n, width, rank)
                                           / width ** 0.5)
        self.key_up = torch.nn.Parameter(torch.zeros(n, rank, width))
        self.value_down = torch.nn.Parameter(torch.randn(n, width, rank)
                                             / width ** 0.5)
        self.value_up = torch.nn.Parameter(torch.zeros(n, rank, width))
        self.bias = torch.nn.Parameter(torch.zeros(n))

    def parameter_count(self):
        return sum(p.numel() for p in self.parameters())

    def sha256(self):
        digest = hashlib.sha256()
        digest.update(repr(("adapter", self.layers, self.rank,
                            self.width)).encode())
        for name, tensor in sorted(self.state_dict().items()):
            digest.update(name.encode())
            digest.update(tensor.detach().contiguous().numpy().tobytes())
        return digest.hexdigest()

    def save(self, path):
        torch.save({"layers": self.layers, "rank": self.rank,
                    "width": self.width, "state": self.state_dict()}, path)

    @classmethod
    def load(cls, path):
        blob = torch.load(path, weights_only=True)
        adapter = cls(blob["layers"], blob["rank"], blob["width"])
        adapter.load_state_dict(blob["state"])
        return adapter

    def to_bytes(self):
        buffer = io.BytesIO()
        torch.save(self.state_dict(), buffer)
        return buffer.getvalue()


def _rotate_positions(engine, keys, positions):
    """Rotate keys (1, h, L, d) by per-token ``positions`` (list of L)."""
    index = torch.tensor([positions], dtype=torch.long)
    cos, sin = engine.model.model.rotary_emb(keys, index)
    rotated, _ = apply_rotary_pos_emb(keys, keys, cos, sin)
    return rotated


def _low_rank(x, down, up):
    """x (1, h, L, d) -> the residual (1, h, L, d) through h*d dims."""
    _, heads, length, dim = x.shape
    flat = x.permute(0, 2, 1, 3).reshape(length, heads * dim)
    delta = flat @ down @ up
    return delta.reshape(1, length, heads, dim).permute(0, 2, 1, 3)


def assemble(engine, adapter, states, layers):
    """Knowledge dict and bias dict for documents in delivery order.

    ``states`` is a list of per-document captures (``engine.capture``
    output: one (keys, values) per layer, post-RoPE at 0..L-1). With
    ``adapter=None`` the result equals ``ww.Worker.knowledge`` for the
    neural method.
    """
    knowledge, bias = {}, {}
    offsets, total = [], 0
    for state in states:
        offsets.append(total)
        total += state[layers[0]][0].shape[2]
    for index in layers:
        keys, values = [], []
        slot = None if adapter is None else adapter.layers.index(index)
        for state, offset in zip(states, offsets):
            k, v = state[index]
            moved = engine.rotate(k, offset)
            if slot is not None:
                length = k.shape[2]
                raw = _rotate_positions(engine, k, [-p for p in range(length)])
                delta = _low_rank(raw, adapter.key_down[slot],
                                  adapter.key_up[slot])
                moved = moved + _rotate_positions(
                    engine, delta, [offset + p for p in range(length)])
                v = v + _low_rank(v, adapter.value_down[slot],
                                  adapter.value_up[slot])
            keys.append(moved)
            values.append(v)
        knowledge[index] = (torch.cat(keys, dim=2), torch.cat(values, dim=2))
        if slot is not None:
            bias[index] = adapter.bias[slot]
    return knowledge, bias, total
