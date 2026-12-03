# Anvil report: IVIK Experiment 004: ranked lexical, dense and hybrid retrieval

**Project:** p60ae0f0 · **Status:** succeeded · **anvil/p60ae0f0:** `7eff8fd9cc06`

all tasks verified and final acceptance passed

**Intent:** IVIK Phase III.3 — Experiment 004: Semantic Recall

Objective

Investigate whether local semantic and hybrid retrieval can improve complete evidence-path recall and end-to-end factual accuracy while reducing the need for repeated frontier-model inference.

Use the existing IVIK repository at https://github.com/derrik/ivik. Review the research charter, methodology, existing implementation, and archived Experiments 002 and 003 before proceeding.

Experiment 003 demonstrated that active recall improved factual accuracy from 64.2% to 71.7% and complete-path recall from 64.2% to 80.8%, but increased mean end-to-end latency from 803 ms to 2,535 ms. The experiment also exposed severe lexical brittleness when frontier-generated search queries contained multiple words.

These findings motivate the next experiment; they are not targets to optimize toward.

Implementation

Preserve the existing exact-phrase SQLite FTS candidate unchanged for historical comparison.

Implement the following additional interchangeable retrieval candidates:

1. Ranked lexical retrieval using SQLite FTS5 and BM25, supporting natural keyword queries.
2. Local dense semantic retrieval using interchangeable embedding models and exact cosine similarity.
3. Hybrid lexical and semantic retrieval using reciprocal rank fusion or another explicitly documented ranking mechanism.

Support these initial embedding models:

* sentence-transformers/all-MiniLM-L6-v2
* BAAI/bge-small-en-v1.5
* Qwen/Qwen3-Embedding-0.6B

Pin model revisions, dependencies, pooling strategies, normalization, inference precision, query instructions, and document preprocessing. Follow each model’s documented retrieval conventions.

Use local inference exclusively for embedding generation. Support CPU execution and GPU acceleration where available. Keep heavy dependencies optional so historical experiments remain runnable.

Use simple exact vector search initially. Do not introduce a dedicated vector database or approximate nearest-neighbor indexing.

Preserve existing candidate isolation, evaluator independence, credential protection, and inference broker security. Acquire and verify model artifacts before isolated execution; do not grant candidate workers unrestricted network or filesystem access.

Experiment 004A — Local retrieval tournament

Conduct retrieval-only evaluation without frontier API calls.

Compare exact-phrase FTS, ranked lexical retrieval, each embedding model, and hybrid configurations.

Use identical corpus contents, questions, document granularity, and evidence budgets wherever possible. Record any unavoidable differences.

Use development worlds to explore retrieval depths of 1, 3, 5, 8, and 16 evidence units. Evaluate both evidence-count-matched and context-token-budget-matched comparisons.

Measure:

* Evidence recall and precision.
* Complete-path recall.
* Performance by question category.
* Retrieval behavior on unanswerable questions.
* Ingestion and embedding generation time.
* Query latency distributions, including cold and warm execution.
* Index storage, model storage, RAM and VRAM consumption.
* Incremental insertion, correction, and deletion behavior.
* Sensitivity to aliases, paraphrases, multi-hop relationships, and obsolete facts.

Investigate whether semantic retrieval can distinguish the current version of a fact from historical versions.

Select promising configurations using development results and a documented accuracy-efficiency selection procedure. Freeze all selected configurations before generating fresh evaluation worlds.

Run a paired evaluation across at least 20 fresh independent world seeds. Preserve question-level results and world-level uncertainty estimates.

Experiment 004B — Frontier intelligence tournament

Evaluate a bounded subset of the retrieval configurations selected in 004A.

Include these controls:

* Existing exact-phrase one-shot retrieval.
* Existing exact-phrase iterative retrieval.
* Exact-phrase iterative retrieval with an accurate description of its search semantics.
* Full-corpus inference.

Include the strongest ranked lexical, semantic, and hybrid candidates from 004A, retaining at least one representative of each architecture where feasible.

Compare one-shot retrieval across selected architectures. Additionally compare iterative retrieval for the most promising configurations, allowing up to three search calls per question.

Use Claude Sonnet 4.6 with the same factual answer contract and generation settings used in Experiment 003. Document differences in retrieval-specific instructions.

Generate at least five fresh matched worlds after freezing configurations. Ensure paired arms receive identical questions and corpus contents. Alternate or randomize execution order using a recorded seed.

Use a maximum estimated live inference budget of $10, including preflight calls. Estimate workload before execution and reduce the number of configurations or worlds uniformly if necessary. Never selectively truncate poorly performing candidates.

