"""Neural delivery: memories compiled to KV by the Experiment 006.7 C2
compiler and read by the unmodified frozen reader.

Fidelity to 006.7: the compiler is loaded by 006.7's own
``interfaces.load`` from ``joint.pt``, and per-memory encoding and
assembly (RoPE re-rotation to bundle offsets, concatenation after the
shared header) are 006.7's ``Compiler.compile_doc`` and
``Engine.assemble_at``, imported from ``samples/experiment-006.7``.
Both are bound to the alpha reader's already-loaded model (one copy of
the weights). The compiler's LoRA deltas are forward hooks, enabled only
while a memory is compiled under the reader's lock. The backbone digest
is checked against the one recorded with the compiler.

Deviation from 006.7 (recorded in ``identity``): the shared header is
the alpha memory-reader prompt, not 006.7's integer-answer prompt (the
step-0 spike found that prompt unsuitable for free-text answers). C2 was
trained under the other header, on synthetic procedural documents.

Artifacts are disposable views of the store. Each is keyed by memory id,
memory version, a digest of the rendered memory text, the header digest
and the compiler digest, so a stale artifact can never match. Deleting
or revising a memory removes its artifacts from memory and disk.
Artifacts of no-longer-current memories are swept at start-up.
"""

import collections
import glob
import hashlib
import json
import os
import sys
import threading
import time

from ivik_alpha import telemetry as tel
from ivik_alpha.reader import SYSTEM, render_memory

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP_DIR = os.path.join(REPO, "samples", "experiment-006.7")


def _sha(data):
    return hashlib.sha256(data if isinstance(data, bytes)
                          else data.encode()).hexdigest()


