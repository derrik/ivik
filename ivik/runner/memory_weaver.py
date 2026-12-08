"""Experiment 006B: measured local BGE and one common language-model reader.

Only loopback inference is supported. No paid client or mocked embedder.
The 005G.2 reference retrieval and isolated-memory comparisons are reported
separately because their query interfaces and evidence formats differ.
"""

import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import time

from ivik.acquisition.clients import LocalClient, ReplyCache, cached_call, local_identity, request_key
from ivik.acquisition.study import (
    Packer, question_records, raw_items, reader_request, score_reply, store_items, token_counter)
from ivik.candidates.embed import TorchModelEmbedder
from ivik.knowledge.corpus import load_corpus
from ivik.knowledge.evaluate import load_annotations
from ivik.llm.http_provider import loopback
from ivik.runner.comprehension import _Index, _connected_rank, _entity_matchers
from ivik.runner.memory_isolation import (
    ARCHIVE, DEFAULT_OUT, PROTOCOL, ROOT, hardware, prepare_world, sha_file,
    snapshot_sources, source_hashes, write_gzip, write_json)

REFERENCE_ARMS = ("raw-bm25", "raw-bge", "normalized-local", "connected-local", "connected-oracle")


def verify_bge(environ=None):
    from ivik.retrieval.models import BY_KEY, model_status
    env = os.environ if environ is None else environ
    spec = BY_KEY["bge-small"]
    root = Path(env["IVIK_MODEL_DIR"]) / "bge-small"
    manifest = json.loads((root / "manifest.json").read_text())
    if (model_status("bge-small", env) != "verified" or
            manifest.get("repo") != spec.repo or manifest.get("revision") != spec.revision or
            set(manifest.get("files", {})) != set(spec.files)):
        raise ValueError("BGE artifact is not the complete pinned model")
    return {"repo": spec.repo, "revision": spec.revision,
            "files_sha256": manifest["files"], "manifest_sha256": sha_file(root / "manifest.json")}


def verify_local(url):
    if not loopback(url):
        raise ValueError("only local loopback inference is authorized")
    identity = local_identity(url)
    pinned = json.loads((ROOT / "samples/experiment-005/005g/llm/frozen-heldout-local.json").read_text())["local_model"]
    for field in ("model_file", "model_bytes", "build", "n_ctx"):
        if identity.get(field) != pinned[field]:
            raise ValueError(f"local model {field} differs from 005G.2")
    identity["model_sha256"] = sha_file(identity["model_path"])
    if identity["model_sha256"] != pinned["model_sha256"]:
        raise ValueError("local model weight hash differs from 005G.2")
    return identity


class MeasuredReader:
    def __init__(self, url, identity, directory):
        self.identity = {k: identity[k] for k in ("model_sha256", "build", "model_file", "n_ctx")}
        self.client = LocalClient(url, "local", timeout=300)
        self.cache = ReplyCache(str(directory / "replies"))
        self.calls = []

    def read(self, question, evidence):
        public = {k: question[k] for k in ("text", "as_of")}
        request = reader_request(self.client, public, evidence)
        request["artifact_identity"] = self.identity
        request["cache_protocol"] = "006B-real-local-v1"
        start = time.perf_counter()
        reply, cached = cached_call(self.cache, "read", self.client, request)
        elapsed = (time.perf_counter() - start) * 1000
        if reply.get("outcome") != "ok":
            raise RuntimeError(f"reader failed: {reply.get('outcome')}")
        if not reply.get("served_model") or not reply.get("input_tokens"):
            raise RuntimeError("reader response lacks execution/usage identity")
        record = {"request_key": request_key(request), "cached": cached, "wall_ms": elapsed,
                  "live_service_ms": 0.0 if cached else reply["latency_ms"],
                  "cached_original_service_ms": reply["latency_ms"] if cached else 0.0,
                  "live_input_tokens": 0 if cached else reply["input_tokens"],
                  "live_output_tokens": 0 if cached else reply["output_tokens"],
                  "replayed_input_tokens": reply["input_tokens"] if cached else 0,
                  "replayed_output_tokens": reply["output_tokens"] if cached else 0,
                  "served_model": reply["served_model"], "outcome": reply["outcome"]}
        self.calls.append(record)
        return reply, record


def pack_exact(items, ranked, count, budget=256):
    """Count the actual complete rendered string, including all separators."""
    lines, chosen = [], []
    for i in ranked:
        line = Packer(count, budget).line(items[i])
        proposed = "\n".join([*lines, line])
        if count(proposed) > budget:
            break
        lines.append(line)
        chosen.append(i)
    text = "\n".join(lines)
    assert count(text) <= budget
    return text, chosen


