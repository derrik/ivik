"""006.6 independent replay: re-answer a sample through a second code path.

    replay.py MODEL_DIR EVALUATE_JSON OUT_JSON [--sample 60] [--seed 7]
        [--arms text,modular-learned,...] [--interface NAME=KIND:PATH ...]

``evaluate.py`` answers with ``Engine.generate``, a manual greedy loop.
This script answers again, without ``evaluate.World``, ``run_arm`` or
``Engine.generate``:

- the world is rebuilt from its seed and split. The delivery, widened if
  the run was, is recomputed;
- the answer key is re-derived twice: by ``suite.solve`` on the specs,
  and by ``suite.symbolic_answer``, a regex parse of the rendered text
  alone;
- each arm's knowledge state is rebuilt from scratch, with no artifact
  store: a full prefill for text, per-document compiles and assembly for
  modular and learned interfaces;
- the reply comes from ``transformers`` ``model.generate`` (greedy,
  ``max_new_tokens`` as recorded), with the state passed as
  ``past_key_values``. The reply is parsed by this file's own regex.

It reports, per arm: agreement with the recorded answer, accuracy
against both keys, and the sample's recorded accuracy.

GPU bf16 kernels differ between the two loops, so replies may diverge
after a few tokens. Agreement is a measured rate, not an identity.
"""

import argparse
import json
import os
import random
import re
import sys

import torch
from transformers import DynamicCache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import suite  # noqa: E402
from engine import Engine  # noqa: E402
import interfaces as ifaces  # noqa: E402

ANSWER = re.compile(r"Answer:\s*\**\s*(-?\d+)")


def parse(text):
    found = ANSWER.findall(text)
    return found[-1] if found else None


@torch.no_grad()
def reply(e, ids, past, max_new):
    kwargs = {}
    if past is not None:
        kwargs["past_key_values"] = DynamicCache(
            ddp_cache_data=[(k.clone(), v.clone()) for k, v in past])
    x = torch.tensor([ids], device=e.device)
    out = e.model.generate(input_ids=x, attention_mask=torch.ones_like(x),
                           max_new_tokens=max_new, do_sample=False,
                           temperature=None, top_p=None, top_k=None,
                           **kwargs)
    return e.tok.decode(out[0, len(ids):], skip_special_tokens=True)


@torch.no_grad()
def state(e, arm, docs, loaded):
    """``(ids_prefix, past)`` for the knowledge part, built from scratch."""
    header = list(e.layout.header_ids)
    ids, _ = e.bundle_ids(docs)
    if arm == "text":
        return ids, None
    if arm == "prefix":
        return ids, e.encode(ids)
    if arm == "modular":
        past = e.assemble([e.compile_doc(d) for d in docs])
    else:
        it = loaded[arm]
        past = it.assemble([it.compile_doc(d) for d in docs])
    n = past[0][0].shape[2]
    if n != len(ids):
        ids = header + [0] * (n - len(header))
    return ids, past


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("evaluate_json")
    ap.add_argument("out")
    ap.add_argument("--sample", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--interface", action="append", default=[])
    ap.add_argument("--max-new", type=int, default=768)
    args = ap.parse_args()

    rec = json.load(open(args.evaluate_json))
    e = Engine(args.model_dir)
    digest = e.parameter_digest()
    loaded = {}
    for spec in args.interface:
        name, rest = spec.split("=", 1)
        kind, path = rest.split(":", 1)
        loaded[name] = ifaces.load(e, kind, path)
    arms = args.arms.split(",")
    rows = rec["questions"]
    pick = sorted(random.Random(args.seed).sample(range(len(rows)),
                                                  min(args.sample,
                                                      len(rows))))
    worlds, out = {}, []
    for i in pick:
        r = rows[i]
        key = (r["seed"], rec["split"], rec["templates"])
        if key not in worlds:
            worlds[key] = suite.build_world(r["seed"], rec["split"],
                                            rec["templates"])
        w = worlds[key]
        q = next(x for x in w["questions"] if x["id"] == r["question_id"])
        if rec.get("width"):
            q = suite.widen(w, q, rec["width"])
        docs = suite.docs_for(w, q)
        specs = dict(w["specs"])
        if q["phase"] == "revised":
            specs.update(w["revised_specs"])
        solved = str(suite.solve(q, specs))
        sym = suite.symbolic_answer(q["question"], docs)
        item = {"index": i, "seed": r["seed"], "question_id": q["id"],
                "workload": q["workload"],
                "recorded_expected": r["expected"], "solve": solved,
                "symbolic": None if sym is None else str(sym), "arms": {}}
        for arm in arms:
            ids, past = state(e, arm, docs, loaded)
            text = reply(e, ids + e.layout.question_ids(q["question"]),
                         past, args.max_new)
            item["arms"][arm] = {"answer": parse(text), "reply": text,
                                 "recorded": r["arms"][arm]["answer"]}
            del past
        out.append(item)
        print("%s %s %s" % (r["seed"], q["id"], {
            a: (v["answer"], v["recorded"]) for a, v in
            item["arms"].items()}), flush=True)
    summary = {"sample": len(out),
               "key_agrees": sum(x["solve"] == x["recorded_expected"]
                                 == x["symbolic"] for x in out),
               "arms": {}}
    for arm in arms:
        n = len(out)
        summary["arms"][arm] = {
            "agree_with_recorded": sum(
                x["arms"][arm]["answer"] == x["arms"][arm]["recorded"]
                for x in out) / n,
            "replay_accuracy": sum(x["arms"][arm]["answer"] == x["solve"]
                                   for x in out) / n,
            "recorded_accuracy": sum(
                x["arms"][arm]["recorded"] == x["recorded_expected"]
                for x in out) / n}
    result = {"evaluate_json": args.evaluate_json, "arms": arms,
              "interfaces": {n: i.identity() for n, i in loaded.items()},
              "summary": summary, "items": out,
              "parameter_sha256": digest,
              "backbone_unchanged": e.parameter_digest() == digest}
    with open(args.out, "w") as handle:
        json.dump(result, handle, indent=1)
    print("SUMMARY " + json.dumps(summary))
    print("BACKBONE unchanged=%s" % result["backbone_unchanged"])


if __name__ == "__main__":
    main()
