"""Warm, arm-local tokenizer-cache timing audit of Experiment 006A.

No language-model inference. All correctness results remain the original
measurements; this supplements timings affected by a shared tokenizer cache.
"""

import argparse
import gzip
import json
from pathlib import Path
import statistics
import time

from ivik.acquisition.study import token_counter
from ivik.memory.associative import ARMS, SharedMemory, aliases_for, grouped, positive_claims
from ivik.runner.memory_isolation import (
    ARCHIVE, DEFAULT_OUT, PROTOCOL, hardware, prepare_world, public_query, sha_file,
    snapshot_sources, source_hashes, write_gzip, write_json)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    dest = args.out / "runtime"
    if (dest / "report.json").exists():
        raise SystemExit("completed output exists")
    config = {"schema": "ivik.memory-runtime-config/v1", "sources": source_hashes(),
              "protocol_sha256": sha_file(PROTOCOL), "repeats": 3,
              "purpose": "post-hoc runtime audit; arm-local fully warmed token counts; rotated arm order",
              "paid_calls": 0}
    write_json(dest / "config.json", config)
    snapshot_sources(dest, config)
    seeds = json.loads((ARCHIVE / "heldout/config.json").read_text())["seeds"]
    measurements = []
    started = time.perf_counter()
    for i, seed in enumerate(seeds):
        learned, oracle, _corpus, _study, _identity = prepare_world(seed, "heldout", args.out)
        for source, store in (("local-llm", learned), ("oracle", oracle)):
            original = json.loads(gzip.decompress((args.out / "mechanism" / f"{source}-{seed}.json.gz").read_bytes()))
            docs = grouped(positive_claims(store))
            arms = ARMS[i % len(ARMS):] + ARMS[:i % len(ARMS)]
            for arm in arms:
                count, _ = token_counter()  # Independent cache, outside arm build timing.
                start = time.perf_counter()
                memory = SharedMemory(arm, aliases_for(store))
                for name, records in docs.items():
                    memory.edit(name, records)
                build_ms = (time.perf_counter() - start) * 1000
                probes = [r for r in original["arms"][arm]["rows"] if r["phase"] == "recall"]
                # Warm using actual predictions; no expected answer goes into the candidate.
                for probe in probes:
                    value, text = memory.query(**public_query(probe), count=count)
                    if (value, text) != (probe["actual"], probe["evidence"]):
                        raise RuntimeError("warm runtime audit differs from recorded behavior")
                timings = []
                for _ in range(3):
                    for probe in probes:
                        start = time.perf_counter()
                        memory.query(**public_query(probe), count=count)
                        timings.append((time.perf_counter() - start) * 1000)
                measurements.append({"source": source, "seed": seed, "arm": arm, "build_ms": build_ms,
                                     "query_ms": timings, "storage": memory.storage(),
                                     "input_trace_sha256": sha_file(args.out / "mechanism" / f"{source}-{seed}.json.gz")})
        print(f"timing audit {seed}", flush=True)
    write_gzip(dest / "timings.json.gz", measurements)
    summary = {}
    for source in ("local-llm", "oracle"):
        summary[source] = {}
        for arm in ARMS:
            selected = [m for m in measurements if m["source"] == source and m["arm"] == arm]
            times = sorted(t for m in selected for t in m["query_ms"])
            summary[source][arm] = {"median_query_ms": statistics.median(times),
                                    "p95_query_ms": times[int(.95 * (len(times) - 1))],
                                    "mean_build_ms": statistics.mean(m["build_ms"] for m in selected),
                                    "mean_logical_state_bytes": statistics.mean(m["storage"]["total_bytes"] for m in selected)}
    write_json(dest / "report.json", {"schema": "ivik.memory-runtime-report/v1", "summary": summary,
                                      "config_sha256": sha_file(dest / "config.json"),
                                      "artifacts": {"timings.json.gz": sha_file(dest / "timings.json.gz")},
                                      "hardware": hardware(), "wall_seconds": time.perf_counter() - started,
                                      "inference_calls": 0, "paid_calls": 0})


if __name__ == "__main__":
    main()
