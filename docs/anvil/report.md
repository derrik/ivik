# Anvil report: IVIK Experiment 005E (Pathfinder): evidence ranking, selection and path composition

**Project:** pc869b43 · **Status:** succeeded · **anvil/pc869b43:** `e971d21404c5`

all tasks verified and final acceptance passed

**Intent:** # IVIK — Experiment 005E: Pathfinder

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

**Extends existing code** from `a8d5ad5da5ca`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p60ae0f0, tests/anvil/p9c873ad, tests/anvil/pa1bf509, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/pc869b43`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Pathfinder registry, pool, rankers, top/mmr selectors and search-corpus | verified | 3 |
| T2 | Path and adaptive selectors, source-independent identity graph pool | verified | 3 |
| T3 | run-retrieval/freeze-retrieval: per-budget selection, oracle ceiling and corpus statistics | verified | 1 |
| T4 | Lifecycle rebuild check, frontier one-shot pathfinders and 005E documentation | verified | 3 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 2 | 0 | `list-retrievers --components` exits 0 and prints 29 lines: line 1 'POOL explore-hash-h1 architecture=exploration', line 5 'POOL adjacency-h1 architecture=adjacency', line 17 'POOL graph-id-h1 architecture=graph-id', line 20 'POOL graph-id-h4 architecture=graph-id', line 21 'RANKER hop model=-', line 23 'RANKER hash model=hash', line 24 'RANKER minilm model=minilm', line 26 'SELECTOR top', line 29 'SELECTOR adaptive'. `list-retrievers --all` still prints exactly 27 lines. |
| AC2 | satisfied | 1 | 0 | Corpus P: chr.md '# Ann Lee' lines 'Ann Lee is a pilot.','Ann Lee is tall.','Ann Lee lives in Port Zed on the planet Kor.','Ann Lee is a member of the Night Club.'; port.md '# Port Zed' 'Port Zed is controlled by the Red Guild.'; guild.md '# Red Guild' 'The Red Guild is a faction.'; kor.md '# Kor' 'Kor is cold.'; club.md '# Night Club' 'The Night Club is a society.'. QP = 'Which faction controls the settlement where Ann Lee lives?'. search-corpus QP --as-of 0 --depth 100 with graph-h2+hop+top, graph-h2+bm25+top, graph-h2+hash+top and graph-h2+hop-bm25+top each print 'SEARCH <name> hits=6' and PATHFIND with 'pool=6 duplicates=0'; the four sets of document:line refs are identical and equal the refs of graph-h2 at --depth 100; graph-h2+hop+top lists HIT texts in graph-h2's order. |
| AC3 | satisfied | 2 | 0 | Corpus D: a.md '# Alpha' 'Alpha is tall.','Alpha knows Beta.'; b.md '# Beta' 'Alpha is tall.','Beta is old.'. search-corpus --retriever adjacency-h1+bm25+top --query 'Alpha' --as-of 0 --depth 10 prints 'SEARCH adjacency-h1+bm25+top hits=2', the text 'Alpha is tall.' in exactly one HIT (a.md:4), and a PATHFIND line containing 'pool=2 duplicates=1 selected=2 rejected_budget=0'. |
| AC4 | satisfied | 4 | 0 | On corpus P with QP --as-of 0, for each selector s in top,mmr,path,adaptive and retriever graph-h2+bm25+s: with --depth 2 at most 2 HIT lines; with --depth 50 --token-budget 12 the HIT texts total at most 12 whitespace words; every HIT text equals the corpus line at its document:line; for top, selected + rejected_budget = pool. graph-h2+bm25+top --depth 2 prints PATHFIND with 'stop=line-budget'. --token-budget 0 => exit 2 'error: --token-budget must be at least 1'; --token-budget 5 with --retriever graph-h2 => exit 2 'error: option requires a pathfinder retriever: --token-budget'. |
| AC5 | satisfied | 2 | 0 | On corpus P with QP --as-of 0 --depth 2: graph-h2+bm25+path prints exactly two HITs, 'Ann Lee lives in Port Zed on the planet Kor.' and 'Port Zed is controlled by the Red Guild.' (a hop-2 fact), whereas graph-h2+hop+top prints 'Ann Lee lives in Port Zed on the planet Kor.' and 'Ann Lee is a member of the Night Club.'. With --trace FILE the JSON 'paths' contains an entry whose refs are ['chr.md:6','port.md:4'] and 'selected' equals ['chr.md:6','port.md:4']. |
| AC6 | satisfied | 1 | 0 | Corpus T = corpus P plus news.md '# News' 'Year: 3' 'From year 3, Port Zed is controlled by the Blue Guild.' and blue.md '# Blue Guild' 'The Blue Guild is a faction.'. graph-h2+bm25+path QP --depth 2: --as-of 0 hits include 'Port Zed is controlled by the Red Guild.' and not the Blue Guild line; --as-of 3 hits include 'From year 3, Port Zed is controlled by the Blue Guild.' and no hit contains 'Red Guild'. |
| AC7 | satisfied | 4 | 0 | Cyclic corpus C: a.md '# Alpha' 'Alpha is a member of the Beta.'; b.md '# Beta' 'Beta is a member of the Gamma.'; c.md '# Gamma' 'Gamma is a member of the Alpha.'. graph-h4+bm25+path and adjacency-h4+hash+path, query 'Alpha' --as-of 0 --depth 10, each exit 0 within 30 s with 'hits=3' and no repeated document:line; their PATHFIND paths value is <= 256. On corpus P, graph-h2+bm25+path QP --max-expansions 3 prints 'paths=' with a value <= 3 and the trace 'paths' list has at most 3 entries; --max-expansions 0 exits 2 with 'error: --max-expansions must be at least 1'. |
| AC8 | satisfied | 3 | 0 | On corpus P with QP --as-of 0 --depth 50: graph-h2+bm25+adaptive prints a PATHFIND line whose stop is low-marginal-value or pool-exhausted and whose selected value is between 1 and 6; graph-h2+bm25+top --depth 50 prints 'stop=pool-exhausted' and 'sufficiency=<a>/6' with 0 <= a <= 6; graph-h2+bm25+top --depth 50 --token-budget 5 prints 'stop=token-budget'. |
| AC9 | satisfied | 1 | 0 | Corpus Q: chr.md '# Ann Lee' 'Ann Lee lives in Port Zed on the planet Kor.'; guild.md '# Red Guild' 'Settlements controlled by the Red Guild: Port Zed.' (no Port Zed or Kor document). Query 'Ann Lee' --as-of 0 --depth 10: graph-id-h2+hop+top prints hits=2 including 'Settlements controlled by the Red Guild: Port Zed.', 'GRAPH entities=4 edges=3 current=3 conflicts=0' and 'IDENTITY entities=4 heading=2 assertion_only=2 ambiguous=0'; graph-h2+hop+top prints hits=1. |
| AC10 | satisfied | 1 | 0 | Corpus A: chr.md '# Ann Lee' 'Ann Lee is also known as AL.','Ann Lee is a pilot.'; bob.md '# Bob Ray' 'Bob Ray is also known as AL.','Bob Ray is a cook.'. graph-id-h1+hop+top --query 'What does AL do?' --as-of 0 prints 'hits=0' and an IDENTITY line ending 'ambiguous=1'; with --trace the JSON 'ambiguous' is ['AL'] and 'initial_entities' is []. |
| AC11 | satisfied | 2 | 0 | On corpus P, graph-id-h2+hop-bm25+mmr QP --as-of 0 --depth 3 --trace F run twice: stdout identical except the LATENCY line (format 'LATENCY <name> explore_ms=<x> rank_ms=<x> select_ms=<x> total_ms=<x>', all >= 0), and both trace files identical except 'latency_ms'; the trace has every documented key, budgets == {'lines': 3, 'tokens': null}, 'initial_entities' == ['Ann Lee'] and every 'selected' ref is in 'pool'. |
| AC12 | satisfied | 2 | 0 | With an empty IVIK_MODEL_DIR, search-corpus --retriever graph-h2+minilm+top exits 2 with stderr 'error: retriever unavailable: graph-h2+minilm+top: model artifacts missing: minilm'; --retriever graph-h2+bm99+top exits 2 with 'error: unknown retriever: graph-h2+bm99+top'. |
| AC13 | satisfied | 1 | 0 | `run-retrieval --seeds 1 --candidates graph-h2+bm25+path,adjacency-h2+hop+top --depths 1,8 --token-budgets 64 --bootstrap-replicates 100` exits 0; for each candidate, right after its COST line a 'PATHFIND <c> pool_mean=' line, then 'ORACLE <c> k=1 ' and 'ORACLE <c> k=8 ' lines; in each ORACLE line oracle >= observed, observed equals the path_recall of the DEPTH line with the same k, gap = oracle-observed (±0.001), and the four counts are non-negative integers. |
| AC14 | satisfied | 1 | 0 | In the report.json of the AC13 run, every question row of a pathfinder candidate has a 'pathfinder' object with 'pool', 'stop', 'latency_ms' and 'failure' (keys '1','8'; values null or one of discovery, traversal, budget, selection), and report['worlds'][0]['corpus_stats'] has integer documents, lines, tokens, entities (>= 1), relationships and numeric mean_neighborhood and density. |
| AC15 | satisfied | 2 | 0 | `freeze-retrieval --out FILE --candidates graph-id-h2+bm25+path,graph-h2+hop-bm25+adaptive` exits 0 and prints 'FROZEN <sha256 of FILE>'; with --candidates graph-h2+bm99+top it exits 2 with 'error: unknown candidate: graph-h2+bm99+top'. |
| AC16 | satisfied | 1 | 0 | `run-lifecycle --seed 1 --candidates graph-id-h2+bm25+path,adjacency-h2+hash+mmr` exits 0, prints PHASE lines for both, 'INGEST graph-id-h2+bm25+path full=1 incremental=2', 'REBUILD graph-id-h2+bm25+path match=yes', 'INGEST adjacency-h2+hash+mmr full=1 incremental=2' and 'REBUILD adjacency-h2+hash+mmr match=yes'. |
| AC17 | satisfied | 4 | 0 | `run-frontier --seed 1 --candidates llm-graph-id-h2+bm25+path` (mock provider) exits 0 and prints a line starting 'CANDIDATE llm-graph-id-h2+bm25+path mode=one-shot '; `run-frontier --seed 1 --retrieval-mode iterative --candidates llm-graph-h2+bm25+top` exits 2 with stderr 'error: exploration candidates support only one-shot mode: llm-graph-h2+bm25+top'; `freeze-frontier --out F --candidates llm-adjacency-h2+bm25+mmr` prints 'FROZEN <sha256>'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 1390431 | 41812 | $2.02 | 386s |
| implementer | pi | qwen3.8-flash-next | 7 | 2 | 22021030 | 307794 | $0.00 | 16879s |
| implementer | claude |  | 3 | 3 | 3138324 | 63944 | $2.34 | 1098s |
| test_author | codex |  | 1 | 1 | 681707 | 10491 | $0.00 | 262s |
| verifier | verifier |  | 7 | 7 | 0 | 0 | $0.00 | 937s |

## Issues

- **worker_failed** T1 attempt 1 failed: implement task produced no commit
- **worker_failed** T1 attempt 2 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_pathfinder.py
- **worker_failed** T2 attempt 1 timed_out: agent exceeded 2700s; sandbox stopped
- **verification_failed** T2 attempt 2 failed verification: 1 acceptance criteria not satisfied
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_pathfinder.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_retrieval_oracle.py
- **worker_failed** T4 attempt 1 timed_out: agent exceeded 2700s; sandbox stopped
- **worker_failed** T4 attempt 2 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_pathfinder_integration.py
