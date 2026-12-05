"""005D frontier reader study (Priority 4, separately preregistered).

A frontier reader answers each question from a fixed evidence package. The
packages are the frozen, archived retrieval selections of the evaluation
(measure.py raw files). No retrieval runs here; nothing is re-selected.

Usage (repository root):
  python3 frontier.py --studies DIR... --raw RAW --out OUT --arms A,B,...
      [--condition C] [--provider mock|anthropic-messages] [--model M]
      [--max-cost 1.00] [--live] [--estimate]

Arms:
  corpus            every permitted document (Year <= as_of) of the condition's corpus
  pkg:<cand>@T<b>   the candidate's delivered selection at token budget b
  oracle@T<b>       a minimum-cost complete evidence path (diagnostic upper
                    bound; answerable questions only)
  none              closed book

Evidence text is the serialization the evaluator costs: for each distinct
document, in first-appearance order, its title and Year lines once, then its
selected lines in delivered order.

Model calls go only through ivik's isolated inference broker
(ivik.llm.client.Broker) with the shared system prompt, JSON answer schema,
temperature 0 and max 256 output tokens; the run-wide cost cap is enforced
before each call (ivik.runner.frontier.Budget: worst-case reservation).
Scoring: ivik.evaluation.strict.score_answer against the condition's answer
key (exact canonical name; abstention for unavailable questions).
"""

import argparse
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chronicle as ch  # noqa: E402
from ivik.evaluation.strict import score_answer  # noqa: E402
from ivik.llm.client import Broker  # noqa: E402
from ivik.llm.http_provider import ENDPOINTS  # noqa: E402
from ivik.llm.parsing import ANSWER_SCHEMA, parse_answer  # noqa: E402
from ivik.llm.prompt import SYSTEM_PROMPT, user_message  # noqa: E402
from ivik.runner.frontier import Budget, permitted_documents  # noqa: E402

PRICES = {"claude-sonnet-4-6": (3.0, 15.0)}  # USD per MTok, platform docs 2026-11


def serialize(corpus, refs):
    order, lines = [], {}
    for doc, line in refs:
        if doc not in lines:
            order.append(doc)
            lines[doc] = []
        lines[doc].append(corpus.lines[doc][line - 1])
    parts = []
    for doc in order:
        head = corpus.lines[doc][:2]
        parts.append("\n".join(head + lines[doc]))
    return "\n\n".join(parts)


def oracle_refs(corpus, hops):
    """Refs of a minimum-cost complete path (ties: fewest lines, then sorted)."""
    import itertools
    best = None
    for combo in itertools.islice(itertools.product(*hops), ch.MAX_PATHS):
        refs = sorted(set().union(*combo))
        key = (corpus.cost(refs), len(refs), refs)
        if best is None or key < best:
            best = key
    return None if best is None else best[2]


def load_selections(raw, study, candidate):
    path = os.path.join(raw, study, candidate + ".json.gz")
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    out = {}
    for rec in payload["records"]:
        for b, entry in rec["budgets"].items():
            refs = entry.get("refs")
            if refs is None:
                refs = rec["deep"][:entry["n"]]
            out[(rec["condition"], rec["id"], int(b))] = [tuple(r) for r in refs]
    return out


