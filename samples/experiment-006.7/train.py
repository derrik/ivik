"""006.7 training (from 006.6): distil text delivery into a learned knowledge compiler.

    train.py pool MODEL_DIR POOL.pt --worlds 60 [--first-seed 1]
        [--widths 6,12,24] [--batch 16]
    train.py train MODEL_DIR POOL.pt OUT.pt --kind modular|compressed
        [--rank 16] [--slots 8] [--steps 1500] [--batch 4]
        [--lr 2e-4] [--mem-lr 1e-3] [--seed 0] [--log LOG.jsonl]
        [--init COMPILER.pt] [--grad-docs 8]

**pool.** Questions come from **train**-split worlds only: train name
inventory, train templates, seeds 1..N. The teacher is the frozen
backbone with the bundle delivered as text. Its greedy reply comes from
batched generation. Its top-32 log-probabilities at every reply position
come from a teacher-forced pass. Only replies whose final answer is
correct are kept, and the number dropped is recorded. With ``--widths``,
each question's bundle is widened (``suite.widen``) to a width drawn
from the list by a seeded RNG; the default keeps the 6-document bundle.

**train.** The student is the frozen reader consuming the compiler's
assembled artifacts, with the teacher's reply teacher-forced. The loss
is cross-entropy against the teacher's renormalised top-32 distribution
at every reply position. Only LoRA and memory parameters train; the
backbone digest is checked before and after.

``--init`` continues from a saved compiler. ``--grad-docs N`` limits
gradient flow to at most N documents per item: the gold documents first,
then random others. The remaining documents are compiled by the same
compiler without gradient. Memory is then bounded for wide bundles, and
the forward pass is unchanged.
"""

import argparse
import json
import os
import random
import sys
import time

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import suite  # noqa: E402
from engine import Engine, answer  # noqa: E402
from interfaces import Compiler  # noqa: E402

TOP_K = 32


@torch.no_grad()
def generate_ids(e, prompts, max_new=768):
    """Batched greedy replies as token ids, up to and including EOS."""
    eos = e.model.generation_config.eos_token_id
    eos = set(eos if isinstance(eos, list) else [eos])
    pad = e.tok.pad_token_id if e.tok.pad_token_id is not None else \
        min(eos)
    width = max(len(p) for p in prompts)
    ids = torch.full((len(prompts), width), pad, dtype=torch.long)
    mask = torch.zeros_like(ids)
    for i, p in enumerate(prompts):
        ids[i, width - len(p):] = torch.tensor(p)
        mask[i, width - len(p):] = 1
    out = e.model.generate(input_ids=ids.to(e.device),
                           attention_mask=mask.to(e.device),
                           max_new_tokens=max_new, do_sample=False,
                           pad_token_id=pad)
    replies = []
    for row in out[:, width:].tolist():
        cut = next((i for i, t in enumerate(row) if t in eos), None)
        replies.append(row if cut is None else row[:cut + 1])
    return replies