def run_reference(seed, learned, oracle, corpus, study, reader, count, embedder):
    entities, claims, evidence = load_annotations(str(study / "private/annotations-delayed"))
    questions = question_records(str(study), evidence, entities, claims)
    raw = raw_items(load_corpus(str(corpus)))
    start = time.perf_counter()
    vectors = embedder.embed_many([i["rank"] for i in raw])
    document_ms = (time.perf_counter() - start) * 1000
    raw_index = _Index([i["rank"] for i in raw])
    acquired = {}
    for name, store in (("local", learned), ("oracle", oracle)):
        items = store_items(store)
        acquired[name] = (items, _Index([i["rank"] for i in items]), _entity_matchers(store))
    rows, query_embedding_ms = [], 0.0
    query_vectors = {}
    # Same questions and reader for every architecture; no expected/proof in ranking.
    for arm in REFERENCE_ARMS:
        for q in questions:
            start = time.perf_counter()
            if arm.startswith("raw-"):
                items = raw
                visible = {i for i, item in enumerate(items) if item["published"] <= q["as_of"]}
                if arm == "raw-bge":
                    t = time.perf_counter()
                    vector = embedder.embed_query(q["text"])
                    query_embedding_ms += (time.perf_counter() - t) * 1000
                    query_vectors[q["id"]] = vector
                    scores = {i: sum(a * b for a, b in zip(vector, vectors[i])) for i in visible}
                    ranked = sorted(visible, key=lambda i: (-scores[i], i))
                else:
                    ranked = raw_index.rank(q["text"], visible)
            else:
                items, index, matchers = acquired["oracle" if arm.endswith("oracle") else "local"]
                visible = {i for i, item in enumerate(items)
                           if max(item["published"], item["effective"]) <= q["as_of"]}
                ranked = (_connected_rank(q["text"], items, index, matchers, visible)
                          if arm.startswith("connected") else index.rank(q["text"], visible))
            text, chosen = pack_exact(items, ranked, count)
            package_ms = (time.perf_counter() - start) * 1000
            reply, runtime = reader.read(q, text)
            outcome, answer, strict, lenient = score_reply(q, reply)
            rows.append({"seed": seed, "arm": arm, "id": q["id"], "question": q["text"],
                         "as_of": q["as_of"], "category": q["category"],
                         "answerable": q["answerable"], "multihop": q["multihop"],
                         "expected": q["expected"], "accepted": q["accepted"], "answer": answer,
                         "strict": strict, "lenient": lenient, "outcome": outcome,
                         "evidence": text, "tokens": count(text), "chosen": chosen,
                         "package_ms": package_ms, "runtime": runtime})
        print(f"Weaver reference seed={seed} arm={arm} done", flush=True)
    embedding = {"runtime": "transformers-forward", "device": embedder._device,
                 "dtype": str(next(embedder._model.parameters()).dtype),
                 "documents": len(raw), "queries": len(query_vectors),
                 "document_embedding_ms": document_ms, "query_embedding_ms": query_embedding_ms,
                 "vectors_sha256": hashlib.sha256(json.dumps([vectors, query_vectors], sort_keys=True).encode()).hexdigest(),
                 "matrix_bytes_fp32": 4 * len(raw) * embedder.dim}
    return rows, embedding


def selected_mechanism_rows(result):
    for arm, block in result["arms"].items():
        selected = []
        for stratum in ("recall", "composition", "absent"):
            selected += [r for r in block["rows"] if r["phase"] == "recall"
                         and r["stratum"] == stratum
                         and (r["expected"] is not None or stratum == "absent")][:4]
        for phase in ("before", "update", "rollback", "forget"):
            selected += [r for r in block["rows"] if r["phase"] == phase][:6]
        yield arm, selected


def run_mechanism(seed, source, directory, reader, count):
    result = json.loads(gzip.decompress((directory / "mechanism" / f"{source}-{seed}.json.gz").read_bytes()))
    rows = []
    for arm, selected in selected_mechanism_rows(result):
        for r in selected:
            q = {"text": r["question"], "as_of": r["as_of"], "expected": r["expected"],
                 "accepted": [r["expected"]] if r["expected"] else [],
                 "answerable": r["expected"] is not None}
            if count(r["evidence"]) > 256:
                raise ValueError("memory package exceeds common evidence budget")
            reply, runtime = reader.read(q, r["evidence"])
            outcome, answer, strict, _ = score_reply(q, reply)
            rows.append({"seed": seed, "source": source, "arm": arm,
                         **{k: r[k] for k in ("id", "question", "as_of", "phase", "stratum", "expected", "evidence", "tokens")},
                         "mechanism_value": r["actual"], "answer": answer,
                         "strict": strict, "outcome": outcome, "runtime": runtime})
        print(f"Weaver memory seed={seed} source={source} arm={arm} done", flush=True)
    return rows


def fraction(rows, field="strict"):
    return {"numerator": sum(r[field] for r in rows), "denominator": len(rows),
            "rate": sum(r[field] for r in rows) / len(rows) if rows else None}


