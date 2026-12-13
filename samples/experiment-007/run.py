#!/usr/bin/env python3
"""Run 007 on a set of worlds: build items, call the local model, score.

    run.py --split dev --seeds 1 2 3 --out RUN [--mock]

Writes, per world, ``RUN/<split>-<seed>/items.json`` (items and the
validator report) and ``outputs.jsonl`` (one row per item, condition and
mechanism), then ``RUN/config.json`` (model identity, prompt digests).
Every model reply is cached under ``$IVIK_EXP007_HOME/cache`` keyed by
the full request, so a re-run replays exactly and an interrupted run
resumes. ``--mock`` uses a deterministic offline client (pipeline test
only; its numbers mean nothing).
"""

import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mechanisms as M  # noqa: E402
import suite  # noqa: E402
from ivik.acquisition import schema as xschema  # noqa: E402
from ivik.acquisition.clients import (LocalClient, MockClient,  # noqa: E402
                                      ReplyCache, local_identity)
from ivik.llm.prompt import SYSTEM_PROMPT  # noqa: E402

CONDITIONS = ("package", "retrieved")
PER_CELL = 8


def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def prompt_digests():
    return {"l0_system": sha(SYSTEM_PROMPT), "l1_system": sha(M.L1_SYSTEM),
            "qp_system": sha(M.QP_SYSTEM), "qp_schema": sha(M.QP_SCHEMA),
            "l1_schema": sha(M.L1_SCHEMA), "l0_schema": sha(M.L0_SCHEMA),
            "extract": xschema.prompt_sha256(),
            "extract_version": xschema.PROMPT_VERSION}


def mock_reply(request):
    """Offline stand-in: abstains / extracts nothing (pipeline test)."""
    if request["schema"] is M.L1_SCHEMA or "check" in json.dumps(request["schema"]):
        return json.dumps({"check": "", "status": "unknown", "answer": None,
                           "citations": [], "confidence": 0.5})
    if "relations" in json.dumps(request["schema"]):
        return json.dumps({"subject": "x", "relations": ["lives_in"],
                           "premise": None})
    if "claims" in json.dumps(request["schema"]):
        return json.dumps({"claims": []})
    return json.dumps({"status": "abstain", "value": None})


def key_docs(world, item):
    """Documents holding any evidence about the facts the gold walk visits."""
    view = suite.View(world, item["edits"])
    g = suite.Gold(view)
    t, q = item["as_of"], item["query"]

    def docs_of(s, p):
        out = set()
        for c in view.by_sp.get((s, p), ()):
            for items in view.groups.get(c["claim_id"], {}).values():
                out.update(i["document"] for i in items)
        return out
    need = set()
    if q["kind"] == "chain":
        entity = q["subject"]
        for p in q["preds"]:
            need |= docs_of(entity, p)
            r = g.resolve(entity, p, t)
            if r.status != suite.KNOWN:
                break
            entity = r.value
    else:
        need |= docs_of(q["subject"], q["predicate"])
        r = g.resolve(q["subject"], q["predicate"], t)
        if r.status == suite.KNOWN and r.value == q["presumed"]:
            need |= docs_of(q["presumed"], q["downstream"])
    return sorted(n for n in need if n in view.docs)


def strip(out):
    keep = ("status", "value", "citations", "confidence", "gate", "parse_ok",
            "tokens", "cached")
    return {k: out[k] for k in keep if k in out}


def d_row(d):
    return {"status": d.status, "value": d.value, "reason": d.reason,
            "spans": [list(s) for s in d.spans]}


WORKERS = int(os.environ.get("IVIK_EXP007_WORKERS", "4"))


