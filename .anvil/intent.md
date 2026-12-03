IVIK Phase III.3 — Experiment 004: Semantic Recall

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
