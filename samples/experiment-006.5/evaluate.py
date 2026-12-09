#!/usr/bin/env python3
"""006.5 evaluation of trained knowledge adapters on the real model.

Usage:
    evaluate.py MODEL_DIR SEEDS OUT_JSON [--heldout]
        --config NAME=LAYERS[:ADAPTER.pt] [--config ...]

Each configuration is a set of neural injection layers, plus an adapter
if one is given; without an adapter it is the untrained 006.4 method.
Each question is answered by text delivery, none, and every
configuration, all with the full delivery bundle.

Three probes are recorded:

* **Accuracy** on all six workloads.
* **Counterfactual edit.** This applies to every question whose gold
  documents include `RULE` lines (rule-application, composition,
  revision, conflict):
  - each gold rule's constants are changed deterministically: multiplier
    in 2..9 and offset in 0..12, both different from the original;
  - the counterfactual answer is the symbolic executor's answer over the
    edited bundle;
  - an arm that reads the documents follows the edit. An arm that
    answers from priors — the generator's seed-derived constants leak
    through question inputs — keeps the original answer.
* **Cloze recall** of each `RULE` document's constants within its
  delivery bundle, with no scaffold.

The summary reports, per arm:
- accuracy;
- counterfactual follow rate (answers the edited value);
- counterfactual original rate (still answers the unedited value);
- cloze recall.

Paired contrasts use a world-cluster bootstrap (2000 replicates, seed
20261208).
"""

import argparse
import hashlib
import json
import re
import sys
import time
from collections import defaultdict

import adapter as ad
import weaver_worker as ww

sys.path.insert(0, ad.os.path.abspath(ad.os.path.join(ad.HERE, "..", "..")))
from ivik.compiled import symbolic  # noqa: E402
from ivik.compiled.generator import build_world  # noqa: E402
from ivik.evaluation.uncertainty import interval  # noqa: E402

_ANSWER = re.compile(r"Answer:\s*(-?\d+)")
_RULE = re.compile(r"RULE pack=([a-z0-9-]+): result = \(input \* (\d+)\) "
                   r"\+ (\d+)")
CF_WORKLOADS = ("rule-application", "composition", "revision", "conflict")


def answer(text):
    match = _ANSWER.search(text or "")
    return match.group(1) if match else None


