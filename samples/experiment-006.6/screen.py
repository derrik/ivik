"""006.6 backbone screen: text-delivery capability on development worlds.

    screen.py MODEL_DIR OUT_JSON [--seeds 1,2,...] [--suite legacy|v2]
              [--batch 16] [--max-new 768] [--thinking off] [--gpu-mem 13GiB]

Development seeds only. Arms:
- ``none``: the question alone, which measures priors;
- ``text``: the question's delivery bundle as text.

The prompt is a chat turn, with the documents as one contiguous block
after a fixed header. This is the layout every later arm shares. Greedy
decoding, bf16 on CUDA. This screen selects a backbone; it is not
evidence for any held-out claim.
"""

import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
sys.path.insert(0, HERE)

SYSTEM = ("You answer questions using the provided documents. Think step "
          "by step, then end with a final line of the form "
          "'Answer: <integer>'.")
MARK = "⁣DOCS⁣"
_ANSWER = re.compile(r"Answer:\s*\**\s*(-?\d+)")


def answer(text):
    found = _ANSWER.findall(text or "")
    return found[-1] if found else None


class Layout:
    """Header / documents / question token layout from the chat template."""

    def __init__(self, tokenizer, thinking=False):
        self.tok = tokenizer
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": MARK + "QUESTION"}]
        kwargs = {}
        if not thinking:
            kwargs["enable_thinking"] = False
        try:
            rendered = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True,
                **kwargs)
        except Exception:
            # Templates without a system role: fold it into the user turn.
            messages = [{"role": "user",
                         "content": SYSTEM + "\n\n" + MARK + "QUESTION"}]
            rendered = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True,
                **kwargs)
        head, rest = rendered.split(MARK)
        before, after = rest.split("QUESTION")
        assert before == ""
        self.header = head
        self.tail = after
        self.header_ids = self.ids(head)

    def ids(self, text):
        return self.tok(text, add_special_tokens=False).input_ids

    def doc_ids(self, text):
        return self.ids("Document:\n" + text.rstrip("\n") + "\n\n")

    def question_ids(self, question):
        return self.ids("Question: " + question + self.tail)

    def text_prompt(self, docs, question):
        ids = list(self.header_ids)
        for d in docs:
            ids += self.doc_ids(d)
        return ids + self.question_ids(question)


def legacy_items(seeds):
    from ivik.compiled.generator import build_world
    for seed in seeds:
        world = build_world(seed, heldout=False)
        key = {e["question_id"]: e for e in world["answer_key"]}
        for q in world["questions"]:
            entry = key[q["question_id"]]
            current = dict(world["documents"])
            if q["phase"] == "revised":
                current.update(world["revisions"])
            yield {"seed": seed, "question_id": q["question_id"],
                   "workload": q["workload"], "question": q["question"],
                   "expected": str(entry["expected"]),
                   "docs": [current[n] for n in entry["delivery"]]}


def v2_items(seeds):
    import suite
    for seed in seeds:
        world = suite.build_world(seed, split="dev")
        for q in world["questions"]:
            yield {"seed": seed, "question_id": q["id"],
                   "workload": q["workload"], "question": q["question"],
                   "expected": q["expected"],
                   "docs": suite.docs_for(world, q)}


@torch.no_grad()
def generate(model, tok, prompts, max_new):
    pad = tok.pad_token_id if tok.pad_token_id is not None else \
        tok.eos_token_id
    width = max(len(p) for p in prompts)
    ids = torch.full((len(prompts), width), pad, dtype=torch.long)
    mask = torch.zeros_like(ids)
    for i, p in enumerate(prompts):
        ids[i, width - len(p):] = torch.tensor(p)
        mask[i, width - len(p):] = 1
    out = model.generate(input_ids=ids.to(model.device),
                         attention_mask=mask.to(model.device),
                         max_new_tokens=max_new, do_sample=False,
                         pad_token_id=pad)
    return [tok.decode(row[width:], skip_special_tokens=True)
            for row in out]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("out")
    parser.add_argument("--seeds", default="1,2,3,4,5,6,7,8")
    parser.add_argument("--suite", default="legacy")
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--max-new", type=int, default=768)
    parser.add_argument("--thinking", default="off")
    parser.add_argument("--arms", default="none,text")
    parser.add_argument("--gpu-mem", default=None,
                        help="split the model between GPU and CPU, e.g. 13GiB")
    args = parser.parse_args()

    tok = AutoTokenizer.from_pretrained(args.model_dir)
    if args.gpu_mem:
        placement = {"device_map": "auto",
                     "max_memory": {0: args.gpu_mem, "cpu": "50GiB"}}
    else:
        placement = {"device_map": "cuda"}
    model = AutoModelForCausalLM.from_pretrained(
        args.model_dir, dtype=torch.bfloat16, **placement)
    model.eval()
    layout = Layout(tok, thinking=args.thinking == "on")
    seeds = [int(s) for s in args.seeds.split(",")]
    items = list((legacy_items if args.suite == "legacy" else v2_items)(
        seeds))
    rows = []
    start = time.time()
    arms = args.arms.split(",")
    for arm in arms:
        prompts = [layout.text_prompt([] if arm == "none" else it["docs"],
                                      it["question"]) for it in items]
        order = sorted(range(len(items)), key=lambda i: len(prompts[i]))
        replies = [None] * len(items)
        for b in range(0, len(order), args.batch):
            chunk = order[b:b + args.batch]
            for i, text in zip(chunk, generate(
                    model, tok, [prompts[i] for i in chunk], args.max_new)):
                replies[i] = text
        for it, prompt, reply in zip(items, prompts, replies):
            got = answer(reply)
            rows.append({"arm": arm, "seed": it["seed"],
                         "question_id": it["question_id"],
                         "workload": it["workload"],
                         "expected": it["expected"], "answer": got,
                         "correct": got == it["expected"],
                         "prompt_tokens": len(prompt),
                         "reply_tokens": len(tok(reply).input_ids),
                         "reply": reply})
        print("arm %s done %.0fs" % (arm, time.time() - start), flush=True)
    result = {"model_dir": args.model_dir, "suite": args.suite,
              "seeds": seeds, "thinking": args.thinking,
              "max_new": args.max_new, "system": SYSTEM,
              "gpu_mem": args.gpu_mem,
              "device_map": sorted({str(v) for v in getattr(
                  model, "hf_device_map", {"": "cuda"}).values()}),
              "header": layout.header, "tail": layout.tail,
              "elapsed_s": time.time() - start,
              "peak_vram_bytes": torch.cuda.max_memory_allocated(),
              "rows": rows}
    with open(args.out, "w") as handle:
        json.dump(result, handle, indent=1)
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        for key in ((r["arm"], "overall"), (r["arm"], r["workload"])):
            by[key][0] += r["correct"]
            by[key][1] += 1
    for arm in arms:
        print("ARM %s %s" % (arm, " ".join(
            "%s=%.3f" % (w, by[(arm, w)][0] / by[(arm, w)][1])
            for w in sorted({k[1] for k in by if k[0] == arm}))))
    trunc = sum(1 for r in rows if r["answer"] is None)
    print("UNPARSED %d/%d  mean_reply_tokens=%.0f  elapsed=%.0fs  "
          "peak_vram=%.1fGB" % (
              trunc, len(rows),
              sum(r["reply_tokens"] for r in rows) / len(rows),
              result["elapsed_s"], result["peak_vram_bytes"] / 1e9))


if __name__ == "__main__":
    main()
