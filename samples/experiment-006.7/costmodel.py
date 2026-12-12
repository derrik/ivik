"""006.7 phase 2: measure the cost model that ``reuse.py`` replays.

    costmodel.py MODEL_DIR COMPILER.pt OUT.json [--scratch DIR]

Every timing is the median of ``--repeats`` runs after one warm-up, with
``torch.cuda.synchronize()`` around the measured region. The fits are
least squares over the measured grid, and the residuals are reported.

| Cost | What is measured | Fit |
|---|---|---|
| prefill | base model forward of ``n`` new tokens given ``p`` cached tokens (DynamicCache of real KV), last-position logits | ``a + b·n + c·n·p + e·n²`` |
| compile | ``Compiler.compile_doc`` (rank-16 LoRA on, header past) for one document of ``n`` tokens | ``a + b·n`` |
| compile_batched | ``Compiler.compile_docs``, batch 16, ``n`` total tokens | ``a + b·n`` per batch call |
| assemble | ``Engine.assemble_at`` for ``k`` artifacts with ``N`` tokens in total | ``a + b·k + c·N`` |
| copy | building a DynamicCache from a KV list (torch.cat copy) | ``a + b·bytes`` |
| h2d | pinned host → GPU ``copy_`` of one buffer | latency + bytes/bandwidth |
| promote | one cached item (36 layers × K, V) pinned host → GPU | ``a + b·bytes`` per item |
| demote_pin | one item GPU → host with ``pin_memory()`` (as ``realrun.py``) | ``a + b·bytes`` per item |
| demote_prealloc | one item GPU → preallocated pinned host buffers | ``a + b·bytes`` per item |
| nvme | read of a fresh file after ``posix_fadvise(DONTNEED)`` | bytes/bandwidth |
"""

import argparse
import json
import os
import statistics
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from engine import Engine  # noqa: E402
import interfaces as ifaces  # noqa: E402

WORDS = ("alpha beta gamma delta epsilon zeta theta kappa lambda sigma "
         "omega river stone field north south input output value unit").split()


def timed(fn, repeats):
    fn()
    torch.cuda.synchronize()
    out = []
    for _ in range(repeats):
        torch.cuda.synchronize()
        t = time.perf_counter()
        fn()
        torch.cuda.synchronize()
        out.append(time.perf_counter() - t)
    return statistics.median(out)


def lstsq(X, y):
    X, y = np.asarray(X, float), np.asarray(y, float)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ coef
    rel = np.abs(pred - y) / y
    return [float(c) for c in coef], {"max_rel_err": float(rel.max()),
                                      "median_rel_err": float(
                                          np.median(rel))}


def doc_of(e, n, seed):
    """A document text whose ``doc_ids`` length is close to ``n``."""
    rng = np.random.default_rng(seed)
    words = []
    while len(e.layout.doc_ids(" ".join(words))) < n:
        words.append(WORDS[rng.integers(len(WORDS))])
    return " ".join(words)


