IVIK — Experiment 005: Nexus

Research objective

Investigate whether explicit knowledge connectivity and local autonomous knowledge exploration can improve factual accuracy, multi-hop reasoning, evidence completeness, and abstention while minimizing frontier-model inference calls.

IVIK is an independent, local-first, architecture-neutral knowledge engine designed to serve frontier intelligence. It is not intended to replace frontier intelligence.

Our objective is not to build a knowledge graph because knowledge graphs are fashionable. Our objective is to determine experimentally whether connected knowledge offers meaningful advantages over similarity-based retrieval.

Repository and prior research

Use the existing IVIK repository:

https://github.com/derrik/ivik

Review the research charter, experimental methodology, candidate interfaces, and archived Experiments 002, 003, 004A, and 004B before beginning.

The following findings motivate this experiment:

* Experiment 004B found that answers with complete evidence paths were correct in 96.6% of observations, compared with 5.9% when evidence paths were incomplete.
* One-shot MiniLM achieved 85.8% factual accuracy, 100% abstention accuracy, and 88.3% overall accuracy at approximately 880 ms and $0.0012 per question.
* Iterative exact-phrase FTS with accurate tool semantics achieved 93.3% factual accuracy and 93.8% overall accuracy at approximately 2.18 seconds and $0.0044 per question.
* Improving the description of the exact-phrase search tool increased factual accuracy by 15 percentage points.
* Iterative ranked retrieval improved multi-hop accuracy but substantially degraded abstention accuracy.
* Neural embeddings improved shallow retrieval, but their advantage over non-neural feature hashing diminished at greater retrieval depths.
* No single-shot retrieval architecture reliably recovered complete multi-hop evidence.
* Reciprocal rank fusion improved shallow precision but degraded deeper evidence-path completeness.

These are historical findings, not acceptance criteria or results to optimize toward.

Central hypotheses

H1. Local relationship traversal can recover complete multi-hop evidence more reliably than single-shot similarity-based retrieval.

H2. Recursive local knowledge exploration can reduce the number of remote frontier inference calls needed to answer compositional questions.

H3. Explicit relationship and provenance information can improve knowledge sufficiency assessment and abstention.

H4. Semantic retrieval and relationship traversal may have complementary strengths.

H5. A simple entity-to-document adjacency index may provide benefits comparable to a more sophisticated typed knowledge graph.

H6. Explicit knowledge representations can improve incremental correction, deletion, and temporal consistency.

H7. These benefits may diminish when knowledge must be extracted from realistic, ambiguous natural-language documents instead of simple declarative statements.

Treat all hypotheses as falsifiable.

Candidate architectures

Preserve existing candidates and historical behavior.

Implement and compare the following architectures:

A — Semantic baseline

Existing one-shot MiniLM retrieval at depth 8.

Include dense hash as an inexpensive non-neural reference.

B — Active recall baseline

Existing iterative exact-phrase SQLite FTS with accurate search semantics and up to three frontier-directed search calls.

This is our current highest-accuracy end-to-end baseline.

C — Gated semantic retrieval

Semantic retrieval with a relevance or evidence-sufficiency gate that permits an empty result.

Calibrate thresholds exclusively on development worlds.

Distinguish an unsuccessful search from a justified conclusion that knowledge is absent. Similarity scores alone must not be treated as proof of factual support.

Evaluate whether gating improves abstention without unnecessarily sacrificing factual recall.

D — Local associative exploration

Perform initial lexical or semantic retrieval, identify entities in the retrieved evidence, and recursively retrieve additional evidence associated with those entities.

This candidate must operate locally, without requiring frontier inference between exploration steps.

Use explicit depth, evidence, branching, and execution budgets. Deduplicate evidence and prevent cycles.

Test whether simple recursive retrieval is sufficient without constructing a typed knowledge graph.

E — Entity adjacency index

Build a lightweight index connecting entities to the documents or evidence units in which they appear.

Support traversal from an initial entity to related evidence and newly discovered entities.

This is deliberately simpler than a typed knowledge graph. Determine how much value comes from connectivity alone.

F — Typed knowledge graph

Construct a graph containing entities, relationships, temporal validity, and provenance extracted from the permitted natural-language corpus.

Support:

* Entity identification and alias resolution.
* Directed and reverse relationship traversal.
* Multi-hop exploration.
* Temporal filtering.
* Relationship correction and supersession.
* Explicit knowledge deletion.
* Evidence provenance.
* Detection of ambiguous or contradictory relationships.

Use SQLite adjacency tables or another minimal local representation initially. Do not introduce a dedicated graph database unless experimental requirements justify it.

G — Hybrid knowledge exploration