def pool(args):
    e = Engine(args.model_dir)
    digest = e.parameter_digest()
    items = []
    widths = [int(x) for x in args.widths.split(",")] if args.widths \
        else [0]
    wrng = random.Random(20261210)
    for seed in range(args.first_seed, args.first_seed + args.worlds):
        w = suite.build_world(seed, "train")
        for q in w["questions"]:
            width = wrng.choice(widths)
            if width:
                q = suite.widen(w, q, width)
            docs = suite.docs_for(w, q)
            ids, _ = e.bundle_ids(docs)
            gold = set(q["gold"])
            if q["workload"] == "reference":
                gold.add(w["specs"][q["unit"]]["base"])
            items.append({"seed": seed, "id": q["id"],
                          "workload": q["workload"], "width": len(docs),
                          "gold_index": [i for i, n in
                                         enumerate(q["delivery"])
                                         if n in gold],
                          "question": q["question"], "docs": docs,
                          "expected": q["expected"],
                          "prompt": ids + e.layout.question_ids(
                              q["question"])})
    order = sorted(range(len(items)), key=lambda i: len(items[i]["prompt"]))
    replies = [None] * len(items)
    t0 = time.time()
    for b in range(0, len(order), args.batch):
        chunk = order[b:b + args.batch]
        outs = generate_ids(e, [items[i]["prompt"] for i in chunk])
        for i, row in zip(chunk, outs):
            replies[i] = row
    print("teacher generation %.0fs" % (time.time() - t0), flush=True)
    kept, dropped = [], 0
    for it, cont in zip(items, replies):
        if answer(e.tok.decode(cont, skip_special_tokens=True)) != \
                it["expected"]:
            dropped += 1
            continue
        full = it["prompt"] + cont
        with torch.no_grad():
            logits = e.model(input_ids=torch.tensor(
                [full], device=e.device)).logits[0].float()
        P = len(it["prompt"])
        steps = logits[P - 1:len(full) - 1]
        top = torch.log_softmax(steps, -1).topk(TOP_K, -1)
        it.update({"continuation": cont,
                   "top_values": top.values.half().cpu(),
                   "top_index": top.indices.int().cpu()})
        kept.append(it)
    torch.save({"items": kept, "dropped": dropped, "worlds": args.worlds,
                "first_seed": args.first_seed, "widths": args.widths,
                "split": "train", "parameter_sha256": digest,
                "backbone_unchanged": e.parameter_digest() == digest},
               args.pool)
    print("pool kept=%d dropped=%d" % (len(kept), dropped))


def student_loss(e, compiler, item, grad_docs=0, rng=None):
    docs = item["docs"]
    with_grad = set(range(len(docs)))
    if grad_docs and len(docs) > grad_docs:
        gold = list(item.get("gold_index", []))[:grad_docs]
        rest = [i for i in range(len(docs)) if i not in gold]
        with_grad = set(gold) | set(rng.sample(rest, grad_docs - len(gold)))
    artifacts = [compiler.compile_doc(d, grad=i in with_grad)
                 for i, d in enumerate(docs)]
    past = compiler.assemble(artifacts)
    kv_len = past[0][0].shape[2]
    q_ids = e.layout.question_ids(item["question"])
    cont = item["continuation"]
    x = q_ids + cont[:-1]
    cache = e.cache(past)
    pos = torch.arange(kv_len, kv_len + len(x), device=e.device)[None]
    out = e.model(input_ids=torch.tensor([x], device=e.device),
                  position_ids=pos, past_key_values=cache, use_cache=True)
    logits = out.logits[0, len(q_ids) - 1:].float()
    logp = torch.log_softmax(logits, -1)
    target = torch.softmax(item["top_values"].float().to(e.device), -1)
    idx = item["top_index"].long().to(e.device)
    return -(target * logp.gather(-1, idx)).sum(-1).mean()