def prefetch(world, items, client, cache, log):
    """Issue every model request of a world concurrently (cache warm-up).
    The scoring pass then replays from the cache in item order, so the
    concurrency cannot change any result."""
    from concurrent.futures import ThreadPoolExecutor
    from ivik.acquisition.clients import cached_call, request_key
    todo = {}
    for item in items:
        view = suite.View(world, item["edits"])
        for doc in view.docs.values():
            req = client.request(xschema.INSTRUCTION, xschema.user_content(doc),
                                 xschema.CLAIMS_SCHEMA, M.EXTRACT_MAX_TOKENS)
            todo.setdefault(request_key(req), ("extract", req))
        for cond in CONDITIONS:
            if cond == "package":
                docs = suite.package(world, item)
            else:
                docs = suite.package(world, dict(item, docs=M.retrieve(view, item)))
            text, _ = suite.render_package(docs)
            from ivik.llm.prompt import user_message
            r0 = client.request(SYSTEM_PROMPT, user_message(
                item["question"], item["as_of"], text), M.L0_SCHEMA,
                M.L0_MAX_TOKENS)
            r1 = client.request(M.L1_SYSTEM, M.l1_user(item, text),
                                M.L1_SCHEMA, M.L1_MAX_TOKENS)
            todo.setdefault(request_key(r0), ("read-l0", r0))
            rq = M.qp_request(client, item)
            todo.setdefault(request_key(rq), ("parse", rq))
            todo.setdefault(request_key(r1), ("read-l1", r1))
    pending = [(role, req) for role, req in todo.values()
               if cache.get(role, req) is None]
    log("prefetch %d requests (%d already cached)" % (
        len(pending), len(todo) - len(pending)))
    began, done = time.time(), [0]

    def one(job):
        role, req = job
        for attempt in range(3):
            reply, _ = cached_call(cache, role, client, req)
            if reply.get("outcome") in ("ok", "refusal"):
                break
            time.sleep(5)
        done[0] += 1
        if done[0] % 50 == 0:
            log("  prefetched %d/%d  %.0fs" % (done[0], len(pending),
                                               time.time() - began))
    # extraction first (longest), readers after
    pending.sort(key=lambda j: j[0] != "extract")
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, pending))