Use semantic or lexical retrieval to identify relevant entry points, then perform bounded relationship traversal to recover additional supporting evidence.

Compare this against both pure semantic retrieval and pure graph traversal.

Diagnostic oracle

Implement a separately labeled diagnostic reference using independently verified entity and relationship annotations derived from the permitted corpus.

The oracle may estimate the upper bound achievable with perfect knowledge extraction, but must not be included in competitive candidate rankings.

Critical information boundary

All competitive candidates must acquire their knowledge from the same permitted natural-language corpus.

Do not allow graph candidates to import canonical simulator state, private entity identifiers, expected answers, benchmark relationship paths, hidden metadata, or future events unavailable at query time.

This is fundamental to experimental validity.

Graph construction must be evaluated as part of the architecture, not treated as a free source of perfect structured knowledge.

Record extraction errors, missing relationships, incorrect relationships, alias-resolution failures, and their downstream effects.

Prefer deterministic extraction as an initial baseline. Optionally investigate a small local language model for extraction, provided this is a separately identified configuration with fully accounted ingestion costs.

Experiment 005A — Local knowledge exploration

Run an entirely local retrieval and exploration tournament before introducing frontier inference.

Use development worlds for implementation, configuration selection, and threshold calibration.

Evaluate:

* Existing one-shot retrieval.
* Gated semantic retrieval.
* Recursive associative retrieval.
* Entity adjacency traversal.
* Typed relationship traversal.
* Semantic-to-graph hybrid exploration.

Compare equivalent evidence-count and context-token budgets.

Explore bounded traversal depths of 1, 2, 3, and 4, with explicit limits on branching and returned evidence.

Measure:

* Evidence recall and precision.
* Complete-path recall.
* Multi-hop complete-path recall.
* Evidence redundancy.
* False or unsupported relationship traversal.
* Retrieval behavior on unanswerable questions.
* Evidence sufficiency assessment.
* Query latency distributions.
* Ingestion and extraction costs.
* Index storage, model storage, RAM, and VRAM usage.
* Number of local exploration steps.
* Performance as world size and graph connectivity increase.

Where appropriate, report results separately for direct, paraphrased, reverse, correction, multi-hop, and unanswerable questions.

Freeze selected configurations before generating at least 20 fresh evaluation worlds.

Use paired world-level comparisons and uncertainty estimates. Preserve the complete evaluation grid, not only favorable operating points.

Experiment 005B — Knowledge lifecycle

Evaluate whether connected knowledge can remain correct as the underlying world evolves.

Use persistent candidate instances and apply incremental events without rebuilding their complete knowledge stores.

Test:

1. Addition of a previously unknown entity.
2. Addition of a relationship between known entities.
3. Correction of an existing relationship.
4. Supersession of a relationship by a later event.
5. Deletion of a fact or supporting source.
6. Deletion of a relationship that invalidates a multi-hop conclusion.
7. Introduction of an alias.
8. Contradictory evidence.
9. Queries concerning historical rather than current state.
10. Unrelated knowledge remaining unchanged after mutations.

Distinguish explicit deletion from historical supersession.

Where multiple sources support a fact, deleting one source must not automatically erase knowledge still supported by other permitted sources.

Measure update latency, storage changes, stale retrieval, correctness after mutation, provenance integrity, and interference with unrelated knowledge.

Include relevant existing lexical and semantic baselines.

Experiment 005C — Frontier intelligence tournament

Evaluate a bounded selection of architectures from 005A and 005B using actual frontier inference.

Required controls:

* Full-corpus inference.
* One-shot MiniLM.
* One-shot dense hash.
* Iterative exact-phrase FTS with accurate semantics.

Include representatives of gated retrieval, associative exploration, entity adjacency, typed graph traversal, and hybrid exploration where technically feasible.

The local exploration candidates should ordinarily deliver their complete evidence package to the frontier model in one inference call.

Use Claude Sonnet 4.6 and equivalent generation settings throughout.

Response-format control

Experiment 004B exposed substantial formatting confounds, particularly in the full-corpus arm.

Before live evaluation, investigate provider-supported structured output or schema-constrained generation using development data.

If supported, preregister a separate format-controlled protocol and apply the identical mechanism to all experimental arms.

If not supported, preserve the established strict response contract and include a separately preregistered diagnostic parser.

Do not retroactively change historical scores. Do not silently change primary scoring after inspecting evaluation results.

Evaluation design

Generate at least five fresh matched worlds after freezing the experimental protocol.

Use identical world state, corpus, questions, answer keys, and comparable evidence budgets across arms.

Randomize or alternate execution order using a recorded seed.

Use the same strict factual scoring, abstention scoring, and independent evidence evaluation established in earlier experiments.

