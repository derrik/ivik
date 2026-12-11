"""006.7 phase 2: run a reuse stream for real and compare it with ``reuse.py``.

    realrun.py MODEL_DIR COMPILER.pt COSTMODEL.json TRACE.json OUT.json
        --scenario JSON --gpu-gb 1 --host-gb 4 [--batched-compile]

Each arm runs the stream on the GPU with real KV tensors: real
prefills, real compiles with the learned compiler, real assembly, and
real pinned-host demotion and promotion.

**Same decisions as the simulator.** Cache bookkeeping is
``reuse.Tiers``, and its move hooks move the tensors. The radix
reuse-length choice is ``reuse``'s own rule. So the real run takes
exactly the simulator's decisions, and only the timing differs.

**What is timed.** From the moment a query arrives to its first-token
logits, CUDA-synchronised. The output holds the measured totals and
per-query times, and the simulator's ``--copy hf`` prediction for the
same stream and capacity.

**IVIK documents** come from the trace. Their content is irrelevant to
cost, so no answers are scored.
"""

import argparse
import json
import os
import sys
import time

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reuse  # noqa: E402
from engine import Engine  # noqa: E402
import interfaces as ifaces  # noqa: E402

GB = 1e9


class Store:
    """key -> per-layer [(k, v)] tensors, moved on Tiers callbacks."""

    def __init__(self, device):
        self.d = {}
        self.device = device

    def moved(self, key, src, dst):
        if dst is None:
            self.d.pop(key, None)
        elif dst == "host" and key in self.d:
            self.d[key] = [(k.to("cpu").pin_memory(), v.to("cpu")
                            .pin_memory()) for k, v in self.d[key]]
        elif dst == "gpu" and src == "host":
            self.d[key] = [(k.to(self.device, non_blocking=True),
                            v.to(self.device, non_blocking=True))
                           for k, v in self.d[key]]


def cat(parts):
    return [(torch.cat([p[i][0] for p in parts], dim=2),
             torch.cat([p[i][1] for p in parts], dim=2))
            for i in range(len(parts[0]))]


@torch.no_grad()
def first_token(e, q_ids, past, start):
    cache = e.cache(past)
    x = torch.tensor([q_ids], device=e.device)
    pos = torch.arange(start, start + len(q_ids), device=e.device)[None]
    out = e.model(input_ids=x, position_ids=pos, past_key_values=cache,
                  use_cache=True, logits_to_keep=1)
    return int(out.logits[0, -1].argmax())


