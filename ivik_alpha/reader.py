"""Local memory reader: Qwen3-4B-Instruct-2507 on CPU.

A CPU port of the Experiment 006.7 engine (``samples/experiment-006.7/
engine.py`` and ``screen.Layout``), keeping its prompt layout

    [header][memory 1]...[memory n][question + generation prompt]

so text delivery and (step 2) compiled neural delivery feed the frozen
reader the same token ids at the same positions. Changes from 006.7:
device fixed to CPU (CUDA calls removed), a memory-reader system prompt
instead of 006.7's integer-answer prompt (the step-0 spike found that
prompt unsuitable), a generation deadline, and token-level timing.

The reader is never trusted for epistemic status: its answers are
checked by the deterministic contract (``query.verify``).
"""

import contextlib
import hashlib
import os
import threading
import time

SYSTEM = ("You answer questions using the provided memory records. Use only "
          "what the records state. If they do not contain the answer, say "
          "that you do not know. Answer briefly, then end with a line "
          "'Sources: ' followed by the ids of the records you used.")
MARK = "⁣DOCS⁣"


def render_memory(m):
    """One memory as a reader document (fixed per memory version, so a
    compiled artifact never needs to change unless the memory does)."""
    bits = [m["kind"].replace("_", " ")]
    if m["modality"] != "asserted":
        bits.append(m["modality"])
    if m["basis"] == "inferred":
        bits.append("inferred")
    when = "recorded " + m["observed_at"][:10]
    again = m.get("last_observed_at") or ""
    if again[:10] > m["observed_at"][:10]:   # said again later (Alpha.1)
        when += ", restated " + again[:10]
    if m.get("valid_from"):
        when += ", valid from " + m["valid_from"][:10]
    if m.get("valid_to"):
        when += ", valid until " + m["valid_to"][:10]
    return "[%s] (%s; %s) %s" % (m["id"], ", ".join(bits), when, m["text"])


class Layout:
    def __init__(self, tok, system=SYSTEM):
        self.tok = tok
        msgs = [{"role": "system", "content": system},
                {"role": "user", "content": MARK + "QUESTION"}]
        rendered = tok.apply_chat_template(msgs, tokenize=False,
                                           add_generation_prompt=True,
                                           enable_thinking=False)
        head, rest = rendered.split(MARK)
        before, after = rest.split("QUESTION")
        assert before == ""
        self.header, self.tail = head, after
        self.header_ids = self.ids(head)

    def ids(self, text):
        return self.tok(text, add_special_tokens=False).input_ids

    def doc_ids(self, text):
        return self.ids("Document:\n" + text.rstrip("\n") + "\n\n")

    def question_ids(self, question, preamble=None):
        """The live part of the prompt, prefilled at query time: an
        optional preamble (for example the contract's assessment), then
        the question. Never part of a compiled artifact."""
        pre = preamble.rstrip("\n") + "\n\n" if preamble else ""
        return self.ids(pre + "Question: " + question + self.tail)


