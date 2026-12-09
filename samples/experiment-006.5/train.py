#!/usr/bin/env python3
"""006.5: build the distillation pool and train the knowledge adapter.

``pool MODEL_DIR OUT.pt [--worlds N] [--first SEED]``
    Builds the training pool and records the teacher's outputs.
    - **Worlds:** N training worlds from seeds ``FIRST..FIRST+N-1``
      (default 1,000,000 + i), with **development templates only**.
      They never use the held-out templates or the dev seeds 3, 7, 11.
    - **Knowledge:** every question's full delivery bundle, with revised
      documents for revised questions.
    - **Teacher:** the frozen model with the bundle *as text*.
    - **Recorded per question:** the teacher's greedy continuation, and at
      each step its top-32 next-token log-probabilities.

``train MODEL_DIR POOL.pt OUT.pt --layers 8-15 [--steps 2000] [--batch 4]
[--lr 1e-3] [--seed 0] [--log LOG]``
    Trains the adapter with the backbone frozen:
    - knowledge goes only through the adapted neural states at
      ``--layers``;
    - the input is prompt + teacher continuation (teacher-forced);
    - the loss is the cross-entropy of the student's next-token
      distribution against the teacher's renormalized top-32
      distribution, averaged over continuation positions.

    The backbone digest is checked after training.
"""

import argparse
import json
import random
import sys
import time

import torch

import adapter as ad
import weaver_worker as ww

sys.path.insert(0, ad.os.path.abspath(ad.os.path.join(ad.HERE, "..", "..")))
from ivik.compiled.generator import build_world  # noqa: E402

TOP_K = 32


def bundle(world, entry, phase, names=None):
    current = dict(world["documents"])
    if phase == "revised":
        current.update(world["revisions"])
    return [current[n] for n in (names or entry["delivery"])]


@torch.no_grad()
def teacher(engine, context, prompt):
    """Greedy text-delivery continuation and top-k log-probs per step."""
    cache = ww.DynamicCache()
    ids = torch.tensor([context + prompt])
    position, generated, tops = 0, [], []
    for _ in range(ww.MAX_NEW_TOKENS):
        positions = torch.arange(position, position + ids.shape[1])
        out = engine.model(input_ids=ids, position_ids=positions[None],
                           past_key_values=cache, use_cache=True)
        cache = out.past_key_values
        position += ids.shape[1]
        logp = out.logits[0, -1].log_softmax(-1)
        values, index = logp.topk(TOP_K)
        token = int(index[0])
        if token == engine.tokenizer.eos_token_id:
            break
        generated.append(token)
        tops.append((values.clone(), index.clone()))
        text = engine.tokenizer.decode(generated)
        if ww._ANSWER_LINE.search(text) or "\n\n" in text:
            break
        ids = torch.tensor([[token]])
    return generated, tops


def build_pool(args):
    engine = ww.Engine(args.model_dir, "all")
    pool = []
    seeds = list(range(args.first, args.first + args.worlds))
    for seed in seeds:
        world = build_world(seed)
        key = {e["question_id"]: e for e in world["answer_key"]}
        for question in world["questions"]:
            entry = key[question["question_id"]]
            docs = bundle(world, entry, question["phase"])
            context = []
            for text in docs:
                context += engine.chunk_ids(text)
            prompt = engine.prompt_ids(question["question"])
            generated, tops = teacher(engine, context, prompt)
            if not generated:
                continue
            pool.append({
                "seed": seed, "question_id": question["question_id"],
                "workload": question["workload"], "documents": docs,
                "prompt": prompt, "continuation": generated,
                "top_values": torch.stack([t[0] for t in tops]),
                "top_index": torch.stack([t[1] for t in tops])})
        print("pool seed %d examples %d %s" % (seed, len(pool),
                                               time.strftime("%H:%M:%S")),
              flush=True)
    torch.save({"seeds": seeds, "top_k": TOP_K, "examples": pool},
               args.out)


