# Phase III.1 — Frontier-model orchestration and end-to-end evaluation

Phase III.1 evaluates a frontier LLM end to end on benchmark V3 worlds: the
model is asked the same validated questions the offline candidates answer,
under equal instructions and generation settings, with or without retrieved
evidence. All inference goes through a provider-independent, OS-isolated
inference broker. Configurations can be frozen and executed on fresh worlds,
and every recorded run can be replayed offline.

## Commands

### `run-frontier`

```bash
python3 ivik.py run-frontier --seed INT | --config FILE (--fresh-worlds N | --seed INT)
    [--size INT] [--mutations INT] [--per-category INT]
    [--candidates LIST] [--retrieval-mode one-shot|iterative] [--trials INT]
    [--provider mock|openai-chat|anthropic-messages] [--model ID]
    [--temperature FLOAT] [--max-output-tokens INT] [--timeout SECONDS]
    [--max-context-chars INT] [--max-tool-calls INT] [--max-calls INT]
    [--max-cost-usd FLOAT] [--input-price-per-mtok FLOAT] [--output-price-per-mtok FLOAT]
    [--mock-script FILE] [--live]
```

Always benchmark version 3. Candidates: `llm-none` (closed-book), `llm-corpus`
(full-corpus), `llm-grep` and `llm-sqlite-fts` (retrieval through the existing
OS-isolated workers). Default candidates are all four in `one-shot` mode and
the two retrieval candidates in `iterative` mode. Answers must obey the atomic
contract — exactly one JSON object `{"status":"answer","value":"..."}` or
`{"status":"abstain","value":null}`; anything else is recorded as `malformed`.
Failures (malformed, refusal, timeout, provider_error, context_exceeded,
budget_exceeded, tool_limit, retrieval_error) count as incorrect and are never
excluded.

Stdout: a `FRONTIER fr-NNNN role=<development|evaluation> ...` header, one
`WORLD seed=<s> questions=<n>` line per world, three lines per candidate
(`CANDIDATE`, `OUTCOMES`, `USAGE`) and the `RESULT` path. Artifacts live in
`$IVIK_HOME/frontier/fr-NNNN/` (`result.json`, `responses.jsonl`,
`records.jsonl`, `worlds/<k>/...`); frontier runs are not registered in
`list-runs`. `result.json` records every setting, the system prompt, world
hashes, latencies, token and cost usage, the broker security report,
reproducibility labels and the sha256 of `responses.jsonl` and
`records.jsonl`.

With `--provider mock` (the default) no network is reached; without
`--mock-script` every call abstains. With a live provider, `--live`, a
positive `--max-cost-usd`, both prices and a model (`--model` or
`IVIK_LLM_MODEL`) are mandatory, checked in that order; if
`IVIK_LLM_API_KEY` is unset the command prints
`LIVE unexecuted: IVIK_LLM_API_KEY not set`, exits 3 and writes nothing.
The credential is handed only to the broker process and is redacted from
everything the broker returns.

### `freeze-frontier`

```bash
python3 ivik.py freeze-frontier --out FILE [any run-frontier setting from --size through --output-price-per-mtok]
```

Writes the settings (by option name), the shared system prompt and the
implementation's source hashes to `FILE` and prints `FROZEN <sha256 of FILE>`.
It calls no provider and needs no key. This is the way to pin a study: the
same file drives development runs (`--seed`) and evaluation runs
(`--fresh-worlds`).

### `run-frontier --config FILE`

The frozen settings are used verbatim; only `--seed`, `--fresh-worlds`,
`--mock-script` and `--live` may accompany `--config` (anything else fails
with `error: settings are fixed by --config`). If the implementation's source
hashes differ from those recorded at freeze time the run refuses to start
(`error: implementation changed since configuration was frozen`).

`--fresh-worlds N` (1..20) draws N distinct seeds from system entropy, marks
the run `role=evaluation` and records `config_sha256` in `result.json`. An
explicit `--seed` marks the run `role=development`, exactly as before.