Record factual accuracy, abstention accuracy, overall correctness, evidence metrics, malformed responses, retrieval latency, inference latency, end-to-end latency, tokens, tool calls, and calculated financial cost.

Analysis

Perform paired question-level and world-level comparisons.

Investigate:

* Whether semantic retrieval rescues paraphrased questions.
* Whether lexical retrieval is better at exact fictional names and identifiers.
* Whether hybrid retrieval combines their advantages.
* Whether improved retrieval closes the gap between passive retrieval and full-corpus inference.
* Whether complete evidence paths continue to predict factual correctness.
* Whether improved search semantics alone account for gains in iterative retrieval.
* Whether semantic retrieval introduces stale knowledge or irrelevant associations.
* Whether additional local computation reduces frontier inference calls and total latency.

Report accuracy-efficiency Pareto frontiers rather than relying exclusively on a single aggregate score.

Treat malformed and non-atomic answers as failures under the established strict scoring contract. Diagnostic analyses may separately characterize otherwise correct responses without changing primary scores.

Verification and deliverables

Preserve historical benchmark versions and experimental artifacts.

Add automated tests for ranking, deterministic tie-breaking, embedding normalization, hybrid fusion, model loading, isolation, incremental updates, and deletion.

Verify matched dataset hashes, frozen configurations, model revisions, source revisions, and offline response replay.

Archive configurations, execution logs, raw results, diagnostic traces, paired comparisons, and actual experimental findings under the repository’s existing experiment conventions.

Produce a research report containing methodology, quantitative results, uncertainty, failure analysis, resource consumption, limitations, and recommendations for the next phase.

Commit changes and artifacts locally. Do not push without authorization.

Constraints

IVIK must remain standalone and independent of Workbench.

Do not introduce graph databases, neural memory overlays, activation injection, fine-tuning, or production serving in this milestone.

Do not assume embeddings are superior to lexical search. Every architecture must earn its complexity through measured evidence.

Proceed autonomously using reasonable engineering judgment. Document deviations, failures, and limitations. Never fabricate results.

The experiment succeeds when it establishes trustworthy comparative measurements, regardless of which architecture wins.