@torch.no_grad()
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("compiler")
    ap.add_argument("out")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--scratch", default=None)
    ap.add_argument("--quick", action="store_true",
                    help="tiny grid, for smoke tests only")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    e = Engine(args.model_dir, device=args.device)
    Q = args.quick
    digest = e.parameter_digest()
    comp = ifaces.load(e, "modular", args.compiler).c
    R = args.repeats
    raw = {"prefill": [], "compile": [], "compile_batched": [],
           "assemble": [], "copy": [], "h2d": [], "promote": [],
           "demote_pin": [], "demote_prealloc": []}
    vocab = e.model.config.vocab_size

    # prefill(n | p)
    # p = header length is measured: any cached prefix switches the
    # attention path, so interpolating from p = 0 is wrong.
    HP = len(e.layout.header_ids)
    for p in ((0, HP, 64) if Q else (0, HP, 256, 1024, 2048, 4096, 8192)):
        past = None
        if p:
            ids = torch.randint(100, vocab - 100, (p,)).tolist()
            past = e.encode(ids)
        for n in ((16, 32, 48) if Q else
                  (16, 32, 64, 128, 256, 512, 1024, 2048, 4096)):
            if n + p > 12288:
                continue
            x = torch.randint(100, vocab - 100, (1, n), device=e.device)
            pos = torch.arange(p, p + n, device=e.device)[None]

            def run():
                cache = e.cache(past)
                e.model(input_ids=x, position_ids=pos,
                        past_key_values=cache, use_cache=True,
                        logits_to_keep=1)
            # The DynamicCache build (a copy) is measured separately and
            # subtracted, so prefill is the forward pass alone.
            t = timed(run, R)
            tc = timed(lambda: e.cache(past), R) if past else 0.0
            raw["prefill"].append({"n": n, "p": p, "s": t - tc,
                                   "with_cache_build_s": t})
        if past:
            nbytes = sum(k.numel() * 2 * 2 for k, _ in past)
            raw["copy"].append({"bytes": nbytes,
                                "s": timed(lambda: e.cache(past), R)})
        del past
        torch.cuda.empty_cache()
        print("prefill p=%d done" % p, flush=True)

    # compile(n), single and batched
    docs = {n: [doc_of(e, n, 1000 * n + j) for j in range(16)]
            for n in ((16, 32) if Q else (16, 32, 64, 96, 128, 192, 256))}
    for n, ds in docs.items():
        real = sum(len(e.layout.doc_ids(d)) for d in ds) / len(ds)
        raw["compile"].append({"n": real, "s": timed(
            lambda: comp.compile_doc(ds[0]), R)})
        raw["compile_batched"].append({"n": real * 16, "docs": 16,
                                       "s": timed(lambda: comp.compile_docs(
                                           ds, 16), R)})
    print("compile done", flush=True)

    # assemble(k, N)
    for t in ((32, 64) if Q else (32, 64, 128)):
        art = comp.compile_doc(docs[min(docs, key=lambda n: abs(n - t))][0])
        for k in ((6, 12) if Q else (6, 24, 48, 96)):
            arts = [art] * k
            ntok = k * art[0][0][0].shape[2]
            raw["assemble"].append({"k": k, "N": ntok, "s": timed(
                lambda: e.assemble_at(arts), R)})
    print("assemble done", flush=True)

    # host (pinned) -> GPU
    for mb in (() if args.device == "cpu" else
               (1, 4, 16, 64, 256, 512)):
        h = torch.empty(mb * 2 ** 20, dtype=torch.uint8).pin_memory()
        d = torch.empty_like(h, device=e.device)
        raw["h2d"].append({"bytes": h.numel(), "s": timed(
            lambda: d.copy_(h, non_blocking=False), R)})
        del h, d

    # Moving one cached item (36 layers of K and V for n tokens), as the
    # real-run validator does: promote = pinned host -> GPU per tensor;
    # demote_pin = .to("cpu").pin_memory() (allocation included);
    # demote_prealloc = copy into preallocated pinned buffers.
    if args.device != "cpu":
        layers = e.model.config.num_hidden_layers
        heads = e.model.config.num_key_value_heads
        hd = e.model.config.head_dim
        for n in ((16, 64) if Q else (16, 64, 256, 1024, 2048)):
            kv = [(torch.randn(1, heads, n, hd, dtype=torch.bfloat16,
                               device=e.device),
                   torch.randn(1, heads, n, hd, dtype=torch.bfloat16,
                               device=e.device)) for _ in range(layers)]
            nbytes = sum(k.numel() * 2 * 2 for k, _ in kv)
            host = [(k.to("cpu").pin_memory(), v.to("cpu").pin_memory())
                    for k, v in kv]
            raw["promote"].append({"bytes": nbytes, "items": 1, "s": timed(
                lambda: [(k.to(e.device, non_blocking=True),
                          v.to(e.device, non_blocking=True))
                         for k, v in host], R)})
            raw["demote_pin"].append({"bytes": nbytes, "items": 1,
                                      "s": timed(lambda: [
                                          (k.to("cpu").pin_memory(),
                                           v.to("cpu").pin_memory())
                                          for k, v in kv], R)})
            raw["demote_prealloc"].append({"bytes": nbytes, "items": 1,
                                           "s": timed(lambda: [
                                               (hk.copy_(k), hv.copy_(v))
                                               for (k, v), (hk, hv)
                                               in zip(kv, host)], R)})
            del kv, host
        torch.cuda.empty_cache()
    print("moves done", flush=True)

    # NVMe read, page cache evicted
    nvme = None
    if args.scratch:
        os.makedirs(args.scratch, exist_ok=True)
        path = os.path.join(args.scratch, "nvme-probe.bin")
        size = 2 * 2 ** 30
        with open(path, "wb") as handle:
            block = os.urandom(2 ** 24)
            for _ in range(size // len(block)):
                handle.write(block)
            handle.flush()
            os.fsync(handle.fileno())
        reads = []
        for _ in range(3):
            fd = os.open(path, os.O_RDONLY)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            t = time.perf_counter()
            while os.read(fd, 2 ** 24):
                pass
            reads.append(time.perf_counter() - t)
            os.close(fd)
        os.remove(path)
        nvme = size / statistics.median(reads)

    fits, quality = {}, {}
    P = raw["prefill"]
    fits["prefill"], quality["prefill"] = lstsq(
        [[1, r["n"], r["n"] * r["p"], r["n"] ** 2] for r in P],
        [r["s"] for r in P])
    fits["compile"], quality["compile"] = lstsq(
        [[1, r["n"]] for r in raw["compile"]],
        [r["s"] for r in raw["compile"]])
    fits["compile_batched"], quality["compile_batched"] = lstsq(
        [[1, r["n"]] for r in raw["compile_batched"]],
        [r["s"] for r in raw["compile_batched"]])
    fits["assemble"], quality["assemble"] = lstsq(
        [[1, r["k"], r["N"]] for r in raw["assemble"]],
        [r["s"] for r in raw["assemble"]])
    fits["copy"], quality["copy"] = lstsq(
        [[1, r["bytes"]] for r in raw["copy"]], [r["s"] for r in raw["copy"]])
    h2d, quality["h2d"] = (lstsq([[1, r["bytes"]] for r in raw["h2d"]],
                                 [r["s"] for r in raw["h2d"]])
                           if raw["h2d"] else ([0.0, 1e-10], {}))
    for name in ("promote", "demote_pin", "demote_prealloc"):
        if raw[name]:
            fits[name], quality[name] = lstsq(
                [[1, r["bytes"]] for r in raw[name]],
                [r["s"] for r in raw[name]])
    out = {"raw": raw, "fits": fits, "fit_quality": quality,
           "h2d_latency_s": max(h2d[0], 0.0), "h2d_pinned_Bps": 1 / h2d[1],
           "nvme_read_Bps": nvme, "repeats": R,
           "compiler": comp.identity(), "parameter_sha256": digest,
           "backbone_unchanged": e.parameter_digest() == digest}
    with open(args.out, "w") as handle:
        json.dump(out, handle, indent=1)
    print(json.dumps({"fits": fits, "fit_quality": quality,
                      "h2d_GBps": out["h2d_pinned_Bps"] / 1e9,
                      "nvme_GBps": (nvme or 0) / 1e9}, indent=1))


if __name__ == "__main__":
    main()
