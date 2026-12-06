# IVIK — Experiment 005G: Comprehension

Investigate whether performing intelligent knowledge acquisition at ingestion time improves IVIK's ability to retrieve, compose and maintain knowledge from narrative information.

Review the existing IVIK research, particularly Pathfinder (005E) and Chronicle (005D). Chronicle demonstrated that our connected retrieval architectures fail on narrative documents, primarily because of their entity-discovery assumptions. It also established that evidence completeness strongly predicts answering accuracy, and that identity and alias information are essential to making evidence interpretable.

Our central hypothesis is that spending intelligence once to understand information may be more effective and economical than repeatedly spending intelligence to interpret it at query time.

Explore deterministic extraction, local neural or LLM-assisted extraction, and optionally frontier-assisted extraction. Compare raw retrieval, normalized textual knowledge and connected knowledge representations. Determine how much benefit comes from acquisition, normalization, entity resolution and connected evidence composition independently.

Investigate extraction accuracy, provenance, identity resolution, multi-hop retrieval, mutability, answering accuracy, computational requirements and amortized ingestion-versus-query costs. Include simple baselines and evaluator-only oracles to isolate failure mechanisms. Address Chronicle's finding that complete factual evidence is not necessarily interpretable evidence.

Follow IVIK's established scientific methodology: reproducible experiments, independent validation, isolated candidates, development and held-out evaluation worlds, frozen configurations, matched budgets and transparent reporting of negative results.

Prioritize local execution on Weaver (RTX 4070 Ti SUPER, 16 GB VRAM, 64 GB RAM). Prepare cost estimates for optional paid experiments, targeting a combined $15 research budget, but require separate authorization before spending.

Preserve historical experiments and architectural neutrality. Keep this investigation bounded so we can proceed to Neural Memory afterward.

Design, implement and independently verify the experimental infrastructure. Execute inexpensive experiments where practical, prepare resumable commands for remaining experiments, and document findings, limitations and recommended next steps under `samples/experiment-005/005g/`.

The objective is scientific discovery, not validating a predetermined architecture.

--- Appended update ---

The tests are closer to our intent. Support Unicode entity names, and distinguish hedged claims from asserted facts. Preserve uncertain information where the representation supports it, but do not treat it as established knowledge.

Reconcile the specification and acceptance tests accordingly, preserving the independence of verification. Resume the mission if possible; otherwise resubmit.

Separately, investigate Anvil's failure-recovery mechanism. Repeated identical failures across independent implementers should trigger specification/test consistency adjudication rather than unconditional retries. Preserve hidden-test isolation, version all revisions, and escalate genuine intent ambiguities to the human.

Design the appropriate mechanism rather than hardcoding a solution to these two failures.
