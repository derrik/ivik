# IVIK - Research Laboratory for Fictional Universe Information Retrieval

IVIK is a CLI tool for reproducible research in information retrieval within fictional universes.

## Installation

IVIK uses Python 3.10+ standard library modules. World generation and validation
are portable; candidate execution requires Linux x86_64 with Landlock ABI 6+
and seccomp. Execution fails closed if the OS boundary cannot be established.
Ripgrep is optional; the grep candidate retains its Python fallback.

## Usage

```bash
python3 ivik.py <command> [args]
```

### Commands

#### `generate-world`
Generate a deterministic fictional universe.

```bash
python3 ivik.py generate-world --seed INT --size INT [--mutations INT] --out DIR
```

- `--seed`: Random seed for deterministic generation
- `--size`: Number of systems (2-100)
- `--mutations`: Number of mutations (1-50)
- `--out`: Output directory

#### `render-corpus`
Render a world to Markdown corpus.

```bash
python3 ivik.py render-corpus --world DIR --out DIR [--renderer template]
```

- `--world`: Directory containing world.json
- `--out`: Output directory for Markdown files
- `--renderer`: Renderer to use (default: template)

#### `generate-benchmark`
Generate benchmark questions and answers.

```bash
python3 ivik.py generate-benchmark --world DIR --out DIR [--per-category INT] [--benchmark-version 1|2|3]
```

- `--world`: Directory containing world.json
- `--out`: Output directory for questions.json and answers.json
- `--per-category`: Questions per category (1-20)

#### `list-candidates`
List available candidate systems.

```bash
python3 ivik.py list-candidates
```

Candidates:
- `none` (control): Always returns "unknown"
- `grep` (baseline): Basic text search
- `sqlite-fts` (baseline): Full-text search
- `llm` (optional): LLM integration (requires IVIK_LLM_API_KEY)
- `oracle` (validation): Returns ground truth

#### `run-experiment`
Run an experiment and record results.

```bash
python3 ivik.py run-experiment --seed INT [--size INT] [--mutations INT] [--per-category INT] [--candidates LIST] [--include-oracle] [--benchmark-version 1|2|3]
```

- `--seed`: Random seed
- `--size`: Number of systems
- `--mutations`: Number of mutations
- `--per-category`: Questions per category
- `--candidates`: Comma-separated candidate names (default: none,grep,sqlite-fts)
- `--include-oracle`: Include oracle candidate
- `--benchmark-version`: default `3` (measurement version 2). Pass
  `--benchmark-version 1|2` to reproduce historical measurements made with the
  legacy question sets and substring scoring.

Each V3 run also prints one `METRICS <candidate> ...` line with the six V3
metrics (evidence recall/precision, factual answer accuracy, abstention and
answerability accuracy, complete path recall).

#### `run-lifecycle`
Measure a candidate across one knowledge mutation: before the update, after the
event document is added incrementally and after it is removed again. The corpus
is ingested exactly once.

```bash
python3 ivik.py run-lifecycle --seed INT [--size INT] [--mutations INT] [--event INT] [--candidates LIST] [--measurement-version 1|2]
```

- `--seed`: Random seed
- `--size`: Number of systems
- `--mutations`: Number of mutations (the event number must be in `1..mutations`)
- `--event`: Which mutation event to study, 1-based chronological (default: 1)
- `--candidates`: Comma-separated candidate names (default: none,grep,sqlite-fts);
  `llm`, `oracle` and `probe` do not support lifecycle

Each phase asks two questions about the changed entity: *historical* (as of year
Y-1, the pre-event value) and *current* (as of year Y, the post-event value).
Measurement version 2 is the default: a current fact with its supporting update
absent requires abstention, while the historical fact remains answerable. It
uses strict atomic answers and a corpus containing no future-event documents.
Version 1 retains the historical scoring and phase semantics. Both versions
use the same OS-isolated worker across ingest, incremental update and deletion.
Stdout reports one `PHASE` line per phase and candidate, then a `CLASSIFY` line
(`stale_before`, `correction`, `deletion`) and an `INGEST` line
(`full=1 incremental=2`, i.e. one full ingest plus one `add_document` and one
`remove_document`).

#### `diagnose-retrieval`
Run the `grep` and `sqlite-fts` baselines on one benchmark (recorded as a
normal run) and attribute every wrong answer to a failure class from the run's
traces: retrieval (the expected value was never retrieved), extraction (it was
retrieved but not read out), hallucination, execution or unclassified.

