# Anvil report: IVIK Experiment 005D completion: Chronicle frontier tournament harness, audit and analysis

**Project:** p748f559 · **Status:** succeeded · **anvil/p748f559:** `44a3c1143b54`

all tasks verified and final acceptance passed

**Intent:** IVIK — Experiment 005D: Chronicle Completion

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

**Extends existing code** from `67cb5da35e54`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p60ae0f0, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p748f559`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Frozen frontier protocol, plan builder and validate-benchmark --chronicle audit | verified | 1 |
| T2 | run-frontier --chronicle execution, resume, budget guard, live guards and list-runs --chronicle | verified | 3 |
| T3 | replay-frontier --chronicle offline verification | verified | 1 |
| T4 | export-results --chronicle analysis, --chronicle-scaling summary and documentation | verified | 3 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 3 | 0 | validate-benchmark --chronicle --worlds 1 (no tokenizer, clean IVIK_HOME) prints CHECK lines for protocol, candidate_sources, worlds, archives, budgets, isolation, accounting, tokenizer, credentials in that order, the accounting detail 'answerable=24 unanswerable=5 contradictory=0', tokenizer skip, every other check pass, then 'AUDIT pass', exit 0. |
| AC2 | satisfied | 1 | 0 | With a copy of the protocol whose candidate_source_sha256 is altered, validate-benchmark --chronicle --protocol COPY --worlds 1 prints 'CHECK candidate_sources fail ...' and 'AUDIT fail', exit 1. |
| AC3 | satisfied | 2 | 0 | With IVIK_LLM_API_KEY=<secret> set and a file under $IVIK_HOME/chronicle containing <secret>, validate-benchmark --chronicle --worlds 1 prints 'CHECK credentials fail ...' and 'AUDIT fail', exit 1; the secret does not appear in stdout or stderr. |
| AC4 | satisfied | 1 | 0 | run-frontier --chronicle --estimate --worlds 1 --arms none,pkg:sqlite-bm25@T256 prints 'PLAN stage=main protocol=modified worlds=1 arms=2 calls=58', 'QUESTIONS answerable=48 unanswerable=10 contradictory=0', two ARM lines (pkg evidence_tokens_max <= 256, none n/a) and an ESTIMATE line with cap_usd=9.00 and worst_case_usd >= estimated_usd; exit 0 and $IVIK_HOME/chronicle holds no run. |
| AC5 | satisfied | 3 | 0 | run-frontier --chronicle --estimate --stage preflight prints 'PLAN stage=preflight protocol=preregistered worlds=1 arms=6 calls=174' and cap_usd=0.50; --stage preflight --worlds 1 fails with 'error: settings are fixed by --stage preflight', exit 2; --arms none,bogus fails with 'error: unknown arm: bogus', exit 2. |
| AC6 | satisfied | 1 | 0 | run-frontier --chronicle --worlds 1 --arms none,pkg:sqlite-bm25@T256,pkg:dense-bge-small@T256 (mock) prints 'CHRONICLE cf-0001 stage=main protocol=modified provider=mock planned=87', 'PROGRESS completed=87/87 ...' and 'STATUS complete', exit 0; calls.jsonl has 87 records with unique keys, every pkg record has evidence complete|partial|absent for available items and n/a for unavailable, none records have evidence absent, billed false; state.json status complete. |
| AC7 | satisfied | 1 | 0 | A mock run with --worlds 2 --arms none,corpus records every corpus item after every none item in calls.jsonl index order, and corpus records exist only for the first 2 worlds. |
| AC8 | satisfied | 1 | 0 | A mock run with --max-calls 10 prints 'STATUS partial' with completed=10/<planned>; --resume cf-0001 completes it (STATUS complete); calls.jsonl then has exactly <planned> records with unique keys and the same answers as an uninterrupted run with the same mock script. |
| AC9 | satisfied | 1 | 0 | After appending a truncated JSON fragment to a partial run's calls.jsonl, --resume completes with STATUS complete and planned unique completed keys; --resume cf-0099 fails with 'error: run not found: cf-0099'; --resume with --worlds fails with 'error: settings are fixed by --resume', exit 2. |
| AC10 | satisfied | 1 | 0 | A mock run with --max-cost-usd 0.001 prints 'STATUS halted_budget' and exits 3, makes no call whose cumulative simulated spend exceeds 0.001, and records no item after the first refusal; --max-cost-usd 50 fails with 'error: --max-cost-usd exceeds the protocol cap 9.00', exit 2. |
| AC11 | satisfied | 1 | 0 | --provider anthropic-messages without --live fails with 'error: live provider requires --live'; with --live and --worlds 1 fails with 'error: live execution requires the unmodified protocol'; with --live and no IVIK_LLM_API_KEY fails with 'error: IVIK_LLM_API_KEY is not set'; each exit 2 and no run directory is created. |
| AC12 | satisfied | 1 | 0 | With IVIK_LLM_API_KEY set to a fake value and no completed mock run of the protocol, run-frontier --chronicle --provider anthropic-messages --live fails with 'error: live execution requires a completed mock pipeline check', exit 2, the fake key appears in no output and no run directory is created. |
| AC13 | satisfied | 2 | 0 | After one complete and one partial mock run, list-runs --chronicle prints 'CHRONICLE cf-0001 ... status=complete completed=n/n ...' and 'CHRONICLE cf-0002 ... status=partial ...' with verification=unchecked, and a LEDGER line with live_spent_usd=0.000000 remaining_usd=10.000000 cap_usd=10.00; exit 0. |
| AC14 | satisfied | 2 | 0 | replay-frontier --chronicle on an untouched mock run prints 'REPLAY cf-0001 calls=<n> mismatches=0' and 'VERIFIED', exit 0, and list-runs --chronicle then shows verification=verified. |
| AC15 | satisfied | 2 | 0 | After flipping the correct field of one record in calls.jsonl, replay-frontier --chronicle prints 'MISMATCH <key> correct', 'NOT VERIFIED', exit 1, and list-runs shows verification=failed. |
| AC16 | satisfied | 1 | 0 | export-results --chronicle on a complete default-mock run prints 'STATUS implementation-test', ARM lines with factual=0.000 abstention=1.000 for each arm, H1/H2/H4/PARETO lines, ends with 'ANALYSIS <DIR>/analysis.json'; REPORT.md has the four headings and 'None: the frontier study awaits authorized execution.'; repeating the export gives byte-identical analysis.json. |
| AC17 | satisfied | 1 | 0 | On a mock run with --worlds 2 over arms none,pkg:sqlite-bm25@T256,pkg:dense-bge-small@T256 whose script answers a name expected by some question, H1 n values per arm sum to the arm's answerable count and its factual equals correct answerable/answerable; H2 counts sum to correct_incomplete; a CONTRAST line pkg:dense-bge-small@T256 - pkg:sqlite-bm25@T256 with class=exploratory and worlds=2 is printed, whose verdict is inconclusive whenever its CI contains 0. |
| AC18 | satisfied | 1 | 0 | export-results --chronicle cf-0042 --out DIR fails with 'error: run not found: cf-0042'; --chronicle with --run fails with 'error: --chronicle cannot be combined with --run'; each exit 2. |
| AC19 | satisfied | 1 | 0 | export-results --chronicle-scaling prints 21 SCALING lines (sizes 5, 10, 20 x 7 candidates) with worlds=20 for size 5 and 5 otherwise; dense-bge-small size 5 recall_c_t256=0.748 and sqlite-bm25 size 5 0.692, graph-h2+hash+path 0.000 at every size; --out FILE writes JSON with the same values; exit 0. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 2783504 | 43629 | $2.34 | 527s |
| implementer | pi | qwen4-35b-a3b | 6 | 6 | 24901300 | 301549 | $0.00 | 7595s |
| implementer | codex |  | 2 | 2 | 2921890 | 24063 | $0.00 | 631s |
| test_author | codex |  | 1 | 1 | 680727 | 12796 | $0.00 | 301s |
| verifier | verifier |  | 10 | 10 | 0 | 0 | $0.00 | 1591s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_chronicle_audit.py
- **verification_failed** T2 attempt 1 failed verification: 3 acceptance criteria not satisfied
- **verification_failed** T2 attempt 2 failed verification: 3 acceptance criteria not satisfied
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_chronicle_replay.py
- **verification_failed** T4 attempt 1 failed verification: 1 acceptance criteria not satisfied
- **verification_failed** T4 attempt 2 failed verification: 2 acceptance criteria not satisfied
