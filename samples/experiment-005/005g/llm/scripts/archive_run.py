#!/usr/bin/env python3
"""Archive a 005G.2 run into the repository, or restore its reply cache.

archive IVIK_HOME RUN_ID DEST
    Copies config/state/report, the run's stdout/stderr logs if given, every
    world's result.json and learned store (gzipped), and every cached model
    reply the run used (extraction and reading) as replies.jsonl.gz. Study
    directories are not copied: they regenerate from the seeds.

restore DEST IVIK_HOME
    Writes the archived replies back into IVIK_HOME/acquisition/cache, so
    `run-acquisition --replay` reproduces the run with no model calls (the
    replay needs a run directory: copy DEST/config.json to
    IVIK_HOME/acquisition/<RUN_ID>/config.json first).
"""

import gzip
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__),
                                                *[".."] * 5)))


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def archive(home, run_id, dest, *logs):
    from ivik.acquisition import schema
    from ivik.acquisition.clients import AnthropicClient, LocalClient, request_key
    from ivik.acquisition.study import FRONTIER_MODEL
    from ivik.knowledge.corpus import load_corpus
    root = os.path.join(home, "acquisition")
    run = os.path.join(root, run_id)
    os.makedirs(dest, exist_ok=True)
    for name in ("config.json", "state.json", "report.json"):
        shutil.copy(os.path.join(run, name), dest)
    for log in logs:
        shutil.copy(log, dest)
    config = load(os.path.join(run, "config.json"))
    keys = []
    model = (config.get("local_model") or {}).get("model_file")
    for seed in config["seeds"]:
        world = os.path.join(run, "worlds", str(seed))
        out = os.path.join(dest, "worlds", str(seed))
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(world, "result.json"), "rb") as src, \
                gzip.open(os.path.join(out, "result.json.gz"), "wb") as dst:
            shutil.copyfileobj(src, dst)
        for name in os.listdir(world):
            if name.startswith("store-") and name not in (
                    "store-oracle", "store-deterministic"):
                with open(os.path.join(world, name, "knowledge.json"), "rb") as src, \
                        gzip.open(os.path.join(out, name + ".json.gz"), "wb") as dst:
                    shutil.copyfileobj(src, dst)
        result = load(os.path.join(world, "result.json"))
        for data in result["arms"].values():
            keys += [("read", r["request_key"]) for r in data["rows"]
                     if "request_key" in r]
        clients = []
        if model and "local-llm" in result["extraction"]:
            clients.append(LocalClient(None, model))
        if "frontier" in result["extraction"]:
            class paid:
                backend = "anthropic"
                model = config.get("frontier_model", FRONTIER_MODEL)
                request = AnthropicClient.request
            clients.append(paid())
        corpus = os.path.join(world, "study", "public", "v4", "corpus")
        for client in clients:
            for document in load_corpus(corpus):
                keys.append(("extract", request_key(client.request(
                    schema.INSTRUCTION, schema.user_content(document),
                    schema.CLAIMS_SCHEMA, 4096))))
    seen = set()
    count = 0
    with gzip.open(os.path.join(dest, "replies.jsonl.gz"), "wt",
                   encoding="utf-8") as handle:
        for role, key in keys:
            if (role, key) in seen:
                continue
            seen.add((role, key))
            entry = load(os.path.join(root, "cache", role, key[:2], key + ".json"))
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    print("ARCHIVED %s replies=%d dest=%s" % (run_id, count, dest))


def restore(dest, home):
    root = os.path.join(home, "acquisition", "cache")
    count = 0
    with gzip.open(os.path.join(dest, "replies.jsonl.gz"), "rt",
                   encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            path = os.path.join(root, entry["role"], entry["key"][:2],
                                entry["key"] + ".json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as out:
                json.dump(entry, out, ensure_ascii=False)
                out.write("\n")
            count += 1
    print("RESTORED replies=%d into %s" % (count, root))


if __name__ == "__main__":
    if sys.argv[1] == "archive":
        archive(*sys.argv[2:])
    elif sys.argv[1] == "restore":
        restore(*sys.argv[2:4])
    else:
        raise SystemExit(__doc__)
