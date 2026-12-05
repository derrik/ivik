"""Offline analysis of Chronicle calls and committed retrieval measurements."""

import gzip
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

from ivik.evaluation.uncertainty import interval
from ivik.llm.prompt import user_message
from ivik.runner.chronicle import (
    ROOT, ChronicleError, _atomic_json, _build_plan, _checkpoint,
    chronicle_home, read_json,
)

EVIDENCE_CLASSES = ("complete", "partial", "absent")
SCALING_CANDIDATES = (
    "sqlite-bm25", "dense-minilm", "dense-bge-small", "graph-h2+hash+path",
    "graph-h2+bm25+path", "hybrid-graph-hash-h2+bm25+top", "graph-id-h2+hop+top",
)


def _rate(count, total):
    return count / total if total else None


def _decimal(value, format_spec=".3f"):
    return format(value, format_spec) if value is not None else "n/a"


def _accuracy(records):
    answerable = [r for r in records if r["available"]]
    unavailable = [r for r in records if not r["available"]]
    return dict(
        answerable=len(answerable), unavailable=len(unavailable),
        factual=_rate(sum(r["correct"] for r in answerable), len(answerable)),
        abstention=_rate(sum(r["correct"] for r in unavailable), len(unavailable)),
        overall=_rate(sum(r["correct"] for r in records), len(records)),
    )


def _incomplete_correct(record):
    return (record["available"] and record["correct"]
            and record["evidence"] in ("partial", "absent"))


def _answer_location(record, item):
    expected = record["expected"].casefold()
    question = item["question"]
    if expected in question["question"].casefold():
        return "answer_in_question"
    without_documents = user_message(question["question"], question["as_of"])
    evidence = item["content"].removesuffix(without_documents).removeprefix("Documents:\n")
    if expected in evidence.casefold():
        return "answer_in_evidence"
    return "answer_absent"


def _arm_analysis(records, calls, prompts):
    totals = _accuracy(records)
    totals.update(
        calls=len(calls),
        input_tokens=sum(r["input_tokens"] or 0 for r in calls),
        output_tokens=sum(r["output_tokens"] or 0 for r in calls),
        cost_usd=sum(r["cost_usd"] for r in calls),
        latency_ms_mean=mean(r["latency_ms"] for r in calls) if calls else 0.0,
    )
    h1 = {}
    for evidence in EVIDENCE_CLASSES:
        group = [r for r in records if r["available"] and r["evidence"] == evidence]
        h1[evidence] = dict(n=len(group), factual=_rate(sum(r["correct"] for r in group), len(group)))
    h2 = dict(correct_incomplete=0, answer_in_question=0, answer_in_evidence=0, answer_absent=0)
    for record in records:
        if _incomplete_correct(record):
            h2["correct_incomplete"] += 1
            h2[_answer_location(record, prompts[record["key"]])] += 1

    temporal = [r for r in records if r["category"] == "correction"]
    wrong = [r for r in records if r["available"] and not r["correct"]]
    h4 = dict(
        unavailable=totals["unavailable"],
        abstained=sum(not r["available"] and r["correct"] for r in records),
        unsupported=sum(not r["available"] and (r["answer"] or {}).get("status") == "answer"
                        for r in records),
        temporal_correct=sum(r["correct"] for r in temporal), temporal_n=len(temporal),
        wrong_complete=sum(r["evidence"] == "complete" for r in wrong),
        wrong_incomplete=sum(r["evidence"] != "complete" for r in wrong),
    )
    return dict(totals, h1=h1, h2=h2, h4=h4)


def _contrasts(protocol, status, arms, records):
    by_world = defaultdict(list)
    for record in records:
        by_world[record["arm"], record["world"]].append(record)
    metrics = {key: _accuracy(group) for key, group in by_world.items()}
    worlds = sorted({world for _, world in metrics})
    results = []
    for contrast in protocol["contrasts"]:
        a, b = contrast["a"], contrast["b"]
        if a not in arms or b not in arms:
            continue
        for metric in ("factual", "overall"):
            deltas = []
            for world in worlds:
                first = metrics.get((a, world), {}).get(metric)
                second = metrics.get((b, world), {}).get(metric)
                if first is not None and second is not None:
                    deltas.append(first - second)
            bootstrap = protocol["bootstrap"]
            result = interval(deltas, repetitions=bootstrap["replicates"], seed=bootstrap["seed"])
            ci = result["ci95"]
            results.append({
                **contrast, "metric": metric, "diff": result["estimate"],
                "ci": ci, "worlds": result["worlds"],
                "verdict": "difference" if ci and (ci[0] > 0 or ci[1] < 0) else "inconclusive",
            })
            if status != "preregistered":
                results[-1]["class"] = "exploratory"
    return results


