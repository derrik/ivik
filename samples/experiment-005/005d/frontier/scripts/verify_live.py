"""Independent verification and analysis of the live Chronicle frontier runs.

This deliberately avoids the harness under test (ivik/runner/chronicle*.py).
- Prompts are rebuilt with the pre-harness 005D builder
  (scripts/frontier.py, commit 857cd7c), from the committed raw selections
  and the locally regenerated studies.
- Answers are re-parsed (ivik.llm.parsing.parse_answer) and rescored
  (ivik.evaluation.strict.score_answer) against answer keys read from each
  study's private annotations (scripts/chronicle.py Study), not from the
  call records.
- Evidence completeness is recomputed from the proof hops.
- Costs are recomputed from the API-reported token counts.

Usage (repository root, embeddings venv python):
  verify_live.py --home CHRONICLE_HOME --preflight cf-0003 --main cf-0004 --out DIR
"""

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
SCRIPTS = os.path.join(ROOT, "samples", "experiment-005", "005d", "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, ROOT)
import chronicle as ch  # noqa: E402
import frontier as fr  # noqa: E402
from ivik.evaluation.strict import score_answer  # noqa: E402
from ivik.evaluation.uncertainty import interval  # noqa: E402
from ivik.llm.parsing import parse_answer  # noqa: E402
from ivik.llm.prompt import SYSTEM_PROMPT  # noqa: E402

STUDIES = os.path.join(ROOT, "samples", "experiment-005", "005d", "evaluation", "studies")
RAW = os.path.join(ROOT, "samples", "experiment-005", "005d", "evaluation", "raw")
FROZEN = os.path.join(ROOT, "samples", "experiment-005", "005d", "frontier", "frozen-frontier.json")
REPS, SEED = 5000, 20261202
COMPLETED = {"ok", "malformed", "refusal"}


def load_run(home, run):
    d = os.path.join(home, run)
    plan = json.load(open(os.path.join(d, "plan.json")))
    state = json.load(open(os.path.join(d, "state.json")))
    calls = [json.loads(line) for line in open(os.path.join(d, "calls.jsonl")) if line.strip()]
    return d, plan, state, calls


def verify(home, run, frozen, tokens, studies_cache):
    d, plan, state, calls = load_run(home, run)
    last = {}
    attempts = Counter()
    for rec in calls:
        last[rec["key"]] = rec
        attempts[rec["key"]] += 1
    items = plan["items"]
    by_world = defaultdict(list)
    for it in items:
        by_world[it["seed"]].append(it)
    checks = Counter()
    problems = []
    out = []
    for seed, its in by_world.items():
        if seed not in studies_cache:
            studies_cache[seed] = ch.Study(os.path.join(STUDIES, "eval-" + seed), tokens)
        study = studies_cache[seed]
        arms = sorted({it["arm"] for it in its})
        rebuilt = {"%s/%s/%s" % (seed, b["arm"], b["question"]["id"]): b
                   for b in fr.build_items(study, RAW, arms, frozen["condition"])}
        sel_cache = {}
        for it in its:
            key = it["key"]
            b = rebuilt.get(key)
            if b is None:
                problems.append("not rebuildable: " + key)
                continue
            h = hashlib.sha256((SYSTEM_PROMPT + b["content"]).encode("utf-8")).hexdigest()
            checks["prompt_hash"] += h == it["prompt_sha256"]
            if h != it["prompt_sha256"]:
                problems.append("prompt hash mismatch: " + key)
            # Evidence tokens: the evaluator's additive cost of the delivered refs
            # (header once per document, each line with "\n"), the preregistered
            # budget measure; not a whole-string count.
            corpus = study.corpus[frozen["condition"]]
            if it["arm"].startswith("pkg:"):
                cand, tb = it["arm"][4:].rsplit("@T", 1)
                if cand not in sel_cache:
                    sel_cache[cand] = fr.load_selections(RAW, "eval-" + seed, cand)
                refs = sel_cache[cand][(frozen["condition"], it["id"], int(tb))]
                expect_tokens = corpus.cost(refs) if refs else 0
            elif it["arm"].startswith("oracle@"):
                refs = fr.oracle_refs(corpus, study.hops[frozen["condition"]][it["id"]])
                expect_tokens = corpus.cost(refs) if refs else 0
            else:
                expect_tokens = None
            if expect_tokens is not None:
                checks["evidence_tokens_checked"] += 1
                checks["evidence_tokens"] += expect_tokens == it["evidence_tokens"]
                if expect_tokens != it["evidence_tokens"]:
                    problems.append("evidence tokens mismatch: " + key)
            budget = re.search(r"@T(\d+)$", it["arm"])
            if budget and (it["evidence_tokens"] or 0) > int(budget.group(1)):
                problems.append("over budget: " + key)
            rec = last.get(key)
            if rec is None or rec["outcome"] not in COMPLETED:
                problems.append("incomplete: " + key)
                continue
            qid = it["id"]
            key_ = study.answers[frozen["condition"]][qid]
            answer = parse_answer(rec["text"]) if rec["text"] is not None else None
            correct = bool(answer) and score_answer(key_["expected"], key_["available"], answer)
            checks["rescored_agree"] += correct == bool(rec["correct"])
            if correct != bool(rec["correct"]):
                problems.append("rescore disagreement: " + key)
            checks["key_agree"] += (key_["expected"] == rec["expected"]
                                    and key_["available"] == rec["available"])
            # evidence completeness, recomputed
            arm = it["arm"]
            hops = study.hops[frozen["condition"]].get(qid)
            if not key_["available"]:
                evidence = "n/a"
            elif arm == "none":
                evidence = "absent"
            elif arm in ("corpus",) or arm.startswith("oracle@"):
                evidence = "complete"
            else:
                cand, tb = arm[4:].rsplit("@T", 1)
                if cand not in sel_cache:
                    sel_cache[cand] = fr.load_selections(RAW, "eval-" + seed, cand)
                refs = sel_cache[cand][(frozen["condition"], qid, int(tb))]
                c = ch.complete(hops, refs) if hops else "none"
                evidence = {"none": "absent"}.get(c, c)
            if key_["available"]:
                checks["evidence_agree"] += evidence == rec["evidence"]
                checks["evidence_checked"] += 1
            checks["model_ok"] += rec.get("model") == frozen["model"]
            tin, tout = rec.get("input_tokens"), rec.get("output_tokens")
            cost = (tin * frozen["input_price_per_mtok"] + tout * frozen["output_price_per_mtok"]) / 1e6
            checks["cost_agree"] += abs(cost - rec["cost_usd"]) < 1e-9
            out.append(dict(run=run, world=seed, arm=arm, id=qid, category=rec.get("category"),
                            available=key_["available"], expected=key_["expected"],
                            status=(answer or {}).get("status"), value=(answer or {}).get("value"),
                            correct=correct, evidence=evidence, evidence_tokens=it["evidence_tokens"],
                            input_tokens=tin, output_tokens=tout, cost=cost,
                            latency_ms=rec.get("latency_ms"), outcome=rec["outcome"],
                            attempts=attempts[key]))
    paid = sum(r["cost_usd"] for r in calls if r.get("billed"))
    summary = dict(run=run, stage=state["stage"], status=state["status"], planned=len(items),
                   completed=sum(1 for it in items if last.get(it["key"], {}).get("outcome") in COMPLETED),
                   records=len(calls), retried_keys=sum(1 for v in attempts.values() if v > 1),
                   outcomes=dict(Counter(r["outcome"] for r in calls)),
                   models=dict(Counter(r.get("model") for r in calls)),
                   checks=dict(checks), problems=problems[:50], n_problems=len(problems),
                   billed_usd_recomputed=round(paid, 6), state_spent_usd=state["spent_usd"])
    return summary, out


def mean(xs):
    return statistics.mean(xs) if xs else None


def world_metric(rows, metric):
    if metric == "factual":
        xs = [r["correct"] for r in rows if r["available"]]
    elif metric == "overall":
        xs = [r["correct"] for r in rows]
    elif metric == "abstention":
        xs = [r["correct"] for r in rows if not r["available"]]
    return mean([float(x) for x in xs])


def paired(cells, a, b, metric, worlds):
    diffs = []
    for w in worlds:
        x, y = cells.get((w, a)), cells.get((w, b))
        if x is None or y is None:
            continue
        mx, my = world_metric(x, metric), world_metric(y, metric)
        if mx is None or my is None:
            continue
        diffs.append(mx - my)
    r = interval(diffs, REPS, SEED)
    ci = r["ci95"]
    verdict = "n/a" if ci is None else ("difference" if ci[0] > 0 or ci[1] < 0 else "no difference detected")
    return dict(a=a, b=b, metric=metric, diff=r["estimate"], ci95=ci, worlds=r["worlds"], verdict=verdict)


def arm_summary(rows):
    ans = [r for r in rows if r["available"]]
    una = [r for r in rows if not r["available"]]
    lat = [r["latency_ms"] for r in rows if r["latency_ms"] is not None]
    cost = sum(r["cost"] for r in rows)
    ncorr = sum(r["correct"] for r in rows)
    return dict(
        calls=len(rows), answerable=len(ans), unavailable=len(una),
        factual=mean([float(r["correct"]) for r in ans]),
        answered_wrong=mean([float(r["status"] == "answer" and not r["correct"]) for r in ans]),
        abstained_on_answerable=mean([float(r["status"] == "abstain") for r in ans]),
        other_status_on_answerable=mean([float(r["status"] not in ("answer", "abstain")) for r in ans]),
        abstention=mean([float(r["correct"]) for r in una]),
        unsupported_on_unavailable=mean([float(r["status"] == "answer") for r in una]),
        overall=mean([float(r["correct"]) for r in rows]),
        complete_evidence=mean([float(r["evidence"] == "complete") for r in ans]),
        factual_given_complete=mean([float(r["correct"]) for r in ans if r["evidence"] == "complete"]),
        n_complete=sum(r["evidence"] == "complete" for r in ans),
        factual_given_partial=mean([float(r["correct"]) for r in ans if r["evidence"] == "partial"]),
        n_partial=sum(r["evidence"] == "partial" for r in ans),
        factual_given_absent=mean([float(r["correct"]) for r in ans if r["evidence"] == "absent"]),
        n_absent=sum(r["evidence"] == "absent" for r in ans),
        mean_input_tokens=mean([r["input_tokens"] for r in rows]),
        mean_evidence_tokens=mean([r["evidence_tokens"] for r in rows if r["evidence_tokens"] is not None]),
        latency_ms_mean=mean(lat), latency_ms_median=statistics.median(lat) if lat else None,
        cost_usd=cost, cost_per_call=cost / len(rows) if rows else None,
        cost_per_correct=cost / ncorr if ncorr else None)


def analyze(rows, frozen):
    worlds = frozen["worlds"]
    cells = defaultdict(list)
    for r in rows:
        cells[(r["world"], r["arm"])].append(r)
    arms = frozen["arms"]
    result = {"arms": {}, "arms_corpus_worlds": {}, "contrasts": [], "exploratory": {}}
    for arm in arms:
        rs = [r for r in rows if r["arm"] == arm]
        if rs:
            result["arms"][arm] = arm_summary(rs)
            per_world = [world_metric(cells[(w, arm)], "factual") for w in worlds if cells.get((w, arm))]
            result["arms"][arm]["factual_ci95"] = interval([x for x in per_world if x is not None], REPS, SEED)["ci95"]
    cw = worlds[:frozen["corpus_worlds"]]
    for arm in arms:
        rs = [r for r in rows if r["arm"] == arm and r["world"] in cw]
        if rs:
            result["arms_corpus_worlds"][arm] = arm_summary(rs)
    for c in frozen["contrasts"]:
        metrics = ["factual"] if c["b"].startswith("oracle") or c["a"].startswith("oracle") else ["factual", "overall"]
        for m in metrics:
            x = paired(cells, c["a"], c["b"], m, worlds)
            x["class"] = c["class"]
            result["contrasts"].append(x)
    # exploratory contrasts (labelled; chosen after the preregistration)
    expl = [("pkg:sqlite-bm25@T256", "oracle@T256", "factual"),
            ("pkg:dense-bge-small@T1024", "oracle@T256", "factual"),
            ("pkg:hybrid-graph-hash-h2+bm25+top@T256", "pkg:graph-h2+hash+path@T256", "factual"),
            ("pkg:dense-bge-small@T256", "none", "factual"),
            ("pkg:sqlite-bm25@T256", "none", "factual"),
            ("pkg:dense-bge-small@T1024", "pkg:sqlite-bm25@T256", "factual"),
            ("pkg:dense-bge-small@T256", "pkg:sqlite-bm25@T256", "abstention"),
            ("pkg:dense-bge-small@T256", "none", "abstention")]
    result["exploratory"]["contrasts"] = [dict(paired(cells, a, b, m, worlds), **{"class": "exploratory"})
                                          for a, b, m in expl]
    corpus_c = [("corpus", "oracle@T256", "factual"), ("corpus", "pkg:dense-bge-small@T1024", "factual"),
                ("corpus", "pkg:dense-bge-small@T256", "factual"), ("corpus", "none", "factual")]
    result["exploratory"]["corpus_two_worlds"] = [dict(paired(cells, a, b, m, cw), **{"class": "exploratory"})
                                                  for a, b, m in corpus_c]
    # Q1: does complete-path recall predict accuracy? (exploratory)
    pk = [a for a in arms if a.startswith("pkg:")]
    pts = []
    for w in worlds:
        for a in pk:
            rs = [r for r in cells.get((w, a), []) if r["available"]]
            if rs:
                pts.append((mean([float(r["evidence"] == "complete") for r in rs]),
                            mean([float(r["correct"]) for r in rs])))
    if len(pts) > 2 and len(set(p[1] for p in pts)) > 1 and len(set(p[0] for p in pts)) > 1:
        xs, ys = zip(*pts)
        result["exploratory"]["recall_accuracy_cells"] = dict(
            n=len(pts), pearson_r=statistics.correlation(xs, ys),
            slope=statistics.linear_regression(xs, ys).slope,
            intercept=statistics.linear_regression(xs, ys).intercept)
    pooled = [r for r in rows if r["arm"] in pk and r["available"]]
    by_ev = {}
    for ev in ("complete", "partial", "absent"):
        per_world = []
        for w in worlds:
            xs = [float(r["correct"]) for r in pooled if r["world"] == w and r["evidence"] == ev]
            if xs:
                per_world.append(mean(xs))
        by_ev[ev] = dict(n=sum(r["evidence"] == ev for r in pooled),
                         factual=mean([float(r["correct"]) for r in pooled if r["evidence"] == ev]),
                         world_ci95=interval(per_world, REPS, SEED)["ci95"])
    result["exploratory"]["pooled_packages_by_evidence"] = by_ev
    # Q2: incomplete-evidence compensation: where were correct-with-incomplete answers?
    return result


def determinism(pre_rows, main_rows):
    main = {(r["world"], r["arm"], r["id"]): r for r in main_rows}
    same_status = same_value = same_correct = n = 0
    for r in pre_rows:
        m = main.get((r["world"], r["arm"], r["id"]))
        if not m:
            continue
        n += 1
        same_status += r["status"] == m["status"]
        same_value += r["status"] == m["status"] and (r["value"] or "") == (m["value"] or "")
        same_correct += r["correct"] == m["correct"]
    return dict(pairs=n, same_status=same_status, same_status_and_value=same_value,
                same_correctness=same_correct)


def scan_credentials(paths):
    """Report files containing anything shaped like an API key (never prints it)."""
    pattern = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{10,}|x-api-key|Authorization:\s*Bearer")
    secret = os.environ.get("IVIK_LLM_API_KEY", "").encode()
    hits = []
    for base in paths:
        for dirpath, _, files in os.walk(base):
            for f in files:
                p = os.path.join(dirpath, f)
                try:
                    data = open(p, "rb").read()
                except OSError:
                    continue
                if pattern.search(data) or (secret and secret in data):
                    hits.append(os.path.relpath(p, ROOT))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", required=True)
    ap.add_argument("--preflight", required=True)
    ap.add_argument("--main", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scan", nargs="*", default=[])
    args = ap.parse_args()
    frozen = json.load(open(FROZEN))
    tokens = ch.Tokens()
    cache = {}
    os.makedirs(args.out, exist_ok=True)
    s_pre, rows_pre = verify(args.home, args.preflight, frozen, tokens, cache)
    s_main, rows_main = verify(args.home, args.main, frozen, tokens, cache)
    ledger = json.load(open(os.path.join(args.home, "ledger.json")))
    verification = dict(preflight=s_pre, main=s_main, ledger=ledger,
                        cumulative_recomputed_usd=round(s_pre["billed_usd_recomputed"]
                                                        + s_main["billed_usd_recomputed"], 6),
                        determinism_preflight_vs_main=determinism(rows_pre, rows_main),
                        credential_hits=scan_credentials(args.scan) if args.scan else None)
    json.dump(verification, open(os.path.join(args.out, "verification-independent.json"), "w"), indent=1)
    analysis = analyze(rows_main, frozen)
    json.dump(analysis, open(os.path.join(args.out, "analysis-independent.json"), "w"), indent=1)
    with open(os.path.join(args.out, "rescored-calls.jsonl"), "w") as h:
        for r in rows_pre + rows_main:
            h.write(json.dumps(r, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in verification.items() if k != "ledger"}, indent=1)[:4000])


if __name__ == "__main__":
    main()
