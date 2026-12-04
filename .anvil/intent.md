# IVIK — Experiment 005E: Pathfinder

## Research objective

Investigate whether local knowledge-path selection can dramatically improve the completeness, relevance, and token efficiency of evidence delivered to frontier intelligence.

IVIK is an independent, local-first, architecture-neutral, mutable knowledge engine. The objective is not to advocate for knowledge graphs, but to discover the most effective mechanisms for assembling sufficient knowledge from available information.

Repository: https://github.com/derrik/ivik

Review the Experiment 005 research artifacts at commit `a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96`, especially the executive summary, 005A, 005B, 005C, and the pre-freeze audit.

## Motivation

Experiment 005 established the following:

- Typed graph and entity adjacency traversal reach 100% of complete multi-hop evidence paths at unlimited retrieval depth in the primary V3 evaluation.
- At a budget of eight evidence lines, complete multi-hop path recall falls to 27% for typed graph traversal and 23% for adjacency.
- At sixteen lines, both reach 46%.
- Two-, three-, and four-hop configurations produce identical ranked lists within the tested evidence budgets because earlier-hop evidence consumes the available context.
- Typed graph traversal produces a smaller unlimited evidence neighborhood than adjacency: median 39 versus 58 lines.
- Exploratory scaling results suggest connected retrieval degrades less than similarity retrieval as corpus size increases.
- Typed graph traversal achieved 90.1% overall frontier accuracy at 920 ms median end-to-end latency and $0.0019 per question.
- Deleting an entity's primary document can destroy graph connectivity despite supporting evidence remaining elsewhere.
- Simple lexical sufficiency gating failed, producing zero correct multi-hop answers in the frontier tournament.

These findings motivate the experiment. They are not acceptance criteria requiring favorable experimental outcomes.

## Central research question

Can IVIK identify and return a compact, sufficient collection of connected evidence without requiring repeated frontier inference?

Distinguish three independent problems:

1. Discovery: locating the relevant region of the knowledge store.
2. Exploration: discovering potentially useful connected evidence.
3. Composition: selecting a sufficient evidence package under a constrained budget.

Experiment 005E focuses primarily on composition.

## Hypotheses

H1. Relevance-ranked evidence selection improves multi-hop complete-path recall relative to hop-ordered traversal.

H2. Ranking connected evidence paths or evidence sets outperforms independently ranking individual evidence units.

H3. Preserving diversity and complementary evidence improves completeness more than maximizing individual relevance scores.

H4. Adaptive evidence budgets improve accuracy-efficiency tradeoffs relative to fixed retrieval depths.

H5. Connectivity provides increasing retrieval advantages as corpus size and distractor density increase.

H6. Entity identity derived from multiple supporting sources improves resilience to document deletion.

H7. Simple deterministic algorithms can capture much of the benefit of intelligent evidence-path selection without requiring additional neural inference.

All hypotheses are falsifiable. Negative results are valuable.

## Part I — Implementation

Preserve every existing candidate, historical artifact, and benchmark version.

Introduce independently interchangeable exploration, evidence-ranking, and evidence-selection strategies where practical. Avoid duplicating entire retrieval implementations for every strategy.

### A — Existing controls

Preserve:

- dense-hash
- dense-minilm
- dense-bge-small
- adjacency-h2
- graph-h2
- hybrid-graph-hash-h1

The existing hop-ordered explorers must remain unchanged for comparison.

### B — Global relevance ranking

Explore the same evidence neighborhood as an existing graph or adjacency candidate, but rank the complete discovered evidence pool by relevance to the original question rather than hop distance.

Evaluate independently:

- BM25 or equivalent lexical relevance.
- Dense hash similarity.
- MiniLM semantic similarity.
- A deterministic combination of relevance and graph distance.

Separate exploration from ranking so comparisons can use identical discovered evidence pools.

### C — Diversity-aware selection

Implement evidence selection that balances relevance with informational diversity.

Investigate deterministic approaches such as maximal marginal relevance, redundancy penalties, and coverage of distinct entities and relationships.

Avoid spending the context budget on multiple statements of the same fact when complementary evidence is available.

Tune selection parameters using development worlds only.

### D — Connected path ranking

Represent candidate knowledge paths as sequences of connected evidence-supported relationships.

Rank paths using configurable signals such as:

- Relevance to the original question.
- Relevance of individual relationships.
- Entity alignment.
- Path length.
- Temporal validity.
- Evidence provenance.
- Redundancy.
- Coverage of distinct query concepts.
- Compatibility between consecutive relationships.

Investigate deterministic beam search and best-first search as initial pathfinding algorithms.

Path scoring must not use expected answers, benchmark supporting-fact annotations, canonical simulator state, or hidden relationship paths.

Do not implement a benchmark-category router or hard-coded question-template solver.