### `replay-frontier`

```bash
python3 ivik.py replay-frontier --run fr-NNNN
```

Offline re-scoring: it re-parses the recorded responses and re-runs the strict
V3 scorer against the run's own archived ground truth — no provider, no
network, no key — and modifies nothing. It prints `REPLAY fr-NNNN`, the
original `CANDIDATE`/`OUTCOMES`/`USAGE` lines, then `MATCH yes` (exit 0) when
the recomputed outcomes and correctness agree with `records.jsonl`, or
`MATCH no` (exit 1). The sha256 stored in `result.json` guards the artifacts:
an edited `responses.jsonl` or `records.jsonl` fails with
`error: recorded artifacts do not match: <filename>` (exit 2), and an
unknown id fails with `error: unknown run: <id>`.

## Deterministic datasets, stochastic models

Reproducibility splits in two, and `result.json` labels each half separately.

* **Datasets are deterministic.** Worlds, corpora, benchmarks and the
  validation proofs come from `--seed` (development) and are byte-identical
  across runs; `--fresh-worlds` seeds are random by design, but every world's
  hashes are recorded and its files archived, so an evaluation world can be
  re-derived and audited after the fact. Scoring is deterministic: replaying
  the recorded responses always yields the same metrics.
* **Model responses are not.** A live provider is a network service whose
  outputs may vary across calls and over time; the mock provider exists
  precisely because it is deterministic (`model_responses: deterministic`
  vs `stochastic` in `result.json`). Every raw response, model id, decoding
  setting and latency is recorded in `responses.jsonl`, so the *measurement*
  of a live run is reproducible even though the run itself is not: replay
  re-scores what the model actually said, it cannot make the model say it
  again. Comparisons between live runs must therefore use fresh worlds,
  repeated trials and the recorded cost/usage, not single point scores.

Because of this split, never present mock output as live results, and never
treat a mock `MATCH yes` as evidence about a real model — it only proves the
measurement pipeline is deterministic.

## Limitations

* Replay re-derives outcomes from recorded responses where they are
  re-derivable (the answer contract, iterative search requests, call-free
  outcomes). Timeout versus provider_error versus refusal cannot be
  distinguished offline from the recorded call alone; the recorded outcome is
  kept and the correctness re-check still applies.
* Budget enforcement is pre-call, using a worst-case reservation; the
  reservation is an estimate of cost, not a provider quote, so realized spend
  can be lower than refused spend.
* `--fresh-worlds` is capped at 20 worlds per command, and each fresh seed is
  used exactly once by that run; the seeds are not re-publishable.
* The iterative protocol is one free-text `search` request per reply with at
  most `--max-tool-calls` executed searches per record; there is no provider
  tool API, no streaming, no retries and no parallel calls. The offer states
  that budget ("up to N text searches") and each result message states how
  many searches remain. Runs recorded before Experiment 003 told the model it
  could request *one* search whatever the budget. A `sqlite-fts` search is an
  exact-phrase FTS5 match on the query text, and lines already shown in the
  same record are not re-sent (a repeat search reports no matched lines);
  the model is told neither.
* Evidence shown to the model is restricted to corpus lines with
  `Year <= as_of`; undated documents are excluded from full-corpus prompts.
* The broker requires Linux Landlock; if isolation cannot be established the
  run fails closed.

## Pilot status

See [`samples/phase-iii.1/README.md`](../samples/phase-iii.1/README.md). The
pilot configuration is frozen and the pipeline was exercised on development
seeds with the deterministic mock, including a fresh-worlds evaluation run
against the mock. **A live fresh-world pilot was not executed**: the build
environment has no `IVIK_LLM_API_KEY`, and `run-frontier --config
pilot-config.json --fresh-worlds 2 --live` correctly reports
`LIVE unexecuted: IVIK_LLM_API_KEY not set` (exit 3) without writing a run.
No live results existed in this repository at that point. The first
archived live frontier results are Experiment 003
([`samples/experiment-003/`](../samples/experiment-003/)).