```bash
python3 ivik.py diagnose-retrieval --seed INT [--size INT] [--mutations INT] [--per-category INT] [--benchmark-version 1|2|3]
```

- `--benchmark-version`: default `1`

Stdout: a `DIAGNOSE seed=<s> questions=<n>` header, one `CANDIDATE <name>
retrieval=<a> extraction=<b> hallucination=<c> execution=<d> unclassified=<e>`
line per baseline (the counts sum to that candidate's incorrect answers),
`EVIDENCE_IDENTICAL <k>/<n>` and `ANSWER_IDENTICAL <k>/<n>` comparing the two
retrievers question by question, `SHARED ivik.candidates.common.compose_answer`
(the answer logic both baselines share), and `RUN <run id>`; the run is
registered and listed by `list-runs`.

#### `run-multiseed`
Repeat the experiment over at least five distinct seeds — each seed an
independent, fully registered run — and aggregate per candidate: mean and
population stdev accuracy, per-category mean/stdev/min/max, per-seed
accuracies, latency percentiles (min/p50/p95/max over all questions of all
seeds) and total execution failures.

```bash
python3 ivik.py run-multiseed --seeds LIST [--size INT] [--mutations INT] [--per-category INT] [--candidates LIST] [--benchmark-version 1|2|3]
```

- `--seeds`: comma-separated distinct integers, at least 5 (duplicates are
counted once; fewer than 5 distinct is an error)
- `--benchmark-version`: default `3` (measurement version 2). Pass
  `--benchmark-version 1|2` to reproduce a historical multi-seed study.

Stdout: `MULTISEED ms-NNNN seeds=<n>`, one `CANDIDATE <name> mean=<0.000>
stdev=<0.000> failures=<n>` line per candidate, `UNIQUE <total unique>/<total
requested>` and `REPORT <path>`. The report at
`$IVIK_HOME/multiseed/ms-NNNN/report.json` also records per seed the
`world_hash`, `benchmark_hash`, `requested_questions` and
`unique_questions`, so the study is auditable: repeating it with the same
seeds in a fresh `IVIK_HOME` reproduces identical hashes.

#### `run-frontier`
End-to-end frontier-LLM evaluation on a V3 world (always benchmark version 3),
through the isolated inference broker. Candidates: `llm-none` (closed-book),
`llm-corpus` (full-corpus), `llm-grep` and `llm-sqlite-fts` (one-shot or
iterative retrieval). Failures (malformed, refusal, timeout, provider errors,
context/budget/tool limits) count as incorrect and are never excluded.

```bash
python3 ivik.py run-frontier --seed INT
python3 ivik.py run-frontier --config FILE --fresh-worlds N   # evaluation worlds
```

- `--seed`: development world (deterministic dataset role)
- `--config`: a `freeze-frontier` file; its settings are used verbatim and
  only `--seed`, `--fresh-worlds`, `--mock-script` and `--live` may accompany
  it
- `--fresh-worlds`: with `--config`, 1..20 evaluation worlds whose seeds come
  from system entropy; `result.json` records `config_sha256`
- `--candidates`: default all four (one-shot) or the two retrieval candidates
  (iterative); `--provider mock|openai-chat|anthropic-messages` (default mock)
- `--trials`, `--max-context-chars`, `--max-tool-calls`, `--max-calls`,
  `--max-cost-usd` with `--input-price-per-mtok`/`--output-price-per-mtok`,
  `--timeout`, `--temperature`, `--max-output-tokens`, `--mock-script`, `--live`

Live providers require `--live`, a positive `--max-cost-usd`, both prices and
a model; without `IVIK_LLM_API_KEY` the command prints
`LIVE unexecuted: IVIK_LLM_API_KEY not set`, exits 3 and writes nothing.
Stdout: `FRONTIER fr-NNNN role=<development|evaluation> ...`, one `WORLD`
line per world, `CANDIDATE`/`OUTCOMES`/`USAGE` per candidate and `RESULT`.

#### `freeze-frontier`
Freeze run-frontier settings (every option from `--size` through
`--output-price-per-mtok`), the shared system prompt and the implementation
source hashes into a configuration file; calls no provider and needs no key.

```bash
python3 ivik.py freeze-frontier --out FILE [--size INT ... --output-price-per-mtok FLOAT]
```

Stdout: `FROZEN <sha256 of FILE>`. A `--config` run refuses to start if the
source hashes changed since the freeze
(`implementation changed since configuration was frozen`).

#### `replay-frontier`
Offline re-scoring of a recorded frontier run: re-parses the recorded
responses and re-runs the strict scorer against the run's archived ground
truth. No provider, no network, no key; the run's files are not modified.

```bash
python3 ivik.py replay-frontier --run fr-NNNN
```

Stdout: `REPLAY fr-NNNN`, the original `CANDIDATE`/`OUTCOMES`/`USAGE` lines,
then `MATCH yes` (exit 0) or `MATCH no` (exit 1). The sha256 hashes recorded
in `result.json` guard the artifacts: an edited `responses.jsonl` or
`records.jsonl` fails with `recorded artifacts do not match: <filename>`
(exit 2); an unknown id with `unknown run: <id>`.

#### `list-runs`
List saved experiment runs.

```bash
python3 ivik.py list-runs
```

Output format: `run-NNNN seed=X size=Y candidates=name1,name2,name3`

#### `export-results`
Export experiment results.

```bash
python3 ivik.py export-results --format json|csv [--run RUN_ID] [--out FILE]
```

- `--format`: Output format (json or csv)
- `--run`: Specific run ID to export
- `--out`: Output file (default: stdout)

## Environment Variables

- `IVIK_HOME`: Directory for runs and registry (default: ./.ivik_home)
- `IVIK_LLM_API_KEY`: API key for LLM candidate
- `IVIK_LLM_MODEL`: Model identifier for LLM candidate
- `IVIK_LLM_URL`: Optional endpoint URL for LLM candidate

## Output

Results are stored in `IVIK_HOME/runs/run-NNNN/` with:
- `corpus/`: Markdown files from render-corpus
- `public/questions.json`: Benchmark questions
- `private/world.json`: World data
- `private/answers.json`: Benchmark answers
- `traces.jsonl`: one JSON line per candidate and question (question, as_of,
  retrieved evidence, answer, expected, correct, latency, error, failure class)
- `result.json`: Experiment results

All results are also appended to `IVIK_HOME/registry.jsonl`.

Lifecycle studies are stored in `IVIK_HOME/lifecycle/lc-NNNN/` with `corpus/`
(the corpus without the event document), `work/` (candidate scratch space) and
`result.json` (phases, answers, evidence and the classify verdicts). They are
not experiment runs and are not registered in `registry.jsonl`.

Multi-seed studies are stored in `IVIK_HOME/multiseed/ms-NNNN/report.json`;
like lifecycle studies they are not registered themselves, but every
individual seed run they aggregate is registered under `runs/` as usual.

Frontier runs are stored in `IVIK_HOME/frontier/fr-NNNN/` (they are not
listed by `list-runs`) with `result.json` (settings, worlds and hashes,
per-candidate metrics/outcomes/usage, broker report, reproducibility labels,
`code_revision`, `source_hashes`, `config_sha256` for `--config` runs, and
the sha256 of both JSONL artifacts), `responses.jsonl` (one line per model
call: request, raw response, usage, latency), `records.jsonl` (one line per
world/candidate/trial/question) and `worlds/<k>/` (the archived corpus,
public questions and private answer key used for offline replay).

## Validity audit

[`docs/phase-ii.1-validity.md`](docs/phase-ii.1-validity.md) describes the current
measurement contracts, OS boundary, fresh evaluation policy and limitations.
The earlier [`docs/validity-audit.md`](docs/validity-audit.md) remains a historical
record of Phase II and its in-process isolation implementation.
[`docs/phase-iii.1.md`](docs/phase-iii.1.md) documents the frontier evaluation
commands, the frozen-configuration/fresh-worlds/offline-replay workflow, the
split between deterministic datasets and stochastic models, and its
limitations.

### Phase II.1 measurement

Benchmark versions 1 and 2 retain their question/answer bytes and legacy
substring scoring. Version 3 uses measurement version 2: exact atomic answers,
known-entity unanswerables, and dated supporting relationship paths.
`run-experiment` and `run-multiseed` default to version 3 for new validity
studies; `generate-benchmark` and `diagnose-retrieval` still default to version
1. To reproduce historical numbers, pass `--benchmark-version 1|2` explicitly.
Do not compare scores across measurement versions.

```bash
# Development: explicit, reusable seeds.
python3 ivik.py run-experiment --seed 42 --size 10 --mutations 10 --per-category 20 --benchmark-version 3 --include-oracle
python3 ivik.py run-multiseed --seeds 1,2,3,4,5 --benchmark-version 3

# Evaluation: freeze implementation and settings, then generate fresh worlds.
python3 ivik.py run-multiseed --fresh-worlds 20 --dataset-role evaluation --benchmark-version 3 --size 10 --mutations 10 --per-category 20
```

Evaluation accepts no caller-selected seeds. A saved plan fixes source hashes,
candidates, parameters and seeds before any world generation or execution.
Each evaluation world is used once; after results are published, replay it as
development data. Reports contain paired candidate comparisons and 95%
percentile bootstrap intervals, resampling entire worlds (5,000 replicates by
default, configurable with `--bootstrap-replicates`).

Results report **evidence recall**, **evidence precision**, **factual answer
accuracy**, **abstention accuracy**, answerability accuracy and complete-path
recall separately, with eligible question counts. Traces hold exact document
and line citations. Private supporting-fact files record every required hop
and its dated evidence. All metrics and version labels are available in JSON;
CSV exports containing revised runs append the revised metrics and versions.

Candidate answers use `{"status":"answer","value":"one factual value"}` or
`{"status":"abstain","value":null}`. Extra fields and additional answer text
receive no credit. Existing baselines retain their original passage outputs;
only citation instrumentation was added. The transport wraps those passages
unchanged, so retrieval can succeed while strict factual answer accuracy is
zero. Network-backed candidates are unavailable in the offline OS boundary.

The Phase III.1 pilot record is preserved under `samples/phase-iii.1/`: the
frozen pilot configuration, the deterministic-mock pipeline validation and
the record that the **live fresh-world pilot remains unexecuted** (no
`IVIK_LLM_API_KEY` was available; nothing there is a live result).

Two fresh 20-world studies are preserved under `samples/phase-ii.1/`, including
the import-boundary review of the first study and a disjoint follow-up under
the final implementation. See the [final report](samples/phase-ii.1/study-002/report.json)
and [verified archive](samples/phase-ii.1/study-002/verification.json).

### Experiment 000 archive

The original laboratory reproducibility check is preserved in
[`samples/experiment-000/comparison.json`](samples/experiment-000/comparison.json),
with both runs' datasets and results under `samples/experiment-000/runs/`.
It ran twice at revision `40529185c12ab292aacd0cefb232930a1bbb70cf` using
`--seed 42 --size 10 --mutations 10 --per-category 20 --include-oracle`.
All answers, correctness flags, and dataset hashes matched; only run IDs and
timing differed. These are historical version-1 results, including ten repeated
correction questions. Candidate scratch databases and the redundant registry
are omitted from the archive; the original run files remain in `.ivik_home/`.

### Experiment 003 archive (Active Recall)

[`samples/experiment-003/`](samples/experiment-003/) holds a preregistered,
paired live comparison of passive one-shot versus model-directed iterative
(up to 3 searches) `llm-sqlite-fts` retrieval with `claude-sonnet-4-6` on five
development-role V3 worlds: frozen configurations, seeds, all run artifacts,
offline replay verification, paired analysis, the
[report](samples/experiment-003/REPORT.md) and an
[executive summary](samples/experiment-003/SUMMARY.md). Iterative runs from
before commit `1139f44` told the model it could make one search whatever
`--max-tool-calls` was; they are not comparable with later iterative runs.

## Benchmark Categories

Questions are generated in six categories:
- `direct`: Direct factual questions
- `paraphrase`: Paraphrased questions
- `reverse`: Reverse direction questions
- `multihop`: Multi-step reasoning questions
- `correction`: Questions about post-mutation values
- `unanswerable`: Questions with no answer in corpus

## Examples

Generate a world, render it, run a benchmark, and evaluate candidates:

```bash
# Generate a world with seed 7, size 4, 3 mutations
python3 ivik.py generate-world --seed 7 --size 4 --mutations 3 --out ./world

# Render to Markdown
python3 ivik.py render-corpus --world ./world --out ./corpus

# Generate benchmark with 5 questions per category
python3 ivik.py generate-benchmark --world ./world --out ./benchmark --per-category 5

# Run experiment
python3 ivik.py run-experiment --seed 7 --size 4 --mutations 3

# List runs
python3 ivik.py list-runs

# Export results as JSON
python3 ivik.py export-results --format json

# Export specific run as CSV
python3 ivik.py export-results --format csv --run run-0001 --out results.csv
```
