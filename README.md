# IVIK - Research Laboratory for Fictional Universe Information Retrieval

IVIK is a CLI tool for reproducible research in information retrieval within fictional universes.

## Installation

No installation required. IVIK is a Python 3 script using only standard library modules.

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
python3 ivik.py generate-benchmark --world DIR --out DIR [--per-category INT]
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
python3 ivik.py run-experiment --seed INT [--size INT] [--mutations INT] [--per-category INT] [--candidates LIST] [--include-oracle]
```

- `--seed`: Random seed
- `--size`: Number of systems
- `--mutations`: Number of mutations
- `--per-category`: Questions per category
- `--candidates`: Comma-separated candidate names (default: none,grep,sqlite-fts)
- `--include-oracle`: Include oracle candidate

#### `run-lifecycle`
Measure a candidate across one knowledge mutation: before the update, after the
event document is added incrementally and after it is removed again. The corpus
is ingested exactly once.

```bash
python3 ivik.py run-lifecycle --seed INT [--size INT] [--mutations INT] [--event INT] [--candidates LIST]
```

- `--seed`: Random seed
- `--size`: Number of systems
- `--mutations`: Number of mutations (the event number must be in `1..mutations`)
- `--event`: Which mutation event to study, 1-based chronological (default: 1)
- `--candidates`: Comma-separated candidate names (default: none,grep,sqlite-fts);
  `llm`, `oracle` and `probe` do not support lifecycle

Each phase asks two questions about the changed entity: *historical* (as of year
Y-1, the pre-event value) and *current* (as of year Y, the post-event value).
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
python3 ivik.py diagnose-retrieval --seed INT [--size INT] [--mutations INT] [--per-category INT] [--benchmark-version 1|2]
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
python3 ivik.py run-multiseed --seeds LIST [--size INT] [--mutations INT] [--per-category INT] [--candidates LIST] [--benchmark-version 1|2]
```

- `--seeds`: comma-separated distinct integers, at least 5 (duplicates are
counted once; fewer than 5 distinct is an error)
- `--benchmark-version`: default `2` (de-duplicated benchmark)

Stdout: `MULTISEED ms-NNNN seeds=<n>`, one `CANDIDATE <name> mean=<0.000>
stdev=<0.000> failures=<n>` line per candidate, `UNIQUE <total unique>/<total
requested>` and `REPORT <path>`. The report at
`$IVIK_HOME/multiseed/ms-NNNN/report.json` also records per seed the
`world_hash`, `benchmark_hash`, `requested_questions` and
`unique_questions`, so the study is auditable: repeating it with the same
seeds in a fresh `IVIK_HOME` reproduces identical hashes.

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

## Validity audit

`docs/validity-audit.md` documents the threat model behind candidate
isolation, its known limitations, the grep vs sqlite-fts retrieval diagnosis
and the recorded multi-seed results.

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