def summarize_reference(rows):
    return {arm: {"supported": fraction([r for r in rows if r["arm"] == arm and r["answerable"]]),
                  "composition": fraction([r for r in rows if r["arm"] == arm and r["answerable"] and r["multihop"]]),
                  "abstention": fraction([r for r in rows if r["arm"] == arm and not r["answerable"]])}
            for arm in REFERENCE_ARMS}


def summarize_mechanism(rows):
    out = {}
    for source in ("local-llm", "oracle"):
        out[source] = {}
        for arm in ("sparse", "connected", "matrix", "hybrid"):
            selected = [r for r in rows if r["source"] == source and r["arm"] == arm]
            summary = {}
            for stratum in ("recall", "composition", "absent"):
                summary[stratum] = fraction([r for r in selected if r["phase"] == "recall" and r["stratum"] == stratum])
            for phase in ("update", "rollback", "forget"):
                summary[phase] = fraction([r for r in selected if r["phase"] == phase and r["id"] == "target"])
            out[source][arm] = summary
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--url", default=os.environ.get("IVIK_LOCAL_LLM_URL"))
    args = parser.parse_args()
    if not args.url:
        raise SystemExit("set IVIK_LOCAL_LLM_URL or --url to the pinned loopback model")
    dest = args.out / "weaver"
    if (dest / "report.json").exists():
        raise SystemExit("completed output exists; choose another --out")
    started = time.perf_counter()
    count, tokenizer_hash = token_counter()
    bge_identity = verify_bge()
    print("Verifying local GGUF weights", flush=True)
    identity = verify_local(args.url)
    import torch
    import transformers
    torch.set_num_threads(2)
    os.environ["IVIK_EMBED_DEVICE"] = "cpu"
    embedder = TorchModelEmbedder("bge-small")
    smoke_start = time.perf_counter()
    smoke = embedder.embed_many(["A city beside a river.", "An experiment in astronomy."])
    if (len(smoke) != 2 or len(smoke[0]) != 384 or smoke[0] == smoke[1] or
            not all(math.isfinite(v) for row in smoke for v in row)):
        raise RuntimeError("BGE forward smoke failed")
    seeds = json.loads((ARCHIVE / "heldout/config.json").read_text())["seeds"][:2]
    config = {"schema": "ivik.memory-weaver-config/v1", "protocol_sha256": sha_file(PROTOCOL),
              "sources": source_hashes(), "models": {"bge": bge_identity, "reader": identity},
              "seeds": seeds, "tokenizer_sha256": tokenizer_hash, "evidence_budget": 256,
              "reader": {"shared_all_arms": True, "temperature": 0, "seed": 0, "max_tokens": 256},
              "torch": torch.__version__, "transformers": transformers.__version__,
              "bge_load_and_smoke_ms": (time.perf_counter() - smoke_start) * 1000,
              "bge_smoke": smoke, "paid_calls": 0}
    write_json(dest / "config.json", config)
    snapshot_sources(dest, config)
    reader = MeasuredReader(args.url, identity, dest)
    all_reference, all_mechanism, embedding, inputs = [], [], [], []
    for seed in seeds:
        learned, oracle, corpus, study, input_identity = prepare_world(seed, "heldout", args.out)
        inputs.append(input_identity)
        reference, emb = run_reference(seed, learned, oracle, corpus, study, reader, count, embedder)
        all_reference += reference
        embedding.append({"seed": seed, **emb})
        write_gzip(dest / f"reference-{seed}.json.gz", reference)
        for source in ("local-llm", "oracle"):
            records = run_mechanism(seed, source, args.out, reader, count)
            all_mechanism += records
            write_gzip(dest / f"memory-{source}-{seed}.json.gz", records)
    write_gzip(dest / "calls.json.gz", reader.calls)
    stats = {"calls_live": sum(not r["cached"] for r in reader.calls),
             "calls_cached": sum(r["cached"] for r in reader.calls)}
    for field in ("wall_ms", "live_service_ms", "cached_original_service_ms", "live_input_tokens",
                  "live_output_tokens", "replayed_input_tokens", "replayed_output_tokens"):
        stats[field] = sum(r[field] for r in reader.calls)
    report = {"schema": "ivik.memory-weaver-report/v1", "protocol": "retrospective two-world pilot",
              "config_sha256": sha_file(dest / "config.json"), "reference": summarize_reference(all_reference),
              "memory": summarize_mechanism(all_mechanism), "embedding": embedding, "reader_costs": stats,
              "inputs": inputs, "wall_seconds": time.perf_counter() - started, "hardware": hardware(),
              "paid_calls": 0, "cost_usd": 0, "max_evidence_tokens": max(
                  r["tokens"] for r in all_reference + all_mechanism),
              "artifacts": {p.name: sha_file(p) for p in sorted(dest.glob("*.gz"))}}
    write_json(dest / "report.json", report)
    print(dest / "report.json", flush=True)


if __name__ == "__main__":
    main()
