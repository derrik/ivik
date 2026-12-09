#!/usr/bin/env python3
"""006.4 development diagnostics on the real model (exploratory only).

These run in-process on the same Engine and attention path as the worker
(``weaver_worker.py``). They are not a frozen evaluation; nothing here is
confirmatory.

* **Layer sweep.** Every question of the given development worlds is
  answered with the knowledge delivered as text, and as modular neural
  states installed at several layer ranges:
  - ``all`` is the all-layer modular control: no cross-document attention,
    otherwise the prefix cache;
  - the ``first-last`` ranges are restricted injections;
  - ``8-15`` is the pre-specified primary range.

  Revised questions use the revised document text.
* **Cloze recall.** For every ``RULE`` document the model must complete
  ``RULE pack=<pack>: result = (input *`` with the document's two
  constants. The document arrives with its questions' delivery bundle, so
  confusable twins are present. This probes whether the knowledge states
  carry the document's content at all, without arithmetic.
* **Single-gold control.** The sweep is repeated with only the gold
  documents delivered. This separates interference from transfer.

Usage: diagnose.py MODEL_DIR SEEDS OUT_JSON [--heldout] [--ranges A,B,...]

``--heldout`` builds the held-out template worlds (as ``run-retrieval
--compiled --config``); ``--ranges`` replaces the default layer ranges.
"""

import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))

import weaver_worker as ww  # noqa: E402
from ivik.compiled.generator import build_world  # noqa: E402

RANGES = ["all", "0-7", "8-15", "16-23", "4-19", "0-15", "8-23"]
_ANSWER = re.compile(r"Answer:\s*(-?\d+)")
_RULE = re.compile(r"RULE pack=([a-z0-9-]+): result = \(input \* (\d+)\) "
                   r"\+ (\d+)")


def answer(text):
    match = _ANSWER.search(text or "")
    return match.group(1) if match else None


def main(model_dir, seeds, out_path, heldout=False, ranges=RANGES):
    engine = ww.Engine(model_dir, "all")
    worker = ww.Worker(engine)
    results = {"ranges": ranges, "heldout": heldout, "questions": [], "cloze": []}

    def neural(documents):
        names = [worker.compile("neural", [{"document": n, "text": t}])
                 ["artifact"] for n, t in documents]
        return names

    for seed in [int(s) for s in seeds.split(",")]:
        world = build_world(seed, heldout=heldout)
        key = {e["question_id"]: e for e in world["answer_key"]}
        for question in world["questions"]:
            entry = key[question["question_id"]]
            current = dict(world["documents"])
            if question["phase"] == "revised":
                current.update(world["revisions"])
            for variant in ("delivered", "gold-only"):
                if variant == "delivered":
                    names = entry["delivery"]
                else:
                    names = []
                    for g in entry["gold"]:
                        if g["document"] not in names:
                            names.append(g["document"])
                docs = [(n, current[n]) for n in names]
                row = {"seed": seed, "question_id": question["question_id"],
                       "workload": question["workload"],
                       "phase": question["phase"], "variant": variant,
                       "expected": entry["expected"],
                       "stale": entry["stale_answer"],
                       "sibling": entry["sibling_answer"], "answers": {}}
                t = worker.generate("text", question["question"],
                                    [d for _, d in docs], [])
                row["answers"]["text"] = answer(t["text"])
                if variant == "delivered":
                    n = worker.generate("none", question["question"], [], [])
                    row["answers"]["none"] = answer(n["text"])
                artifacts = neural(docs)
                for spec in ranges:
                    layers = ww.parse_layers(spec, engine.n_layers)
                    r = worker.generate("neural", question["question"], [],
                                        artifacts, layers=layers)
                    row["answers"][spec] = answer(r["text"])
                for name in artifacts:
                    worker.release(name)
                results["questions"].append(row)
        # Cloze recall of each RULE document within its delivery bundle.
        seen = set()
        for entry in world["answer_key"]:
            for g in entry["gold"]:
                match = _RULE.fullmatch(g["text"])
                if not match or g["document"] in seen:
                    continue
                seen.add(g["document"])
                pack = match.group(1)
                target = (match.group(2), match.group(3))
                docs = [(n, world["documents"][n]) for n in entry["delivery"]]
                prompt = engine.ids("RULE pack=%s: result = (input *" % pack)
                row = {"seed": seed, "document": g["document"],
                       "target": target, "answers": {}}

                def read(text):
                    found = re.match(r"\s*(\d+)\) \+ (\d+)", text)
                    return found.groups() if found else None

                context = []
                for _, text in docs:
                    context += engine.chunk_ids(text)
                row["answers"]["none"] = read(engine.greedy(prompt)[0])
                row["answers"]["text"] = read(engine.greedy(
                    context + prompt)[0])
                artifacts = neural(docs)
                for spec in ranges:
                    knowledge, total = worker.knowledge(
                        "neural", artifacts,
                        ww.parse_layers(spec, engine.n_layers))
                    row["answers"][spec] = read(engine.greedy(
                        prompt, knowledge, start=total)[0])
                for name in artifacts:
                    worker.release(name)
                results["cloze"].append(row)
        print("seed %d done %s" % (seed, time.strftime("%H:%M:%S")),
              flush=True)
    with open(out_path, "w") as handle:
        json.dump(results, handle, indent=1)
    # Summary.
    for variant in ("delivered", "gold-only"):
        rows = [r for r in results["questions"] if r["variant"] == variant]
        arms = list(rows[0]["answers"])
        print("SWEEP %s n=%d %s" % (variant, len(rows), " ".join(
            "%s=%.3f" % (a, sum(r["answers"][a] == r["expected"]
                                for r in rows) / len(rows)) for a in arms)))
        print("AGREE-WITH-TEXT %s %s" % (variant, " ".join(
            "%s=%.3f" % (a, sum(r["answers"][a] == r["answers"]["text"]
                                for r in rows) / len(rows))
            for a in arms if a != "text")))
    rows = results["cloze"]
    arms = list(rows[0]["answers"])
    print("CLOZE n=%d %s" % (len(rows), " ".join(
        "%s=%.3f" % (a, sum(tuple(r["answers"][a] or ()) == tuple(r["target"])
                            for r in rows) / len(rows)) for a in arms)))


if __name__ == "__main__":
    args = sys.argv[1:]
    heldout = "--heldout" in args
    ranges = RANGES
    if "--ranges" in args:
        ranges = args[args.index("--ranges") + 1].split(",")
    main(args[0], args[1], args[2], heldout, ranges)
