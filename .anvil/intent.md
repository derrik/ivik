Implement Phase II of IVIK: experimental validity, benchmark integrity, and diagnostic instrumentation. Preserve the existing Genesis implementation and Experiment 000 reproducibility.

The objective is to establish that IVIK’s laboratory produces scientifically meaningful results before introducing more sophisticated knowledge architectures.

Requirements:

1. Implement independent ground-truth validation that derives expected answers from canonical world state without reusing the benchmark question generator’s answer-generation logic.
2. Validate information availability. Every answerable question must have sufficient supporting evidence in the corpus available to the candidate at query time. Unanswerable questions must genuinely lack sufficient evidence.
3. Detect duplicate and semantically equivalent benchmark questions. Report requested sample sizes, actual unique sample sizes, and category coverage. Do not silently duplicate questions to satisfy requested counts.
4. Implement incremental knowledge lifecycle experiments. Evaluate the same candidate before a mutation, apply an update without rebuilding its entire knowledge store, and evaluate afterward. Distinguish historical truth, current truth, factual correction, and explicit knowledge deletion.
5. Enforce and test isolation between candidate execution and private canonical state, expected answers, held-out datasets, and evaluation logic. Document the threat model and any remaining isolation limitations.
6. Introduce structured diagnostic traces containing candidate inputs, retrieved evidence, raw answers, expected answers, correctness decisions, timings, and failure classifications. Where instrumentation permits, distinguish retrieval failures from answer-extraction and reasoning failures.
7. Investigate why Markdown/ripgrep and SQLite FTS produced identical correctness results in Experiment 000. Identify shared implementation logic and determine whether retrieval or downstream answer extraction is responsible for observed failures.
8. Execute a multi-seed experiment across at least five independently generated worlds. Report per-category accuracy, variation between seeds, unique question counts, latency distributions, and execution failures.
9. Preserve deterministic generation, experiment manifests, dataset hashing, and reproducibility checks. Version benchmark changes explicitly so historical and new results are not incorrectly treated as directly comparable.
10. Add automated tests that deliberately introduce incorrect answer keys, unsupported questions, duplicate questions, stale knowledge, and attempted ground-truth access, demonstrating that the laboratory detects these failures.

Deliver working code, automated tests, actual experimental results, a documented validity audit, and an explicit list of unresolved limitations. Do not fabricate results or conceal failed experiments.

Do not introduce vector retrieval, neural memory, fine-tuning, new production infrastructure, or Workbench integration in this phase. Prefer minimal changes to the existing architecture.

The success criterion is confidence in the experimental methodology, not improved candidate accuracy.
