IVIK — Experiment 005D: Chronicle Completion

Objective

Complete the outstanding scientific studies for Experiment 005D, The Chronicle, using the existing V4 narrative benchmark, frozen candidate architectures, and preregistered experimental protocols.

Repository: https://github.com/derrik/ivik

Reference revision: 705b81933e632fc47dc4f17fd6f0beb1328c4e1d.

Inspect the current repository state before beginning. Preserve and verify any additional experimental results committed after the reference revision rather than unnecessarily repeating completed studies.

Research context

The completed Chronicle representation tournament established that:

* Frozen Pathfinder architectures achieve 100% complete-path recall on template documents but 0% on narrative documents.
* Entity discovery is the principal failure mechanism.
* Perfect entity-recognition projections recover substantial performance, but additional traversal and evidence-packaging limitations remain.
* At a matched 256-token evidence budget, BGE-small achieves 74.8% complete-path recall, MiniLM achieves 70.2%, and BM25 achieves 69.2% on narrative documents with natural questions.
* No competitive architecture achieves more than 13% multi-hop complete-path recall in that condition.
* The evaluator establishes that sufficient evidence fits within the 256-token budget for every primary factorial question.

These are retrieval measurements. We have not yet established their implications for end-to-end frontier intelligence.

Required reading

Review:

* samples/experiment-005/005d/RESULTS.md
* samples/experiment-005/005d/PREREGISTRATION.md
* samples/experiment-005/005d/audit/AUDIT.md
* samples/experiment-005/005d/frontier/
* samples/experiment-005/005d/scaling/
* Experiment 005E reports and archived frontier configurations.

Use the existing preregistrations as the authoritative experimental protocols.

Task 1 — Experimental integrity and execution readiness

Audit the prepared frontier and scaling harnesses.

Verify:

* Frozen candidate source hashes and configurations.
* Model artifact availability and integrity.
* Evaluation-world manifests.
* Equivalent information availability across matched representations.
* Serialized evidence-token budgets.
* Candidate isolation from private annotations and answer keys.
* Structured-output compatibility.
* Correct accounting of answerable, unanswerable and contradictory questions.
* Reproducible dataset regeneration.
* Safe handling of API credentials.
* Budget enforcement and interruption recovery.

Identify existing completed studies and avoid duplicate execution.

Use mock providers for implementation verification.

Correct any execution-blocking defects before scientific execution. Document corrections and deviations without silently modifying preregistered outcomes.

Task 2 — Complete the scaling study

Execute the existing preregistered Chronicle scaling study if it has not already completed.

Preserve its world sizes, candidate configurations, seeds, mutation counts, linguistic families, evidence budgets and analysis procedures.

Investigate:

* Whether BM25 remains competitive with learned embeddings as narrative corpora grow.
* Whether narrative multi-hop retrieval deteriorates with corpus size.
* Whether increased distractor volume changes architectural rankings.
* How ingestion time, query latency, memory and storage scale.
* Whether larger evidence budgets compensate for retrieval degradation.

Keep retrieval-quality scaling distinct from computational scaling.

Archive raw measurements, world manifests, resource measurements, analysis outputs and a scientific report.

Do not add new extraction mechanisms or optimize existing candidates during evaluation.

Task 3 — Execute the frontier tournament

Complete the existing preregistered Chronicle frontier tournament using Claude Sonnet 4.6.

Use the frozen configuration, matched evaluation worlds, response contract, candidate shortlist and evidence budgets.

Authorized research expenditure: a maximum of $10 USD for live frontier inference, including all preflight calls and retries associated with this tournament.

Account for any expenditure already recorded for this study.

Live execution is permitted only on the authorized research machine with appropriately configured credentials. An isolated implementation sandbox without those credentials must not attempt to bypass isolation or credential restrictions.

Before paid execution:

* Complete a mock-provider pipeline check.
* Verify the actual serialized context sizes.
* Estimate worst-case expenditure.
* Confirm the global budget guard.
* Confirm that the experiment can resume without repeating completed paid calls.

If the frozen protocol cannot fit within the authorized budget, stop before evaluation and report the blocker or produce a documented preregistration amendment before collecting new results.

Do not silently reduce the number of worlds or candidate arms.

