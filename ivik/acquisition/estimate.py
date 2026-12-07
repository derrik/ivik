"""Offline paid-cost estimate for 005G.2, from a completed local run.

Nothing here touches the network. Paid extraction and paid reading are
estimated separately, per world, from the exact request texts of a
completed local run (extraction prompts are rebuilt from its corpora;
reader prompts are read from the reply cache by request key).

Token model, calibrated on the 2,328 billed Sonnet 4.6 calls of 005D.F
(``samples/experiment-005/005d/frontier/runs/cf-0004``): a least-squares
fit gives input tokens = 244 + bytes / 3.94. The estimate uses the more
conservative 3.5 bytes per token, a fixed overhead of 300 tokens per reader
call and 600 per extraction call (its schema is larger), and output tokens
equal to the local model's measured output times 1.3. The worst case is
what the guard reserves: every prompt byte as a token plus the maximum
output tokens.
"""

import os

from ivik.acquisition import AcquisitionError

BYTES_PER_TOKEN = 3.5
READ_OVERHEAD = 300
EXTRACT_OVERHEAD = 600
OUTPUT_MARGIN = 1.3


def _tokens(size, overhead):
    return overhead + size / BYTES_PER_TOKEN


def estimate_paid(run_id, prices=None, environ=None):
    from ivik.acquisition import schema
    from ivik.acquisition.clients import LocalClient, ReplyCache
    from ivik.acquisition.study import (EXTRACT_MAX_TOKENS, FRONTIER_MODEL,
                                        FRONTIER_PRICES, READ_MAX_TOKENS,
                                        _read_json, _root)
    from ivik.knowledge.corpus import load_corpus
    prices = prices or FRONTIER_PRICES
    run_dir = os.path.join(_root(environ), run_id or "")
    if not os.path.isfile(os.path.join(run_dir, "report.json")):
        raise AcquisitionError("completed run not found: %s" % run_id)
    config = _read_json(os.path.join(run_dir, "config.json"))
    cache = ReplyCache(os.path.join(_root(environ), "cache"))
    model = (config.get("local_model") or {}).get("model_file")
    local = LocalClient(None, model)
    lines = ["ESTIMATE run=%s model=%s prices=%.2f/%.2f bytes_per_token=%.1f"
             % (run_id, FRONTIER_MODEL, prices[0], prices[1], BYTES_PER_TOKEN)]
    totals = {"extract": [0.0, 0.0], "read": {}}
    for seed in config["seeds"]:
        world = os.path.join(run_dir, "worlds", str(seed))
        corpus = os.path.join(world, "study", "public", "v4", "corpus")
        est = worst = 0.0
        for document in load_corpus(corpus):
            request = local.request(schema.INSTRUCTION,
                                    schema.user_content(document),
                                    schema.CLAIMS_SCHEMA, EXTRACT_MAX_TOKENS)
            size = len((request["system"] + request["user"]).encode("utf-8"))
            reply = cache.get("extract", request)
            out = (reply or {}).get("output_tokens") or 500
            est += (_tokens(size, EXTRACT_OVERHEAD) * prices[0]
                    + out * OUTPUT_MARGIN * prices[1]) / 1e6
            worst += (size * prices[0] + EXTRACT_MAX_TOKENS * prices[1]) / 1e6
        totals["extract"][0] += est
        totals["extract"][1] += worst
        result = _read_json(os.path.join(world, "result.json"))
        for arm, data in result["arms"].items():
            a_est = a_worst = 0.0
            for row in data["rows"]:
                if "request_key" not in row:
                    continue
                path = os.path.join(cache.root, "read", row["request_key"][:2],
                                    row["request_key"] + ".json")
                entry = _read_json(path)
                size = len((entry["request"]["system"]
                            + entry["request"]["user"]).encode("utf-8"))
                out = entry["reply"].get("output_tokens") or 20
                a_est += (_tokens(size, READ_OVERHEAD) * prices[0]
                          + out * OUTPUT_MARGIN * prices[1]) / 1e6
                a_worst += (size * prices[0] + READ_MAX_TOKENS * prices[1]) / 1e6
            slot = totals["read"].setdefault(arm, [0.0, 0.0])
            slot[0] += a_est
            slot[1] += a_worst
    worlds = len(config["seeds"])
    est, worst = totals["extract"]
    lines.append("EXTRACT per_world_usd=%.4f worst_per_world_usd=%.4f" % (
        est / worlds, worst / worlds))
    read_est = read_worst = 0.0
    for arm, (a_est, a_worst) in totals["read"].items():
        lines.append("READ %s per_world_usd=%.4f worst_per_world_usd=%.4f" % (
            arm, a_est / worlds, a_worst / worlds))
        read_est += a_est
        read_worst += a_worst
    lines.append("READ all_arms per_world_usd=%.4f worst_per_world_usd=%.4f" % (
        read_est / worlds, read_worst / worlds))
    return lines
