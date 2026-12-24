# IVIK - Research Laboratory for Fictional Universe Information Retrieval

IVIK is a CLI tool for reproducible research in information retrieval within fictional universes.

## Canonical publication

**[IVIK research report — From retrieving a source to justifying an answer](docs/research/revised/REPORT.md)**

Derrik Sakima · 21 December 2026 · [PDF](docs/research/revised/IVIK-Research.pdf) · [Executive summary](docs/research/revised/EXECUTIVE-SUMMARY.md)

The revised report is the canonical account of the completed initial research
program, covering Experiments 000–008, the neural-memory continuations and
IVIK Alpha. It is an openly available, AI-assisted technical research report.
The two rounds of AI review do not constitute formal academic peer review.

- [Release notes for the research report, edition 1.0](docs/research/revised/RELEASE-NOTES.md)
- [Reproduction guide and offline checks](docs/research/revised/reproduction/README.md)
- [IVIK V0 recommendation](docs/research/revised/IVIK-V0-RECOMMENDATION.md) · The combined design remains untested. · [IVIK V0 assessment contract](docs/v0-assessment.md) · [IVIK V0 local service & operator guide](docs/v0-service.md) · [IVIK V0 optional MCP adapter](docs/v0-mcp.md) · [IVIK V0 benchmark & test record](docs/v0-benchmark.md)

### Research archive