Task 4 — Analyze retrieval versus intelligence

Investigate the following research questions.

H1 — Evidence completeness predicts answer correctness

Measure factual accuracy conditional on complete, partial and absent supporting evidence.

Determine whether the relationship observed in V3 persists with narrative documents.

H2 — Readers can compensate for incomplete evidence

Measure correct answers produced without complete annotated evidence.

Distinguish:

* Legitimate reasoning from partial information.
* Alternative supporting evidence missing from evaluator annotations.
* Unsupported guesses.
* Scoring artifacts.

Do not automatically classify every correct answer with incomplete annotated support as hallucination.

H3 — BM25 remains competitive end to end

Compare lexical and neural retrieval under matched conditions.

Determine whether BGE-small’s retrieval advantage translates into a meaningful factual-accuracy advantage over BM25.

Report paired world-level uncertainty estimates.

Do not interpret a statistically insignificant difference as evidence of equivalence.

H4 — Narrative knowledge increases epistemic difficulty

Measure unsupported answers, false-premise failures, abstention, contradictory evidence handling and temporal reasoning.

Distinguish failures caused by missing knowledge from failures caused by incorrect interpretation of available knowledge.

Preserve the established scoring contract.

Report any exploratory diagnostic scoring separately.

H5 — Context efficiency remains valuable

Compare factual accuracy and overall correctness against:

* Evidence-token consumption.
* Total frontier input and output tokens.
* Frontier inference calls.
* Local retrieval latency.
* End-to-end latency.
* API expenditure.
* Ingestion cost.
* Peak local memory.

Produce accuracy-cost-latency Pareto comparisons where supported by the measured candidates.

Task 5 — Reproducibility and reporting

Perform all applicable integrity checks:

* Offline frontier replay.
* Matched question-set verification.
* Corpus and configuration hash verification.
* Independent metric recomputation.
* Candidate isolation verification.
* Model identity verification.
* Budget accounting.
* Credential leakage checks.
* Deterministic local-study regeneration.

Archive results under:

samples/experiment-005/005d/

Update RESULTS.md and the relevant experiment documentation.

Produce a consolidated executive summary answering:

1. Which architectures perform best on narrative information?
2. Does complete evidence remain sufficient for accurate frontier reasoning?
3. How much does the frontier reader compensate for incomplete retrieval?
4. Does BM25 remain competitive with neural embeddings?
5. Which failures should the next knowledge-acquisition experiment address?
6. Which conclusions from V3 survive V4?
7. Which conclusions must be revised?

Clearly distinguish preregistered findings, exploratory observations, implementation tests and unresolved questions.

Anvil execution requirements

Structure the mission into independently verifiable tasks with durable intermediate artifacts.

Persist:

* Completed-world and completed-arm state.
* Run identifiers.
* Frozen configurations.
* Partial measurements.
* Actual API expenditure.
* Remaining expenditure allowance.
* Verification status.
* Failure and interruption diagnostics.

Resume interrupted studies from verified checkpoints rather than restarting them.

Paid inference must be executed through an explicitly authorized operator workflow, not repeatedly triggered by implementation attempts or acceptance tests.

Use inexpensive deterministic verification and local execution wherever practical.

Acceptance tests must verify functionality, experimental integrity, resumability and reporting. They must not require a particular scientific hypothesis to be supported.

If Anvil cannot execute live inference from its sandbox, complete and verify the local tasks, provide an exact resumable operator command, and clearly mark the frontier study as awaiting authorized execution. Do not mark unexecuted experiments as completed.

Scope boundaries

Do not implement:

* New entity or relationship extractors.
* New embedding architectures.
* New graph or pathfinding algorithms.
* A materialized graph index.
* Experiment 005G Comprehension.
* Experiment 005F Epistemics.
* Experiment 006 Neural Memory.
* LLM-generated narrative corpora.
* Production serving or Workbench integration.

Do not silently modify historical V3 or V4 results.

Narrative lifecycle remains a separately staged study unless its existing implementation is already sufficient to execute a frozen protocol.

Commit implementation changes and scientific artifacts locally. Do not push without authorization.

The mission succeeds when it produces trustworthy, reproducible evidence, regardless of which architecture performs best.