**Extends existing code** from `48c3d823f386`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/pa1bf509, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p60ae0f0`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | sqlite-bm25, dense-hash and hybrid-hash retrievers, search-corpus and list-retrievers | verified | 1 |
| T2 | Embedding model registry, acquisition, verification and optional local inference | verified | 2 |
| T3 | run-retrieval: retrieval-only tournament | verified | 1 |
| T4 | Frontier candidates for new retrievers, retrieval depth and search descriptions | verified | 2 |
| T5 | Frozen retrieval configs, fresh-world evaluation, Experiment 004 archive and docs | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given a corpus directory with one document a.md whose lines are '# A', 'Year: 1', 'Zorvath commands the fleet.' (line 3) and 'The fleet sails north.' (line 4), when 'search-corpus --corpus DIR --retriever sqlite-bm25 --query "who commands zorvath fleet" --as-of 5' runs, then it exits 0, prints 'SEARCH sqlite-bm25 hits=2' first and the first HIT line is 'HIT 1 <doc>:3 score=<positive %.6f> Zorvath commands the fleet.' |
| AC2 | satisfied | 1 | 0 | Given two documents a.md and b.md (Year: 1) each with the identical content line 'Kestrel Reach is a moon.', when search-corpus --retriever sqlite-bm25 --query 'kestrel' --as-of 1 runs, then the hits are ranked 1 a.md:3 and 2 b.md:3 with equal scores; and when a document's Year is greater than --as-of, none of its lines is returned. |
| AC3 | satisfied | 1 | 0 | Given a corpus line 'Orin Vale rules Tarsis.', when search-corpus --retriever dense-hash --query 'Orin Vale rules Tarsis.' runs, then that line is HIT 1 with score=1.000000 (normalised vectors, cosine 1), every printed score is <= 1.000000, and a query without [a-z0-9] characters (e.g. '!!!') prints 'SEARCH dense-hash hits=0'. |
| AC4 | satisfied | 2 | 0 | Given a corpus and query, when search-corpus --retriever hybrid-hash --depth 3 runs, then exactly min(3, number of fused lines) HIT lines are printed and each score equals, to 6 decimals, the sum over sqlite-bm25 and dense-hash of 1/(60+rank) of that line in their own search-corpus outputs at --depth 100 (a line absent from one list contributes 0), sorted by score desc then document then line. |
| AC5 | satisfied | 1 | 0 | Given an empty IVIK_MODEL_DIR, when list-retrievers runs, then it exits 0 and prints 10 RETRIEVER lines in the documented order including 'RETRIEVER sqlite-bm25 architecture=bm25 model=- status=available', 'RETRIEVER dense-hash architecture=dense model=hash status=available' and 'RETRIEVER dense-minilm architecture=dense model=minilm status=unavailable: model artifacts missing: minilm'. |
| AC6 | satisfied | 2 | 0 | Given an empty IVIK_MODEL_DIR, when 'run-experiment --seed 1 --candidates sqlite-bm25,dense-minilm' runs, then it exits 0, prints 'CANDIDATE dense-minilm skipped: model artifacts missing: minilm' and a 'CANDIDATE sqlite-bm25 accuracy=' line; and 'search-corpus --retriever dense-minilm ...' exits 2 with stderr 'error: retriever unavailable: dense-minilm: model artifacts missing: minilm'. |
| AC7 | satisfied | 1 | 0 | Given a source directory containing every file listed by list-models for minilm, when 'fetch-model --model minilm --source DIR' runs, then it exits 0, prints 'FETCHED minilm files=<count> manifest=<sha256 of the written manifest.json>', and $IVIK_MODEL_DIR/minilm/manifest.json maps every listed file to its sha256; after one copied file is modified, list-retrievers shows 'status=unavailable: model artifacts do not match manifest: minilm' for dense-minilm. |
| AC8 | satisfied | 2 | 0 | 'fetch-model --model nope' exits 2 with 'error: unknown model: nope'; 'fetch-model --model hash' exits 2 with 'error: model needs no artifacts: hash'; 'fetch-model --model minilm --source DIR' with a listed file absent exits 2 with 'error: source missing file: <name>' and writes no manifest. |
| AC9 | satisfied | 1 | 0 | When list-models runs, then it exits 0 with exactly four MODEL lines in order hash, minilm, bge-small, qwen3-0.6b; the hash line contains 'repo=- revision=- dim=256 pooling=hashing normalize=l2 query_prefix=no files=- status=builtin'; the minilm line contains 'repo=sentence-transformers/all-MiniLM-L6-v2', 'dim=384 pooling=mean' and 'query_prefix=no'; bge-small contains 'repo=BAAI/bge-small-en-v1.5', 'dim=384 pooling=cls', 'query_prefix=yes'; qwen3-0.6b contains 'repo=Qwen/Qwen3-Embedding-0.6B', 'dim=1024 pooling=last-token', 'query_prefix=yes'; revision is 40 lowercase hex or 'unpinned'. |
| AC10 | satisfied | 2 | 0 | search-corpus exits 2 with 'error: unknown retriever: nope' for --retriever nope, 'error: --depth must be at least 1' for --depth 0 and 'error: corpus not found: <DIR>' for a missing directory; with --retriever sqlite-fts it prints matching lines in document,line order with score=n/a. |
| AC11 | satisfied | 1 | 0 | When 'run-lifecycle --seed 2 --candidates sqlite-bm25,dense-hash,hybrid-hash' runs, then it exits 0 and prints 'INGEST sqlite-bm25 full=1 incremental=2', 'INGEST dense-hash full=1 incremental=2' and 'INGEST hybrid-hash full=1 incremental=2', with PHASE and CLASSIFY lines for each. |
| AC12 | satisfied | 2 | 0 | When 'run-multiseed --seeds 1,2,3,4,5 --candidates sqlite-bm25' runs, then it exits 0 and prints a 'CANDIDATE sqlite-bm25 mean=' line; in run-experiment, traces for sqlite-bm25 carry at most 8 evidence refs per question. |
| AC13 | satisfied | 1 | 0 | When 'run-retrieval --seeds 1,2' runs, then it exits 0; the first line is 'RETRIEVAL rt-0001 role=development worlds=2 questions=<total>', then two WORLD lines with 64-hex hashes, then for each of sqlite-fts, sqlite-bm25, dense-hash, hybrid-hash in order: five DEPTH lines (k=1,3,5,8,16), four BUDGET lines (tokens=32,64,128,256) and one COST line; the last line is 'REPORT <path>' and that file exists. |
| AC14 | satisfied | 1 | 0 | In 'run-retrieval --seeds 3' output, for every candidate recall and path_recall at k=16 are >= those at k=1 (numerically, n/a excepted), mean_lines on BUDGET lines is non-decreasing in tokens, and the WORLD world_hash equals the hash printed by 'generate-world --seed 3 --size 5 --mutations 4' ('WORLD <hash>'). |
| AC15 | satisfied | 3 | 0 | run-retrieval exits 2 with 'error: unknown candidate: nope' (--candidates nope), 'error: candidate names must be unique', 'error: seeds must be distinct' (--seeds 1,1), 'error: depths must be positive integers' (--depths 0), 'error: token budgets must be positive integers' (--token-budgets x), '--fresh-worlds requires --config'; with an empty IVIK_MODEL_DIR and --candidates sqlite-bm25,dense-minilm it prints 'SKIPPED dense-minilm model artifacts missing: minilm' and exits 0. |
| AC16 | satisfied | 1 | 0 | The run-retrieval report.json has 'questions' with one entry per world, candidate and question containing 'ranked' ([{document, line, score}], at most max depth) and 'category'; per candidate per-category path recall per depth; and 'paired' world-level comparisons with 'ci95' (non-null with >= 2 worlds). Running the same command in a fresh IVIK_HOME gives identical 'ranked' lists and DEPTH/BUDGET lines. |
| AC17 | satisfied | 2 | 0 | When 'freeze-retrieval --out F --size 4 --candidates sqlite-bm25,dense-hash' runs, it prints 'FROZEN <sha256 of F>'; then 'run-retrieval --config F --fresh-worlds 2' exits 0 with header 'RETRIEVAL rt-NNNN role=evaluation worlds=2 ...' and report.json records config_sha256 equal to that hash and size 4; 'run-retrieval --config F --fresh-worlds 2 --size 5' exits 2 'error: settings are fixed by --config'; '--config F' alone exits 2 'error: --config requires --fresh-worlds'. |
| AC18 | satisfied | 1 | 0 | Given a frozen retrieval config whose recorded source hashes were edited, run-retrieval --config F --fresh-worlds 1 exits 2 with 'error: implementation changed since configuration was frozen' and writes no report. |
| AC19 | satisfied | 2 | 0 | When 'run-frontier --seed 1 --candidates llm-sqlite-bm25,llm-hybrid-hash --retrieval-depth 3' runs (mock provider), then it exits 0, prints CANDIDATE/OUTCOMES/USAGE lines for both, and every records.jsonl record of those candidates cites at most 3 evidence lines; result.json settings contain retrieval_depth 3 and search_description 'literal'. '--retrieval-depth 0' exits 2 with 'error: --retrieval-depth must be at least 1'. |
| AC20 | satisfied | 2 | 0 | 'run-frontier --seed 1 --retrieval-mode iterative --candidates llm-dense-hash' with a mock script whose first entry is a text entry holding the search request {"tool":"search","query":"fleet"} exits 0 with tool_calls >= 1 on its USAGE line; 'run-frontier --seed 1 --retrieval-mode iterative --candidates llm-none' exits 2 with 'error: iterative mode supports only retrieval candidates' (this changes the message asserted in tests/unit/test_frontier_retrieval.py). |
| AC21 | satisfied | 2 | 0 | With '--retrieval-mode iterative --search-description accurate --candidates llm-sqlite-fts', the first request's user message in responses.jsonl contains the paragraph 'Search semantics: each search returns every line containing the query words as one contiguous phrase, in that order (case and punctuation ignored); prefer a single name or short phrase.'; with --candidates llm-sqlite-bm25 --retrieval-depth 5 it contains 'Search semantics: each search ranks lines by BM25 keyword relevance to any query word and returns at most 5 lines.'; without the option no request contains 'Search semantics:'. |
| AC22 | satisfied | 1 | 0 | 'freeze-frontier --out F --candidates llm-sqlite-bm25 --retrieval-depth 5 --search-description accurate' prints 'FROZEN <sha>' and F's settings include retrieval_depth 5 and search_description 'accurate'; 'run-frontier --config F --seed 1' exits 0 and its result.json settings match. |
| AC23 | satisfied | 2 | 0 | samples/experiment-004/ contains REPORT.md and frozen retrieval configuration(s) whose sha256 matches the config_sha256 recorded in an archived run-retrieval report.json with role 'evaluation' and at least 20 worlds; README.md documents run-retrieval, search-corpus, list-retrievers, list-models and fetch-model. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 1517611 | 35197 | $1.82 | 318s |
| implementer | pi | qwen3.8-flash-next | 7 | 7 | 20566801 | 257740 | $0.00 | 13931s |
| test_author | codex |  | 1 | 1 | 754896 | 12052 | $0.00 | 275s |
| verifier | verifier |  | 9 | 9 | 0 | 0 | $0.00 | 943s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_retrievers.py
- **verification_failed** T2 attempt 1 failed verification: 1 acceptance criteria not satisfied
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_model_registry.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_run_retrieval.py
- **verification_failed** T4 attempt 1 failed verification: 1 acceptance criteria not satisfied
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_frontier_depth.py, tests/unit/test_frontier_retrieval.py
- **existing_tests_changed** T5 T5 changed existing tests: tests/unit/test_retrieval_freeze.py