Set a maximum estimated frontier inference budget of $10, inclusive of preflight calls.

Estimate the total workload before execution. If necessary, reduce the number of configurations uniformly before evaluation rather than selectively stopping unfavorable candidates.

Record:

* Factual accuracy.
* Abstention accuracy.
* Overall correctness.
* Multi-hop accuracy.
* Evidence recall and precision.
* Complete-path recall.
* Unsupported answers.
* Malformed responses.
* Local exploration steps.
* Remote inference calls.
* Token consumption.
* Local and end-to-end latency distributions.
* Financial cost.

Include paired question-level and world-level comparisons.

The primary product-oriented outcome is overall correctness, including abstention, evaluated alongside latency and cost. Report factual accuracy separately.

Experiment 005D — Benchmark realism

Our existing worlds use relatively small, template-generated documents. This may favor deterministic extraction and lexical matching.

Introduce an additional, separately versioned benchmark track containing more realistic natural-language evidence.

Include:

* Longer narrative documents.
* Multiple facts per document.
* Aliases and indirect references.
* Irrelevant but plausible distractors.
* Relationships expressed in different linguistic forms.
* Historical accounts and obsolete information.
* Similar names belonging to distinct entities.
* Ambiguous and conflicting accounts.
* Relationships requiring three or more hops.

Preserve canonical deterministic ground truth and independently validate that questions are answerable from the evidence actually supplied.

If using an LLM to render documents, verify semantic fidelity before admitting them into the benchmark. Do not assume generated prose accurately represents canonical facts.

Keep the existing V3 benchmark unchanged.

Conduct a bounded robustness comparison using representative candidate architectures. Report realistic-corpus results separately from template-corpus results.

If this track becomes substantial enough to require its own implementation milestone, deliver a scoped follow-up plan rather than compromising the integrity of the primary experiments.

Analysis

Investigate the following questions:

* Does local exploration close the gap between one-shot and frontier-directed iterative retrieval?
* Does a typed knowledge graph outperform simple entity adjacency?
* Does graph extraction introduce enough errors to negate traversal benefits?
* Can semantic entry points compensate for imperfect entity resolution?
* Can an evidence-sufficiency gate restore abstention accuracy?
* Does the strong association between complete evidence and factual correctness reproduce?
* Can connected knowledge be updated incrementally without leaving stale relationships?
* How much additional ingestion complexity is justified by query-time improvements?
* Does the architecture remain competitive when the corpus becomes more realistic?
* Can we achieve high overall accuracy with a single frontier inference call?

Distinguish failures caused by:

* Entity identification.
* Knowledge extraction.
* Relationship representation.
* Retrieval.
* Traversal.
* Temporal filtering.
* Missing evidence.
* Incorrect evidence.
* Unsupported inference.
* Response formatting.
* Frontier reasoning.

Produce accuracy-cost, accuracy-latency, and accuracy-resource Pareto frontiers.

Do not declare architectures equivalent merely because a statistical test fails to detect a difference.

Treat question-level tests as exploratory where observations are clustered within worlds. Report world-level paired effects and qualify uncertainty when the number of independent worlds is small.

Verification and deliverables

Preserve all existing experiment artifacts and historical benchmark versions.

Add automated tests covering extraction, alias resolution, relationship direction, bounded traversal, cycle prevention, temporal filtering, provenance, deletion, incremental updates, isolation, and deterministic tie-breaking.

Verify:

* Frozen configurations and source revisions.
* Pinned model artifacts.
* Identical paired datasets.
* Independent evaluation.
* Candidate and broker isolation.
* Offline response replay.
* Reproducible local retrieval rankings.
* Complete budget accounting.

Archive Experiment 005 under the existing repository conventions, including preregistration, configurations, world seeds, manifests, execution logs, raw measurements, diagnostic traces, paired comparisons, and research reports.

Produce an executive summary describing the findings and their implications for IVIK’s product architecture.

Explicitly document deviations, failed experiments, environmental limitations, and unresolved questions.

Commit code and experiment artifacts locally. Do not push without authorization.

Constraints

Do not implement mutable neural weights, logit overlays, activation injection, fine-tuning, production serving, or Workbench integration in this milestone.

Do not prematurely select a production architecture.

Prefer the simplest implementation that permits a meaningful scientific comparison.

IVIK must remain independent of Workbench and any particular intelligence provider.

Proceed autonomously using reasonable engineering judgment. Where scope or budget requires staging, prioritize 005A, 005B, and 005C, and document the remaining work.

Never fabricate results.

The experiment succeeds when it produces trustworthy evidence, regardless of whether graph-based knowledge, recursive retrieval, or a simpler architecture performs best.