class Reader:
    def __init__(self, model_dir, threads=4, max_new=96):
        self.model_dir = model_dir
        self.threads = threads
        self.max_new = max_new
        self.state = "not_loaded"
        self.error = None
        self.load_seconds = None
        self.identity = {"model_dir": model_dir}
        # One model user at a time (generation, or the neural compiler,
        # whose LoRA hooks are live while it encodes). Queries announce
        # themselves in ``waiting`` so background compilation yields.
        self.lock = threading.RLock()
        self.waiting = 0
        self._wlock = threading.Lock()
        self.model = self.tok = self.layout = None

    def load(self):
        self.state = "loading"
        try:
            os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            torch.set_num_threads(self.threads)
            t0 = time.perf_counter()
            self.tok = AutoTokenizer.from_pretrained(self.model_dir)
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_dir, dtype=torch.bfloat16)
            self.model.eval()
            for p in self.model.parameters():
                p.requires_grad_(False)
            self.layout = Layout(self.tok)
            # Touch every weight once so the first query is not slowed by
            # paging the memory-mapped checkpoint in (and record its digest).
            self.identity.update(self._identity())
            self.load_seconds = round(time.perf_counter() - t0, 2)
            self.state = "ready"
        except Exception as exc:          # reported by status/doctor
            self.state = "failed"
            self.error = "%s: %s" % (type(exc).__name__, exc)

    def _identity(self):
        h = hashlib.sha256()
        for name, p in sorted(self.model.state_dict().items()):
            h.update(name.encode())
            h.update(p.detach().contiguous().view(
                __import__("torch").uint8).numpy().tobytes())
        cfg = os.path.join(self.model_dir, "config.json")
        with open(cfg, "rb") as f:
            cfg_sha = hashlib.sha256(f.read()).hexdigest()
        return {"parameter_sha256": h.hexdigest(), "config_sha256": cfg_sha,
                "dtype": "bfloat16", "device": "cpu",
                "threads": self.threads, "system_sha256": hashlib.sha256(
                    SYSTEM.encode()).hexdigest()}

    @contextlib.contextmanager
    def turn(self):
        """Exclusive use of the model, ahead of background compilation."""
        with self._wlock:
            self.waiting += 1
        try:
            self.lock.acquire()
        finally:
            with self._wlock:
                self.waiting -= 1
        try:
            yield
        finally:
            self.lock.release()

    def prompt_ids(self, docs, question, preamble=None):
        ids = list(self.layout.header_ids)
        for d in docs:
            ids += self.layout.doc_ids(d)
        return ids + self.layout.question_ids(question, preamble)

    def generate(self, ids, past=None, deadline=None, max_new=None,
                 cancel=None):
        """Greedy reply to ``ids`` (``past``: KV covering a prefix).
        ``cancel`` (a threading.Event) stops generation at the next token,
        or before prefill if it is already set.

        Returns dict(text, ttft_s, total_s, new_tokens, tok_per_s,
        prompt_tokens, timed_out, truncated, cancelled).
        """
        import torch
        from transformers import DynamicCache
        from ivik_alpha import telemetry as tel
        max_new = max_new or self.max_new
        with self.lock, torch.no_grad(), tel.span(
                "generate", **{"tokens.prompt": len(ids)}) as sp:
            t0 = time.perf_counter()
            if cancel is not None and cancel.is_set():
                sp.set(cancelled=True)
                return {"text": "", "ttft_s": 0.0, "total_s": 0.0,
                        "new_tokens": 0, "prompt_tokens": len(ids),
                        "tok_per_s": 0.0, "timed_out": False,
                        "truncated": False, "cancelled": True}
            if past:
                cache = DynamicCache(ddp_cache_data=[(k, v) for k, v in past])
            else:
                cache = DynamicCache(config=self.model.config)
            P = cache.get_seq_length()
            x = torch.tensor([ids[P:]])
            pos = torch.arange(P, len(ids))[None]
            out = self.model(input_ids=x, position_ids=pos,
                             past_key_values=cache, use_cache=True)
            token = int(out.logits[0, -1].argmax())
            ttft = time.perf_counter() - t0
            eos = self.model.generation_config.eos_token_id
            eos = set(eos if isinstance(eos, list) else [eos])
            new, p, timed_out, cancelled = [token], len(ids), False, False
            while token not in eos and len(new) < max_new:
                if deadline and time.monotonic() > deadline:
                    timed_out = True
                    break
                if cancel is not None and cancel.is_set():
                    cancelled = True
                    break
                out = self.model(input_ids=torch.tensor([[token]]),
                                 position_ids=torch.tensor([[p]]),
                                 past_key_values=cache, use_cache=True)
                token = int(out.logits[0, -1].argmax())
                new.append(token)
                p += 1
            total = time.perf_counter() - t0
            sp.set(ttft_s=round(ttft, 3), timed_out=timed_out,
                   cancelled=cancelled, **{"tokens.new": len(new)})
        n = len(new)
        return {"text": self.tok.decode(new, skip_special_tokens=True).strip(),
                "ttft_s": round(ttft, 3), "total_s": round(total, 3),
                "new_tokens": n, "prompt_tokens": len(ids),
                "tok_per_s": round((n - 1) / max(total - ttft, 1e-6), 2),
                "timed_out": timed_out, "cancelled": cancelled,
                "truncated": n >= max_new and token not in eos}

    def answer_text(self, docs, question, deadline=None, cancel=None,
                    preamble=None, max_new=None):
        return self.generate(self.prompt_ids(docs, question, preamble),
                             deadline=deadline, cancel=cancel,
                             max_new=max_new)