class Neural:
    def __init__(self, reader, store, c2_path, cache_dir, cache_mib=1024,
                 compile_pause_s=0.05, max_attempts=3):
        self.reader = reader
        self.store = store
        self.c2_path = c2_path
        self.cache_dir = cache_dir
        self.cache_bytes = cache_mib * 2**20
        self.pause = compile_pause_s
        self.max_attempts = max_attempts
        self.state = "not_loaded"
        self.error = None
        self.identity = {}
        self.ram = collections.OrderedDict()   # key -> (kv, start, nbytes)
        self.ram_bytes = 0
        self.ram_limit = 256 * 2**20
        self.clock = threading.Lock()          # guards ram + files
        self.counts = collections.Counter()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.worker = None
        store.on_forget.append(self.forget)

    # -- loading ----------------------------------------------------------
    def load(self):
        """Bind 006.7's compiler to the loaded reader; verify identity."""
        self.state = "loading"
        try:
            import torch
            if EXP_DIR not in sys.path:
                sys.path.insert(0, EXP_DIR)
            import engine as E          # 006.7
            import interfaces           # 006.7
            meta_path = self.c2_path + ".json"
            with open(meta_path) as f:
                meta = json.load(f)
            r = self.reader
            if r.identity.get("parameter_sha256") != meta["parameter_sha256"]:
                raise RuntimeError("backbone digest differs from the one the "
                                   "compiler was trained with")
            eng = E.Engine.__new__(E.Engine)
            eng.model_dir, eng.tok, eng.model = r.model_dir, r.tok, r.model
            eng.device = torch.device("cpu")
            eng.layout = r.layout                  # alpha header
            eng.inv_freq = r.model.model.rotary_emb.inv_freq.float()
            eng.n_layers = r.model.config.num_hidden_layers
            eng._header = None
            with r.turn():
                iface = interfaces.load(eng, "modular", self.c2_path)
                ident = iface.identity()
            if ident["sha256"] != meta["compiler_sha256"]:
                raise RuntimeError("compiler digest mismatch")
            if ident["rank"] != 16 or ident["slots"] != 0:
                raise RuntimeError("expected the modular rank-16 C2 compiler")
            self.engine, self.iface = eng, iface
            code = {n: _sha(open(os.path.join(EXP_DIR, n), "rb").read())
                    for n in ("engine.py", "interfaces.py")}
            self.identity = {
                "compiler": "006.7 C2 (modular, rank 16, slots 0)",
                "compiler_sha256": ident["sha256"],
                "file_sha256": ident["file_sha256"],
                "parameters": ident["parameters"],
                "backbone_sha256": meta["parameter_sha256"],
                "code_sha256": code,
                "header_sha256": _sha(SYSTEM),
                "deviation": "alpha memory-reader header instead of the "
                             "006.7 integer-answer header",
            }
            self.key_suffix = "%s.%s" % (ident["sha256"][:12],
                                         _sha(SYSTEM)[:12])
            os.makedirs(self.cache_dir, exist_ok=True)
            self.sweep()
            self.state = "ready"
        except Exception as exc:
            self.state = "failed"
            self.error = "%s: %s" % (type(exc).__name__, exc)

    # -- artifact cache ---------------------------------------------------
    def key(self, m):
        return "%s.v%d.%s.%s" % (m["id"], m["version"],
                                 _sha(render_memory(m))[:12], self.key_suffix)

    def _path(self, key):
        return os.path.join(self.cache_dir, key + ".pt")

    def _remember(self, key, kv, start, nbytes):
        self.ram[key] = (kv, start, nbytes)
        self.ram.move_to_end(key)
        self.ram_bytes += nbytes
        while self.ram_bytes > self.ram_limit and len(self.ram) > 1:
            _, (_, _, n) = self.ram.popitem(last=False)
            self.ram_bytes -= n

    def get(self, m, compile_missing=True):
        """``(kv, start, how)`` for memory ``m``; how is ram|disk|compiled.
        Caller holds the reader turn."""
        import torch
        k = self.key(m)
        with self.clock:
            if k in self.ram:
                self.ram.move_to_end(k)
                self.counts["hit_ram"] += 1
                kv, start, _ = self.ram[k]
                return kv, start, "ram"
            p = self._path(k)
            if os.path.exists(p):
                art = torch.load(p, weights_only=True)
                os.utime(p)
                kv = [tuple(x) for x in art["kv"]]
                self._remember(k, kv, art["start"], art["nbytes"])
                self.counts["hit_disk"] += 1
                return kv, art["start"], "disk"
        if not compile_missing:
            return None
        kv, start = self.compile(m)
        return kv, start, "compiled"

    def compile(self, m, trigger="inline"):
        """Compile one memory version, cache it, and return (kv, start).
        Caller holds the reader turn."""
        with tel.span("compile", trigger=trigger) as sp:
            out = self._compile(m)
            sp.set(**{"tokens.prompt": out[0][0][0].shape[2]})
        tel.record("compile_duration", self.last_compile_s, trigger=trigger)
        return out

    def _compile(self, m):
        import torch
        t0 = time.perf_counter()
        kv, start = self.iface.compile_doc(render_memory(m))
        kv = [(k.contiguous(), v.contiguous()) for k, v in kv]
        nbytes = sum(k.numel() * k.element_size() * 2 for k, _ in kv)
        k = self.key(m)
        with self.clock:
            tmp = self._path(k) + ".tmp"
            torch.save({"kv": kv, "start": start, "nbytes": nbytes}, tmp)
            os.replace(tmp, self._path(k))
            self._remember(k, kv, start, nbytes)
        # Deleted or revised while compiling: the artifact must not stay.
        if not self.store.is_current(m["id"], m["version"]):
            self.forget(m["id"])
            raise RuntimeError("memory changed during compilation")
        self.counts["compiled"] += 1
        self.last_compile_s = round(time.perf_counter() - t0, 3)
        self._evict_disk()
        return kv, start

    def forget(self, memory_id):
        """Remove every artifact of a memory (any version)."""
        with self.clock:
            for key in [k for k in self.ram if k.startswith(memory_id + ".")]:
                self.ram_bytes -= self.ram.pop(key)[2]
            for p in glob.glob(os.path.join(self.cache_dir,
                                            memory_id + ".*")):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def sweep(self):
        """Remove artifacts not belonging to a current memory version,
        or made by another compiler or header."""
        current = self.store.active_versions()
        removed = 0
        for p in glob.glob(os.path.join(self.cache_dir, "*")):
            name = os.path.basename(p)
            parts = name.split(".")
            keep = (len(parts) == 6 and parts[-1] == "pt" and
                    current.get(parts[0]) == int(parts[1][1:]) and
                    "%s.%s" % (parts[3], parts[4]) == self.key_suffix)
            if not keep:
                os.remove(p)
                removed += 1
        self.counts["swept"] += removed
        return removed

    def _evict_disk(self):
        files = [(os.stat(p).st_mtime, os.path.getsize(p), p) for p in
                 glob.glob(os.path.join(self.cache_dir, "*.pt"))]
        total = sum(s for _, s, _ in files)
        for _, size, p in sorted(files):
            if total <= self.cache_bytes:
                break
            os.remove(p)
            total -= size
            self.counts["evicted"] += 1

    def disk_usage(self):
        files = glob.glob(os.path.join(self.cache_dir, "*.pt"))
        return {"artifacts": len(files),
                "bytes": sum(os.path.getsize(p) for p in files),
                "limit_bytes": self.cache_bytes, "ram_artifacts": len(self.ram),
                "ram_bytes": self.ram_bytes}

    # -- background worker -----------------------------------------------
    def start_worker(self):
        self.store.recover_compile_queue()
        self.worker = threading.Thread(target=self._run, daemon=True,
                                       name="compile-worker")
        self.worker.start()

    def _run(self):
        while not self.stop.is_set():
            if self.reader.waiting:            # queries go first
                time.sleep(0.05)
                continue
            job = self.store.claim_compile()
            if job is None:
                self.wake.wait(2.0)
                self.wake.clear()
                continue
            m = job["memory"]
            try:
                with tel.span("compile.job", trigger="background",
                              attempts=job["attempts"]):
                    with self.reader.turn():
                        if self.get(m, compile_missing=False) is None:
                            self.compile(m, "background")
                self.store.finish_compile(m["id"], m["version"], True)
                tel.count("compile_jobs", outcome="done")
            except Exception as exc:
                self.counts["compile_errors"] += 1
                state = self.store.finish_compile(
                    m["id"], m["version"], False,
                    "%s: %s" % (type(exc).__name__, exc), self.max_attempts)
                tel.count("compile_jobs", outcome="retry" if state ==
                          "pending" else "failed")
                tel.event("compile job failed", 30,
                          **{"error.type": type(exc).__name__,
                             "attempts": job["attempts"]})
            time.sleep(self.pause)

    def shutdown(self):
        self.stop.set()
        self.wake.set()
        if self.worker:
            self.worker.join(timeout=30)

    # -- answering ----------------------------------------------------------
    def answer(self, memories, question, deadline=None, cancel=None,
               preamble=None, max_new=None):
        """Neural reply over ``memories`` (in delivery order). Raises on
        any failure; never falls back to text."""
        r = self.reader
        with r.turn():
            t0 = time.perf_counter()
            arts, how = [], collections.Counter()
            with tel.span("artifacts.fetch",
                          **{"memories.delivered": len(memories)}) as sp:
                for m in memories:
                    kv, start, h = self.get(m)
                    arts.append((kv, start))
                    how[h] += 1
                    tel.count("artifact_fetch", source=h)
                    if h == "compiled":
                        self.store.finish_compile(m["id"], m["version"], True)
                sp.set(artifacts=len(arts))
            with tel.span("assemble", artifacts=len(arts)):
                past = self.engine.assemble_at(arts)
            prep = time.perf_counter() - t0
            ids = list(r.layout.header_ids)
            for m in memories:
                ids += r.layout.doc_ids(render_memory(m))
            live = r.layout.question_ids(question, preamble)
            ids += live
            P = past[0][0].shape[2]
            if P != len(ids) - len(live):
                raise RuntimeError("assembled KV length %d does not match "
                                   "the layout" % P)
            out = r.generate(ids, past=past, deadline=deadline,
                             cancel=cancel, max_new=max_new)
        out["prepare_s"] = round(prep, 3)
        out["artifacts"] = dict(how)
        return out
