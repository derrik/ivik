"""Paired, isolated CPU study of incremental Chronicle memory."""

import hashlib
from itertools import count, product
import json
import os
from pathlib import Path
import platform
import random
import re
import statistics
from time import perf_counter

from ivik.evaluation.strict import canonical, contract_error, score_answer
from ivik.evaluation.uncertainty import quantile
from ivik.narrative.contract import Access, ContractError
from ivik.narrative.families import family_names
from ivik.narrative.render import NarrativeSettings, render_narrative
from ivik.narrative.study import contract_answer
from ivik.render import corpus_hash, write_corpus
from ivik.render.base import RenderError
from ivik.runner import neural_config, neural_weaver
from ivik.runner.process import CandidateProcess, WorkerError, WorkerIsolationError
from ivik.validation.facts import derive_path
from ivik.world import generate_world, index

METRICS = ("recall", "composition", "update", "deletion", "interference", "abstention")
EVENT = {
    "leader_change": ("faction", "old_leader", "new_leader", "led_by",
                      "Who leads the {}?"),
    "relocation": ("character", "from_settlement", "to_settlement", "lives_in",
                   "In which settlement does {} live?"),
    "control_change": ("settlement", "from_faction", "to_faction", "controlled_by",
                       "Which faction controls {}?"),
}
SEED_ERROR = "--seeds must contain 1 to 5 distinct integers in 0..2147483647"
SELECTOR_ERROR = "choose --seeds or --config with --fresh-worlds"
STUDY_ERROR = "neural memory study failed"


def _parse_seeds(text, limits):
    fields = [part.strip() for part in text.split(",")]
    lower, upper = limits["count"]
    if not lower <= len(fields) <= upper:
        raise neural_config.NeuralConfigError(SEED_ERROR)
    seeds = []
    for field in fields:
        if not re.fullmatch("[0-9]+", field):
            raise neural_config.NeuralConfigError(SEED_ERROR)
        digits = field.lstrip("0") or "0"
        if len(digits) > 10:
            raise neural_config.NeuralConfigError(SEED_ERROR)
        seeds.append(int(digits))
    lower, upper = limits["range"]
    if len(set(seeds)) != len(seeds) or any(not lower <= seed <= upper for seed in seeds):
        raise neural_config.NeuralConfigError(SEED_ERROR)
    return seeds


def _new_run():
    root = Path(neural_config.state_dir())
    root.mkdir(parents=True, exist_ok=True)
    numbers = [int(path.name[3:]) for path in root.iterdir()
               if re.fullmatch(r"nm-[0-9]{4,}", path.name)]
    for number in count(max(numbers, default=0) + 1):
        path = root / f"nm-{number:04d}"
        try:
            path.mkdir()
        except FileExistsError:
            continue
        return path


def _write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(neural_config.config_bytes(value))
    tmp.replace(path)


def _answer(value):
    return {"status": "abstain" if value is None else "answer", "value": value}


def _question(form, subject, year):
    return {"question": f"As of year {year}: {form.format(subject)}", "as_of": year}


def _choose_event(world, access, evidence):
    names = index(world)
    for event in sorted(world["events"], key=lambda row: (row["year"], row["id"])):
        subject_field, old_field, new_field, predicate, form = EVENT[event["type"]]
        subject = event[subject_field]
        year = event["year"]
        history = _question(form, names[subject]["name"], year - 1)
        current = _question(form, names[subject]["name"], year)
        old = names[event[old_field]]["name"]
        new = names[event[new_field]]["name"]
        if derive_path(world, history)[:2] != (old, True):
            continue
        if derive_path(world, current)[:2] != (new, True):
            continue
        historical = access.resolve(subject, predicate, year - 1)
        present = access.resolve(subject, predicate, year)
        if not (historical.supported and present.supported
                and historical.value == event[old_field] and present.value == event[new_field]):
            continue
        # Every visible complete support group for the new value must depend
        # on the same update document. Consider earlier claims of that value too.
        groups = []
        for claim in access.by_sp[subject, predicate]:
            if claim["object"] == present.value:
                groups.extend(access.establishing_groups(claim["claim_id"], year))
        if not groups:
            continue
        indispensable = set.intersection(*({item["document"] for item in items}
                                           for _, items in groups))
        for name in sorted(indispensable):
            if access.years[name] != year:
                continue
            before = {doc: date for doc, date in access.years.items() if date < year}
            added = Access(access.entity_list, access.claim_list, evidence,
                           {**before, name: year})
            if contract_answer(current, added, world)[0] != new:
                continue
            return event, name, history, current, old, new
    raise neural_config.NeuralConfigError(STUDY_ERROR)


