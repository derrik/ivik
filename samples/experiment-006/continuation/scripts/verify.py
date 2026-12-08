"""Offline hash, evidence, reply and independent scoring audit. No inference."""

import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[4]
DEST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ivik.acquisition.clients import request_key
from ivik.acquisition.study import score_reply, token_counter
from ivik.llm.prompt import user_message
from ivik.memory.associative import ARMS, json_bytes, positive_claims
from ivik.runner.memory_isolation import equal, metrics, rate, summarize, write_json
from ivik.runner.memory_weaver import summarize_reference, summarize_mechanism
from ivik.runner.lm_edit_poc import correct, summarize as summarize_lm


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_gzip(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def main():
    manifest = json.loads((DEST / "manifest.json").read_text())
    for name, record in manifest["files"].items():
        raw = (DEST / name).read_bytes()
        assert sha(raw) == record["sha256"] and len(raw) == record["bytes"], name
    for name, digest in manifest["historical_pilots_unchanged"].items():
        assert sha((ROOT / name).read_bytes()) == digest, name
    for section in ("mechanism", "capacity", "capacity-initial", "weaver", "lm-poc", "runtime"):
        config = json.loads((DEST / section / "config.json").read_text())
        report = json.loads((DEST / section / "report.json").read_text())
        assert sha((DEST / section / "config.json").read_bytes()) == report["config_sha256"]
        with zipfile.ZipFile(DEST / section / "executed-source.zip") as source:
            for name, digest in config["sources"].items():
                assert sha(source.read(name)) == digest, (section, name)
            assert sha(source.read("docs/experiment-006-continuation-protocol.md")) == config["protocol_sha256"]
        for name, digest in report["artifacts"].items():
            assert sha((DEST / section / name).read_bytes()) == digest
    count, _tokenizer = token_counter()
    worlds = []
    for path in sorted((DEST / "mechanism").glob("*.gz")):
        world = read_gzip(path)
        assert len({b["acquired_sha256"] for b in world["arms"].values()}) == 1
        query_sets = []
        for block in world["arms"].values():
            query_sets.append([(r["id"], r["phase"], r["question"], r["as_of"], r["expected"]) for r in block["rows"]])
            for r in block["rows"]:
                assert r["correct"] == equal(r["actual"], r["expected"])
                assert r["tokens"] == count(r["evidence"]) <= 256
            assert block["metrics"] == metrics(block["rows"])
        assert all(q == query_sets[0] for q in query_sets)
        worlds.append(world)
    mechanism_report = json.loads((DEST / "mechanism/report.json").read_text())
    for identity in mechanism_report["inputs"]:
        raw = (ROOT / identity["archive"]).read_bytes()
        assert sha(raw) == identity["archive_sha256"]
        acquired = json.loads(gzip.decompress(raw))
        assert sha(json_bytes(acquired["documents"])) == identity["corpus_sha256"]
        world = next(w for w in worlds if w["seed"] == identity["seed"] and w["source"] == "local-llm")
        assert world["claims"] == len(positive_claims(acquired))
        assert world["arms"]["sparse"]["acquired_sha256"] == sha(json_bytes(positive_claims(acquired)))
    # Fixed-seed bootstrap resampling depends on recorded cluster order.
    seed_order = [row["seed"] for row in mechanism_report["inputs"]]
    worlds.sort(key=lambda world: seed_order.index(world["seed"]))
    assert summarize(worlds) == mechanism_report["summary"]
    timings = read_gzip(DEST / "runtime/timings.json.gz")
    runtime_summary = {}
    for row in timings:
        trace_path = DEST / "mechanism" / f"{row['source']}-{row['seed']}.json.gz"
        assert sha(trace_path.read_bytes()) == row["input_trace_sha256"]
        probes = read_gzip(trace_path)["arms"][row["arm"]]["rows"]
        assert len(row["query_ms"]) == 3 * sum(p["phase"] == "recall" for p in probes)
    for source in ("local-llm", "oracle"):
        runtime_summary[source] = {}
        for arm in ARMS:
            selected = [r for r in timings if r["source"] == source and r["arm"] == arm]
            assert len(selected) == 10
            times = sorted(t for r in selected for t in r["query_ms"])
            runtime_summary[source][arm] = {
                "median_query_ms": statistics.median(times),
                "p95_query_ms": times[int(.95 * (len(times) - 1))],
                "mean_build_ms": statistics.mean(r["build_ms"] for r in selected),
                "mean_logical_state_bytes": statistics.mean(r["storage"]["total_bytes"] for r in selected)}
    assert runtime_summary == json.loads((DEST / "runtime/report.json").read_text())["summary"]
    capacity = read_gzip(DEST / "capacity/capacity.json.gz")
    for cell in capacity:
        for stratum in ("recall", "composition", "absent"):
            expected = rate(equal(p["actual"], p["expected"]) for p in cell["probes"] if p["stratum"] == stratum)
            assert expected == cell["metrics"][stratum]
        assert cell["forget_correct"] == (cell["deleted_value"] is None)
    entries = [json.loads(line) for line in gzip.decompress((DEST / "weaver/replies.jsonl.gz").read_bytes()).splitlines()]
    cache = {}
    for entry in entries:
        assert entry["key"] == request_key(entry["request"])
        assert entry["request"]["backend"] == "local"
        assert entry["request"]["artifact_identity"]["model_sha256"] == json.loads((DEST / "weaver/config.json").read_text())["models"]["reader"]["model_sha256"]
        assert entry["reply"]["outcome"] == "ok" and entry["reply"]["served_model"]
        cache[entry["key"]] = entry
    reference, memory, runtimes = [], [], []
    for pattern, target in (("reference-*.gz", reference), ("memory-*.gz", memory)):
        for path in sorted((DEST / "weaver").glob(pattern)):
            for r in read_gzip(path):
                entry = cache[r["runtime"]["request_key"]]
                assert entry["request"]["user"] == user_message(r["question"], r["as_of"], r["evidence"])
                assert r["tokens"] == count(r["evidence"]) <= 256
                q = {"expected": r["expected"], "answerable": r.get("answerable", r["expected"] is not None),
                     "accepted": r.get("accepted", [r["expected"]] if r["expected"] else [])}
                outcome, answer, strict, _lenient = score_reply(q, entry["reply"])
                assert (outcome, answer, strict) == (r["outcome"], r["answer"], r["strict"])
                if r["runtime"]["cached"]:
                    assert r["runtime"]["live_service_ms"] == 0 and r["runtime"]["live_input_tokens"] == 0
                runtimes.append(r["runtime"])
                target.append(r)
    report = json.loads((DEST / "weaver/report.json").read_text())
    assert summarize_reference(reference) == report["reference"]
    assert summarize_mechanism(memory) == report["memory"]
    assert report["reader_costs"]["calls_live"] == sum(not r["cached"] for r in runtimes)
    assert report["reader_costs"]["calls_cached"] == sum(r["cached"] for r in runtimes)
    results = [read_gzip(DEST / "lm-poc" / (s + ".json.gz")) for s in ("dev-pilot", "heldout")]
    for result in results:
        for row in result["rows"]:
            assert row["correct"] == correct(row["text"], row["expected"])
            assert row["fired"] == any(t["target"] is not None for t in row["trace"])
            assert row["tokens"] == [t["generated_token"] for t in row["trace"]]
            for token in row["trace"]:
                if token["target"] is not None:
                    assert token["target"] == token["generated_token"] == token["final_argmax"]
    report_lm = json.loads((DEST / "lm-poc/report.json").read_text())
    assert summarize_lm(results) == report_lm["summary"]
    assert report_lm["model_parameters_unchanged"]
    summary = {"status": "pass", "manifest_files": len(manifest["files"]), "mechanism_world_source_pairs": len(worlds),
               "capacity_cells": len(capacity), "exact_replies": len(cache), "reader_observations": len(reference) + len(memory),
               "lm_observations": sum(len(r["rows"]) for r in results), "runtime_arm_world_measurements": len(timings),
               "paid_calls": 0, "inference_calls": 0}
    write_json(DEST / "verification.json", summary)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