Return original evidence and provenance rather than unsupported synthesized facts.

### E — Budget-aware evidence composition

Select evidence as a collection rather than as independent ranked items.

Investigate whether preserving connectivity and complementary relationships produces better evidence packages under a fixed budget.

Compare simple greedy selection with at least one bounded path-based or set-based selection algorithm.

Respect both evidence-count and context-token budgets.

Measure the cost of exploration separately from the cost of evidence selection.

### F — Adaptive exploration and stopping

Implement a bounded strategy that can stop exploring when additional evidence has low estimated marginal value.

Investigate:

- Minimum and maximum evidence budgets.
- Marginal relevance improvement.
- Discovery of new entities and relationships.
- Evidence redundancy.
- Frontier exhaustion.
- Estimated sufficiency.

Do not equate similarity, connectivity, or frontier exhaustion with proof that a question is answerable.

Distinguish budget exhaustion from evidence insufficiency.

### G — Source-independent entity identity

Implement an independently selectable entity-resolution improvement that does not require an entity to possess its own primary document.

Entities may be supported by multiple permitted documents, aliases, or extracted relationship assertions.

Removing one document must not erase an entity or relationship that remains supported elsewhere.

Track the sources supporting entity existence separately from the sources supporting individual relationships.

Handle ambiguous aliases and overlapping names explicitly.

Test this improvement independently of ranking changes so its contribution can be isolated.

### H — Diagnostic oracle

Implement a strictly evaluator-side evidence-selection oracle.

Given the evidence pool discovered by a candidate and the evaluator's known supporting paths, calculate whether an optimal evidence selection could fit a complete path inside each budget.

This is a diagnostic ceiling, not a deployable candidate.

Use it to distinguish:

- Evidence that was never discovered.
- Evidence that was discovered but poorly ranked.
- Evidence that could not fit within the requested budget.

The oracle must not be accessible to competitive candidates.

## Part II — Experimental instrumentation

For every exploration query, record:

- Initial entities and evidence.
- Discovered candidate evidence.
- Traversed relationships.
- Candidate paths considered.
- Ranking and selection decisions.
- Final evidence package.
- Evidence rejected by budget constraints.
- Duplicate and redundant evidence.
- Exploration steps.
- Termination reason.
- Token and evidence-count budgets.
- Exploration latency.
- Ranking latency.
- Selection latency.
- Total query latency.

The independent evaluator must classify incomplete-path failures as discovery failures, traversal failures, selection failures, or budget infeasibility where those distinctions can be established.

Preserve candidate isolation, evaluator independence, frozen configuration checks, deterministic tie-breaking, and model artifact verification.

No network access or frontier inference is permitted during local exploration.

## Part III — Experiment execution support

Implement reproducible experiment drivers and analysis tooling for the following studies.

### 005E.1 — Evidence composition tournament

Use the existing V3 benchmark to isolate improvements from changes in benchmark realism.

Conduct development sweeps on seeds 1–5.

Evaluate evidence budgets of 1, 3, 5, 8, 16, and 32 lines, and token budgets of 32, 64, 128, 256, and 512.

Compare original hop ordering against relevance ranking, diversity-aware selection, connected path ranking, and budget-aware composition.

Where possible, use identical discovered evidence pools to isolate ranking and selection effects.

Freeze algorithms and parameters before drawing at least 20 fresh evaluation worlds.

Primary metric: multi-hop complete-path recall at depth 8.

Secondary metrics:

- Overall complete-path recall.
- Multi-hop recall at other budgets.
- Evidence precision and redundancy.
- Minimum budget needed to recover complete evidence.
- Oracle selection ceiling.
- Gap between observed selection and oracle selection.
- Local latency, memory, and storage.
- Behavior on unanswerable questions.

Report per-category results and paired world-cluster uncertainty estimates.

### 005E.2 — Scaling tournament

Test whether the exploratory scaling advantage discovered in 005A reproduces.

Use at least 20 matched fresh worlds per primary world-size condition:

- 5 systems.
- 10 systems.
- 20 systems.

If computationally feasible, add larger stress-test conditions, such as 50 and 100 systems, reported separately.

Also investigate increased relationship density independently of world size, using a separately identified benchmark condition if generator changes are needed.

Compare frozen representatives of lexical retrieval, dense retrieval, original graph traversal, adjacency, and the strongest path-selection strategies.

Keep evidence budgets constant across world sizes.

Record corpus size, entity count, relationship count, average neighborhood size, graph density, ingestion costs, memory usage, and query costs.

Distinguish retrieval-quality scaling from computational scaling.

Current graph candidates reconstruct their graph during each query. Do not describe them as materialized incremental graph indexes.

If implementing a materialized index, evaluate it separately and verify semantic equivalence with the original representation before using its performance measurements.

