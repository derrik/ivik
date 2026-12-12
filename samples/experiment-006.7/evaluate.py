"""006.7 evaluation (from 006.6): delivery arms on one frozen backbone.

    evaluate.py MODEL_DIR OUT_JSON --split dev|heldout --seeds 1,2,...
        [--arms none,text,prefix,modular,symbolic]
        [--cf text,modular] [--interface NAME=KIND:PATH ...]
        [--templates SPLIT] [--max-new 768] [--width N]
        [--order canonical] [--batched NAME ...]

Every question is answered by every arm, from the same token layout (see
``engine.py``). For each world it records:

- per question: the answer, the reply, TTFT, generation time, and the
  KV length the question attends to;
- **counterfactual edits** (arms in ``--cf``): the gold constants are
  changed, and the expected answer is recomputed from the specs;
- **compile accounting:**
  - prefix artifacts are keyed by the exact bundle;
  - modular artifacts are keyed by document text;
  - a revision invalidates exactly the artifacts whose text changed.
- **artifact bytes and compile time.**

``--width N`` widens every delivery to N documents with further
non-gold world documents (``suite.widen``). This is a long-knowledge
and composition stress; counterfactual edits use the widened bundle.

006.7 options (both off by default; without them the behaviour is that
of 006.6):
- ``--order canonical`` sorts each bundle by the sha256 of each
  document's text, a global key independent of the question. The
  counterfactual bundle gets the same permutation. This measures the
  accuracy of the document reordering that the radix-canon control
  relies on.
- ``--batched NAME`` compiles a bundle's missing documents for
  interface NAME in one batched call (``Compiler.compile_docs``)
  instead of one by one.

The JSON is rewritten after every world. At the end, the parameter
digest is checked against the digest taken at start.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from collections import defaultdict

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
import suite  # noqa: E402
from engine import Engine, answer  # noqa: E402
from ivik.evaluation.uncertainty import interval  # noqa: E402


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class World:
    """Per-world artifact stores with compile accounting."""

    def __init__(self, engine, interfaces, batched=()):
        self.e = engine
        self.interfaces = interfaces
        self.batched = set(batched)
        self.docs = defaultdict(dict)        # arm -> doc sha -> kv
        self.compiles = defaultdict(int)
        self.compile_s = defaultdict(float)
        self.bytes = defaultdict(int)        # arm -> live artifact bytes
        self.bundles = defaultdict(set)

    def _timed(self, arm, fn):
        torch.cuda.synchronize()
        t = time.perf_counter()
        out = fn()
        torch.cuda.synchronize()
        self.compile_s[arm] += time.perf_counter() - t
        self.compiles[arm] += 1
        return out

    def doc_kv(self, arm, doc, count=True):
        key = sha(doc)
        store = self.docs[arm]
        if key not in store:
            if arm == "modular":
                fn = lambda: self.e.compile_doc(doc)  # noqa: E731
            else:
                fn = lambda: self.interfaces[arm].compile_doc(doc)  # noqa
            if count:
                kv = self._timed(arm, fn)
                self.bytes[arm] += self.e.nbytes(
                    kv if arm == "modular" else kv[0])
            else:
                kv = fn()
            if not count:
                return kv
            store[key] = kv
        return store[key]

    def past(self, arm, docs, count=True):
        if arm == "text":
            return None
        if arm == "prefix":
            key = sha("\x00".join(docs))
            if count and key not in self.bundles["prefix"]:
                self.bundles["prefix"].add(key)
                kv = self._timed("prefix",
                                 lambda: self.e.compile_prefix(docs))
                self.bytes["prefix"] += self.e.nbytes(kv)
                return kv
            return self.e.compile_prefix(docs)
        if arm in self.batched:
            store = self.docs[arm]
            missing = sorted({d for d in docs if sha(d) not in store})
            comp = self.interfaces[arm].c
            if missing and count:
                arts = self._timed(arm, lambda: comp.compile_docs(missing))
                self.compiles[arm] += len(missing) - 1
                for d, art in zip(missing, arts):     # art = (kv, start)
                    store[sha(d)] = art
                    self.bytes[arm] += self.e.nbytes(art[0])
            elif missing:
                fresh = dict(zip(missing, comp.compile_docs(missing)))
                return self.interfaces[arm].assemble(
                    [fresh[d] if d in fresh else store[sha(d)]
                     for d in docs])
        kvs = [self.doc_kv(arm, d, count) for d in docs]
        if arm == "modular":
            return self.e.assemble(kvs)
        return self.interfaces[arm].assemble(kvs)


def run_arm(engine, world, arm, docs, question, max_new, count=True):
    ids, _ = engine.bundle_ids(docs)
    header = list(engine.layout.header_ids)
    if arm == "none":
        ids, past = header, None
    else:
        past = world.past(arm, docs, count)
    if past is not None and past[0][0].shape[2] != len(ids):
        # Compressed artifacts: the knowledge occupies kv_len positions;
        # the filler ids are covered by the cache and never processed.
        ids = header + [0] * (past[0][0].shape[2] - len(header))
    full = ids + engine.layout.question_ids(question)
    text, ttft, total, n = engine.generate(full, past=past, max_new=max_new)
    kv_len = past[0][0].shape[2] if past else 0
    return {"answer": answer(text), "reply": text, "ttft_s": ttft,
            "gen_s": total, "new_tokens": n, "kv_len": kv_len,
            "prompt_len": len(full)}


def load_interfaces(engine, specs):
    out = {}
    for spec in specs:
        name, rest = spec.split("=", 1)
        kind, path = rest.split(":", 1)
        import interfaces
        out[name] = interfaces.load(engine, kind, path)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    parser.add_argument("out")
    parser.add_argument("--split", default="dev")
    parser.add_argument("--templates", default=None)
    parser.add_argument("--seeds", required=True)
    parser.add_argument("--arms", default="none,text,prefix,modular,symbolic")
    parser.add_argument("--cf", default="text,modular")
    parser.add_argument("--interface", action="append", default=[])
    parser.add_argument("--max-new", type=int, default=768)
    parser.add_argument("--width", type=int, default=0)
    parser.add_argument("--order", default="retrieval",
                        choices=("retrieval", "canonical"))
    parser.add_argument("--batched", action="append", default=[])
    args = parser.parse_args()

    engine = Engine(args.model_dir)
    digest_start = engine.parameter_digest()
    interfaces = load_interfaces(engine, args.interface)
    arms = args.arms.split(",") + list(interfaces)
    cf_arms = [a for a in args.cf.split(",") if a] + list(interfaces)
    model_arms = [a for a in arms if a != "symbolic"]
    results = {"model_dir": args.model_dir, "split": args.split,
               "templates": args.templates or args.split,
               "width": args.width or None,
               "order": args.order, "batched": args.batched,
               "arms": arms, "cf_arms": cf_arms,
               "interfaces": {n: i.identity() for n, i in
                              interfaces.items()},
               "parameter_sha256_start": digest_start,
               "header_tokens": len(engine.layout.header_ids),
               "questions": [], "worlds": []}
    start = time.time()
    for seed in [int(s) for s in args.seeds.split(",")]:
        w = suite.build_world(seed, args.split, args.templates)
        world = World(engine, interfaces, args.batched)
        for q in w["questions"]:
            if args.width:
                q = suite.widen(w, q, args.width)
            docs = suite.docs_for(w, q)
            perm = list(range(len(docs)))
            if args.order == "canonical":
                perm = sorted(perm, key=lambda i: sha(docs[i]))
                docs = [docs[i] for i in perm]
            row = {"seed": seed, "question_id": q["id"],
                   "workload": q["workload"], "phase": q["phase"],
                   "expected": q["expected"], "arms": {},
                   "counterfactual": None,
                   "doc_tokens": [len(engine.layout.doc_ids(d))
                                  for d in docs]}
            for arm in model_arms:
                row["arms"][arm] = run_arm(engine, world, arm, docs,
                                           q["question"], args.max_new)
            if "symbolic" in arms:
                got = suite.symbolic_answer(q["question"], docs)
                row["arms"]["symbolic"] = {
                    "answer": None if got is None else str(got)}
            cf = suite.counterfactual(w, q)
            if cf and cf_arms:
                cf_docs, cf_expected = cf
                cf_docs = [cf_docs[i] for i in perm]
                row["counterfactual"] = {"expected": cf_expected, "arms": {}}
                for arm in cf_arms:
                    r = run_arm(engine, world, arm, cf_docs, q["question"],
                                args.max_new, count=False)
                    row["counterfactual"]["arms"][arm] = {
                        "answer": r["answer"], "reply": r["reply"]}
            results["questions"].append(row)
        results["worlds"].append({
            "seed": seed, "documents": len(w["documents"]),
            "doc_tokens": {n: len(engine.layout.doc_ids(t))
                           for n, t in w["documents"].items()},
            "compiles": dict(world.compiles),
            "compile_s": dict(world.compile_s),
            "artifact_bytes": dict(world.bytes),
            "unique_bundles": len(world.bundles["prefix"])})
        print("seed %d done %.0fs" % (seed, time.time() - start), flush=True)
        with open(args.out, "w") as handle:
            json.dump(results, handle, indent=1)
    results["parameter_sha256_end"] = engine.parameter_digest()
    results["backbone_unchanged"] = (results["parameter_sha256_end"]
                                     == digest_start)
    results["elapsed_s"] = time.time() - start
    with open(args.out, "w") as handle:
        json.dump(results, handle, indent=1)
    summarize(results)


def contrast(rows, score, arm, base):
    per = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        world = per[row["seed"]]
        world[0] += score(row, arm)
        world[1] += score(row, base)
        world[2] += 1
    deltas = [(v[0] - v[1]) / v[2] for _, v in sorted(per.items())]
    ci = interval(deltas, 2000, 20261210)["ci95"] if len(deltas) > 1 \
        else None
    ci = ci or [deltas[0], deltas[0]]
    return "%+.3f [%+.3f, %+.3f]" % (sum(deltas) / len(deltas), ci[0], ci[1])


def summarize(results):
    rows = results["questions"]
    arms = results["arms"]

    def right(row, arm):
        return int(row["arms"][arm]["answer"] == row["expected"])

    print("ACCURACY n=%d %s" % (len(rows), " ".join(
        "%s=%.3f" % (a, sum(right(r, a) for r in rows) / len(rows))
        for a in arms)))
    for w in suite.WORKLOADS:
        sub = [r for r in rows if r["workload"] == w]
        if sub:
            print("  %-10s n=%3d %s" % (w, len(sub), " ".join(
                "%s=%d" % (a, sum(right(r, a) for r in sub)) for a in arms)))
    cf = [r for r in rows if r["counterfactual"]]

    def follow(row, arm):
        return int(row["counterfactual"]["arms"][arm]["answer"]
                   == row["counterfactual"]["expected"])

    def original(row, arm):
        return int(row["counterfactual"]["arms"][arm]["answer"]
                   == row["expected"])
    if cf:
        cfa = results["cf_arms"]
        print("COUNTERFACTUAL n=%d follow %s | original %s" % (
            len(cf),
            " ".join("%s=%.3f" % (a, sum(follow(r, a) for r in cf) / len(cf))
                     for a in cfa),
            " ".join("%s=%.3f" % (a, sum(original(r, a) for r in cf)
                                  / len(cf)) for a in cfa)))
    if "prefix" in arms and "text" in arms:
        same = sum(r["arms"]["prefix"]["answer"] == r["arms"]["text"]
                   ["answer"] for r in rows)
        same_reply = sum(r["arms"]["prefix"]["reply"] == r["arms"]["text"]
                         ["reply"] for r in rows)
        print("AGREEMENT prefix text answers=%d/%d replies=%d/%d"
              % (same, len(rows), same_reply, len(rows)))
    for a in arms:
        if a in ("text", "none", "symbolic") or "text" not in arms:
            continue
        print("CONTRAST %s-text accuracy %s" % (a, contrast(rows, right, a,
                                                            "text")))
        if cf and a in results["cf_arms"] and "text" in results["cf_arms"]:
            print("CONTRAST %s-text follow   %s" % (a, contrast(
                cf, follow, a, "text")))
    for a in arms:
        if a == "symbolic":
            continue
        t = [r["arms"][a]["ttft_s"] for r in rows]
        kv = [r["arms"][a]["kv_len"] for r in rows]
        print("TIMING %s ttft_median=%.1fms gen_mean=%.2fs kv_len_mean=%.0f"
              % (a, 1e3 * sorted(t)[len(t) // 2],
                 sum(r["arms"][a]["gen_s"] for r in rows) / len(rows),
                 sum(kv) / len(kv)))
    worlds = results["worlds"]
    for a in sorted({k for w in worlds for k in w["compiles"]}):
        print("ARTIFACTS %s compiles=%d compile_s=%.2f bytes_per_world=%.1fMB"
              % (a, sum(w["compiles"].get(a, 0) for w in worlds),
                 sum(w["compile_s"].get(a, 0) for w in worlds),
                 sum(w["artifact_bytes"].get(a, 0) for w in worlds)
                 / len(worlds) / 1e6))
    print("BACKBONE unchanged=%s" % results.get("backbone_unchanged"))


if __name__ == "__main__":
    main()