def _make_world(seed, settings, families):
    world_settings = settings["world"]
    world = generate_world(seed, world_settings["size"], world_settings["mutations"])
    documents, annotations = render_narrative(world, NarrativeSettings(
        families=families, publication=world_settings["publication"]))
    years = {name: int(text.split("\n", 2)[1].removeprefix("Year: "))
             for name, text in documents.items()}
    access = Access(annotations["entities.json"], annotations["claims.json"],
                    annotations["evidence.json"], years)
    event, update, history, current, old, new = _choose_event(
        world, access, annotations["evidence.json"])
    year = event["year"]
    before = {name: documents[name] for name, date in years.items() if date < year}
    ordinary = Access(access.entity_list, access.claim_list, annotations["evidence.json"],
                      {name: years[name] for name in before})
    added = Access(access.entity_list, access.claim_list, annotations["evidence.json"],
                   {**ordinary.years, update: year})
    phases = settings["phases"]
    probes = []

    def probe(question, category, hops, values, unrelated=False):
        probes.append({"id": f"p{len(probes) + 1:03d}", **question,
                       "category": category, "hops": hops, "unrelated": unrelated,
                       "expected": dict(zip(phases, map(_answer, values)))})

    probe(history, "historical", 1, [old] * 3)
    probe(current, "current", 1, [None, new, None])
    # Use the mutation's as-of date for all stable probes. Their independent
    # truth and visible proof must agree in both snapshots.
    subject = event[EVENT[event["type"]][0]]
    subject_name = index(world)[subject]["name"]
    steady = (
        ("factual", "In which settlement does {} live?", 1, world["characters"], 3),
        ("composition", "Which faction controls the settlement where {} lives?",
         2, world["characters"], 3),
        ("unrelated_stable", "Who leads the {}?", 1, world["factions"], 2),
    )
    for category, form, hops, entities, limit in steady:
        n = 0
        for entity in entities:
            if entity["id"] == subject:
                continue
            question = _question(form, entity["name"], year)
            value, available, path = derive_path(world, question)
            if not available or any(edge["subject"] == subject_name for edge in path):
                continue
            proof = contract_answer(question, ordinary, world)
            if proof[0] != value or proof != contract_answer(question, added, world):
                continue
            probe(question, category, hops, [value] * 3, unrelated=True)
            n += 1
            if n == limit:
                break
        if not n:
            raise neural_config.NeuralConfigError(STUDY_ERROR)
    unsupported = _question("What is the registration code of {}?",
                            world["characters"][0]["name"], year)
    if derive_path(world, unsupported)[1]:
        raise neural_config.NeuralConfigError(STUDY_ERROR)
    probe(unsupported, "never_supported", 1, [None] * 3)
    return before, update, documents[update], probes, event


def _milliseconds(start):
    return (perf_counter() - start) * 1000


def _normalized(answer):
    if contract_error(answer):
        return ("malformed", json.dumps(answer, sort_keys=True))
    return (answer["status"], canonical(answer["value"]) if answer["value"] else None)


def _counts(records):
    results = {metric: [] for metric in (*METRICS, "unrelated_correctness")}
    before = {row["id"]: _normalized(row["actual"]) for row in records
              if row["phase"] == "before" and row["unrelated"]}
    for row in records:
        phase, category = row["phase"], row["category"]
        correct = row["correct"]
        if row["expected"]["status"] == "abstain":
            results["abstention"].append(correct)
        elif phase == "before":
            metric = "composition" if row["hops"] == 2 else "recall"
            results[metric].append(correct)
        if category == "current" and phase != "before":
            results["update" if phase == "after_update" else "deletion"].append(correct)
        if row["unrelated"]:
            results["unrelated_correctness"].append(correct)
            if phase != "before":
                results["interference"].append(
                    before[row["id"]] != _normalized(row["actual"]))
    return {metric: _metric(sum(values), len(values)) for metric, values in results.items()}


