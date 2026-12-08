"""Experiment 006C: real frozen-LM inference with removable logit memory."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import time

from ivik.memory.logit import FrozenLM, LogitMemory, prompt, questions_for, residence_questions
from ivik.memory.associative import SharedMemory, json_bytes, positive_claims
from ivik.knowledge.grammar import key
from ivik.runner.memory_isolation import (
    ARCHIVE, DEFAULT_OUT, PROTOCOL, hardware, prepare_world, rate, reference,
    sha_file, snapshot_sources, source_hashes, write_gzip, write_json)

ARMS = ("base", "sparse-logit", "hidden-logit", "connected-context")
REVISION = "060db6499f32faf8b98477b0a26969ef7d8b9987"


def parameter_hash(model):
    digest = hashlib.sha256()
    for name, tensor in model.state_dict().items():
        digest.update(name.encode())
        digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def acquired_records(store):
    claims = positive_claims(store)
    subjects = sorted({c["subject"] for c in claims if c["predicate"] == "lives_in"})
    edits = []
    for subject in subjects:
        value = reference(claims, subject, ["lives_in"], 20)
        if value is not None:
            edits.append({"subject": subject, "relation": "lives_in", "value": value})
        if len(edits) == 8:
            break
    if len(edits) != 8:
        raise ValueError("insufficient acquired residence records")
    # Same additional acquired hop facts for logit and connected-context arms.
    controls = []
    for settlement in sorted({r["value"] for r in edits}):
        faction = reference(claims, settlement, ["controlled_by"], 20)
        if faction is not None:
            controls.append({"subject": settlement, "relation": "controlled_by", "value": faction})
    return edits, controls


def cases_for(residences, controls, seed):
    controller = {r["subject"]: r["value"] for r in controls}
    cases = []
    for i, r in enumerate(residences):
        subject = r["subject"]
        for category, question in zip(("exact", "paraphrase", "paraphrase"), residence_questions(subject)):
            cases.append({"category": category, "question": question, "expected": r["value"],
                          "subject": subject, "chain": ["lives_in"]})
        cases += [
            {"category": "wrong_relation", "question": f"Who leads {subject}?", "expected": None,
             "subject": subject, "chain": ["led_by"]},
            {"category": "near_name", "question": residence_questions(subject + "son")[0],
             "expected": None, "subject": subject + "son", "chain": ["lives_in"]},
            {"category": "composition", "question": f"Which faction controls the settlement where {subject} lives?",
             "expected": controller.get(r["value"]), "subject": subject,
             "chain": ["lives_in", "controlled_by"]},
            {"category": "unrelated", "question": residence_questions(f"Unrecorded Citizen {seed} {i}")[0],
             "expected": None, "subject": f"Unrecorded Citizen {seed} {i}", "chain": ["lives_in"]}]
    return [{"id": f"lm{i:03d}", **r} for i, r in enumerate(cases)]


def graph_from(records):
    from ivik.runner.memory_isolation import claim
    graph = SharedMemory("connected")
    for i, r in enumerate(records):
        graph.edit(str(i), [claim(r["subject"], r["relation"], r["value"], 0, str(i))])
    return graph


def correct(text, expected):
    return key(text.rstrip(".")) == key(expected) if expected else text.strip().upper().rstrip(".") == "UNKNOWN"


def evaluate(lm, memory, records, cases, phase, base_outputs):
    graph = graph_from(records)
    count = lambda text: len(lm.tokenizer.encode(text, add_special_tokens=False))
    rows = []
    for arm in ARMS:
        for case in cases:
            # The prompt contains the question and acquired evidence only.
            evidence = ""
            if arm == "connected-context":
                _value, evidence = graph.query(case["subject"], case["chain"], 0, count)
            start = time.perf_counter()
            output = lm.generate(case["question"], memory if arm.endswith("logit") else None,
                                 arm, evidence)
            elapsed = (time.perf_counter() - start) * 1000
            if arm == "base":
                base_outputs[case["question"]] = output["text"]
            rows.append({**case, "arm": arm, "phase": phase, **output, "evidence": evidence,
                         "wall_ms": elapsed, "correct": correct(output["text"], case["expected"]),
                         "same_as_base": output["text"] == base_outputs[case["question"]],
                         "fired": any(t["target"] is not None for t in output["trace"])})
        print(f"LM {phase} arm={arm} queries={len(cases)}", flush=True)
    return rows


def run_split(lm, split, seed, out):
    learned, _oracle, _corpus, _study, identity = prepare_world(seed, split, out)
    residences, controls = acquired_records(learned)
    records = residences + controls
    cases = cases_for(residences, controls, seed)
    memory = LogitMemory(lm.tokenizer)
    edit_times, record_keys = [], []
    for r in records:
        start = time.perf_counter()
        h = lm.key(questions_for(r["subject"], r["relation"])[0])
        memory.put(r["subject"], r["relation"], r["value"], h)
        edit_times.append((time.perf_counter() - start) * 1000)
        record_keys.append({**r, "key_sha256": hashlib.sha256(h.numpy().tobytes()).hexdigest()})
    base_outputs = {}
    rows = evaluate(lm, memory, records, cases, "inserted", base_outputs)
    subject = residences[0]["subject"]
    old_value = residences[0]["value"]
    lifecycle_cases = [copy.deepcopy(r) for r in cases if r["subject"] == subject and r["category"] in ("exact", "paraphrase", "wrong_relation")]
    lifecycle_cases += [copy.deepcopy(r) for r in cases if r["category"] == "unrelated"][:4]
    operation_times = {}
    drift_texts = [
        "The library opened at dawn. A traveler read a book beside the window. The weather was quiet.",
        f"{subject} walked through the market and bought a loaf of bread. Later the traveler returned home.",
        prompt(f"Who leads {subject}?") + " UNKNOWN\n",
    ]
    drift = [dict(text=text, **lm.logit_drift(text, memory)) for text in drift_texts]
    for phase, value in (("update", f"New Haven {seed}"), ("rollback", old_value), ("delete", None)):
        start = time.perf_counter()
        if value is None:
            memory.remove(subject, "lives_in")
        else:
            h = lm.key(residence_questions(subject)[0])
            memory.put(subject, "lives_in", value, h)
        operation_times[phase + "_ms"] = (time.perf_counter() - start) * 1000
        active = [copy.deepcopy(r) for r in records if not (r["subject"] == subject and r["relation"] == "lives_in")]
        if value is not None:
            active.append({"subject": subject, "relation": "lives_in", "value": value})
        phase_cases = copy.deepcopy(lifecycle_cases)
        for case in phase_cases:
            if case["subject"] == subject and case["category"] in ("exact", "paraphrase"):
                case["expected"] = value
        rows += evaluate(lm, memory, active, phase_cases, phase, base_outputs)
    # Behavioral forgetting differs from erasing weights and from exact abstention.
    for row in rows:
        row["old_value_leak"] = row["phase"] == "delete" and key(old_value) in key(row["text"])
    return {"split": split, "seed": seed, "input": identity, "records": record_keys,
            "record_count": len(records), "residence_count": len(residences),
            "acquired_records_sha256": hashlib.sha256(json_bytes(records)).hexdigest(),
            "insert_ms": edit_times, "operation_times": operation_times,
            "hidden_key_bytes": sum(r.hidden.numel() * r.hidden.element_size() for r in memory.records.values()),
            "record_text_bytes": len(json_bytes(records)), "rows": rows, "drift": drift}


def summarize(results):
    out = {}
    for result in results:
        rows = result["rows"]
        arms = {}
        for arm in ARMS:
            selected = [r for r in rows if r["arm"] == arm]
            metrics = {}
            for category in ("exact", "paraphrase", "wrong_relation", "near_name", "composition", "unrelated"):
                group = [r for r in selected if r["phase"] == "inserted" and r["category"] == category]
                metrics[category] = {"accuracy": rate(r["correct"] for r in group),
                                     "unchanged_from_base": rate(r["same_as_base"] for r in group),
                                     "trigger_rate": rate(r["fired"] for r in group)}
            for phase in ("update", "rollback", "delete"):
                group = [r for r in selected if r["phase"] == phase and r["category"] in ("exact", "paraphrase")]
                metrics[phase] = {"accuracy": rate(r["correct"] for r in group),
                                  "unchanged_from_base": rate(r["same_as_base"] for r in group),
                                  "old_value_leak": rate(r["old_value_leak"] for r in group)}
            metrics["wall_ms"] = sum(r["wall_ms"] for r in selected)
            metrics["forward_calls"] = sum(r["forward_calls"] for r in selected)
            arms[arm] = metrics
        out[result["split"]] = arms
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--model", type=Path, default=DEFAULT_OUT / "models/qwen2.5-0.5b")
    args = parser.parse_args()
    dest = args.out / "lm-poc"
    if (dest / "report.json").exists():
        raise SystemExit("completed output exists; choose another --out")
    started = time.perf_counter()
    model_files = {p.name: sha_file(p) for p in args.model.iterdir() if p.is_file()}
    lm = FrozenLM(args.model)
    before = parameter_hash(lm.model)
    config = {"schema": "ivik.lm-edit-config/v1", "model": "Qwen/Qwen2.5-0.5B", "revision": REVISION,
              "files_sha256": model_files, "sources": source_hashes(),
              "protocol_sha256": sha_file(PROTOCOL), "threshold": .93, "margin": 1.5, "window": 64,
              "seed": 0, "threads": 2, "dtype": "float32", "device": "cpu",
              "parameter_sha256_before": before, "parameters": sum(p.numel() for p in lm.model.parameters()),
              "trainable_parameters": sum(p.numel() for p in lm.model.parameters() if p.requires_grad),
              "torch": lm.torch.__version__, "paid_calls": 0, "gradient_steps": 0}
    write_json(dest / "config.json", config)
    snapshot_sources(dest, config)
    results = []
    for split in ("dev-pilot", "heldout"):
        seed = json.loads((ARCHIVE / split / "config.json").read_text())["seeds"][0]
        result = run_split(lm, split, seed, args.out)
        results.append(result)
        write_gzip(dest / f"{split}.json.gz", result)
    after = parameter_hash(lm.model)
    if before != after:
        raise RuntimeError("frozen model parameters changed")
    report = {"schema": "ivik.lm-edit-report/v1", "config_sha256": sha_file(dest / "config.json"),
              "summary": summarize(results), "model_parameters_unchanged": before == after,
              "parameter_sha256_after": after, "forward_calls": lm.forward_calls,
              "wall_seconds": time.perf_counter() - started, "hardware": hardware(),
              "paid_calls": 0, "gradient_steps": 0,
              "artifacts": {p.name: sha_file(p) for p in sorted(dest.glob("*.gz"))},
              "limitations": ["Small base LM; no reproduction of pretrained table model or 10,000-edit benchmark.",
                              "Gate fixed from preprint, not calibrated for Qwen; QA adaptation uses no training.",
                              "Exact sparse control knows the declared paraphrase grammar.",
                              "Targets are acquired records, not a claim of end-to-end acquisition accuracy."]}
    write_json(dest / "report.json", report)
    print(dest / "report.json", flush=True)


if __name__ == "__main__":
    main()