@torch.no_grad()
def run_arm(e, comp, cost, stream, texts, arm, gpu, host, batched):
    store = Store(e.device)
    tiers = reuse.Tiers(gpu, host, None, (), store.moved)
    order = reuse.make_order(arm, stream)
    H = len(e.layout.header_ids)
    header = e.header_kv()
    times = []
    for q in stream:
        docs = [texts[n] for n in q["names"]]
        q_ids = e.layout.question_ids(q["question"])
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        ntok = sum(q["tok"])
        if arm == "text":
            ids = list(e.layout.header_ids)
            for d in docs:
                ids += e.layout.doc_ids(d)
            first_token(e, ids + q_ids, None, 0)
        elif arm == "exact":
            key = ("exact",) + tuple(q["keys"])
            size = (H + ntok) * reuse.BPT
            if tiers.where(key) is None:
                ids, _ = e.bundle_ids(docs)
                store.d[key] = e.encode(ids)
                tiers.stats["computed_tokens"] += ntok
            tiers.put_gpu(key, size, {key})
            first_token(e, q_ids, store.d[key], H + ntok)
        elif arm.startswith("radix"):
            keys, tok, ds = list(q["keys"]), list(q["tok"]), docs
            if order is not None:
                idx = sorted(range(len(keys)), key=lambda i: order(keys[i]))
                keys = [keys[i] for i in idx]
                tok = [tok[i] for i in idx]
                ds = [ds[i] for i in idx]
            path = [("radix",) + tuple(keys[:i + 1])
                    for i in range(len(keys))]
            pinned = set(path)
            avail = []
            for i, node in enumerate(path):
                where = tiers.where(node)
                if where is None:
                    break
                size = tok[i] * reuse.BPT
                avail.append(0.0 if where == "gpu" else cost.h2d(size))
            best_r, best, acc = 0, None, 0.0
            for r in range(len(avail) + 1):
                if r:
                    acc += avail[r - 1]
                rest = sum(tok[r:])
                c = acc + (cost.prefill(rest, H + sum(tok[:r])) if rest
                           else 0.0)
                if best is None or c < best:
                    best_r, best = r, c
            r = best_r
            for i in range(r):
                tiers.put_gpu(path[i], tok[i] * reuse.BPT, pinned)
            past = cat([header] + [store.d[path[i]] for i in range(r)]) \
                if r else header
            if r < len(path):
                rest_ids, lens = [], []
                for d in ds[r:]:
                    ids = e.layout.doc_ids(d)
                    rest_ids += ids
                    lens.append(len(ids))
                new = e.encode(rest_ids, start=H + sum(tok[:r]), past=past)
                off = 0
                for i, n in zip(range(r, len(path)), lens):
                    store.d[path[i]] = [(k[:, :, off:off + n].clone(),
                                         v[:, :, off:off + n].clone())
                                        for k, v in new]
                    off += n
                    tiers.put_gpu(path[i], n * reuse.BPT, pinned)
                tiers.stats["computed_tokens"] += sum(lens)
                past = cat([past, new])
            for node in reversed(path):
                tiers.touch(node)
            first_token(e, q_ids, past, H + ntok)
        else:  # modular
            keys = [("doc", k) for k in q["keys"]]
            pinned = set(keys)
            missing = [i for i, k in enumerate(keys)
                       if tiers.where(k) is None]
            if missing:
                if batched:
                    arts = comp.compile_docs([docs[i] for i in missing])
                else:
                    arts = [comp.compile_doc(docs[i]) for i in missing]
                for i, (kv, _) in zip(missing, arts):
                    store.d[keys[i]] = kv
                tiers.stats["computed_tokens"] += sum(q["tok"][i]
                                                      for i in missing)
            for k, n in zip(keys, q["tok"]):
                tiers.put_gpu(k, n * reuse.BPT, pinned)
            past = e.assemble_at([(store.d[k], H) for k in keys])
            first_token(e, q_ids, past, H + ntok)
        torch.cuda.synchronize()
        times.append(time.perf_counter() - t0)
    return {"arm": arm, "total_s": sum(times), "times": times,
            "stats": dict(tiers.stats), "peak_gpu_GB": tiers.peak["gpu"] / GB}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("compiler")
    ap.add_argument("costmodel")
    ap.add_argument("trace")
    ap.add_argument("out")
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--gpu-gb", type=float, default=1.0)
    ap.add_argument("--host-gb", type=float, default=4.0)
    ap.add_argument("--batched-compile", action="store_true")
    ap.add_argument("--arms",
                    default="text,exact,radix,radix-canon-pop,modular")
    args = ap.parse_args()
    sc = json.loads(args.scenario)
    trace = json.load(open(args.trace))
    stream = reuse.build(trace, sc)
    texts = {}
    for w in trace["worlds"]:
        for name, d in w["documents"].items():
            texts["%d/%s" % (w["seed"], name)] = d["text"]
    cost_d = json.load(open(args.costmodel))
    if not args.batched_compile:
        cost_d["fits"].pop("compile_batched", None)
    cost = reuse.Cost(cost_d)
    e = Engine(args.model_dir)
    digest = e.parameter_digest()
    comp = ifaces.load(e, "modular", args.compiler).c
    gpu, host = args.gpu_gb * GB, args.host_gb * GB
    # Warm-up: one query per arm on a throwaway cache.
    for arm in args.arms.split(","):
        run_arm(e, comp, cost, stream[:2], texts, arm, gpu, host,
                args.batched_compile)
    rows = []
    for arm in args.arms.split(","):
        real = run_arm(e, comp, cost, stream, texts, arm, gpu, host,
                       args.batched_compile)
        sim = reuse.simulate(cost, stream, arm, gpu, host, copy="hf")
        rows.append({"arm": arm, "real_total_s": real["total_s"],
                     "sim_total_s": sim["total_s"],
                     "ratio_sim_over_real": sim["total_s"] / real["total_s"],
                     "real_times": real["times"], "sim_times": sim["times"],
                     "real_stats": real["stats"], "sim_stats": sim["stats"]})
        print("%-16s real %.2fs sim %.2fs ratio %.3f" % (
            arm, real["total_s"], sim["total_s"],
            sim["total_s"] / real["total_s"]), flush=True)
        torch.cuda.empty_cache()
    out = {"scenario": sc, "gpu_gb": args.gpu_gb, "host_gb": args.host_gb,
           "batched_compile": args.batched_compile, "rows": rows,
           "parameter_sha256": digest,
           "backbone_unchanged": e.parameter_digest() == digest}
    with open(args.out, "w") as handle:
        json.dump(out, handle)
    print("BACKBONE unchanged=%s" % out["backbone_unchanged"])


if __name__ == "__main__":
    main()