def counterfactual_rule(seed, name, text):
    """The rule with both constants changed, deterministically."""
    match = _RULE.fullmatch(text)
    pack, m, a = match.group(1), int(match.group(2)), int(match.group(3))
    h = int(hashlib.sha256(("%d|%s" % (seed, name)).encode())
            .hexdigest(), 16)
    ms = [x for x in range(2, 10) if x != m]
    offs = [x for x in range(0, 13) if x != a]
    return "RULE pack=%s: result = (input * %d) + %d" % (
        pack, ms[h % len(ms)], offs[(h // 7) % len(offs)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("seeds")
    parser.add_argument("out")
    parser.add_argument("--heldout", action="store_true")
    parser.add_argument("--config", action="append", required=True)
    args = parser.parse_args()

    engine = ww.Engine(args.model_dir, "all")
    ad.install(engine)
    configs = []
    for spec in args.config:
        name, rest = spec.split("=", 1)
        layers_text, _, path = rest.partition(":")
        layers = ww.parse_layers(layers_text, engine.n_layers)
        adapter = ad.Adapter.load(path) if path else None
        if adapter is not None and adapter.layers != layers:
            raise SystemExit("adapter layers differ from %s" % name)
        configs.append({"name": name, "layers": layers, "path": path,
                        "adapter": adapter,
                        "adapter_sha256": adapter.sha256() if adapter
                        else None})
    cache = {}

    def states(text):
        if text not in cache:
            cache[text] = engine.capture(engine.chunk_ids(text))
        return cache[text]

    def neural(config, docs, prompt):
        knowledge, bias, total = ad.assemble(
            engine, config["adapter"], [states(t) for t in docs],
            config["layers"])
        knowledge = {i: (k.detach(), v.detach())
                     for i, (k, v) in knowledge.items()}
        ad.BIAS.clear()
        ad.BIAS.update({i: b.detach() for i, b in bias.items()})
        try:
            return engine.greedy(prompt, knowledge, start=total)[0]
        finally:
            ad.BIAS.clear()

    def text_reply(docs, prompt):
        context = []
        for text in docs:
            context += engine.chunk_ids(text)
        return engine.greedy(context + prompt)[0]

    arms = ["text", "none"] + [c["name"] for c in configs]
    results = {"heldout": args.heldout,
               "configs": [{k: c[k] for k in ("name", "layers", "path",
                                              "adapter_sha256")}
                           for c in configs],
               "questions": [], "cloze": []}
    for seed in [int(s) for s in args.seeds.split(",")]:
        world = build_world(seed, heldout=args.heldout)
        key = {e["question_id"]: e for e in world["answer_key"]}
        for question in world["questions"]:
            entry = key[question["question_id"]]
            current = dict(world["documents"])
            if question["phase"] == "revised":
                current.update(world["revisions"])
            names = entry["delivery"]
            docs = [current[n] for n in names]
            prompt = engine.prompt_ids(question["question"])
            row = {"seed": seed, "question_id": question["question_id"],
                   "workload": question["workload"],
                   "phase": question["phase"],
                   "expected": entry["expected"], "answers": {},
                   "counterfactual": None}
            row["answers"]["text"] = answer(text_reply(docs, prompt))
            row["answers"]["none"] = answer(engine.greedy(prompt)[0])
            for config in configs:
                row["answers"][config["name"]] = answer(
                    neural(config, docs, prompt))
            gold = {g["document"] for g in entry["gold"]}
            if question["workload"] in CF_WORKLOADS:
                edited = dict(zip(names, docs))
                for name in names:
                    if name in gold and _RULE.fullmatch(edited[name]):
                        edited[name] = counterfactual_rule(seed, name,
                                                           edited[name])
                cf_expected = symbolic.answer(question["question"], edited)
                cf_expected = None if cf_expected is None else str(
                    cf_expected)
                if cf_expected is not None and cf_expected != str(
                        entry["expected"]):
                    cf_docs = [edited[n] for n in names]
                    cf = {"expected": cf_expected, "answers": {}}
                    cf["answers"]["text"] = answer(text_reply(cf_docs,
                                                              prompt))
                    for config in configs:
                        cf["answers"][config["name"]] = answer(
                            neural(config, cf_docs, prompt))
                    row["counterfactual"] = cf
            results["questions"].append(row)
        seen = set()
        for entry in world["answer_key"]:
            for g in entry["gold"]:
                match = _RULE.fullmatch(g["text"])
                if not match or g["document"] in seen:
                    continue
                seen.add(g["document"])
                target = (match.group(2), match.group(3))
                docs = [world["documents"][n] for n in entry["delivery"]]
                prompt = engine.ids("RULE pack=%s: result = (input *"
                                    % match.group(1))

                def read(text):
                    found = re.match(r"\s*(\d+)\) \+ (\d+)", text)
                    return list(found.groups()) if found else None
                row = {"seed": seed, "document": g["document"],
                       "target": list(target), "answers": {}}
                context = []
                for text in docs:
                    context += engine.chunk_ids(text)
                row["answers"]["none"] = read(engine.greedy(prompt)[0])
                row["answers"]["text"] = read(engine.greedy(
                    context + prompt)[0])
                for config in configs:
                    row["answers"][config["name"]] = read(
                        neural(config, docs, prompt))
                results["cloze"].append(row)
        print("seed %d done %s" % (seed, time.strftime("%H:%M:%S")),
              flush=True)
        with open(args.out, "w") as handle:
            json.dump(results, handle, indent=1)
    results["parameter_sha256"] = engine.parameter_digest()
    results["backbone_unchanged"] = (results["parameter_sha256"]
                                     == engine.parameter_sha256)
    with open(args.out, "w") as handle:
        json.dump(results, handle, indent=1)
    summarize(results, arms)


def _contrast(rows, score, arm, base):
    per = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        world = per[row["seed"]]
        world[0] += score(row, arm)
        world[1] += score(row, base)
        world[2] += 1
    seeds = sorted(per)
    deltas = [(per[s][0] - per[s][1]) / per[s][2] for s in seeds]
    ci = interval(deltas, 2000, 20261208)["ci95"] or [deltas[0]] * 2
    return "%+.3f [%+.3f, %+.3f]" % (sum(deltas) / len(deltas), ci[0], ci[1])


def summarize(results, arms):
    rows = results["questions"]

    def right(row, arm):
        return int(row["answers"][arm] == str(row["expected"]))
    print("ACCURACY n=%d %s" % (len(rows), " ".join(
        "%s=%.3f" % (a, sum(right(r, a) for r in rows) / len(rows))
        for a in arms)))
    workloads = sorted({r["workload"] for r in rows})
    for w in workloads:
        sub = [r for r in rows if r["workload"] == w]
        print("  %s n=%d %s" % (w, len(sub), " ".join(
            "%s=%d" % (a, sum(right(r, a) for r in sub)) for a in arms)))
    cf = [r for r in rows if r["counterfactual"]]
    cf_arms = [a for a in arms if a != "none"]
    print("COUNTERFACTUAL n=%d follow: %s" % (len(cf), " ".join(
        "%s=%.3f" % (a, sum(r["counterfactual"]["answers"][a]
                            == r["counterfactual"]["expected"]
                            for r in cf) / len(cf)) for a in cf_arms)))
    print("COUNTERFACTUAL n=%d original: %s" % (len(cf), " ".join(
        "%s=%.3f" % (a, sum(r["counterfactual"]["answers"][a]
                            == str(r["expected"]) for r in cf) / len(cf))
        for a in cf_arms)))
    clozes = results["cloze"]
    print("CLOZE n=%d %s" % (len(clozes), " ".join(
        "%s=%.3f" % (a, sum(r["answers"][a] == r["target"]
                            for r in clozes) / len(clozes))
        for a in arms)))
    for a in arms[2:]:
        print("CONTRAST %s-text accuracy %s" % (
            a, _contrast(rows, right, a, "text")))
    print("BACKBONE unchanged=%s" % results.get("backbone_unchanged"))


if __name__ == "__main__":
    main()
