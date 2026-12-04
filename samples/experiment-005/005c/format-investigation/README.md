# Experiment 005C — response-format investigation (development data)

Purpose (005 brief, "Response-format control"): before freezing 005C,
establish whether the provider supports schema-constrained output for
`claude-sonnet-4-6`, and whether it removes 004B's formatting confound.

## Provider support

The Claude API documents **structured outputs** (`output_config.format`,
`type: json_schema`) as generally available, with `claude-sonnet-4-6` in the
supported-model list. Output is constrained during decoding to the schema.
Documented caveats:
- `stop_reason: refusal` or `max_tokens` can still yield non-conforming text;
- the first request with a new schema compiles a grammar (extra latency);
- the API injects a format system prompt (extra input tokens).

Source: platform.claude.com/docs/en/build-with-claude/structured-outputs,
read 2026-12-03.

Implementation: commit `3a843ebc` (`--response-format json-schema`).
- One-shot schema: `{"status": "answer"|"abstain", "value": string|null}`.
- Iterative schema: that object `anyOf` `{"tool": "search", "query": string}`.
- The strict parser and scorer are unchanged. The schema cannot tie
  `value: null` to `abstain`, so the parser still rejects
  `{"status":"abstain","value":"unknown"}`.
- The default (`free`) keeps every request byte-identical, and all archived
  003/004B runs replay unchanged.

## Live probe

Development seed 1, 2 questions per category (12 questions), Sonnet 4.6,
temperature 0, 256 max output tokens. Logged in `investigation.log`; run
directories in `runs/`; all four replay offline as `MATCH yes`.

| Run | Arm | Format | Malformed | Overall | Abstention | Cost | Median call latency |
|---|---|---|---|---|---|---|---|
| fr-0001 | full corpus | free | 3 / 12 | 9 / 12 | 0 / 2 | $0.1725 | 1.25 s |
| fr-0002 | full corpus | json-schema | 0 / 12 | 12 / 12 | 2 / 2 | $0.1762 | 1.57 s (first 2.19 s) |
| fr-0003 | one-shot dense-minilm | json-schema | 0 / 12 | 10 / 12 | 2 / 2 | $0.0205 | 1.06 s |
| fr-0004 | iterative fts, accurate | json-schema | 0 / 12 (1 tool_limit) | 10 / 12 | 2 / 2 | $0.0916 | 1.09 s |

All three free-format failures were reasoning prose before the JSON, the 004B
pattern. Under the schema the iterative arm still issued 24 searches through
the `anyOf` alternative. Input tokens rose by about 194 per call (the
injected format prompt).

Investigation spend: **$0.460785**, counted against 005C's $10 budget.

## Decision for 005C

Structured output is supported and removes the format confound on this
sample, so 005C preregisters the **format-controlled protocol**: every arm
runs with `--response-format json-schema`. The scorer is unchanged; historical
004B scores are not re-scored. Whether to also run the legacy free-format
protocol is decided in the 005C preregistration from the budget estimate.
These 12 questions are development data, too few to estimate any effect.
