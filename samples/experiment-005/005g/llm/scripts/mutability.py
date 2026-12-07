#!/usr/bin/env python3
"""Mutability of a learned store: incremental ingestion and one edit.

For one world of a finished 005G.2 run (local-llm extractor, reply cache):
  1. Stream the corpus year by year into ONE store directory and count, per
     step, the documents the extractor had to read (store cache misses).
  2. Compare the final streamed store with a fresh batch acquisition
     (byte-identical knowledge.json expected).
  3. Edit one document (swap a fact sentence's object for another settlement
     of the world), re-acquire, and record: extraction calls (expected 1),
     the changed claims, and the as-of fact for the edited subject.
Model calls go through the same reply cache, so steps 1-2 are free replays;
the edited document costs one live local call.

Usage: mutability.py IVIK_HOME RUN_ID SEED OUT_JSON
"""

import filecmp
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__),
                                                *[".."] * 5)))


def main(home, run_id, seed, out_json):
    os.environ["IVIK_HOME"] = home
    from ivik.acquisition import study
    from ivik.acquisition.clients import LocalClient, ReplyCache, local_url
    from ivik.knowledge.corpus import load_corpus
    from ivik.knowledge.store import acquire, facts, load_store, _lookup
    root = os.path.join(home, "acquisition")
    config = study._read_json(os.path.join(root, run_id, "config.json"))
    corpus = os.path.join(root, run_id, "worlds", seed, "study", "public",
                          "v4", "corpus")
    client = LocalClient(local_url(), config["local_model"]["model_file"])
    cache = ReplyCache(os.path.join(root, "cache"))
    work = tempfile.mkdtemp(prefix="mutability-")
    out = {"run": run_id, "seed": int(seed), "steps": []}
    try:
        documents = load_corpus(corpus)
        years = sorted({d.year for d in documents})
        stream = os.path.join(work, "stream-corpus")
        os.makedirs(stream)
        store = os.path.join(work, "store")
        for year in years:
            for d in documents:
                if d.year == year:
                    shutil.copy(os.path.join(corpus, d.name), stream)
            stats = {k: 0 for k in ("documents", "calls_live", "input_tokens",
                                    "output_tokens", "truncated", "malformed",
                                    "unprovenanced", "invalid", "ungrounded",
                                    "claims_proposed")}
            stats.update(latency_ms=0.0, cost_usd=0.0)
            fn = study._llm_extract_fn(client, cache, stats)
            _path, info = acquire(stream, store, "local-llm", extract=fn)
            out["steps"].append({"year": year, "documents": info["documents"],
                                 "extracted_now": stats["documents"],
                                 "update": info["update"],
                                 "claims": info["claims"]})
        batch = os.path.join(work, "batch")
        s2 = {k: 0 for k in ("documents", "calls_live", "input_tokens",
                             "output_tokens", "truncated", "malformed",
                             "unprovenanced", "invalid", "ungrounded",
                             "claims_proposed")}
        s2.update(latency_ms=0.0, cost_usd=0.0)
        acquire(corpus, batch, "local-llm",
                extract=study._llm_extract_fn(client, cache, s2))
        out["stream_equals_batch"] = filecmp.cmp(
            os.path.join(store, "knowledge.json"),
            os.path.join(batch, "knowledge.json"), shallow=False)
        out["total_extracted_streaming"] = sum(s["extracted_now"]
                                               for s in out["steps"])
        # Edit: find an asserted lives_in sentence naming its subject, and
        # move that person to another settlement of the world.
        before = load_store(store)
        target = None
        settlements = sorted({c["object"] for c in before["claims"]
                              if c["predicate"] == "lives_in"})
        for claim in before["claims"]:
            prov = claim["provenance"][0]
            if (claim["predicate"] == "lives_in" and claim["modality"] == "asserted"
                    and claim["subject"] in prov["text"]
                    and claim["object"] in prov["text"]):
                other = next(s for s in settlements if s != claim["object"])
                target = (claim, prov, other)
                break
        if target is None:
            raise SystemExit("no editable lives_in sentence found")
        claim, prov, other = target
        path = os.path.join(stream, prov["document"])
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        line = lines[prov["line"] - 1]
        new_sentence = prov["text"].replace(claim["object"], other)
        lines[prov["line"] - 1] = (line[:prov["start"]] + new_sentence
                                   + line[prov["end"]:])
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
        s3 = {k: 0 for k in s2}
        s3.update(latency_ms=0.0, cost_usd=0.0)
        _path, info = acquire(stream, store, "local-llm",
                              extract=study._llm_extract_fn(client, cache, s3))
        after = load_store(store)
        entity, _d, _c = _lookup(after, claim["subject"])
        found, conflicts = facts(after, entity, None)
        out["edit"] = {
            "document": prov["document"], "subject": claim["subject"],
            "old_object": claim["object"], "new_object": other,
            "old_sentence": prov["text"], "new_sentence": new_sentence,
            "update": info["update"], "extracted_now": s3["documents"],
            "live_calls": s3["calls_live"],
            "latency_ms": s3["latency_ms"],
            "claims_before": len(before["claims"]),
            "claims_after": len(after["claims"]),
            "lives_in_after": [f[1] for f in found if f[0] == "lives_in"],
            "lives_in_conflicts": [c[1] for c in conflicts if c[0] == "lives_in"],
            "new_object_from_edited_doc": any(
                c["subject"] == claim["subject"] and c["predicate"] == "lives_in"
                and c["object"] == other
                and c["provenance"][0]["document"] == prov["document"]
                for c in after["claims"]),
            "other_sources_for_old_object": sorted({
                "%s:%d" % (c["provenance"][0]["document"],
                           c["provenance"][0]["line"])
                for c in after["claims"]
                if c["subject"] == claim["subject"]
                and c["predicate"] == "lives_in"
                and c["object"] == claim["object"]}),
            "old_object_still_from_edited_doc": any(
                c["subject"] == claim["subject"] and c["predicate"] == "lives_in"
                and c["object"] == claim["object"]
                and c["provenance"][0]["document"] == prov["document"]
                and c["provenance"][0]["line"] == prov["line"]
                for c in after["claims"])}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(out_json, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "steps"},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:5])
