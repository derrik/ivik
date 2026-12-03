# Anvil report: IVIK Phase II: experimental validity and benchmark integrity

**Project:** p191463e · **Status:** succeeded · **anvil/p191463e:** `6dcbdf9c5866`

all tasks verified and final acceptance passed

**Intent:** Implement Phase II of IVIK: experimental validity, benchmark integrity, and diagnostic instrumentation. Preserve the existing Genesis implementation and Experiment 000 reproducibility.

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

**Extends existing code** from `434077c292e8`: its tests that passed then (in tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p191463e`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Benchmark versioning, de-duplication, validation | verified | 1 |
| T2 | Traces, failure classes, isolation, versioned runs | verified | 1 |
| T3 | Incremental lifecycle experiments | verified | 1 |
| T4 | Diagnosis, multi-seed study and audit docs | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 2 | 0 | Given a world, a corpus and a version-2 benchmark generated from it, validate-benchmark prints 'TRUTH checked=<n> mismatches=0', no ISSUE lines, ends with 'VALID' and exits 0. |
| AC2 | satisfied | 3 | 0 | Given the same inputs but one answerable answers.json entry's expected value changed to a different entity name, validate-benchmark prints 'ISSUE truth <id> expected=<wrong> derived=<true value>', mismatches=1, ends with 'INVALID' and exits 1. |
| AC3 | satisfied | 2 | 0 | Given an unanswerable question whose true_answer code is added to a new corpus document, validate-benchmark prints 'ISSUE evidence-present <id>', unsupported>=1, 'INVALID', exit 1. |
| AC4 | satisfied | 1 | 0 | Given all corpus documents containing an answerable question's expected value (with Year <= as_of) removed from the corpus directory, validate-benchmark prints 'ISSUE unsupported <id>', 'INVALID', exit 1. |
| AC5 | satisfied | 2 | 0 | Given size 2 and a default (version 1) benchmark with --per-category 20, validate-benchmark --per-category 20 prints 'SAMPLE requested=120 actual=120 unique=<u> duplicates=<d>' with d>0, 'ISSUE duplicate <id> of <id>' lines, six COVERAGE lines with requested=20 and unique<actual for at least one category, 'INVALID', exit 1. |
| AC6 | satisfied | 1 | 0 | With the same world and --benchmark-version 2 --per-category 20, generate-benchmark prints 'UNIQUE <u>/120' with u<120, questions.json has u questions with no two in the same category equal-after-normalization or equivalent, manifest.json unique_total equals u, and validate-benchmark reports duplicates=0 and actual equal to unique. |
| AC7 | satisfied | 2 | 0 | generate-benchmark without --benchmark-version produces questions.json/answers.json and a 'BENCHMARK <n> <sha>' line identical to --benchmark-version 1, writes manifest.json with benchmark_version 1 and actual_total, and --benchmark-version 3 fails with 'error: benchmark version must be 1 or 2', exit 2. |
| AC8 | satisfied | 1 | 0 | run-experiment result.json contains benchmark_version (1 by default, 2 with --benchmark-version 2), requested_questions and unique_questions; with version 2 unique_questions equals the number of questions and the hashes.benchmark differs from the version-1 run only through the question set. |
| AC9 | satisfied | 1 | 0 | After run-experiment with candidates none,grep,sqlite-fts, <run dir>/traces.jsonl has one JSON line per candidate and question with the fields run_id, candidate, id, category, question, as_of, evidence, answer, expected, correct, latency_ms, error, failure_class; line count equals 3 x questions; expected matches private/answers.json. |
| AC10 | satisfied | 1 | 0 | In traces, correct answers have failure_class null; wrong answers to unanswerable questions have 'hallucination'; wrong answerable answers are 'retrieval' when N(expected) is absent from the joined evidence and 'extraction' when present; the none candidate's wrong answerable answers are 'retrieval' with evidence []; oracle and llm traces have evidence null. |
| AC11 | satisfied | 1 | 0 | run-experiment --candidates probe prints 'ISOLATION probe blocked=3', 'CANDIDATE probe accuracy=0.000 failures=<question count>', result.json isolation_violations=3 for probe, error text containing 'isolation violation', and exits 0; running it does not alter the private files. |
| AC12 | satisfied | 1 | 0 | run-experiment --candidates grep,sqlite-fts --include-oracle prints no ISOLATION line, grep/sqlite-fts accuracies are unchanged from the same run without isolation checks (equal to the version-1 values for that seed), and oracle accuracy=1.000. |
| AC13 | satisfied | 1 | 0 | run-lifecycle --seed S --candidates grep: grep prints PHASE lines for before, after-update, after-delete in order; after-update both historical and current are pass for a seed/event whose values are retrievable, and INGEST grep full=1 incremental=2 is printed. |
| AC14 | satisfied | 1 | 0 | For candidate grep, 'before' current=fail with stale_before=yes when the pre-event value is retrieved; after-update current=pass, CLASSIFY correction=pass; after-delete current answer reverts to the pre-event value so CLASSIFY deletion=pass. For none every PHASE value is fail and CLASSIFY correction=fail. |
| AC15 | satisfied | 2 | 0 | run-lifecycle with --event 0, or greater than --mutations, fails 'error: event out of range' exit 2; with --candidates llm fails 'error: candidate does not support lifecycle: llm' exit 2; two invocations create lc-0001 and lc-0002 under $IVIK_HOME/lifecycle with result.json. |
| AC16 | satisfied | 1 | 0 | diagnose-retrieval --seed 1 prints DIAGNOSE with the question count, one CANDIDATE line each for grep and sqlite-fts whose counts sum to the number of incorrect answers in the recorded run, 'EVIDENCE_IDENTICAL <k>/<n>' and 'ANSWER_IDENTICAL <k>/<n>' with k==n if their traces are identical, the SHARED line and a RUN line; the run is listed by list-runs. |
| AC17 | satisfied | 1 | 0 | run-multiseed --seeds 1,2,3,4,5 creates five registered runs and $IVIK_HOME/multiseed/ms-0001/report.json containing for each candidate mean_accuracy, stdev_accuracy, per_category with mean/stdev/min/max for six categories, per_seed_accuracy of length 5, latency_ms min/p50/p95/max, failures; and per-seed world_hash, benchmark_hash, requested_questions, unique_questions; stdout has MULTISEED, CANDIDATE, UNIQUE and REPORT lines. |
| AC18 | satisfied | 2 | 0 | run-multiseed with fewer than five distinct seeds (e.g. 1,2,3,3,4) fails with 'error: at least 5 distinct seeds required', exit 2, creating no run; repeating a valid call in a fresh IVIK_HOME gives identical world_hash and benchmark_hash per seed. |
| AC19 | satisfied | 2 | 0 | run-experiment --benchmark-version 3 fails 'error: benchmark version must be 1 or 2' exit 2; default version-1 runs keep their current stdout format and hashes (world, corpus, benchmark) for a given seed. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 2 | 2 | 1999197 | 61695 | $1.39 | 478s |
| implementer | pi | qwen3.8-flash-next | 4 | 4 | 11141334 | 163821 | $0.00 | 7735s |
| test_author | codex |  | 1 | 1 | 882028 | 13229 | $0.00 | 328s |
| verifier | verifier |  | 6 | 6 | 0 | 0 | $0.00 | 199s |

## Issues

- **invalid_output**  architect output rejected
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_validate_benchmark.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_run_traces_isolation.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_lifecycle.py
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_diagnose_multiseed.py