def train(args):
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    e = Engine(args.model_dir)
    digest = e.parameter_digest()
    # ``--pool`` may list several pools, comma-separated; their items are
    # concatenated (006.7 candidate C2 trains on both 006.6 pools).
    datas = [torch.load(p, map_location="cpu", weights_only=False)
             for p in args.pool.split(",")]
    items = [it for d in datas for it in d["items"]]
    data = {"worlds": sum(d["worlds"] for d in datas),
            "dropped": sum(d["dropped"] for d in datas),
            "widths": "|".join(str(d.get("widths") or "6") for d in datas),
            "first_seed": ",".join(str(d.get("first_seed", 1))
                                   for d in datas)}
    compiler = Compiler(e, args.kind, rank=args.rank, slots=args.slots)
    if args.init:
        state = torch.load(args.init, map_location="cpu")
        assert state["kind"] == args.kind and state["rank"] == args.rank
        compiler.lora.load_state_dict({k: v.to(e.device) for k, v in
                                       state["lora"].items()})
        if state.get("memory") is not None:
            compiler.memory.data.copy_(state["memory"].to(e.device))
    groups = [{"params": list(compiler.lora.parameters()), "lr": args.lr}]
    if compiler.memory is not None:
        groups.append({"params": [compiler.memory], "lr": args.mem_lr})
    opt = torch.optim.AdamW(groups, weight_decay=0.0)
    log = open(args.log, "w") if args.log else None
    t0, smooth = time.time(), None
    step, oom_skipped = 0, 0
    while step < args.steps:
        opt.zero_grad(set_to_none=True)
        total = 0.0
        batch = rng.sample(items, args.batch)
        try:
            for item in batch:
                loss = student_loss(e, compiler, item, args.grad_docs,
                                    rng) / args.batch
                loss.backward()
                total += float(loss)
        except torch.OutOfMemoryError:
            # Discard the whole step: no partial gradients are applied.
            loss = None
            opt.zero_grad(set_to_none=True)
            torch.cuda.empty_cache()
            oom_skipped += 1
            print("step %d discarded: out of memory (%d so far)" % (
                step + 1, oom_skipped), flush=True)
            continue
        step += 1
        torch.nn.utils.clip_grad_norm_(compiler.trainable(), 1.0)
        opt.step()
        smooth = total if smooth is None else 0.98 * smooth + 0.02 * total
        if log:
            log.write(json.dumps({"step": step, "loss": total,
                                  "smooth": smooth,
                                  "elapsed_s": time.time() - t0}) + "\n")
            log.flush()
        if step % 50 == 0:
            print("step %d loss %.4f smooth %.4f %.0fs" % (
                step, total, smooth, time.time() - t0), flush=True)
        if args.save_every and step % args.save_every == 0:
            compiler.save(args.out + ".step%d" % step)
    compiler.save(args.out)
    meta = {"kind": args.kind, "rank": args.rank, "slots": compiler.slots,
            "steps": args.steps, "batch": args.batch, "lr": args.lr,
            "mem_lr": args.mem_lr, "seed": args.seed,
            "pool_items": len(items), "pool_worlds": data["worlds"],
            "pool_dropped": data["dropped"],
            "pool_widths": data.get("widths"),
            "pool_first_seed": data.get("first_seed", 1),
            "pools": args.pool, "init": args.init,
            "grad_docs": args.grad_docs,
            "parameters": compiler.parameter_count(),
            "compiler_sha256": compiler.sha256(),
            "parameter_sha256": digest,
            "backbone_unchanged": e.parameter_digest() == digest,
            "elapsed_s": time.time() - t0, "final_smooth_loss": smooth,
            "oom_skipped_steps": oom_skipped}
    with open(args.out + ".json", "w") as handle:
        json.dump(meta, handle, indent=1)
    print(json.dumps(meta))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pool")
    p.add_argument("model_dir")
    p.add_argument("pool")
    p.add_argument("--worlds", type=int, default=60)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--first-seed", type=int, default=1)
    p.add_argument("--widths", default="")
    t = sub.add_parser("train")
    t.add_argument("model_dir")
    t.add_argument("pool")
    t.add_argument("out")
    t.add_argument("--kind", required=True)
    t.add_argument("--rank", type=int, default=16)
    t.add_argument("--slots", type=int, default=8)
    t.add_argument("--steps", type=int, default=1500)
    t.add_argument("--batch", type=int, default=4)
    t.add_argument("--lr", type=float, default=2e-4)
    t.add_argument("--mem-lr", type=float, default=1e-3)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--log", default=None)
    t.add_argument("--save-every", type=int, default=0)
    t.add_argument("--init", default=None)
    t.add_argument("--grad-docs", type=int, default=0)
    args = parser.parse_args()
    (pool if args.cmd == "pool" else train)(args)


if __name__ == "__main__":
    main()
