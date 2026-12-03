# Anvil report: IVIK Phase III.1: frontier-model orchestration and end-to-end evaluation

**Project:** pa1bf509 · **Status:** succeeded · **anvil/pa1bf509:** `c6e836947e57`

all tasks verified and final acceptance passed

**Intent:** Implement IVIK Phase III.1: frontier intelligence orchestration and end-to-end knowledge-system evaluation.

Preserve all existing benchmark versions, historical artifacts, strict scoring, evidence validation, OS-level candidate isolation and reproducibility guarantees. Make benchmark V3 the default for new experiments while retaining explicit historical reproduction modes.

The purpose of this milestone is to measure the practical value of local knowledge systems when consumed by a frontier language model, rather than treating retrieval passages as final answers.

Implement a provider-independent LLM interface and a trusted, narrowly scoped inference broker that preserves the existing candidate isolation boundary. Candidate workers must not receive API credentials, unrestricted network access, private benchmark information or evaluator access. The inference broker must operate exclusively on explicitly permitted inputs and must not be able to access private evaluation artifacts.

Implement four initial end-to-end candidates:

1. Frontier LLM without access to the knowledge corpus.
2. Frontier LLM with the entire permitted corpus, subject to explicit context limits.
3. Frontier LLM with evidence retrieved by the existing Markdown/ripgrep implementation.
4. Frontier LLM with evidence retrieved by the existing SQLite FTS implementation.

Use equivalent answer instructions, model configurations and generation budgets. Distinguish one-shot retrieval from optional iterative tool-assisted retrieval, and do not combine their results without explicit labeling.

Require the existing atomic answer-or-abstain contract. Record malformed responses, refusals, timeouts and provider failures without silently excluding them from results. Keep retrieval evidence separate from generated answers.

Measure factual answer accuracy, abstention accuracy, evidence recall and precision, complete-path recall, ingestion time, retrieval latency, model latency, end-to-end latency, input and output tokens, tool calls, storage consumption and reported inference costs.

Record exact model identifiers, prompts, decoding settings, provider metadata, raw responses and experiment configuration. Distinguish deterministic dataset reproducibility from stochastic model behavior. Support repeated model trials and offline replay of recorded responses.

Provide configurable provider adapters, a deterministic mock provider for automated tests, explicit experiment budgets and a cost-limited live evaluation mode. Never fabricate live experimental results.

Include automated tests for broker isolation, credential protection, answer parsing, provider errors, budget enforcement, and prevention of ground-truth leakage.

Use development worlds for implementation and debugging, then freeze configurations before conducting a small fresh-world live pilot. Archive actual results and document limitations. If live credentials are unavailable, clearly report that live evaluation remains unexecuted.

Do not implement embeddings, vector databases, knowledge graphs, neural memory, fine-tuning or Workbench integration in this milestone. Establish a trustworthy end-to-end frontier-model baseline first.

IVIK remains a standalone, architecture-neutral knowledge-engine research project.

