#!/usr/bin/env python3
"""Independent verification of a 005G.2 run (ga-NNNN), offline.

Written separately from ivik/acquisition/study.py; it shares only the
pinned tokenizer loader and the reply-cache file layout. For every reader
row it:
  1. finds the cached request and reply by the row's request key;
  2. re-extracts the package text from the request, checks its sha256
     against the row, re-counts its pinned-Qwen3 tokens (each line plus a
     newline) and checks the count and the budget;
  3. re-parses the reply with its own strict parser and re-scores it
     against private/v4/answers.json (strict: expected; lenient: accepted);
  4. checks the package text against the gold claim-bearing sentence
     (a text-level upper bound for 'factual').
For every LLM-extracted store it checks that each claim's provenance text
equals the corpus slice and that the cited sentence occurs in the cached
model reply for that document. Finally it scans the run for credentials.

Usage: verify_run.py IVIK_HOME RUN_ID OUT_DIR
"""

import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__),
                                                *[".."] * 5)))


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def canon(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def strict_parse(text):
    try:
        value = json.loads(text.strip())
    except Exception:
        return None
    if not isinstance(value, dict) or set(value) != {"status", "value"}:
        return None
    if value["status"] == "abstain" and value["value"] is None:
        return value
    if value["status"] == "answer" and isinstance(value["value"], str) \
            and value["value"].strip():
        return value
    return None


def main(home, run_id, out_dir):
    from ivik.runner.chronicle import load_tokens, tokenizer_path
    count = load_tokens(tokenizer_path())
    root = os.path.join(home, "acquisition")
    run = os.path.join(root, run_id)
    config = load(os.path.join(run, "config.json"))
    budget = config["token_budget"]
    checks = {k: [0, 0] for k in (
        "cache_entry", "question_in_prompt", "package_sha256",
        "package_tokens", "within_budget", "answer_reparse", "strict_rescore",
        "lenient_rescore", "factual_text_consistent", "provenance_slice",
        "claim_in_cached_reply", "extraction_cache_complete")}
    mismatches = []
    rescored = []

    def tick(name, ok, detail=None):
        checks[name][0] += 1
        checks[name][1] += bool(ok)
        if not ok and len(mismatches) < 200:
            mismatches.append({"check": name, "detail": detail})

    for seed in config["seeds"]:
        world = os.path.join(run, "worlds", str(seed))
        if not os.path.isfile(os.path.join(world, "result.json")):
            print("SKIP world %d (not finished)" % seed)
            continue
        study = os.path.join(world, "study")
        questions = {q["id"]: q for q in load(os.path.join(
            study, "public", "v4", "questions.json"))}
        answers = {a["id"]: a for a in load(os.path.join(
            study, "private", "v4", "answers.json"))}
        evidence = load(os.path.join(study, "private", "annotations-delayed",
                                     "evidence.json"))
        groups = {}
        for item in evidence:
            groups.setdefault((item["claim_id"], item["document"],
                               item["support_group"]), []).append(item)
        result = load(os.path.join(world, "result.json"))
        for arm, data in result["arms"].items():
            for row in data["rows"]:
                if "request_key" not in row:
                    continue
                key = row["request_key"]
                path = os.path.join(root, "cache", "read", key[:2], key + ".json")
                tick("cache_entry", os.path.isfile(path), [seed, arm, row["id"]])
                if not os.path.isfile(path):
                    continue
                entry = load(path)
                user = entry["request"]["user"]
                q = questions[row["id"]]
                tick("question_in_prompt",
                     user.endswith("As of year: %d\nQuestion: %s" % (
                         q["as_of"], q["question"])), [seed, arm, row["id"]])
                match = re.match(r"Documents:\n(.*)\n\nAs of year: ", user, re.S)
                package = match.group(1) if match else None
                sha = hashlib.sha256((package if package is not None
                                      else "\0none").encode("utf-8")).hexdigest()
                tick("package_sha256", sha == row["package_sha256"],
                     [seed, arm, row["id"]])
                tokens = sum(count(line + "\n") for line in package.split("\n")) \
                    if package else 0
                tick("package_tokens", tokens == row["tokens"],
                     [seed, arm, row["id"], tokens, row["tokens"]])
                tick("within_budget", tokens <= budget, [seed, arm, row["id"]])
                text = entry["reply"].get("text")
                answer = strict_parse(text) if entry["reply"].get(
                    "outcome") == "ok" and isinstance(text, str) else None
                tick("answer_reparse", answer == row.get("answer"),
                     [seed, arm, row["id"]])
                gold = answers[row["id"]]
                answerable = bool(gold.get("available") and gold.get("proof"))
                if answer is None:
                    strict = lenient = False
                elif not answerable:
                    strict = lenient = answer["status"] == "abstain"
                else:
                    strict = (answer["status"] == "answer"
                              and canon(answer["value"]) == canon(gold["expected"]))
                    accepted = {canon(a) for a in (gold.get("accepted")
                                                   or [gold["expected"]])}
                    lenient = (answer["status"] == "answer"
                               and canon(answer["value"]) in accepted)
                tick("strict_rescore", int(strict) == row["strict"],
                     [seed, arm, row["id"]])
                tick("lenient_rescore", int(lenient) == row["lenient"],
                     [seed, arm, row["id"]])
                if answerable and row["factual"] and package is not None:
                    # Every proof claim's claim-bearing sentence must occur
                    # in the package text for some visible support group.
                    ok = True
                    for claim in gold["proof"]:
                        cores = [g[-1]["text"] for k, g in groups.items()
                                 if k[0] == claim
                                 and g[0]["published"] <= q["as_of"]]
                        ok &= any(c in package for c in cores)
                    tick("factual_text_consistent", ok, [seed, arm, row["id"]])
                rescored.append({"world": seed, "arm": arm, "id": row["id"],
                                 "strict": int(strict), "lenient": int(lenient)})
        # Learned stores: provenance and traceability to the cached reply.
        for name in os.listdir(world):
            if not name.startswith("store-") or name in ("store-oracle",
                                                         "store-deterministic"):
                continue
            store = load(os.path.join(world, name, "knowledge.json"))
            corpus = os.path.join(study, "public", "v4", "corpus")
            lines = {}
            for doc in os.listdir(corpus):
                with open(os.path.join(corpus, doc), encoding="utf-8") as h:
                    lines[doc] = h.read().split("\n")
            cached_text = {}
            from ivik.acquisition import schema
            from ivik.acquisition.clients import (AnthropicClient,
                                                  LocalClient, request_key)
            from ivik.acquisition.study import FRONTIER_MODEL
            from ivik.knowledge.corpus import load_corpus
            if name == "store-frontier":
                # The paid client's request shape, without a broker or key.
                class client:
                    backend = "anthropic"
                    model = config.get("frontier_model", FRONTIER_MODEL)
                    request = AnthropicClient.request
                client = client()
            else:
                client = LocalClient(None, config["local_model"]["model_file"])
            for document in load_corpus(corpus):
                request = client.request(schema.INSTRUCTION,
                                         schema.user_content(document),
                                         schema.CLAIMS_SCHEMA, 4096)
                k = request_key(request)
                p = os.path.join(root, "cache", "extract", k[:2], k + ".json")
                tick("extraction_cache_complete", os.path.isfile(p),
                     [seed, document.name])
                if os.path.isfile(p):
                    cached_text[document.name] = load(p)["reply"]["text"] or ""
            for claim in store["claims"]:
                for prov in claim["provenance"]:
                    line = lines[prov["document"]][prov["line"] - 1]
                    tick("provenance_slice",
                         line[prov["start"]:prov["end"]] == prov["text"],
                         [seed, claim["id"]])
                    reply = cached_text.get(prov["document"], "")
                    tick("claim_in_cached_reply",
                         json.dumps(prov["text"], ensure_ascii=False)[1:-1]
                         in reply or prov["text"] in reply,
                         [seed, claim["id"]])
    # Credential scan: key-shaped strings anywhere in the run or the cache.
    pattern = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")
    hits = 0
    for base in (run, os.path.join(root, "cache")):
        for dirpath, _dirs, files in os.walk(base):
            for f in files:
                try:
                    with open(os.path.join(dirpath, f), encoding="utf-8",
                              errors="ignore") as h:
                        hits += len(pattern.findall(h.read()))
                except OSError:
                    pass
    os.makedirs(out_dir, exist_ok=True)
    summary = {"run": run_id, "checks": {k: {"checked": v[0], "passed": v[1]}
                                         for k, v in checks.items()},
               "credential_hits": hits, "mismatches": mismatches,
               "all_passed": all(v[0] == v[1] for v in checks.values())
               and hits == 0}
    with open(os.path.join(out_dir, "verification-%s.json" % run_id), "w") as h:
        json.dump(summary, h, indent=2)
    with open(os.path.join(out_dir, "rescored-%s.jsonl" % run_id), "w") as h:
        for r in rescored:
            h.write(json.dumps(r) + "\n")
    for k, v in checks.items():
        print("CHECK %s %d/%d" % (k, v[1], v[0]))
    print("CREDENTIAL_HITS %d" % hits)
    print("ALL_PASSED %s" % summary["all_passed"])


if __name__ == "__main__":
    main(*sys.argv[1:4])