### 005E.3 — Knowledge lifecycle

Repeat relevant Experiment 005B lifecycle scenarios using the new path-selection and entity-identity candidates.

Include:

- Relationship reactivation.
- Supersession and historical queries.
- Explicit deletion.
- Multiple supporting sources.
- Hub-document deletion.
- Alias introduction and ambiguity.
- Contradictory evidence.
- Additive relationships between existing entities.
- Unrelated knowledge preservation.

Verify incremental state against fresh rebuilds.

Measure whether evidence-path ranking introduces stale conclusions or whether source-independent identity preserves still-supported paths.

Include tests for dated statements within otherwise permitted documents.

### 005E.4 — Frontier tournament

Prepare a preregistered live comparison using Claude Sonnet 4.6 and the schema-constrained response protocol from 005C.

Include:

- Full corpus.
- One-shot MiniLM.
- Original graph-h2.
- Original adjacency-h2.
- Accurate iterative FTS.
- The strongest new deterministic path-selection architecture.
- The strongest new semantic or hybrid path-selection architecture.
- An adaptive-budget candidate, if supported by development results.

Select candidates using a documented rule before generating fresh frontier evaluation worlds.

Use at least seven matched fresh worlds, subject to the total $10 frontier API budget, including preflight costs.

Apply identical response contracts and model settings across arms.

Preserve strict atomic-answer scoring. Report non-atomic answers separately without retroactively changing the scoring contract.

Measure factual accuracy, overall accuracy, multi-hop accuracy, abstention, unsupported answers, complete-path recall, token consumption, frontier calls, latency distributions, and cost.

The new local exploration candidates should ordinarily require only one frontier inference call per question.

Do not automatically run paid inference from an isolated implementation environment. Provide the executable driver, budget estimate, and operator instructions for execution on the authorized research machine.

## Part IV — Scientific analysis

Investigate:

1. How much of the graph's unlimited-depth recall survives intelligent evidence composition?
2. Is path-level ranking better than individual relevance ranking?
3. Does evidence diversity recover missing supporting facts?
4. Can simple adjacency match a typed graph when both use better selection?
5. Does the connectivity advantage grow with corpus size?
6. Does source-independent entity identity solve the observed hub-deletion failure?
7. How close are deployable candidates to the evaluator-side oracle?
8. Can local pathfinding approach full-corpus factual accuracy without full-corpus token costs?
9. Can adaptive evidence packages preserve abstention accuracy?
10. What is the simplest architecture on the accuracy-cost-latency Pareto frontier?

Use paired comparisons and world-level uncertainty estimates.

Do not claim equivalence merely because a difference is statistically insignificant.

Keep exploratory diagnostics separate from preregistered primary outcomes.

## Acceptance and verification

Acceptance criteria must verify functionality and experimental integrity, not require a particular architecture to win.

Include independent tests demonstrating:

- A necessary later-hop fact can survive a tight evidence budget.
- Evidence-ranking strategies can operate on identical discovered pools.
- Connected path construction preserves original evidence and provenance.
- Evidence budgets are never exceeded.
- Duplicate evidence is handled correctly.
- Cyclic graphs terminate.
- Search and branching budgets are enforced.
- Temporal validity is respected.
- Entity identity survives removal of one supporting document.
- Ambiguous identity does not silently resolve to an arbitrary entity.
- Incremental updates agree with fresh rebuilds.
- Oracle information is inaccessible to competitive candidates.
- Identical frozen inputs produce deterministic local results.
- Existing historical candidates and experiments remain compatible.
- Frontier integration works with a mock provider.

Use synthetic fixtures independent of the V3 generator wherever practical.

## Deliverables

- Implemented candidate architectures and configuration registry.
- Reusable pathfinding, ranking, and evidence-composition interfaces.
- Independent automated tests.
- Frozen configuration and experiment-driver support.
- Reproducible analysis scripts.
- Experiment documentation.
- Proposed preregistration and execution instructions.
- Experimental archives under `samples/experiment-005/005e/`.
- An executive summary of actual measured findings, if experiments are executed.

Clearly distinguish implemented capabilities, acceptance-test results, development diagnostics, and completed scientific experiments.

If execution requires unavailable model artifacts, credentials, or compute resources, report the blocker and provide exact commands for execution on Weaver.

Commit changes locally. Do not push without authorization.

## Scope boundaries

Do not implement Experiment 005D's full narrative benchmark in this mission. Preserve it as an independent robustness track.

Do not implement neural memory, logit overlays, activation injection, model fine-tuning, production serving, or Workbench integration.

Do not introduce a large framework or dedicated graph database without an experimentally justified requirement.

Prefer simple deterministic algorithms first.

Do not prematurely select IVIK's production architecture.

The experiment succeeds when it produces trustworthy scientific evidence, irrespective of which architecture performs best.