def _metric(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


def _run_arm(name, settings, corpus, update, text, probes, mediator=None):
    public_settings = {key: settings[key] for key in (
        "evidence_token_budget", "max_hops", "encoder")}
    llm = None
    if mediator is not None and name in neural_weaver.WEAVER_ARMS:
        # Public model identities only; the model call itself stays behind
        # the trusted loopback mediator (no sockets in the worker).
        from ivik.retrieval.models import BY_KEY
        spec = BY_KEY["bge-small"]
        public_settings["weaver"] = {
            "model": mediator.model,
            "bge": {"dim": spec.dim, "seed": settings["encoder"]["seed"],
                    "prefix": spec.query_prefix},
        }
        llm = mediator
    resources = {}
    observations, counters, latencies = [], {}, []
    with CandidateProcess(name, timeout=settings["worker"]["timeout_seconds"],
                          neural_settings=public_settings, llm=llm) as worker:
        for phase, action, time_key in zip(
                settings["phases"],
                (lambda: worker.ingest(corpus, {}),
                 lambda: worker.add_document(update, text),
                 lambda: worker.remove_document(update)),
                ("build_ms", "write_ms", "delete_ms")):
            start = perf_counter()
            action()
            resources[time_key] = _milliseconds(start)
            for probe in probes:
                start = perf_counter()
                reply = worker.answer(probe)
                latency = _milliseconds(start)
                expected = probe["expected"][phase]
                latencies.append(latency)
                observations.append({
                    **{k: probe[k] for k in ("id", "category", "hops", "unrelated",
                                             "question", "as_of")},
                    "phase": phase, "expected": expected, "actual": reply,
                    "correct": score_answer(expected["value"], expected["status"] == "answer",
                                            reply),
                    "latency_ms": latency,
                })
            storage = worker.storage_bytes()
            counters[phase] = {**worker.call("neural_stats"), "serialized_state_bytes": storage}
        final = counters[settings["phases"][-1]]
        resources.update(query_ms=sum(latencies), median_query_ms=statistics.median(latencies),
                         p95_query_ms=quantile(latencies, 0.95),
                         worker_cpu_seconds=final["worker_cpu_seconds"],
                         peak_worker_rss_bytes=final["peak_worker_rss_bytes"],
                         serialized_state_bytes=final["serialized_state_bytes"],
                         vram_bytes=None)
        security = worker.security
    result = {"name": name, "metrics": _counts(observations), "resources": resources,
              "security": security, "counters": counters, "probes": observations}
    if llm is not None:
        result["embedding"] = counters[settings["phases"][-1]].get("weaver") or {
            "embeddings": 0, "embedding_ms": 0.0}
    return result


def _world(run, seed, settings, families, names, mediator=None):
    before, update, text, probes, event = _make_world(seed, settings, families)
    directory = run / "worlds" / str(seed)
    corpus = directory / "before"
    update_dir = directory / "update"
    before_sha = write_corpus(before, corpus)
    write_corpus({update: text}, update_dir)
    updated_sha = corpus_hash({**before, update: text})
    trace = {
        "schema": "ivik.neural-memory-trace/v1", "seed": seed, "families": families,
        "event": event, "update_document": update, "probes": probes,
        "snapshots": dict(zip(settings["phases"], [
            {"corpus_sha256": before_sha, "documents": sorted(before)},
            {"corpus_sha256": updated_sha, "documents": sorted([*before, update])},
            {"corpus_sha256": before_sha, "documents": sorted(before)},
        ])),
        "arms": [_run_arm(name, settings, corpus, update, text, probes, mediator)
                 for name in names],
    }
    path = directory / "trace.json"
    _write_json(path, trace)
    return {"seed": seed, "corpus_sha256": updated_sha,
            "probe_sha256": hashlib.sha256(neural_config.config_bytes(probes)).hexdigest(),
            "trace": str(path.relative_to(run))}, trace["arms"]


def _pooled(entries):
    return _metric(sum(e["numerator"] for e in entries), sum(e["denominator"] for e in entries))


def _paired(worlds, settings):
    contrasts = settings["contrasts"]
    comparisons = []
    for first, second in product(contrasts["candidates"], contrasts["baselines"]):
        summary = {}
        for metric in METRICS:
            pairs = [(world[first]["metrics"][metric], world[second]["metrics"][metric])
                     for world in worlds]
            usable = [(a, b) for a, b in pairs if a["denominator"] and b["denominator"]]

            def delta(sample):
                a, b = zip(*sample)
                return _pooled(a)["rate"] - _pooled(b)["rate"]

            estimate = delta(usable) if usable else None
            ci = None
            if len(usable) >= 2:
                rng = random.Random(settings["bootstrap_seed"])
                draws = [delta(rng.choices(usable, k=len(usable)))
                         for _ in range(settings["bootstrap_replicates"])]
                tail = (1 - settings["confidence_interval"]) / 2
                ci = [quantile(draws, tail), quantile(draws, 1 - tail)]
            summary[metric] = {"estimate": estimate, "ci95": ci, "worlds": len(usable)}
        comparisons.append({"first": first, "second": second, "metrics": summary})
    return comparisons


def _summary(name, worlds):
    blocks = [world[name] for world in worlds]
    resources = [block["resources"] for block in blocks]
    result = {field: sum(row[field] for row in resources) for field in (
        "build_ms", "write_ms", "delete_ms", "query_ms", "worker_cpu_seconds",
        "serialized_state_bytes")}
    latencies = [row["latency_ms"] for block in blocks for row in block["probes"]]
    result.update(median_query_ms=statistics.median(latencies),
                  p95_query_ms=quantile(latencies, 0.95), vram_bytes=None,
                  peak_worker_rss_bytes=max(r["peak_worker_rss_bytes"] for r in resources))
    return {"name": name, "resources": result,
            "metrics": {metric: _pooled([b["metrics"][metric] for b in blocks])
                        for metric in blocks[0]["metrics"]}}


def run_study(seeds=None, config=None, fresh_worlds=None, profile=None):
    """Validate selectors, record the run inputs, and publish a complete report."""
    if profile is not None and profile not in neural_config.PROFILES:
        raise neural_config.NeuralConfigError("--profile must be cpu or weaver")
    if config is None:
        if seeds is None or fresh_worlds is not None:
            raise neural_config.NeuralConfigError(SELECTOR_ERROR)
        settings = neural_config.protocol_settings()
        selected = _parse_seeds(seeds, settings["seed_ranges"]["development"])
        profile = profile or "cpu"
        protocol, families = "development", "dev"
        models = neural_config.model_identities(profile)
        fingerprint = neural_config.code_fingerprint()
    else:
        if seeds is not None or fresh_worlds is None:
            raise neural_config.NeuralConfigError(SELECTOR_ERROR)
        bounds = neural_config.protocol_settings()["fresh_worlds"]
        if not bounds["min"] <= fresh_worlds <= bounds["max"]:
            raise neural_config.NeuralConfigError("--fresh-worlds must be between 1 and 10")
        frozen = neural_config.read_config(config)
        neural_config.verify_inputs(frozen)
        settings, profile, models = frozen["protocol"], frozen["profile"], frozen["models"]
        if settings != neural_config.protocol_settings():
            raise neural_config.NeuralConfigError(f"invalid neural memory config: {config}")
        fingerprint = frozen["code_fingerprint"]
        lower, upper = settings["seed_ranges"]["frozen"]["range"]
        selected = None
        protocol, families = "frozen", "heldout"
    mediator = None
    if profile == "weaver":
        # Preflight: raises 'weaver profile unavailable' before any write
        # when the pinned BGE artifact or the loopback endpoint is missing.
        mediator = neural_weaver.Mediator()
    names = settings["arms"][profile]
    manifest = {"schema": "ivik.neural-memory-run/v1", "mode": protocol,
                "protocol": protocol, "profile": profile, "families": families,
                "family_names": family_names(families), "settings": settings,
                "input_config_digest": config, "models": models,
                "code_fingerprint": fingerprint}
    try:
        run = _new_run()
        if selected is None:
            # The digest-addressed protocol already exists. Archive it alongside
            # the run before drawing evaluation seeds from system entropy.
            _write_json(run / "frozen-config.json", frozen)
            selected = random.SystemRandom().sample(range(lower, upper + 1), fresh_worlds)
        manifest.update(run=run.name, seeds=selected)
        _write_json(run / "config.json", manifest)
        worlds, outcomes = [], []
        for seed in selected:
            entry, arms = _world(run, seed, settings, families, names, mediator)
            worlds.append(entry)
            outcomes.append({arm["name"]: arm for arm in arms})
        weaver_section, reader, costs, cache_info, probe_outcomes = _weaver_report(
            mediator, models, settings, outcomes, selected)
        report = {
            "schema": "ivik.neural-memory-report/v1", "run": run.name,
            "profile": profile, "protocol": protocol, "seeds": selected,
            "worlds": worlds, "arms": [_summary(name, outcomes) for name in names],
            "models": models, "identities": models, "families": families,
            "family_names": manifest["family_names"],
            "hardware": {"platform": platform.platform(), "machine": platform.machine(),
                         "processor": platform.processor() or None,
                         "logical_cpus": os.cpu_count(), "python": platform.python_version()},
            "paid_calls": 0, "weaver": weaver_section,
            "reader": reader, "costs": costs, "reply_cache": cache_info,
            "probe_outcomes": probe_outcomes,
            "limitations": [
                "The frozen encoder and mutable output weights are a proxy and do not edit an LLM backbone.",
                "Results depend on deterministic claim acquisition and the shared evidence reader.",
                "The experiment measures fictional Chronicle worlds on the recorded CPU host.",
            ],
            "bootstrap": {"method": "paired world-cluster percentile",
                          "estimand": "difference of pooled rates (first minus second)",
                          "replicates": settings["bootstrap_replicates"],
                          "seed": settings["bootstrap_seed"],
                          "confidence_level": settings["confidence_interval"]},
            "paired_deltas": _paired(outcomes, settings),
        }
        path = run / "report.json"
        _write_json(path, report)
    except WorkerIsolationError as exc:
        raise neural_config.NeuralConfigError("candidate isolation unavailable") from exc
    except (WorkerError, RenderError, ContractError) as exc:
        raise neural_config.NeuralConfigError(STUDY_ERROR) from exc
    return _lines(report, path)


def _weaver_report(mediator, models, settings, outcomes, seeds):
    """Report sections for the Weaver profile (None-valued on the cpu one)."""
    if mediator is None:
        return ({"status": "skipped", "reason": "CPU profile"}, None, None, None,
                None)
    from ivik.runner import neural_weaver
    embedding = {"embeddings": 0, "embedding_ms": 0.0}
    for world in outcomes:
        block = world.get("raw-bge") or {}
        row = block.get("embedding") or {}
        embedding["embeddings"] += row.get("embeddings", 0)
        embedding["embedding_ms"] += row.get("embedding_ms", 0.0)
    cost = mediator.costs()
    reader = {"kind": "local-greedy", "shared": False,
              "shared_arms": list(neural_weaver.WEAVER_ARMS),
              "other_arms": "deterministic-reader",
              "budget_tokens": settings["evidence_token_budget"],
              "max_tokens": 256, "model": mediator.model,
              "temperature": 0, "seed": 0}
    cache = {"root": neural_config.replies_dir(), "entries": mediator.entries()}
    section = {"status": "rehearsal", "scientific_measurement": False, "models": models,
               "endpoint": "loopback-only",
               "request_timeout_seconds": neural_weaver.REQUEST_TIMEOUT,
               "reader": reader, "embedder": {
                   "artifact": "bge-small",
                   "runtime": "stdlib-sign-projection-fallback",
                   "reason": "historical rehearsal always uses hash projection; no BGE forward pass"},
               "reply_cache": cache, "costs": cost, "embedding": embedding,
               "paid_calls": 0}
    probe_outcomes = {str(seed): {arm: [
        {"probe": row["id"], "phase": row["phase"], "expected": row["expected"],
         "actual": row["actual"], "correct": row["correct"]}
        for row in block["probes"]]
        for arm, block in world.items()}
        for seed, world in zip(seeds, outcomes)}
    return section, reader, {"embedding": embedding,
                             "extraction": cost["extract"],
                             "reader": cost["read"]}, cache, probe_outcomes


def _lines(report, path):
    lines = ["NEURAL-MEMORY %s protocol=%s profile=%s worlds=%d" % (
        report["run"], report["protocol"], report["profile"], len(report["worlds"]))]
    lines.extend(f"WORLD {seed}" for seed in report["seeds"])
    for arm in report["arms"]:
        rates = []
        for name in METRICS:
            rate = arm["metrics"][name]["rate"]
            formatted = "n/a" if rate is None else f"{rate:.3f}"
            rates.append(f"{name}={formatted}")
        lines.append(" ".join(["ARM", arm["name"], *rates]))
    return [*lines, f"REPORT {path}"]