| Stage | Documents |
|---|---|
| Original edition | [Manuscript](docs/research/REPORT.md) · [PDF](docs/research/IVIK-Research.pdf) |
| Initial AI reviews | [Claude Opus](docs/research/PEER-REVIEW-OPUS.md) · [Gemini Carbon](docs/research/PEER-REVIEW-CARBON.md) |
| Revision | [Response to reviewers](docs/research/revised/RESPONSE-TO-REVIEWERS.md) · [Changelog](docs/research/revised/CHANGELOG.md) · [Version reviewed](https://github.com/derrik/ivik/tree/75bdcc473d63f5604834ed8535bf6a9ec816f869/docs/research/revised) |
| Final AI reviews | [Claude Opus](docs/research/FINAL-REVIEW-OPUS.md) · [Gemini Carbon](docs/research/FINAL-REVIEW-CARBON.md) |

The [founding brief](https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md)
defines the local-first, architecture-neutral objective. The working copy
of that file describes the later Experiment 006.4 task.

## Installation

IVIK uses Python 3.10+ standard library modules. World generation and validation
are portable; candidate execution requires Linux x86_64 with Landlock ABI 6+
and seccomp. Execution fails closed if the OS boundary cannot be established.
Ripgrep is optional; the grep candidate retains its Python fallback.

## Services

Two services keep knowledge on this machine. Neither is reachable from the network.

| Service | What it is |
|---|---|
| **IVIK V0** (`ivik-v0.service`) | The knowledge service: versioned sources, evidence search and scoped assessments over a Unix socket. [Operator guide](docs/v0-service.md). An optional [MCP adapter](docs/v0-mcp.md) gives assistants access to it. |
| **IVIK Alpha** (`ivik-alpha.service`) | The research demonstrator with a local reader model. [Guide](ivik_alpha/README.md). |

They run from a pinned release of `main`, never from a checkout, so editing or switching branches here
does not affect them:

```bash
scripts/deploy.sh            # deploy the newest commit on origin/main
scripts/deploy.sh COMMIT     # deploy that commit; also how to roll back
```

The script tests V0, builds a release in `~/.local/lib/ivik/`, takes a V0 snapshot, installs the units
in [`deploy/`](deploy/), and restarts the services. If one of them isn't ready within two minutes, it
puts the previous release back. It needs [`uv`](https://docs.astral.sh/uv/), and Alpha also needs
[its model](ivik_alpha/README.md#install). Two timers run beside V0: a daily snapshot and its metrics.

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

##### Paired representation study (Experiment 005D)

```bash
python3 ivik.py generate-benchmark --paired --seed INT --out DIR
```

Builds its own world (no `--world`). Optional: `--size 5`, `--mutations 4`,
`--per-category 5`, `--families`, `--doc-length` and the narrative level
options. Writes `public/<cond>/{corpus/,questions.json}` for `control`, `A`,
`B`, `C`, `v4`; `private/` (world, annotations, answers, `mapping.json`); and
`study.json`. Prints one `CONDITION` line each and `PAIRS <n>`. `--out` must be
empty or absent. See `docs/experiment-005d.md`.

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
  `llm`, `oracle` and `probe` do not support lifecycle. The seventeen
  explorer retrievers are accepted: the explorer worker ingests once and
  applies `add_document`/`remove_document` incrementally (lexicon, adjacency
  and graph updated in place, without a full re-ingest), so each explorer
  prints `INGEST <name> full=1 incremental=2`.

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

Pathfinder candidates (see "Pathfinders" below) are accepted too. Their
`INGEST <name> full=1 incremental=2` line is followed by
`REBUILD <name> match=<yes|no>`: `yes` only if, in every phase, both probes
return the same hits from the incrementally updated worker as from a new
worker that freshly ingests the same documents.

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

#### `list-retrievers`
Report all ten retrieval candidates — architecture, embedding model key and
availability. Order: `sqlite-fts`, `sqlite-bm25`, `dense-hash`,
`dense-minilm`, `dense-bge-small`, `dense-qwen3-0.6b`, `hybrid-hash`,
`hybrid-minilm`, `hybrid-bge-small`, `hybrid-qwen3-0.6b`.

```bash
python3 ivik.py list-retrievers
```

Output: one `RETRIEVER <name> architecture=<exact-phrase|bm25|dense|hybrid>
model=<key|-> status=available` line per retriever, or
`... status=unavailable: <reason>` where the reason is
`model artifacts missing: <key>`, `model artifacts do not match manifest: <key>`
or `optional dependency missing: <module>`.

With `--all` the same ten lines are followed, after them and in a fixed
order, by the seventeen *explorer* retrievers of Experiment 005
(`gated-hash`, `explore-hash-h1..h4`, `adjacency-h1..h4`, `graph-h1..h4`,
`hybrid-graph-hash-h1..h4`), each reported as
`RETRIEVER <name> architecture=<gated|exploration|adjacency|graph|hybrid-graph>
model=<hash|-> status=available` (explorers are local and always available).
Without `--all` the output is unchanged.

With `--components` the command instead prints the pathfinder components:
20 `POOL <pool> architecture=<explorer architecture|graph-id>` lines, five
`RANKER <ranker> model=<key|->` lines and four `SELECTOR <selector>` lines.

#### `list-models`
Report the four registered embedding models with their pinned configuration
and artifact status.

```bash
python3 ivik.py list-models
```

Output: one `MODEL <key> repo=<repo|-> revision=<40-hex|unpinned|-> dim=<n>
pooling=<hashing|mean|cls|last-token> normalize=l2 query_prefix=<yes|no>
files=<comma list|-> status=<builtin|missing|verified|mismatch>` line per
model, in order `hash`, `minilm`, `bge-small`, `qwen3-0.6b`. `hash` is the
standard-library reference embedding (status `builtin`, no artifacts).

#### `fetch-model`
Acquire one model's artifacts — copied from a local `--source DIR` (offline)
or downloaded from the pinned Hugging Face revision — into
`$IVIK_MODEL_DIR/<key>/files/`, and write `manifest.json`
(`{model, repo, revision, source, files: {name: sha256}}`) beside them.

```bash
python3 ivik.py fetch-model --model KEY [--source DIR]
```

Stdout: `FETCHED <key> files=<n> manifest=<sha256 of manifest.json>`. Errors
(exit 2, no manifest written): `unknown model: <k>`,
`model needs no artifacts: hash`, `source missing file: <name>`,
`model revision not pinned: <key>` and `cannot fetch model: <reason>`.

#### `search-corpus`
Run a single retriever over a corpus directory inside the isolated worker and
print the ranked hits. One evidence unit is one content line; only lines of
documents with `Year: <= --as-of` are candidates.

```bash
python3 ivik.py search-corpus --corpus DIR --retriever NAME --query TEXT --as-of INT [--depth INT=8]
```

Stdout: `SEARCH <name> hits=<n>`, then per hit
`HIT <rank> <document>:<line> score=<%.6f|n/a> <line text>` (`sqlite-fts`
returns the first K lines in document, line order with `score=n/a`). Ranked
retrievers sort by score desc, then document, then line. `hybrid-<x>` fuses
`sqlite-bm25` and `dense-<x>` rankings by reciprocal rank fusion
(`1/(60+rank)`, each ranked list truncated to 100). `--retriever` also
accepts every explorer (see below); explorer searches then print a trailer
after the hits: `GATE gated-hash query_entities=<n> passed=<n>
verdict=<supported|absent|no-entity>` for `gated-hash`, otherwise
`EXPLORE <name> hops=<n> steps=<n> entities=<n>` (hops executed with a
non-empty frontier, steps/sub-searches, visited entities), and for the
graph architectures additionally `GRAPH entities=<n> edges=<n> current=<n>
conflicts=<n>`. Errors: `unknown retriever: X`, `corpus not found: DIR`,
`--depth must be at least 1`, `retriever unavailable: <name>: <reason>`.

`--retriever` also accepts pathfinders, which add the options
`--token-budget INT`, `--max-expansions INT` (default 256) and `--trace FILE`
(see "Pathfinders" below).

#### Pathfinders (Experiment 005E)

A pathfinder is named `<pool>+<ranker>+<selector>`, for example
`graph-id-h2+bm25+path`. It runs in the isolated worker and is local,
deterministic and (except the `minilm` ranker) standard-library only.

- **Pools** (what is explored, N = 1..4): `explore-hash-hN`, `adjacency-hN`,
  `graph-hN`, `hybrid-graph-hash-hN` and `graph-id-hN`. The pool is every line
  the explorer returns at unlimited depth; lines with identical tokens are
  dropped and counted as duplicates. `graph-id-hN` is `graph-hN` with
  source-independent identity: entities are also derived from relationship
  assertions, so an entity and its edges survive without its own document.
  Ambiguous aliases resolve to nothing and are counted.
- **Rankers**: `hop` (`1/(1+hop)`), `bm25` (k1=1.2, b=0.75), `hash`, `minilm`
  (needs the fetched `minilm` artifacts), `hop-bm25` (half normalised BM25,
  half hop score).
- **Selectors**: `top` (rank order), `mmr` (0.7 relevance, 0.3 redundancy),
  `path` (beam search, width 8, over connected line sequences, then rank-order
  fill) and `adaptive` (stops before a line adding no new query concept or
  entity).

`--depth` is the line budget; `--token-budget` limits the whitespace words of
the selected line texts. Neither is ever exceeded.

Pathfinder `search-corpus` output: `SEARCH <name> hits=<n>`, `HIT` lines in
selection order (score = ranker score; text unaltered), then
`PATHFIND <name> pool=<n> duplicates=<n> selected=<n> rejected_budget=<n>
paths=<n> stop=<line-budget|low-marginal-value|token-budget|pool-exhausted>
sufficiency=<covered>/<concepts>`, for graph pools `GRAPH ...`, for graph-id
pools `IDENTITY entities=<n> heading=<n> assertion_only=<n> ambiguous=<n>`,
and `LATENCY <name> explore_ms=<x> rank_ms=<x> select_ms=<x> total_ms=<x>`.
`sufficiency` is a lexical diagnostic, not proof that a question is
answerable. `--trace FILE` writes the whole query record as JSON (pool,
paths, ranking, selection, budgets, stop reasons, entity sources, latencies).
Errors: `unknown retriever: <name>`, `--token-budget must be at least 1`,
`--max-expansions must be at least 1`,
`option requires a pathfinder retriever: <--option>`.

Pathfinders are also accepted by `run-retrieval`, `freeze-retrieval`,
`run-lifecycle` and (as `llm-<pathfinder>`, one-shot) `run-frontier` and
`freeze-frontier`. The study protocols are in
[docs/experiment-005e.md](docs/experiment-005e.md).

#### Explorers (Experiment 005)

Seventeen local, deterministic, stdlib-only explorer retrievers run in the
same isolated worker and learn only from the permitted corpus (documents
with `Year <= as_of`); one evidence unit is one content line as before.
They share a lexicon rebuilt from the candidate documents: each document
heading (text after `# `, with a trailing ` system` removed) is an entity
name, a line `<A> is also known as <B>.` makes `B` an alias of `A`, and
mentions match names/aliases case-sensitively with no `[A-Za-z0-9]` character
immediately before or after. Hops expand at most 8 frontier entities
(sorted by lines reaching them desc, then name asc), never re-expand visited
entities, return each line only for the first hop reaching it, and stop when
the frontier is empty. Output order: hop ascending; hop-0 lines in dense-hash
rank, hops >= 1 by query-token overlap desc, document asc, line asc; first
`--depth` hits, scored by hop as `%.6f` (hop 0 scores 0.000000).

- `adjacency-hN` (architecture `adjacency`, model `-`): starts from the
  query's entities and adds, per hop, all lines mentioning a frontier entity.
  A query with no known entity returns no hits
  (`EXPLORE <name> hops=0 steps=0 entities=0`).
- `explore-hash-hN` (`exploration`, `hash`): hop 0 is the top 4 `dense-hash`
  lines; each hop then runs one `sqlite-bm25` sub-search (top 4) per frontier
  entity and adds unseen lines; `steps` counts the sub-searches.
- `gated-hash` (`gated`, `hash`): keeps only `dense-hash` lines (score > 0)
  that mention a query entity and lexically support the queried relation
  (relation tokens = query tokens minus matched mention tokens, digits and
  common stop words; a line passes on an exact relation token or a
  shared first-four-character prefix at length >= 4), in dense order with
  the dense score. The verdict distinguishes `no-entity` (the query names no
  known entity) from `absent` (no line passes) and `supported`.
- `graph-hN` / `hybrid-graph-hash-hN` (`graph` / `hybrid-graph`): typed
  temporal knowledge-graph traversal (and its semantic-to-graph hybrid).
  Whole-line patterns extract `member_of`, `lives_in`, `located_on`,
  `controlled_by`, `led_by` and `in_system` edges with their source lines; a
  leading `From year <Y>, ` sets `valid_from` (else the document year).
  "no longer" lines end edges, a newer object supersedes an older one for
  every predicate but `member_of`, and two or more current objects count as a
  conflict. Statements and endings dated after `as_of` are not yet in effect.
  Each hop adds the source lines of the frontier entities' current edges and
  their attribute (non-pattern) lines. The hybrid starts with the top 4
  `dense-hash` lines and also enters the graph through their entities.

Every explorer is also accepted by `run-retrieval` and `freeze-retrieval`
(with exploration and gate measurements, see below), by `run-lifecycle`
(incremental add/remove through the worker) and — as `llm-<explorer>` — by
`run-frontier` and `freeze-frontier` in one-shot mode only (see below);
defaults are unchanged.

#### `run-retrieval`
Retrieval-only tournament (no LLM anywhere): every candidate sees the same V3
worlds, corpora and questions; each question text is retrieved once at the
maximum depth and all depth and token-budget metrics are computed from that
single ranked list with the same V3 evidence metrics as the answer
experiments.

```bash
python3 ivik.py run-retrieval --seeds LIST
python3 ivik.py run-retrieval --config FILE --fresh-worlds N   # evaluation worlds
```

- `--seeds`: comma-separated distinct integers (development worlds)
- `--config` / `--fresh-worlds`: a `freeze-retrieval` file plus 1..100
  evaluation worlds whose seeds come from system entropy; the report records
  `config_sha256`, and the run refuses to start if the implementation source
  or the recorded model artifacts changed since the freeze
- `--size 5 --mutations 4 --per-category 5`,
  `--candidates sqlite-fts,sqlite-bm25,dense-hash,hybrid-hash` (the seventeen
  explorer names are also accepted; defaults unchanged),
  `--depths 1,3,5,8,16`, `--token-budgets 32,64,128,256`,
  `--bootstrap-replicates 5000` (tokens = whitespace words of the line
  texts; a budget takes the longest fitting prefix)

Stdout: `RETRIEVAL rt-NNNN role=<development|evaluation> worlds=<w>
questions=<n>`, one `WORLD seed=<s> questions=<n> world_hash=<hex>
corpus_hash=<hex> benchmark_hash=<hex>` line per world, then per candidate
(in list order) the `DEPTH <c> k=<k> recall=… precision=… path_recall=…
unanswerable_empty=…` lines, the `BUDGET <c> tokens=<b> recall=…
precision=… path_recall=… mean_lines=…` lines and one `COST <c>
ingest_ms=… cold_ms=… warm_p50_ms=… warm_p95_ms=… storage_bytes=<n>` line
(an unavailable candidate prints only `SKIPPED <c> <reason>`). Explorer
candidates then print one measurement line after their own `COST` line:
`EXPLORE <c> steps_mean=<x> entities_mean=<x>` (means over all questions;
`steps` = hops executed, or bm25 sub-searches for `explore-hash-hN`) or,
for `gated-hash`,
`GATE gated-hash answerable_supported=<x> unanswerable_absent=<x>` (the
fraction of answerable questions whose verdict is `supported` and of
unanswerable questions whose verdict is `absent`). Non-explorer candidates
print nothing extra.

For pathfinder candidates exploration runs once per question; `DEPTH k` is the
selection with a k-line budget and `BUDGET b` the selection with a b-token
budget and no line limit. After the `COST` line come
`PATHFIND <c> pool_mean=<x> duplicates_mean=<x> explore_ms_p50=<x>
rank_ms_p50=<x> select_ms_p50=<x>` and, per depth,
`ORACLE <c> k=<k> observed=<x> oracle=<x> gap=<x> discovery=<n> traversal=<n>
budget=<n> selection=<n>`. The oracle is computed only by the trusted
controller, from answer keys the worker never sees: `oracle` is the path
recall an ideal selection from the same pool could reach within k lines, and
the counts classify incomplete answerable questions. In the report each
pathfinder question row has a `pathfinder` object and each world has
`corpus_stats`.

Finally `REPORT <path>`. The report at
`$IVIK_HOME/retrieval/rt-NNNN/report.json`
holds question-level ranked results, per-category results, per-world metrics
(the explorer `exploration` counts per world and pooled) and paired
world-level comparisons with bootstrap 95% intervals; ranked
lists and DEPTH/BUDGET lines are deterministic for the same seeds. Errors
include `unknown candidate: X`, `candidate names must be unique`,
`seeds must be distinct`, `depths must be positive integers`,
`token budgets must be positive integers`, `--fresh-worlds requires --config`,
`--config requires --fresh-worlds`, `--fresh-worlds must be between 1 and
100`, `settings are fixed by --config`,
`implementation changed since configuration was frozen` and
`model artifacts changed since configuration was frozen`.

##### Narrative study mode

```bash
python3 ivik.py run-retrieval --study DIR [--candidates sqlite-fts,sqlite-bm25] [--depths 1,3,5,8,16]
```

Measures retrievers (including explorers and pathfinders) on a paired study in
isolated workers that see only public data. Prints `NARRATIVE-STUDY nv-NNNN`,
`RESULT` lines per candidate, condition and depth, `CATEGORY` lines for v4,
`ATTRIBUTION` lines and `REPORT $IVIK_HOME/narrative/nv-NNNN/report.json`. A
candidate whose model is unavailable prints `SKIPPED <c> <reason>`. No other
`run-retrieval` option is accepted. Read the limits in
`docs/experiment-005d.md` before interpreting B and C.

##### Comprehension study (Experiment 005G)

```bash
python3 ivik.py run-retrieval --comprehension --seeds LIST [--arms LIST] [--token-budget T=256] [--bootstrap-replicates N=5000] [--stop-after N]
python3 ivik.py run-retrieval --comprehension --freeze FILE [--families dev|heldout] [--arms LIST] [--token-budget T] [--bootstrap-replicates N]
python3 ivik.py run-retrieval --comprehension --config FILE --fresh-worlds N [--stop-after N]   # held-out: 1..50 fresh worlds
python3 ivik.py run-retrieval --comprehension --resume cg-NNNN [--stop-after N]
```

This mode compares eight evidence-package arms on paired Chronicle worlds
(`generate-benchmark --paired --publication matched`):
- `raw-bm25`;
- `oracle-evidence`;
- `normalized-{deterministic,deterministic-noid,oracle}`;
- `connected-{deterministic,deterministic-noid,oracle}`.

Each package is packed by BM25 rank into `--token-budget` whitespace
tokens. Held-out families are only reachable through a frozen config with
fresh worlds.

Output:
- `COMPREHENSION`, then one `WORLD` line per world processed;
- once every world is done: `EXTRACT` lines (extraction precision and
  recall against gold), `ARM` lines (complete, interpretable,
  multihop_complete, mean_tokens), `CONTRAST` lines (acquisition,
  extraction_gap, resolution, connection, interpretability, with 95%
  world-cluster bootstrap intervals), `COST` lines, `STATUS complete` and
  `REPORT`;
- `--stop-after` leaves a run at `STATUS partial`, and `--resume` finishes
  it.

`--freeze` prints `FROZEN <FILE> sha256=<hex>`. Runs live in
`$IVIK_HOME/comprehension/cg-NNNN/`, which holds `config.json`,
`state.json`, `worlds/` and `report.json`. See
`samples/experiment-005/005g/`.

#### Neural memory comparison (Experiment 006)

The completed [continuation study](docs/experiment-006-continuation.md)
compares architectures over identical archived 005G.2 knowledge, runs genuine
BGE/Qwen inference on Weaver, and tests a mutable logit layer inside an actual
language model. Neither tested memory approach demonstrates an advantage over
the strong sparse and connected controls. See the
[audit](docs/experiment-006-audit.md) and
[reproduction commands and artifacts](samples/experiment-006/continuation/README.md).

The commands below retain the historical CPU experiment. The old `weaver`
profile is a wiring rehearsal and now requires
`IVIK_ALLOW_NEURAL_REHEARSAL=1`; it always discloses hash embeddings and mixed
readers. For real measurements use `python -m ivik.runner.memory_weaver` as
documented in the continuation, with the local embedding environment.

```bash
python3 ivik.py freeze-retrieval --neural-memory [--profile cpu|weaver]
python3 ivik.py run-retrieval --neural-memory (--seeds LIST [--profile cpu|weaver] | --config DIGEST --fresh-worlds N)
```

`freeze-retrieval --neural-memory` writes the frozen protocol, code
fingerprint and (on `weaver`) the pinned model identities to
`$IVIK_HOME/neural-memory/configs/<digest>.json`; `--profile weaver`
additionally requires the prerequisites below. `run-retrieval
--neural-memory` runs the paired comparison in isolated workers and prints
`NEURAL-MEMORY`, `WORLD`, one `ARM` line per arm and
`REPORT $IVIK_HOME/neural-memory/nm-NNNN/report.json`. Runs retain
per-world outcomes, paired bootstrap deltas and per-arm resource
measurements; Weaver runs additionally retain the reply cache.

Weaver profile prerequisites (checked before any write; when missing, the
command exits 2 with stderr `error: weaver profile unavailable` and leaves
`IVIK_HOME` untouched):

- the pinned BGE-small artifact, installed with
  `python3 ivik.py fetch-model --model bge-small [--source DIR]` into
  `IVIK_MODEL_DIR` (default `$IVIK_HOME/models`);
- a reachable local model on a loopback address, exported as
  `IVIK_LOCAL_LLM_URL=http://127.0.0.1:PORT/v1/chat/completions` with
  `IVIK_LOCAL_LLM_MODEL=local`; its `GET /props` identity must match the
  served model frozen in
  `samples/experiment-005/005g/llm/frozen-heldout-local.json`.

Weaver arms call the model only through a trusted loopback-only mediator
(no sockets inside workers), cache exact replies under
`$IVIK_HOME/neural-memory/replies/` (replayed offline on rerun), and make
zero paid calls. Offline rehearsal tooling and pilot artifacts are in
`samples/experiment-006/`; see `docs/experiment-006.md` for the protocol.

#### Beyond Facts workloads (Experiment 006.2)

`run-retrieval --workloads` runs a bounded seven-workload suite
(declarative control plus procedural, conceptual, implicit,
counter-parametric, disambiguation and distractor workloads) over six
conventional arms (none, bm25, dense-hash, connected, full-context,
gold-evidence), attributes every incorrect answer to exactly one failure
stage (acquisition, storage, retrieval, consumption, reasoning) and ranks
the workloads where the best conventional arm leaves ≥ 0.100 headroom for
a neural-interface experiment. `--reader local` serves the evidence to the
loopback Weaver endpoint (`IVIK_LOCAL_LLM_URL`), greedy decoding, exact
request/reply cache under the run directory, failing closed with
`error: local reader unavailable` before any report. See
[docs/experiment-006.2.md](docs/experiment-006.2.md) for the literature
review, baseline results and the ranked falsifiable experiments, and
[samples/experiment-006.2/](samples/experiment-006.2/) for the compact
configs and reports.

```bash
python3 ivik.py freeze-retrieval --workloads [--reader deterministic|local]
python3 ivik.py run-retrieval --workloads (--seeds LIST [--reader deterministic|local] | --config DIGEST --fresh-worlds N)
```

Runs live in `$IVIK_HOME/beyond-facts/bf-NNNN/` (`config.json` first,
`report.json` last, never overwritten); frozen configs are digest-addressed
under `$IVIK_HOME/beyond-facts/configs/`. Without `--workloads` both
commands behave exactly as before.

#### Applying knowledge (Experiment 006.3)

`run-retrieval --application` runs the application suite: six workloads
(rule-application, procedural-execution, synthetic-language, simulation,
counter-parametric, induction) in which acquired knowledge must be applied,
not just retrieved, over eight conventional arms (none, bm25, dense-hash,
hybrid, iterative, pack, full-context, gold-evidence). Every incorrect
answer is attributed to exactly one stage (retrieval, consumption,
reasoning or generalization); each workload is classified as
consumption-limited, retrieval-limited or solved from its retrieval and
consumption gaps, and one workload is named as the candidate for a
KBLaM-style neural-interface comparison. Questions and answer keys are
pre-registered before any arm runs; reports bind them by hash and carry
world-cluster bootstrap intervals. `--reader local` serves every question
to the loopback Weaver endpoint (`IVIK_LOCAL_LLM_URL`), verifying the
served model via `/v1/models` (and optionally the model-file SHA-256 from
`/props`), recording server-reported token usage per record, and failing
closed (`error: local reader unavailable`, `local model identity
unverified`, `local model identity changed`, `local reader token usage
missing`, `local reader call failed`) before or during the run — an
incomplete run never has a `report.json`. See
[docs/experiment-006.3.md](docs/experiment-006.3.md) for the design,
results and reproduction commands, and
[samples/experiment-006.3/](samples/experiment-006.3/) for the compact
configs, reports and the loopback mock used for the mechanism check.

```bash
python3 ivik.py freeze-retrieval --application [--reader deterministic|local]
python3 ivik.py run-retrieval --application (--seeds LIST [--reader deterministic|local] | --config DIGEST --fresh-worlds N)
```

Runs live in `$IVIK_HOME/applied/ap-NNNN/` (`config.json` first,
`questions.json` and `answer-key.json` before any arm runs, `report.json`
last, never overwritten); frozen configs are digest-addressed under
`$IVIK_HOME/applied/configs/`. Without `--application` both commands
behave exactly as before.

#### Compiled knowledge (Experiment 006.4)

`run-retrieval --compiled` runs the six-workload compiled-knowledge suite
(rule-application, procedural-execution, composition, revision, conflict,
induction) over an authoritative per-run document store, with rules that
vary per world and per pack, unseen question inputs, confusable distractor
packs and a mid-run revision. The `weaver` backend runs the none, text,
prefix-cache, neural and symbolic arms on one frozen model behind a
verified loopback neural worker (`IVIK_NEURAL_URL`; optionally pinned with
`IVIK_NEURAL_SHA256`): compiled artifacts are disposable, keyed by the
source SHA-256, compiled on first use, reused, invalidated and released on
revision, and released at world end. The report adds per-question tokens
and latency, artifact accounting, a paired neural-versus-conventional
bootstrap comparison (`COMPARE` lines) and a capability/efficiency
`VERDICT`. The worker fails closed (`error: neural worker unavailable`,
`error: neural worker identity unverified`, `error: neural worker identity
changed`, `error: neural worker call failed`) and a failed run never has a
`report.json`. See [docs/experiment-006.4.md](docs/experiment-006.4.md)
for the design, results and reproduction commands, and
[samples/experiment-006.4/](samples/experiment-006.4/) for the Weaver
harness and the loopback mock used for the mechanism check. On the pinned
Qwen2.5-0.5B (held-out, 10 worlds), training-free injection at layers 8-15
scored 0.006 against text's 0.342. The exact prefix cache matched text
on 360/360 questions. See `samples/experiment-006.4/RESULTS.md`.
Follow-up 006.5 trained a 65k-parameter adapter on the frozen backbone
for the 8-15 injection. It raised that arm to 0.289 against text's 0.342.
Non-inferiority to text is inconclusive, and the arm follows edited
documents less faithfully than text. See `samples/experiment-006.5/RESULTS.md`.
Follow-up 006.6 moved to Qwen3-4B-Instruct-2507 (text 0.969 held-out). A
learned per-document compiler (rank-16 LoRA, active only during encoding)
made modular delivery non-inferior to text at 6 documents: +0.008
[−0.015, +0.029] accuracy. At 24 documents the result is inconclusive. It
stored 0.074× the bytes of exact prefix caching at equal time to first
token. See `samples/experiment-006.6/RESULTS.md`.
Follow-up 006.7 retrained the compiler with the header bug fixed, on
6-24-document bundles. It is non-inferior to text at 6 and 24 documents
(accuracy −0.019 [−0.039, +0.003] at 24) and inconclusive at 48
(−0.075). On realistic IVIK retrieval streams it was not efficient
against radix prefix caching with bounded memory (E1 4/12, E2 8/12, E3
1/12). By the preregistered rule, integration is not justified. See
`samples/experiment-006.7/RESULTS.md`. The neural-memory line (006–006.7)
is closed without product integration; findings and limitations are
collected in `docs/neural-memory-closeout.md`.

Experiment 007 (epistemics) asked which capabilities a trustworthy V0
needs in order to tell known, inferred, uncertain and unknown apart. It
measured this on minimal-pair cells with retrieval held constant (10
held-out worlds, local Qwen4-35B-A3B).
- The baseline reader answered unsupported on 0.340 of items that
  should not be answered.
- An epistemic-contract prompt cut that to 0.140.
- A deterministic contract over an LLM-extracted, provenance-carrying
  ledger cut it to 0.029, at equal decision accuracy.
- Verifying the reader with that ledger cut it to 0.017, at 0.306
  over-abstention.

All five contract capabilities were necessary: visibility, modality,
supersession, conflict detection and premise checking. Self-reported
confidence was weak (AUROC 0.59), and incomplete retrieval caused
unsupported answers even under perfect reasoning. See
`samples/experiment-007/RESULTS.md`.

```bash
python3 ivik.py freeze-retrieval --compiled [--backend offline|weaver]
python3 ivik.py run-retrieval --compiled (--seeds LIST [--backend offline|weaver] | --config DIGEST --fresh-worlds N)
```

Runs live in `$IVIK_HOME/compiled/nc-NNNN/` (`config.json` first,
`store/`, `questions.json` and `answer-key.json` before any arm runs,
`report.json` last, never overwritten); frozen configs are digest-addressed
under `$IVIK_HOME/compiled/configs/`. Without
`--compiled` both commands behave exactly as before.

#### Knowledge acquisition (Experiment 005G)

The 005G modes turn a narrative corpus into a maintainable knowledge
store. A store holds claims with modality, provenance and resolved
identity.

```bash
python3 ivik.py render-corpus --acquire --corpus DIR --out DIR [--extractor deterministic|deterministic-noid|oracle|mock-llm|local-llm|frontier] [--annotations DIR] [--mock-script FILE] [--estimate] [--live] [--max-cost-usd X]
python3 ivik.py search-corpus --knowledge DIR --entity NAME [--as-of N] [--via P1,P2,...] [--established-only]
python3 ivik.py validate-benchmark --knowledge DIR --annotations DIR --corpus DIR
```

**`render-corpus --acquire`** writes `DIR/knowledge.json` and prints:
- `ACQUIRE`, `MODALITY`, `IDENTITY` and `UPDATE`;
- `REJECTED`;
- `STORE`.

Re-acquisition re-extracts only added or changed documents. The result is
byte-identical to a fresh acquisition.

Extractors:
- `oracle` is evaluator-only and is built from gold annotations.
- `frontier --estimate` prints an offline cost estimate.
- Paid frontier extraction needs `--live`, `IVIK_LLM_API_KEY` and
  `--max-cost-usd`.

**`search-corpus --knowledge`** prints `ENTITY`, then:
- `FACT` and `CONFLICT` lines for established values as of a year;
- `NOTE` lines for hedged, disputed, denied and quoted claims;
- `PATH` lines for multi-hop chains, with `--via`;
- `AMBIGUOUS` for an alias that two entities claim.

**`validate-benchmark --knowledge`** scores a store against gold
annotations. It prints `EXTRACTION`, five `MODALITY` lines,
`UNCERTAIN_AS_FACT`, `IDENTITY` and `PROVENANCE`.

#### `freeze-retrieval`
Freeze the `run-retrieval` settings (everything except `--seeds`,
`--config` and `--fresh-worlds`), the implementation source hashes and the
manifest/file hashes of every model the candidates need into a configuration
file; runs no worlds and no workers.

```bash
python3 ivik.py freeze-retrieval --out FILE [--size INT] [--mutations INT] [--per-category INT] [--candidates LIST] [--depths LIST] [--token-budgets LIST] [--bootstrap-replicates INT]
```

`--candidates` also accepts the explorer names (they need no fetched model
artifacts). Stdout: `FROZEN <sha256 of FILE>`. A `run-retrieval --config`
run refuses to
start when the source hashes or the model artifacts changed since the freeze
and then writes no report.

#### `run-frontier`
End-to-end frontier-LLM evaluation on a V3 world (always benchmark version 3),
through the isolated inference broker. Candidates: `llm-none` (closed-book),
`llm-corpus` (full-corpus), `llm-grep` and `llm-sqlite-fts` (one-shot or
iterative retrieval), plus `llm-<retriever>` for every registry retriever
and `llm-<explorer>` for the seventeen explorers. Explorer candidates are
one-shot only: their evidence is the explorer's top `--retrieval-depth`
lines for the question text, and with `--retrieval-mode iterative` they are
rejected before any run is recorded with
`error: exploration candidates support only one-shot mode: <name>` (exit 2);
`freeze-frontier` validates the same way. `llm-<pathfinder>` candidates
follow the same rule and message: their evidence is the pathfinder's selection
with a line budget of `--retrieval-depth` for the question text. Failures (malformed, refusal,
timeout, provider errors,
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
- `IVIK_MODEL_DIR`: Directory holding fetched embedding model artifacts and
  their manifests (default: `$IVIK_HOME/models`)
- `IVIK_EMBED_DEVICE`: Embedding inference device for optional models: `cpu`,
  `cuda` or `auto` (default `auto`: cuda if available else cpu); recorded in
  reports
- `IVIK_LLM_API_KEY`: API key for LLM candidate
- `IVIK_LLM_MODEL`: Model identifier for LLM candidate
- `IVIK_LLM_URL`: Optional endpoint URL for LLM candidate
- `IVIK_LOCAL_LLM_URL`: OpenAI-compatible chat-completions URL for
  `render-corpus --acquire --extractor local-llm`
- `IVIK_LOCAL_LLM_MODEL`: Model name sent to the local server (default `local`)
- `IVIK_NEURAL_URL`: Loopback origin of the 006.4 neural worker serving
  `/v1/identity`, `/v1/compile`, `/v1/generate` and `/v1/release`;
  required by `run-retrieval --compiled --backend weaver` (unset by default)
- `IVIK_NEURAL_SHA256`: Expected `model_sha256` of the worker identity;
  with `--backend weaver` a mismatch fails closed (unset by default)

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

### Experiment 004 archive (Ranked retrieval)

[`samples/experiment-004/`](samples/experiment-004/) holds the ranked
lexical/dense/hybrid retrieval tournament: a development sweep
(`run-retrieval --seeds 1,2,3,4,5`), the frozen evaluation configuration
[`config-004a.json`](samples/experiment-004/config-004a.json) (its sha256 is
the `config_sha256` recorded in the archived 20-fresh-world evaluation
report), full `report.json` files, stdout logs, accuracy-efficiency and
Pareto tables, paired comparisons, the model-artifact acquisition attempt and
the [report](samples/experiment-004/REPORT.md). The neural dense models
(MiniLM, BGE-small, Qwen3-Embedding-0.6B) and the frontier arm (004B) were
not executable in the experiment environment and are recorded as unexecuted.
Methodology: [docs/phase-iii.3.md](docs/phase-iii.3.md).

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
