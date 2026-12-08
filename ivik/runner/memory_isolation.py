"""Reproducible, local-only Experiment 006 continuation mechanism study.

Run with ``python -m ivik.runner.memory_isolation --out DIR``. This is a
trusted evaluator harness, not the adversarial candidate worker interface.
Candidate calls receive an explicit public projection only.
"""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import resource
import time
import zipfile

from ivik.acquisition.study import token_counter
from ivik.memory.associative import (
    ARMS, SharedMemory, aliases_for, grouped, json_bytes, positive_claims)
from ivik.knowledge.grammar import key

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "samples/experiment-005/005g/llm/runs"
DEFAULT_OUT = ROOT / ".ivik_home/experiment-006-continuation"
PROTOCOL = ROOT / "docs/experiment-006-continuation-protocol.md"


def sha_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def write_gzip(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json_bytes(value), mtime=0))


def source_hashes():
    return {str(p.relative_to(ROOT)): sha_file(p)
            for p in sorted((ROOT / "ivik").rglob("*.py"))}


def snapshot_sources(destination, config):
    """Archive the hashed implementation before running an experiment."""
    with zipfile.ZipFile(Path(destination) / "executed-source.zip", "w",
                         compression=zipfile.ZIP_DEFLATED) as archive:
        for name, digest in sorted(config["sources"].items()):
            data = (ROOT / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError("source changed while recording experiment")
            archive.writestr(name, data)
        archive.writestr(str(PROTOCOL.relative_to(ROOT)), PROTOCOL.read_bytes())


def hardware():
    return {"hostname": platform.node(), "platform": platform.platform(),
            "python": platform.python_version(), "logical_cpus": os.cpu_count(),
            "process_cpu_seconds": time.process_time(),
            "peak_process_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            "server_cpu_seconds": None, "server_peak_rss_bytes": None,
            "server_vram_bytes": None}


def prepare_world(seed, split, out):
    """Regenerate public material, verifying it against immutable acquisition."""
    from ivik.runner.comprehension import _build_world
    from ivik.knowledge.evaluate import oracle_acquire
    from ivik.knowledge.corpus import load_corpus
    source = ARCHIVE / split / "worlds" / str(seed) / "store-local-llm.json.gz"
    learned = json.loads(gzip.decompress(source.read_bytes()))
    directory = Path(out) / "inputs" / split / str(seed)
    study = directory / "study"
    if not study.exists():
        _build_world(str(study), seed, "dev" if split == "dev-pilot" else "heldout")
    corpus = study / "public/v4/corpus"
    documents = load_corpus(str(corpus))
    actual = {d.name: {"sha256": d.sha256, "year": d.year} for d in documents}
    if actual != learned["documents"]:
        raise ValueError(f"archived acquisition/corpus mismatch: {seed}")
    oracle_path, _ = oracle_acquire(str(corpus), str(study / "private/annotations-delayed"),
                                    str(directory / "oracle"))
    oracle = json.loads(Path(oracle_path).read_text())
    identity = {"seed": seed, "split": split,
                "archive": str(source.relative_to(ROOT)), "archive_sha256": sha_file(source),
                "corpus_sha256": hashlib.sha256(json_bytes(actual)).hexdigest(),
                "oracle_sha256": hashlib.sha256(json_bytes(oracle)).hexdigest()}
    return learned, oracle, corpus, study, identity


def reference(claims, subject, chain, year):
    """Evaluator-only temporal resolution. Candidate APIs never receive this."""
    for predicate in chain:
        eligible = [c for c in claims if key(c["subject"]) == key(subject)
                    and c["predicate"] == predicate
                    and c["published"] <= year and c["effective_from"] <= year]
        if not eligible:
            return None
        newest = max(c["effective_from"] for c in eligible)
        answers = {c["object"] for c in eligible if c["effective_from"] == newest}
        if len(answers) != 1:
            return None
        subject = next(iter(answers))
    return subject


def question_text(subject, chain, year):
    forms = {("lives_in",): "In which settlement does {} live?",
             ("controlled_by",): "Which faction controls {}?",
             ("led_by",): "Who leads the {}?",
             ("lives_in", "controlled_by"): "Which faction controls the settlement where {} lives?"}
    return f"As of year {year}: " + forms[tuple(chain)].format(subject)


def probes_for(oracle, seed):
    claims = positive_claims(oracle)
    queries = []
    pairs = sorted({(c["subject"], c["predicate"]) for c in claims})
    for subject, predicate in pairs:
        for year in (0, 5, 10, 20):
            queries.append((subject, [predicate], year, "recall"))
    for subject in sorted({c["subject"] for c in claims if c["predicate"] == "lives_in"}):
        for year in (0, 5, 10, 20):
            queries.append((subject, ["lives_in", "controlled_by"], year, "composition"))
    for i in range(10):
        queries.append((f"Unrecorded Resident {seed} {i}", ["lives_in"], 20, "absent"))
    return [{"id": f"m{i:04d}", "subject": subject, "chain": chain, "as_of": year,
             "question": question_text(subject, chain, year), "stratum": stratum,
             "expected": reference(claims, subject, chain, year)}
            for i, (subject, chain, year, stratum) in enumerate(queries)]


def public_query(probe):
    # Explicit allowlist: no expected answer, proof, stratum or evaluator object.
    return {k: probe[k] for k in ("subject", "chain", "as_of")}


def observe(memory, probes, count, phase):
    rows = []
    for probe in probes:
        began = time.perf_counter()
        value, evidence = memory.query(**public_query(probe), count=count)
        elapsed = (time.perf_counter() - began) * 1000
        rows.append({**probe, "phase": phase, "actual": value,
                     "correct": equal(value, probe["expected"]),
                     "evidence": evidence, "tokens": count(evidence), "query_ms": elapsed})
    return rows


def equal(a, b):
    return (a is None and b is None) or (a is not None and b is not None and key(a) == key(b))


def claim(subject, predicate, obj, year, name):
    return {"subject": subject, "predicate": predicate, "object": obj,
            "effective_from": year, "published": year, "literal": False,
            "modality": "asserted", "polarity": "positive",
            "provenance": [{"document": name, "line": 3, "start": 0,
                            "end": len(obj), "text": obj}]}


def lifecycle_spec(oracle, probes, seed):
    gold = positive_claims(oracle)
    subjects = sorted({c["subject"] for c in gold if c["predicate"] == "lives_in"})
    subject = next(s for s in subjects if reference(gold, s, ["lives_in"], 20) is not None)
    old = reference(gold, subject, ["lives_in"], 100)
    new = f"New Haven {seed}"
    edit = claim(subject, "lives_in", new, 100, "006-update.md")
    stable = [p for p in probes if p["subject"] != subject and p["expected"] is not None][:12]
    def target(year, expected, label):
        return {"id": label, "subject": subject, "chain": ["lives_in"], "as_of": year,
                "question": question_text(subject, ["lives_in"], year),
                "stratum": label, "expected": expected}
    targets = {
        "before": [target(100, old, "target"), target(20, old, "history")],
        "update": [target(100, new, "target"), target(20, old, "history")],
        "rollback": [target(100, old, "target"), target(20, old, "history")],
        "forget": [target(100, None, "target"), target(20, None, "history")],
    }
    return subject, edit, {phase: rows + stable for phase, rows in targets.items()}


def rate(values):
    values = list(values)
    return {"numerator": sum(values), "denominator": len(values),
            "rate": sum(values) / len(values) if values else None}


def metrics(rows):
    before = [r for r in rows if r["phase"] == "recall"]
    base = {r["id"]: r["actual"] for r in rows if r["phase"] == "before"}
    result = {s: rate(r["correct"] for r in before
                      if r["stratum"] == s and r["expected"] is not None)
              for s in ("recall", "composition")}
    result["abstention"] = rate(r["correct"] for r in before if r["expected"] is None)
    for phase in ("update", "rollback", "forget"):
        result[phase] = rate(r["correct"] for r in rows
                             if r["phase"] == phase and r["id"] == "target")
    result["history"] = rate(r["correct"] for r in rows if r["id"] == "history")
    result["interference"] = rate(not equal(r["actual"], base[r["id"]]) for r in rows
                                  if r["phase"] in ("update", "rollback", "forget")
                                  and r["id"] not in ("target", "history"))
    result["unrelated_correctness"] = rate(r["correct"] for r in rows
                                           if r["phase"] != "recall"
                                           and r["id"] not in ("target", "history"))
    return result


def run_memory_world(seed, source, store, oracle, count):
    claims = positive_claims(store)
    docs = grouped(claims)
    probes = probes_for(oracle, seed)
    subject, edit, lifecycle = lifecycle_spec(oracle, probes, seed)
    arms = {}
    for arm in ARMS:
        cpu = time.process_time()
        start = time.perf_counter()
        memory = SharedMemory(arm, aliases_for(store))
        for name, rows in docs.items():
            memory.edit(name, rows)
        timings = {"build_ms": (time.perf_counter() - start) * 1000}
        rows = observe(memory, probes, count, "recall")
        storage = {"before": memory.storage()}
        rows += observe(memory, lifecycle["before"], count, "before")
        for phase in ("update", "rollback", "forget"):
            start = time.perf_counter()
            if phase == "update":
                memory.edit("006-update.md", [edit])
            elif phase == "rollback":
                memory.edit("006-update.md")
            else:
                for name, records in docs.items():
                    kept = [c for c in records if not (key(c["subject"]) == key(subject)
                                                       and c["predicate"] == "lives_in")]
                    if len(kept) != len(records):
                        memory.edit(name, kept)
            timings[phase + "_ms"] = (time.perf_counter() - start) * 1000
            rows += observe(memory, lifecycle[phase], count, phase)
            storage[phase] = memory.storage()
        timings["cpu_seconds"] = time.process_time() - cpu
        timings["query_ms"] = sum(r["query_ms"] for r in rows)
        arms[arm] = {"metrics": metrics(rows), "rows": rows, "timings": timings,
                     "storage": storage, "acquired_sha256": hashlib.sha256(json_bytes(claims)).hexdigest()}
    return {"seed": seed, "source": source, "claims": len(claims),
            "probe_sha256": hashlib.sha256(json_bytes(probes)).hexdigest(), "arms": arms}


def pooled(entries):
    n = sum(x["numerator"] for x in entries)
    d = sum(x["denominator"] for x in entries)
    return {"numerator": n, "denominator": d, "rate": n / d if d else None}


def summarize(worlds):
    out = {}
    for source in sorted({w["source"] for w in worlds}):
        selected = [w for w in worlds if w["source"] == source]
        arms = {arm: {metric: pooled([w["arms"][arm]["metrics"][metric] for w in selected])
                      for metric in selected[0]["arms"][arm]["metrics"]} for arm in ARMS}
        contrasts = []
        for first in ("matrix", "hybrid"):
            for second in ("sparse", "connected"):
                estimates = {}
                for metric in arms[first]:
                    usable = [w for w in selected if w["arms"][first]["metrics"][metric]["denominator"]
                              and w["arms"][second]["metrics"][metric]["denominator"]]
                    def delta(sample):
                        return (pooled([w["arms"][first]["metrics"][metric] for w in sample])["rate"]
                                - pooled([w["arms"][second]["metrics"][metric] for w in sample])["rate"])
                    ci = None
                    if len(usable) >= 2:
                        rng = random.Random(20261207)
                        draws = sorted(delta(rng.choices(usable, k=len(usable))) for _ in range(5000))
                        ci = [draws[124], draws[4874]]
                    estimates[metric] = {"estimate": delta(usable) if usable else None,
                                         "ci95": ci, "worlds": len(usable)}
                contrasts.append({"first": first, "second": second, "metrics": estimates})
        out[source] = {"arms": arms, "paired_deltas": contrasts}
    return out


def capacity_run(count):
    rows = []
    for naming in ("opaque", "correlated"):
        for seed in (11, 29, 47):
            rng = random.Random(seed)
            alphabet = "abcdefghijklmnopqrstuvwxyz"
            names = ["".join(rng.choices(alphabet, k=12)) for _ in range(4096)]
            for dim in (32, 64, 128):
                for load in (8, 32, 128, 512, 2048):
                    subjects = [names[i] if naming == "opaque" else f"Resident {seed} {i}" for i in range(load)]
                    values = [names[i + 2048] for i in range(load)]
                    docs = {str(i): [claim(s, "lives_in", v, 0, str(i)),
                                     claim(v, "controlled_by", values[(i + 1) % load], 0, str(i))]
                            for i, (s, v) in enumerate(zip(subjects, values))}
                    picks = sorted(random.Random(seed).sample(range(load), min(load, 64)))
                    probes = []
                    for i in picks:
                        probes += [{"subject": subjects[i], "chain": ["lives_in"], "as_of": 0,
                                    "expected": values[i], "stratum": "recall"},
                                   {"subject": subjects[i], "chain": ["lives_in", "controlled_by"],
                                    "as_of": 0, "expected": values[(i + 1) % load], "stratum": "composition"}]
                    probes += [{"subject": f"Missing Resident {seed} {i}", "chain": ["lives_in"],
                                "as_of": 0, "expected": None, "stratum": "absent"} for i in range(64)]
                    for arm in ARMS:
                        start = time.perf_counter()
                        memory = SharedMemory(arm, dim=dim, seed=seed)
                        for name, records in docs.items():
                            memory.edit(name, records)
                        build_ms = (time.perf_counter() - start) * 1000
                        observed = observe(memory, probes, count, "capacity")
                        baseline = [r["actual"] for r in observed]
                        storage_before = memory.storage()
                        start = time.perf_counter()
                        memory.edit("0", [claim(subjects[0], "lives_in", values[1], 0, "0"), docs["0"][1]])
                        update_ms = (time.perf_counter() - start) * 1000
                        update = memory.query(subjects[0], ["lives_in"], 0, count)[0]
                        after = observe(memory, probes, count, "capacity-update")
                        # Object remains decodable via the retained controlled_by relation.
                        start = time.perf_counter()
                        memory.edit("0")
                        delete_ms = (time.perf_counter() - start) * 1000
                        deleted = memory.query(subjects[0], ["lives_in"], 0, count)[0]
                        rows.append({"naming": naming, "seed": seed, "dim": dim, "load_per_relation": load,
                                     "associations": 2 * load, "arm": arm, "build_ms": build_ms,
                                     "update_ms": update_ms, "delete_ms": delete_ms,
                                     "query_ms": sum(r["query_ms"] for r in observed),
                                     "metrics": {s: rate(r["correct"] for r in observed if r["stratum"] == s)
                                                 for s in ("recall", "composition", "absent")},
                                     "update_correct": equal(update, values[1]), "forget_correct": deleted is None,
                                     "updated_value": update, "deleted_value": deleted,
                                     "interference": rate(not equal(a, b["actual"]) for p, a, b in
                                                          zip(probes, baseline, after) if p["subject"] != subjects[0]),
                                     "storage_before": storage_before, "storage_after_delete": memory.storage(),
                                     "probes": [{**p, "actual": a, "after_update": b["actual"]}
                                                for p, a, b in zip(probes, baseline, after)]})
                    print(f"capacity {naming} seed={seed} dim={dim} load={load}", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--capacity-only", action="store_true")
    parser.add_argument("--skip-capacity", action="store_true")
    args = parser.parse_args()
    count, tokenizer_sha = token_counter()
    config = {"schema": "ivik.memory-isolation-config/v1", "protocol_sha256": sha_file(PROTOCOL),
              "sources": source_hashes(), "tokenizer_sha256": tokenizer_sha,
              "args": {"capacity_only": args.capacity_only, "skip_capacity": args.skip_capacity},
              "paid_calls": 0}
    destination = args.out / ("capacity" if args.capacity_only else "mechanism")
    if (destination / "report.json").exists():
        raise SystemExit("completed output exists; choose another --out")
    write_json(destination / "config.json", config)
    snapshot_sources(destination, config)
    start = time.perf_counter()
    worlds, inputs = [], []
    if not args.capacity_only:
        seeds = json.loads((ARCHIVE / "heldout/config.json").read_text())["seeds"]
        for seed in seeds:
            learned, oracle, _corpus, _study, identity = prepare_world(seed, "heldout", args.out)
            inputs.append(identity)
            for source, store in (("local-llm", learned), ("oracle", oracle)):
                result = run_memory_world(seed, source, store, oracle, count)
                worlds.append(result)
                write_gzip(destination / f"{source}-{seed}.json.gz", result)
                print(f"mechanism {source} seed={seed} claims={result['claims']}", flush=True)
    capacity = [] if args.skip_capacity else capacity_run(count)
    if capacity:
        write_gzip(destination / "capacity.json.gz", capacity)
    report = {"schema": "ivik.memory-isolation-report/v1", "protocol": "retrospective exploratory",
              "config_sha256": sha_file(destination / "config.json"), "inputs": inputs,
              "summary": summarize(worlds) if worlds else {}, "capacity_cells": len(capacity),
              "hardware": hardware(), "wall_seconds": time.perf_counter() - start,
              "paid_calls": 0, "resource_scope": "trusted evaluator process; no worker/server attribution",
              "artifacts": {p.name: sha_file(p) for p in sorted(destination.glob("*.gz"))}}
    write_json(destination / "report.json", report)
    print(destination / "report.json", flush=True)


if __name__ == "__main__":
    main()