def _pareto(arms):
    points = {
        arm: (data["overall"], _rate(data["input_tokens"], data["calls"]) or 0.0)
        for arm, data in arms.items()
    }
    return {
        arm: dict(
            overall=overall, input_tokens_per_call=tokens,
            optimal=overall is not None and not any(
                other is not None and other >= overall and cost <= tokens
                and (other > overall or cost < tokens)
                for other, cost in points.values()
            ),
        )
        for arm, (overall, tokens) in points.items()
    }


def _status(state):
    if state["provider"] == "mock":
        return "implementation-test"
    if state["status"] != "complete":
        return "partial"
    if state["protocol"] == "modified":
        return "exploratory"
    return "preregistered"


def _analysis_lines(analysis):
    lines = [f"STATUS {analysis['status']}"]
    arms = analysis["arms"]
    for arm, data in arms.items():
        lines.append(
            f"ARM {arm} answerable={data['answerable']} unavailable={data['unavailable']}"
            f" factual={_decimal(data['factual'])} abstention={_decimal(data['abstention'])}"
            f" overall={_decimal(data['overall'])} calls={data['calls']}"
            f" input_tokens={data['input_tokens']} output_tokens={data['output_tokens']}"
            f" cost_usd={data['cost_usd']:.6f} latency_ms_mean={data['latency_ms_mean']:.1f}"
        )
    for arm, data in arms.items():
        for evidence, result in data["h1"].items():
            lines.append(
                f"H1 {arm} evidence={evidence} n={result['n']} factual={_decimal(result['factual'])}"
            )
    for arm, data in arms.items():
        lines.append(f"H2 {arm} " + " ".join(f"{key}={value}" for key, value in data["h2"].items()))
    for arm, data in arms.items():
        h4 = data["h4"]
        lines.append(
            f"H4 {arm} unavailable={h4['unavailable']} abstained={h4['abstained']}"
            f" unsupported={h4['unsupported']} temporal={h4['temporal_correct']}/{h4['temporal_n']}"
            f" wrong_complete={h4['wrong_complete']} wrong_incomplete={h4['wrong_incomplete']}"
        )
    for contrast in analysis["contrasts"]:
        ci = contrast["ci"]
        ci_text = f"[{ci[0]:+.3f},{ci[1]:+.3f}]" if ci else "n/a"
        lines.append(
            f"CONTRAST {contrast['a']} - {contrast['b']} metric={contrast['metric']}"
            f" class={contrast['class']} diff={_decimal(contrast['diff'], '+.3f')} ci={ci_text}"
            f" worlds={contrast['worlds']} verdict={contrast['verdict']}"
        )
    for arm, point in analysis["pareto"].items():
        tokens = point["input_tokens_per_call"]
        optimal = "yes" if point["optimal"] else "no"
        lines.append(f"PARETO {arm} overall={_decimal(point['overall'])}"
                     f" input_tokens_per_call={tokens:.1f} optimal={optimal}")
    return lines


def _report(run, status, lines):
    findings = ["None: the frontier study awaits authorized execution."]
    exploratory = ["H2 classifies the location of expected answers in incomplete-evidence cases."]
    implementation = ["See the mock pipeline checks in the frontier study status."]
    results = lines[1:]
    if status == "implementation-test":
        implementation = results
    elif status == "preregistered":
        findings = [line for line in results
                    if line.startswith(("ARM ", "H1 ", "H4 ")) or "class=preregistered" in line]
        exploratory.extend(line for line in results
                           if line.startswith(("H2 ", "PARETO ")) or "class=exploratory" in line)
    else:
        exploratory.extend(results)

    sections = (
        ("Preregistered findings", findings),
        ("Exploratory observations", exploratory),
        ("Implementation tests", implementation),
        ("Unresolved questions", [
            "How closely does reader accuracy track complete-path recall across evidence budgets?",
            "How precise are the paired contrasts across worlds?",
        ]),
    )
    text = [f"# Chronicle frontier analysis for {run}", "", f"Status **{status}**"]
    for title, entries in sections:
        text.extend(("", f"## {title}", ""))
        if len(entries) == 1:
            text.extend(entries)
        else:
            text.extend(f"- {entry}" for entry in entries)
    return "\n".join(text) + "\n"


