# Phase III.3 — Ranked lexical, dense and hybrid retrieval (Experiment 004)

This phase replaces the assumption that one exact-phrase retriever is a good
enough index with a *controlled tournament* between interchangeable retrieval
candidates, all evaluated on identical V3 worlds, corpora, questions and line
granularity. Two studies are in scope:

* **004A — retrieval-only tournament** (`run-retrieval`): no LLM anywhere;
  evidence quality (recall, precision, complete-path recall), unanswerable
  behaviour, token-efficiency and latency per retriever, development sweep
  plus a frozen configuration evaluated on fresh worlds.
* **004B — frontier tournament** (`run-frontier` with `llm-<retriever>`
  candidates): end-to-end answers with the new retrievers exposed to the
  model, within a $10 estimated cost cap. **Unexecuted** in this environment
  (`IVIK_LLM_API_KEY` is not set); see `samples/experiment-004/REPORT.md`.

The archive lives in [`samples/experiment-004/`](../samples/experiment-004/).

## Evidence unit and as-of filtering

One evidence unit is exactly one **content line**: non-empty, not a `# `
heading, not a `Year:` line. Only lines of documents whose `Year:` is
`<= as_of` are candidates. Every retriever sees the same corpus directory and
the same question text, and returns ranked `(document, line)` refs; all
metrics are computed in the trusted controller with the same
`FactIndex.retrieval_metrics` used by the answer experiments (Phase II.1).

## Retriever definitions

Order everywhere (list-retrievers, reports): `sqlite-fts`, `sqlite-bm25`,
`dense-hash`, `dense-minilm`, `dense-bge-small`, `dense-qwen3-0.6b`,
`hybrid-hash`, `hybrid-minilm`, `hybrid-bge-small`, `hybrid-qwen3-0.6b`.

**sqlite-fts** — the historical exact-phrase retriever, unchanged: FTS5
phrase query, unranked (document, line order), score `n/a`, and it returns
**at most 8 lines** regardless of `--depth` (see *Unavoidable differences*).

**sqlite-bm25** — ranked lexical. FTS5 `unicode61`; the query is the distinct
lowercase `[a-z0-9]+` tokens of the question, each quoted, joined by `OR`
(no tokens → no hits); score is `-bm25()` (SQLite defaults k1=1.2, b=0.75).

**dense-hash** — the standard-library reference embedding. Tokens are the
lowercase `[a-z0-9]+` tokens; the features of a text are each token as
`w:<token>` plus each character trigram of `#<token>#` as `c:<tri>`; every
feature hashes to a bucket `int(sha256(feature utf-8).hexdigest(),16) % 256`,
each bucket is counted, the vector is L2-normalised, and the score is the
cosine (dot) product. Lines with score `<= 0` are excluded. This is a
bag-of-substrings embedding, *not* a semantic model: it exists so a dense
pipeline can be measured, reproduced and regression-tested with nothing but
the standard library.

**dense-\<model\>** — MiniLM, BGE-small-en-v1.5 and Qwen3-Embedding-0.6B
from `list-models`; exact cosine similarity over all candidate lines (no
vector database, no approximate index), L2-normalised vectors.

**hybrid-\<x\>** — reciprocal rank fusion (RRF) of `sqlite-bm25` and
`dense-<x>`: each ranked list is truncated to its top 100, and the fused
score of a line is `sum 1/(60 + rank)` over the two lists (rank 1-based; a
line missing from one list contributes 0 for that list).

All ranked retrievers order by score desc, then document name asc, then line
asc, and return the top K (`--depth`). Ties are therefore never decided by
insertion or hash order.

## Model conventions

* Registry (`ivik/retrieval/models.py`): `minilm` =
  `sentence-transformers/all-MiniLM-L6-v2` (384-d, mean pooling, no query
  prefix); `bge-small` = `BAAI/bge-small-en-v1.5` (384-d, CLS pooling,
  query prefix `Represent this sentence for searching relevant passages: `);
  `qwen3-0.6b` = `Qwen/Qwen3-Embedding-0.6B` (1024-d, last-token pooling,
  instruction-style query prefix). Documents are always embedded unprefixed;
  prefixes apply to queries only.
* Revisions are pinned only when they could be verified against the hub;
  otherwise they are recorded as `unpinned` and hub downloads refuse to run
  rather than trusting an unverified commit — `unpinned` is the honest value
  and can be replaced by `resolve_commit()` where the hub is reachable.
  All three were pinned on 2026-12-03 from a host that could reach the hub
  (minilm `1110a243…`, bge-small `5c38ec7c…`, qwen3-0.6b `97b0c614…`;
  full ids in the registry), after checking every listed file exists at
  that commit. minilm's maximum sequence length was corrected from 512 to
  its documented 256 (`sentence_bert_config.json`); corpus lines are far
  shorter, so no result depends on it.