def run_world(split, seed, out_dir, client, cache, log):
    world = suite.World(split, seed)
    report = {}
    items = suite.build_items(split, seed, PER_CELL, report)
    wdir = os.path.join(out_dir, "%s-%d" % (split, seed))
    os.makedirs(wdir, exist_ok=True)
    with open(os.path.join(wdir, "items.json"), "w") as h:
        json.dump({"items": items, "validation": report}, h, indent=1)
    extractor = M.Extractor(client, cache)
    prefetch(world, items, client, cache, log)
    rows = []
    path = os.path.join(wdir, "outputs.jsonl")
    began = time.time()
    store_cache = {}
    for n, item in enumerate(items):
        view = suite.View(world, item["edits"])
        years = dict(view.years)
        query = M.parse_question(item["question"])
        query_llm = M.parse_question_llm(client, cache, item)
        kd = key_docs(world, item)
        # the store: extracted ledger over the whole (edited) corpus
        skey = json.dumps(item["edits"], sort_keys=True)
        if skey not in store_cache:
            docs_all = [view.docs[nm] for nm in sorted(view.docs)]
            store_cache.clear()
            store_cache[skey] = (M.extracted_ledger(extractor, docs_all),
                                 M.oracle_ledger(world, view, view.docs))
        store_ext, store_or = store_cache[skey]
        row = {"id": item["id"], "cell": item["cell"], "world": "%s-%d" % (
            split, seed), "parsed": query is not None, "key_docs": kd,
            "query_llm": query_llm,
            "conditions": {}}
        row["conditions"]["store"] = {
            "D-ext": d_row(M.d_answer(store_ext, query, item["as_of"])),
            "D-oracle": d_row(M.d_answer(store_or, query, item["as_of"])),
            "D-ext-qp": d_row(M.d_answer(store_ext, query_llm, item["as_of"])),
            "ablations": {cap: {
                "D-ext": d_row(M.d_answer(store_ext, query, item["as_of"],
                                          dict(M.FULL, **{cap: False}))),
                "D-oracle": d_row(M.d_answer(store_or, query, item["as_of"],
                                             dict(M.FULL, **{cap: False})))}
                for cap in M.CAPABILITIES}}
        for cond in CONDITIONS:
            if cond == "package":
                docs = suite.package(world, item)
            else:
                names = M.retrieve(view, item)
                docs = suite.package(world, dict(item, docs=names))
            names = [d.name for d in docs]
            text, index = suite.render_package(docs)
            l0 = M.read_l0(client, cache, item, text)
            l1 = M.read_l1(client, cache, item, text)
            led_ext = M.extracted_ledger(extractor, docs)
            led_or = M.oracle_ledger(world, view, names)
            d_ext = M.d_answer(led_ext, query, item["as_of"])
            d_or = M.d_answer(led_or, query, item["as_of"])
            light = M.h_light(l1, item, index, years)
            full = M.h_full(light, d_ext, led_ext)
            abl = {}
            for cap in M.CAPABILITIES:
                caps = dict(M.FULL, **{cap: False})
                de = M.d_answer(led_ext, query, item["as_of"], caps)
                do = M.d_answer(led_or, query, item["as_of"], caps)
                abl[cap] = {"D-ext": d_row(de), "D-oracle": d_row(do),
                            "H-full": strip(M.h_full(light, de, led_ext))}
            cited = {}
            for name, o in (("L1", l1), ("H-light", light), ("H-full", full)):
                cited[name] = [list(index[c][:4]) for c in o["citations"]
                               if c in index]
            row["conditions"][cond] = {
                "docs": names,
                "retrieval_complete": set(kd) <= set(names),
                "retrieval_recall": (len(set(kd) & set(names)) / len(kd))
                if kd else None,
                "L0": strip(l0), "L1": strip(l1), "H-light": strip(light),
                "H-full": strip(full), "D-ext": d_row(d_ext),
                "D-oracle": d_row(d_or), "cited_spans": cited,
                "D-ext-qp": d_row(M.d_answer(led_ext, query_llm,
                                             item["as_of"])),
                "ablations": abl}
        rows.append(row)
        with open(path, "a" if n else "w") as h:
            h.write(json.dumps(row) + "\n")
        if (n + 1) % 11 == 0:
            log("%s-%d  %d/%d items  %.0fs  extract %s" % (
                split, seed, n + 1, len(items), time.time() - began,
                json.dumps(extractor.stats)))
    with open(os.path.join(wdir, "extraction.json"), "w") as h:
        json.dump(extractor.stats, h, indent=1)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=("dev", "heldout"))
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    cache_root = os.path.join(suite.H8, "cache-mock" if a.mock else "cache")
    cache = ReplyCache(cache_root)
    if a.mock:
        client = MockClient(mock_reply)
        identity = {"model_file": "mock"}
    else:
        url = os.environ.get("IVIK_LOCAL_LLM_URL",
                             "http://127.0.0.1:8082/v1/chat/completions")
        identity = local_identity(url)
        client = LocalClient(url, identity["model_file"])
    config = {"split": a.split, "seeds": a.seeds, "per_cell": PER_CELL,
              "world_args": suite.WORLD_ARGS, "model": identity,
              "prompts": prompt_digests(), "retrieve_k": M.RETRIEVE_K,
              "cache": cache_root, "mock": a.mock,
              "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(os.path.join(a.out, "config.json"), "w") as h:
        json.dump(config, h, indent=1)

    def log(msg):
        line = time.strftime("%H:%M:%S ") + msg
        print(line, flush=True)
    for seed in a.seeds:
        run_world(a.split, seed, a.out, client, cache, log)
        log("world %s-%d done" % (a.split, seed))
    config["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(os.path.join(a.out, "config.json"), "w") as h:
        json.dump(config, h, indent=1)


if __name__ == "__main__":
    main()