def train(args):
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    engine = ww.Engine(args.model_dir, args.layers)
    ad.install(engine)
    layers = engine.neural_layers
    blob = torch.load(args.pool, weights_only=False)
    examples = blob["examples"]
    adapter = ad.Adapter(layers, rank=args.rank)
    optimizer = torch.optim.Adam(adapter.parameters(), lr=args.lr)
    cache = {}

    def states(text):
        if text not in cache:
            captured = engine.capture(engine.chunk_ids(text))
            cache[text] = {i: captured[i] for i in layers}
        return cache[text]

    log = open(args.log, "w") if args.log else None
    order = []
    started = time.time()
    running = None
    for step in range(1, args.steps + 1):
        total_loss = 0.0
        for _ in range(args.batch):
            if not order:
                order = list(range(len(examples)))
                rng.shuffle(order)
            example = examples[order.pop()]
            knowledge, bias, offset = ad.assemble(
                engine, adapter, [states(t) for t in example["documents"]],
                layers)
            prompt, cont = example["prompt"], example["continuation"]
            ids = prompt + cont[:-1]
            ad.BIAS.clear()
            ad.BIAS.update(bias)
            ww._STATE.knowledge = knowledge
            try:
                logits = engine.model(
                    input_ids=torch.tensor([ids]),
                    position_ids=torch.arange(offset, offset + len(ids))[None],
                    use_cache=False).logits[0, len(prompt) - 1:]
            finally:
                ww._STATE.knowledge = None
                ad.BIAS.clear()
            logp = logits.log_softmax(-1)
            target = example["top_values"].softmax(-1)
            picked = logp.gather(1, example["top_index"])
            loss = -(target * picked).sum(-1).mean() / args.batch
            loss.backward()
            total_loss += float(loss)
        optimizer.step()
        optimizer.zero_grad()
        running = total_loss if running is None else (
            0.98 * running + 0.02 * total_loss)
        if step % 25 == 0 or step == 1:
            line = {"step": step, "loss": round(total_loss, 4),
                    "smoothed": round(running, 4),
                    "bias": [round(float(b), 3) for b in adapter.bias],
                    "elapsed_s": round(time.time() - started, 1)}
            print(json.dumps(line), flush=True)
            if log:
                log.write(json.dumps(line) + "\n")
                log.flush()
        if args.save_every and step % args.save_every == 0:
            adapter.save(args.out + ".step%d" % step)
    adapter.save(args.out)
    unchanged = engine.parameter_digest() == engine.parameter_sha256
    summary = {"adapter_sha256": adapter.sha256(),
               "parameters": adapter.parameter_count(),
               "layers": layers, "steps": args.steps, "batch": args.batch,
               "lr": args.lr, "rank": args.rank, "seed": args.seed,
               "pool_seeds": [blob["seeds"][0], blob["seeds"][-1]],
               "pool_examples": len(examples),
               "backbone_unchanged": unchanged,
               "parameter_sha256": engine.parameter_sha256,
               "elapsed_s": round(time.time() - started, 1)}
    print("TRAINED " + json.dumps(summary), flush=True)
    with open(args.out + ".json", "w") as handle:
        json.dump(summary, handle, indent=1)
    if not unchanged:
        raise SystemExit("backbone parameters changed")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pool")
    p.add_argument("model_dir")
    p.add_argument("out")
    p.add_argument("--worlds", type=int, default=40)
    p.add_argument("--first", type=int, default=1_000_000)
    t = sub.add_parser("train")
    t.add_argument("model_dir")
    t.add_argument("pool")
    t.add_argument("out")
    t.add_argument("--layers", default="8-15")
    t.add_argument("--steps", type=int, default=2000)
    t.add_argument("--batch", type=int, default=4)
    t.add_argument("--lr", type=float, default=1e-3)
    t.add_argument("--rank", type=int, default=16)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--save-every", type=int, default=0)
    t.add_argument("--log")
    args = parser.parse_args()
    if args.command == "pool":
        if args.first <= 11:
            raise SystemExit("training seeds must avoid development seeds")
        build_pool(args)
    else:
        train(args)


if __name__ == "__main__":
    main()