**Extends existing code** from `59694283fbb0`: its tests that passed then (in tests/anvil/p191463e, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/pa1bf509`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Make benchmark V3 the default for new experiments | verified | 1 |
| T2 | Provider interface, isolated inference broker and run-frontier core | verified | 3 |
| T3 | Retrieval candidates with one-shot and iterative modes | verified | 2 |
| T4 | Budgets and live provider adapters with credential protection | verified | 2 |
| T5 | Frozen configurations, fresh worlds, offline replay, docs and pilot record | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 2 | 0 | run-experiment --seed 1 with no --benchmark-version records benchmark_version 3 and measurement_version 2 and prints METRICS lines. This intentionally changes behavior checked by tests/unit/test_run_traces_isolation.py (test_defaults_to_version_one and the TestGuard/TestIsolation/TestTraces tests that rely on the v1 default); those tests must be updated to pass --benchmark-version 1, with assertions otherwise unchanged. |
| AC2 | satisfied | 1 | 0 | run-multiseed --seeds 1,2,3,4,5 --candidates none with no --benchmark-version writes a report with benchmark_version 3 and measurement_version 2. |
| AC3 | satisfied | 2 | 0 | run-frontier --seed 1 --candidates llm-none,llm-corpus (default mock) exits 0 and prints FRONTIER, WORLD, per-candidate CANDIDATE/OUTCOMES/USAGE and RESULT lines as in usage, with mode closed-book and full-corpus, live=no, ok equal to responses, evidence metrics n/a. |
| AC4 | satisfied | 1 | 0 | In responses.jsonl of that run, request.system, max_output_tokens, temperature and model are identical across llm-none and llm-corpus; llm-corpus requests contain corpus lines from documents with Year <= as_of and none from later documents; llm-none requests contain no corpus lines. |
| AC5 | satisfied | 2 | 0 | With a mock script cycling a correct-format answer, prose, a code-fenced JSON object, an extra-key object, refusal, timeout and provider_error, OUTCOMES counts each (ok, malformed, refusal, timeout, provider_error), records.jsonl holds every record, failures equals the non-ok count, and failed records are incorrect and remain in responses. |
| AC6 | satisfied | 1 | 0 | With --max-context-chars 10, every llm-corpus record has outcome context_exceeded, calls=0, and no line is written to responses.jsonl for it, while llm-none is unaffected. |
| AC7 | satisfied | 1 | 0 | --trials 3 yields responses = 3 * questions per candidate with trial values 1..3 in records.jsonl, and two runs with the same seed and mock script give identical world/corpus/benchmark hashes, outcomes and answers. |
| AC8 | satisfied | 1 | 0 | result.json, responses.jsonl and records.jsonl contain every field listed in usage, including exact model id, system_prompt, decoding settings, raw responses, latencies, token counts, storage, cost_usd (computed from given prices) and reproducibility labels. |
| AC9 | satisfied | 1 | 0 | --model and --temperature values appear verbatim in each recorded request and in result.json; without prices cost_usd prints n/a. |
| AC10 | satisfied | 1 | 0 | No request in responses.jsonl contains a question category, the world seed field, unanswerable_kind, supporting-fact data, private file paths or the expected value other than as it occurs in permitted question/corpus text (llm-none requests contain only the instructions, question and as_of). |
| AC11 | satisfied | 1 | 0 | result.json broker reports backend landlock, established true, fail_closed true; the broker runs in a separate process whose filesystem access excludes IVIK_HOME and the ivik/evaluation and ivik/validation sources. |
| AC12 | satisfied | 1 | 0 | run-frontier --seed 1 (default candidates) reports four candidates; llm-grep and llm-sqlite-fts have mode one-shot, numeric evidence_recall/precision/path_recall, evidence refs in records.jsonl, and their requests include the cited corpus lines; evidence is stored separately from answers. |
| AC13 | satisfied | 1 | 0 | --retrieval-mode iterative with a script of a search request then an answer yields mode=iterative, tool_calls equal to the number of records, two calls per record, retrieved lines in the second request, and the first request has no documents. |
| AC14 | satisfied | 1 | 0 | In iterative mode a script that always requests search with --max-tool-calls 1 yields outcome tool_limit for every record with exactly 1 tool call each; in one-shot mode the same reply is malformed. |
| AC15 | satisfied | 1 | 0 | --retrieval-mode iterative with --candidates llm-none fails with 'error: iterative mode supports only llm-grep,llm-sqlite-fts', exit 2. |
| AC16 | satisfied | 1 | 0 | --max-calls 2 results in exactly 2 provider calls; all remaining records have outcome budget_exceeded and are still counted in responses. |
| AC17 | satisfied | 3 | 0 | --max-cost-usd with both prices set so one reservation exceeds it makes calls=0 with every record budget_exceeded; --max-cost-usd without prices is an error with the usage message, exit 2. |
| AC18 | satisfied | 1 | 0 | For a non-mock provider: missing --live, missing --max-cost-usd, and missing model each give their error with exit 2; with all present but no IVIK_LLM_API_KEY, stdout is 'LIVE unexecuted: IVIK_LLM_API_KEY not set', exit 3, and no fr directory is created. |
| AC19 | satisfied | 2 | 0 | openai-chat and anthropic-messages with IVIK_LLM_URL pointing at a local 127.0.0.1 server send the documented headers and body, and parse text, refusal, usage and model; HTTP 500, a redirect (not followed) and a slow response are recorded as provider_error, provider_error and timeout. |
| AC20 | satisfied | 1 | 0 | With IVIK_LLM_API_KEY set and a local server that echoes the key in success and error bodies and headers, the key appears nowhere in stdout, stderr or any file under IVIK_HOME (it is redacted). |
| AC21 | satisfied | 1 | 0 | A non-loopback http IVIK_LLM_URL for a live provider gives 'error: insecure provider URL', exit 2. |
| AC22 | satisfied | 2 | 0 | freeze-frontier --out F --candidates llm-none --trials 2 prints FROZEN <sha256 of F>; run-frontier --config F --fresh-worlds 2 prints role=evaluation, two WORLD lines with different entropy seeds, uses the frozen settings and records config_sha256. |
| AC23 | satisfied | 2 | 0 | run-frontier --config F combined with --trials gives 'error: settings are fixed by --config'; --fresh-worlds without --config errors; a config whose source_hashes were altered gives 'error: implementation changed since configuration was frozen'; all exit 2. |
| AC24 | satisfied | 2 | 0 | replay-frontier --run fr-0001 without any key prints the original CANDIDATE/OUTCOMES/USAGE lines and MATCH yes, leaving the run's files unchanged. |
| AC25 | satisfied | 2 | 0 | Editing responses.jsonl makes replay-frontier fail with 'error: recorded artifacts do not match: responses.jsonl', exit 2; an unknown id gives 'error: unknown run: <id>'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 978638 | 23674 | $0.75 | 217s |
| implementer | pi | qwen3.8-flash-next | 8 | 5 | 21359971 | 354289 | $0.00 | 18264s |
| implementer | claude |  | 1 | 1 | 528432 | 25301 | $0.67 | 217s |
| test_author | codex |  | 1 | 1 | 945678 | 17387 | $0.00 | 390s |
| verifier | verifier |  | 8 | 8 | 0 | 0 | $0.00 | 514s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_default_benchmark_version.py, tests/unit/test_run_traces_isolation.py
- **worker_failed** T2 attempt 1 timed_out: agent exceeded 2700s; sandbox stopped
- **worker_failed** T2 attempt 2 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_frontier.py
- **verification_failed** T3 attempt 1 failed verification: 2 acceptance criteria not satisfied
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_frontier.py, tests/unit/test_frontier_retrieval.py
- **worker_failed** T4 attempt 1 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/live_server.py, tests/unit/test_frontier_live.py
- **existing_tests_changed** T5 T5 changed existing tests: tests/unit/test_frontier_freeze_replay.py