def build_items(study, raw, arms, condition):
    items = []
    corpus = study.corpus[condition]
    selections = {}
    for arm in arms:
        if arm.startswith("pkg:"):
            cand = arm[4:].rsplit("@T", 1)[0]
            selections[cand] = load_selections(raw, os.path.basename(study.path.rstrip("/")), cand)
    for question in study.questions[condition]:
        answer = study.answers[condition][question["id"]]
        for arm in arms:
            documents = None
            if arm == "corpus":
                documents = permitted_documents(corpus.docs, question["as_of"])
            elif arm == "none":
                documents = None
            elif arm.startswith("oracle@T"):
                hops = study.hops[condition].get(question["id"])
                if hops is None:
                    continue
                refs = oracle_refs(corpus, hops)
                documents = serialize(corpus, refs) if refs else None
            elif arm.startswith("pkg:"):
                cand, budget = arm[4:].rsplit("@T", 1)
                refs = selections[cand][(condition, question["id"], int(budget))]
                documents = serialize(corpus, refs) if refs else None
            else:
                raise SystemExit("unknown arm: %s" % arm)
            items.append({"arm": arm, "question": question, "answer": answer,
                          "content": user_message(question["question"], question["as_of"],
                                                  documents),
                          "evidence_tokens": None if documents is None else
                          corpus.tokens.count(documents)})
    return items


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--studies", nargs="+", required=True)
    p.add_argument("--raw", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--arms", required=True)
    p.add_argument("--condition", default="C")
    p.add_argument("--provider", default="mock")
    p.add_argument("--model", default="claude-sonnet-4-6")
    p.add_argument("--max-cost", type=float, default=0.0)
    p.add_argument("--live", action="store_true")
    p.add_argument("--estimate", action="store_true",
                   help="print the cost estimate and worst-case reservation; no calls")
    args = p.parse_args()
    arms = [a for a in args.arms.split(",") if a]
    tokens = ch.Tokens()
    prices = PRICES.get(args.model, (None, None))
    config = {"model": args.model, "system_prompt": SYSTEM_PROMPT, "max_output_tokens": 256,
              "temperature": 0.0, "response_format": "json-schema",
              "retrieval_mode": "one-shot", "timeout": 60.0, "max_calls": None,
              "max_cost_usd": args.max_cost if args.max_cost > 0 else None,
              "input_price_per_mtok": prices[0], "output_price_per_mtok": prices[1]}
    plan = []
    for path in args.studies:
        study = ch.Study(path, tokens)
        for item in build_items(study, args.raw, arms, args.condition):
            item["study"] = os.path.basename(path.rstrip("/"))
            plan.append(item)
    # Estimate: Claude tokens ~ bytes/3.6 for this prose (Sonnet 4.6 tokenizer is
    # not available offline); reservation uses bytes (the Budget's worst case).
    est, worst = {}, {}
    for item in plan:
        text = SYSTEM_PROMPT + item["content"]
        n = len(text.encode("utf-8")) / 3.6 + 40
        est[item["arm"]] = est.get(item["arm"], 0.0) + (n * prices[0] + 30 * prices[1]) / 1e6
        worst[item["arm"]] = worst.get(item["arm"], 0.0) + (
            len(text.encode("utf-8")) * prices[0] + 256 * prices[1]) / 1e6
    summary = {"calls": len(plan), "estimated_usd": round(sum(est.values()), 4),
               "estimated_by_arm": {k: round(v, 4) for k, v in est.items()},
               "worst_case_usd": round(sum(worst.values()), 4)}
    print(json.dumps(summary, indent=1))
    if args.estimate:
        return
    live = args.live and args.provider != "mock"
    credential = os.environ.get("IVIK_LLM_API_KEY", "") if live else None
    if args.provider != "mock" and not live:
        raise SystemExit("refusing a non-mock provider without --live")
    if live and not credential:
        raise SystemExit("IVIK_LLM_API_KEY not set")
    os.makedirs(args.out, exist_ok=True)
    forbidden = [os.path.join(os.path.abspath(s), "private") for s in args.studies] + \
        [os.path.abspath(args.raw)]
    budget = Budget(config)
    log_path = os.path.join(args.out, "calls.jsonl")
    done = set()
    if os.path.exists(log_path):
        with open(log_path) as handle:
            for line in handle:
                rec = json.loads(line)
                if rec["outcome"] not in ("budget_exceeded",):
                    done.add((rec["study"], rec["arm"], rec["id"]))
                    budget.record(rec.get("cost_usd"), None)
    script = None if live else [{"text": '{"status":"abstain","value":null}'}]
    with Broker(args.provider if live else "mock", script, forbidden=forbidden,
                api_key=credential, endpoint=ENDPOINTS.get(args.provider) if live else None) as broker, \
            open(log_path, "a") as log:
        for item in plan:
            key = (item["study"], item["arm"], item["question"]["id"])
            if key in done:
                continue
            request = {"model": config["model"], "system": config["system_prompt"],
                       "messages": [{"role": "user", "content": item["content"]}],
                       "max_output_tokens": config["max_output_tokens"],
                       "temperature": config["temperature"], "output_schema": ANSWER_SCHEMA}
            allowed, reservation = budget.check(request)
            rec = {"study": item["study"], "arm": item["arm"], "id": item["question"]["id"],
                   "category": item["question"].get("category"),
                   "as_of": item["question"]["as_of"],
                   "evidence_tokens": item["evidence_tokens"]}
            if not allowed:
                rec.update(outcome="budget_exceeded")
                log.write(json.dumps(rec) + "\n")
                continue
            reply = broker.call(request, config["timeout"])
            response = reply.get("response") or {}
            tin, tout = response.get("input_tokens"), response.get("output_tokens")
            cost = None if None in (tin, tout, prices[0]) else (tin * prices[0] + tout * prices[1]) / 1e6
            budget.record(cost, reservation)
            text = response.get("text")
            answer = parse_answer(text) if text is not None else None
            outcome = reply.get("outcome") if reply.get("response") is None else \
                ("refusal" if response.get("refusal") else ("ok" if answer else "malformed"))
            key_ = item["answer"]
            rec.update(outcome=outcome, text=text, answer=answer, input_tokens=tin,
                       output_tokens=tout, cost_usd=cost, latency_ms=reply.get("latency_ms"),
                       error=reply.get("error"), expected=key_["expected"],
                       available=key_["available"],
                       correct=bool(answer) and score_answer(key_["expected"], key_["available"], answer))
            log.write(json.dumps(rec) + "\n")
            log.flush()
    print(json.dumps({"spent_usd": round(budget.spent, 6), "calls": budget.calls}))


if __name__ == "__main__":
    main()