* `fetch-model` copies/downloads every listed file into
  `$IVIK_MODEL_DIR/<key>/files/` and writes `manifest.json`
  (`{model, repo, revision, source, files: {name: sha256}}`). A retriever is
  available only while its artifacts match that manifest *and* the optional
  dependency (`torch`, see `requirements-embeddings.txt`) imports; reasons:
  `model artifacts missing`, `do not match manifest`, `optional dependency
  missing`. Workers may read the verified model directory and the package
  install path, and never have network access. They may also read
  `/dev/urandom` (torch's runtime opens it at import) and have a 16 GiB
  address-space cap (qwen3-0.6b in fp32 peaks near 9.2 GB virtual on CPU).
  Both were found when the models first ran in the sandbox on 2026-12-03;
  before that no neural model had executed inside a worker.
* Device selection is `IVIK_EMBED_DEVICE` (`cpu|cuda|auto`) and is recorded
  in reports.

## run-retrieval methodology

For each seed a V3 world is built (identical world building and hashes as
the frontier study), rendered once, and every candidate ingests that same
corpus directory in its own isolated worker. Each question text is the
query, executed **exactly once at the maximum requested depth**; from that
single ranked list:

* depth `k` = the first `k` hits;
* budget `b` = the longest prefix whose *total* tokens fit `b`, where a
  line's token count is its **whitespace words** (see below).

`recall`, `precision` and `path_recall` are means over answerable questions
of the V3 evidence metrics on those refs; `unanswerable_empty` is the
fraction of unanswerable questions retrieving zero lines; `cold_ms` is the
first query of each world, the rest are warm; the independent unit for
paired comparisons is the **world** (paired percentile bootstrap, 95%
intervals, fixed bootstrap seed, so intervals reproduce in a fresh
`IVIK_HOME`).

### Token approximation

Tokens are approximated by whitespace words of the line texts. This is not a
tokenizer: for the short declarative English lines of the synthetic corpus
it tracks real token counts roughly, it is identical for every candidate
(so the comparison is fair), and it is exactly reproducible. Budget numbers
are therefore *comparative* evidence-efficiency figures, not billing
figures; 004B's cost accounting instead uses provider-returned token counts.

### Frozen configurations and fresh worlds

`freeze-retrieval` writes the settings, the sha256 of every `ivik/**/*.py`
source file and the manifest/file hashes of every model the candidates need.
`run-retrieval --config F --fresh-worlds N` (1 ≤ N ≤ 100) draws N distinct
seeds from system entropy — worlds never seen during development — and
refuses to start (`exit 2`, no report written) when the implementation or the
model artifacts differ from the frozen state
(`implementation changed since configuration was frozen`,
`model artifacts changed since configuration was frozen`). The sha256 of the
config file itself is recorded as `config_sha256` in `report.json`.

## Unavoidable differences between candidates

These are honest limits of the comparison, not bugs to hide:

* **sqlite-fts returns at most 8 lines.** Its worker interface predates
  ranked retrieval and caps results at 8 (the historical one-shot evidence
  budget); `--depth 16` therefore cannot give it 16 lines. Its depth/budget
  curves flatten at 8 and its `COST` and Pareto entries must be read with
  that cap in mind. It is kept unchanged on purpose as the historical
  control.
* **sqlite-fts scores are `n/a`.** It is unranked (document, line order), so
  no score can be reported and no score-based calibration is possible.
* **Token counting is an approximation** (whitespace words), applied
  identically to all candidates.
* **Latency numbers are environment-relative.** `ingest_ms`, `cold_ms` and
  warm percentiles are measured on the experiment host (workers are isolated
  processes, so process startup dominates differences); only the ordering is
  interpretable across candidates.
* **dense-hash is not semantic.** Comparisons of `dense-hash` with real
  embedding models measure the dense *pipeline*, not neural quality; neural
  rows are only meaningful once artifacts and dependencies are available.

## Experiment 004A results

See [`samples/experiment-004/REPORT.md`](../samples/experiment-004/REPORT.md)
for the development sweep, the documented accuracy-efficiency selection, the
frozen 20-fresh-world evaluation, paired comparisons and the Pareto tables,
and for exactly which arms (neural dense models, 004B) were unexecuted and
why.