def export_chronicle(run, out):
    directory = chronicle_home() / run
    if not re.fullmatch(r"cf-\d{4,}", run) or not (directory / "state.json").is_file():
        raise ChronicleError(f"run not found: {run}")
    if out is None:
        raise ChronicleError("--chronicle requires --out")
    state = read_json(directory / "state.json")
    plan = read_json(directory / "plan.json")
    protocol = read_json(directory / "protocol.json")
    calls, _, _ = _checkpoint(directory / "calls.jsonl")

    # A retry replaces the item's score. All attempts contribute to call costs.
    latest = {r["key"]: r for r in calls}
    records = sorted(latest.values(), key=lambda r: r["index"])
    needed = {r["key"]: r["arm"] for r in records if _incomplete_correct(r)}
    prompts = {}
    if needed:
        # Oracle and corpus evidence is complete for answerable items.
        # Only rebuild arms that contributed an H2 case.
        needed_arms = set(needed.values())
        items, _ = _build_plan(directory / "studies", protocol, plan["worlds"],
                               [arm for arm in plan["arms"] if arm in needed_arms],
                               False, "")
        prompts = {item["key"]: item for item in items if item["key"] in needed}

    arms = {
        arm: _arm_analysis([r for r in records if r["arm"] == arm],
                           [r for r in calls if r["arm"] == arm], prompts)
        for arm in plan["arms"]
    }
    status = _status(state)
    analysis = dict(run=run, status=status, arms=arms, pareto=_pareto(arms),
                    contrasts=_contrasts(protocol, status, arms, records))
    lines = _analysis_lines(analysis)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    analysis_path = out / "analysis.json"
    _atomic_json(analysis_path, analysis)
    (out / "REPORT.md").write_text(_report(run, status, lines), encoding="utf-8")
    return [*lines, f"ANALYSIS {analysis_path}"]


def _scaling_row(size, candidate, archives):
    recall, multihop, resources = [], [], []
    for path in archives:
        with gzip.open(path, "rt", encoding="utf-8") as source:
            data = json.load(source)
        answerable = [r for r in data["records"] if r["condition"] == "C" and r["answerable"]]
        multi = [r for r in answerable if r["hops"] >= 2]
        recall.append(mean(r["budgets"]["256"]["cov"] == "complete" for r in answerable))
        if multi:
            multihop.append(mean(r["budgets"]["256"]["cov"] == "complete" for r in multi))
        resources.append(data["resources"]["matched"])
    return dict(
        size=size, candidate=candidate, worlds=len(archives),
        recall_c_t256=round(mean(recall), 3), multihop_c_t256=round(mean(multihop), 3),
        ingest_ms=round(mean(r["ingest_ms"] for r in resources), 1),
        query_ms=round(sum(r["query_ms_total"] for r in resources)
                       / sum(r["queries"] for r in resources), 3),
        peak_rss_kib=max(r["peak_rss_kib"] for r in resources),
        corpus_tokens=round(mean(r["corpus_tokens"] for r in resources)),
    )


def scaling_summary():
    base = Path(ROOT) / "samples/experiment-005/005d"
    directories = (
        (5, base / "evaluation/raw"),
        (10, base / "scaling/raw/s10"),
        (20, base / "scaling/raw/s20"),
    )
    return [
        _scaling_row(size, candidate, sorted(directory.glob(f"*/{candidate}.json.gz")))
        for size, directory in directories for candidate in SCALING_CANDIDATES
    ]


def export_scaling(out=None):
    rows = scaling_summary()
    lines = [
        "SCALING size={size} candidate={candidate} worlds={worlds}"
        " recall_c_t256={recall_c_t256:.3f} multihop_c_t256={multihop_c_t256:.3f}"
        " ingest_ms={ingest_ms:.1f} query_ms={query_ms:.3f}"
        " peak_rss_kib={peak_rss_kib:d} corpus_tokens={corpus_tokens:d}".format(**row)
        for row in rows
    ]
    if out is not None:
        _atomic_json(Path(out), rows)
    return lines
