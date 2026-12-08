# Anvil report: IVIK Experiment 006.2: Beyond Facts workload baselines

**Project:** p87540e9 · **Status:** succeeded · **anvil/p87540e9:** `3a2f25fcc206`

all tasks verified and final acceptance passed

**Intent:** IVIK — Experiment 006.2: Beyond Facts

Investigate whether our existing benchmarks overlook classes of knowledge for which neural memory or neural knowledge delivery could offer meaningful advantages over conventional retrieval.

Review Experiment 006 and the preceding IVIK research. Our associative memory and logit injection experiments demonstrated feasibility but no architectural advantage. Our existing benchmarks predominantly evaluate discrete declarative knowledge, where symbolic storage is particularly strong.

Expand our experimental workloads to investigate procedural knowledge, conceptual generalization, implicit associations, counter-parametric belief revision, contextual disambiguation and reasoning under large amounts of relevant and distracting information.

Establish strong conventional baselines and determine where existing text-based knowledge delivery succeeds or fails. Distinguish acquisition, storage, retrieval, consumption and reasoning failures.

Review relevant research, particularly KBLaM, TokenMem, CacheBlend, MoNe, WISE and Parametric RAG. Investigate the hypothesis that conventional storage should remain authoritative while model-specific neural interfaces compile and deliver knowledge directly into inference.

Identify the most promising, falsifiable neural-interface experiments based on observed baseline limitations, rather than assuming a neural mechanism must be advantageous.

Follow IVIK’s established scientific methodology. Preserve historical results, architectural neutrality and reproducibility. Prioritize local execution on Weaver and keep the investigation bounded.

The objective is to discover workloads and measurable capabilities that justify further neural-memory research.

**Extends existing code** from `a1bdeca05228`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p47bbd65, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p87540e9`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Build the workload suite, baselines and failure attribution | verified | 3 |
| T2 | Freeze the protocol and run held-out worlds | verified | 1 |
| T3 | Weaver local reader, literature review and findings | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given a fresh IVIK_HOME, when 'run-retrieval --workloads --seeds 3' runs, then it exits 0 with empty stderr and stdout has 15+k lines (k >= 1): 'WORKLOADS bf-0001 protocol=development reader=deterministic worlds=1 questions=42', 'WORLD 3 questions=42 corpus_hash=<64 hex> benchmark_hash=<64 hex>', ARM/FAILURES pairs for none, bm25, dense-hash, connected, full-context, gold-evidence in that order with the seven workload keys in spec order and three-decimal rates, k OPPORTUNITY lines, and last 'REPORT <IVIK_HOME>/beyond-facts/bf-0001/report.json', which exists. |
| AC2 | satisfied | 2 | 0 | Given 'run-retrieval --workloads --seeds 4, 9' in a fresh IVIK_HOME, then the header reads worlds=2 questions=84, WORLD lines appear for 4 then 9 with differing corpus_hash values, and every ARM rate is a multiple of 1/12 to within 0.0005. |
| AC3 | satisfied | 1 | 0 | Given any successful --workloads run with w worlds, then for every arm the six FAILURES counts sum to 42*w, correct equals the sum over workloads of ARM rate*6*w (rounded), the none arm has correct=0 and all its failures counted as retrieval, and gold-evidence has acquisition=0, storage=0 and retrieval=0. |
| AC4 | satisfied | 1 | 0 | Given a successful --workloads run, then either the only OPPORTUNITY line is 'OPPORTUNITY none' or each line's workload is not declarative, best equals the maximum of the bm25, dense-hash, connected and full-context ARM rates for that workload with best_arm the earliest arm attaining it, gold equals the gold-evidence rate, gap equals 1-best within 0.001 and is >= 0.100, ranks are 1..k, lines are ordered by gap descending, no qualifying workload is missing, and dominant is one of the five stage names. |
| AC5 | satisfied | 1 | 0 | Given a successful run with seed 3, then report.json has schema 'ivik.beyond-facts-report/v1', run 'bf-0001', seeds [3], 252 records each with the specified fields, stage null exactly when correct is true, per-arm stage counts equal the FAILURES line, every counter-parametric record has a non-null prior_answer different from expected, and intervals has intervals[arm][workload] = {low, high} with 0<=low<=rate<=high<=1 (1e-9 tolerance), rate being the exact correct/6 from records, not the printed value. |
| AC6 | satisfied | 1 | 0 | Given 'run-retrieval --workloads --seeds 3,7' run in two different fresh IVIK_HOMEs, then both stdouts are identical except for the IVIK_HOME prefix of the REPORT path, and the records arrays of the two report.json files are equal. |
| AC7 | satisfied | 1 | 0 | Given one completed --workloads run, when a second run is made in the same IVIK_HOME, then it prints run bf-0002 and REPORT .../bf-0002/report.json, and the bytes of bf-0001/report.json are unchanged. |
| AC8 | satisfied | 2 | 0 | In a fresh IVIK_HOME, each of these exits 2 with empty stdout, the exact stderr line and no beyond-facts directory: '--workloads' alone -> 'error: choose --seeds or --config with --fresh-worlds'; '--workloads --seeds 1,1' and '--seeds 1,2,3,4,5,6' and '--seeds -1' -> 'error: --seeds must contain 1 to 5 distinct integers in 0..2147483647'; '--workloads --seeds 1 --size 5' -> 'error: option not allowed with --workloads: --size'; '--workloads --seeds 1 --neural-memory' -> 'error: option not allowed with --workloads: --neural-memory'; '--workloads --seeds 1 --reader gpt' -> 'error: --reader must be deterministic or local'. |
| AC9 | satisfied | 1 | 0 | Given 'run-retrieval --seeds 1 --reader deterministic' (no --workloads), then it exits 2 with empty stdout and stderr exactly 'error: option requires --workloads: --reader'. |
| AC10 | satisfied | 2 | 0 | Given a fresh IVIK_HOME, 'freeze-retrieval --workloads' exits 0 and prints one line 'FROZEN <IVIK_HOME>/beyond-facts/configs/<d>.json sha256=<d>' where d is 64 lowercase hex equal to the SHA-256 of that file, whose JSON has schema 'ivik.beyond-facts-config/v1' and reader 'deterministic'; running it again prints the identical line; 'freeze-retrieval --workloads --out x' fails with exit 2 and 'error: option not allowed with --workloads: --out'. |
| AC11 | satisfied | 1 | 0 | Given a digest d from 'freeze-retrieval --workloads', when 'run-retrieval --workloads --config d --fresh-worlds 2' runs, then it exits 0, the header reads 'protocol=frozen reader=deterministic worlds=2 questions=84', the two WORLD seeds are distinct integers in 6..2147483647, and the run's config.json has 'input_config_digest' equal to d. |
| AC12 | satisfied | 6 | 0 | Each exits 2 with empty stdout and the exact stderr line: '--config abc --fresh-worlds 1' -> '--config must be a SHA-256 digest'; an unknown 64-hex digest -> 'workload config not found: <digest>'; a frozen file edited after freezing -> 'invalid workload config: <digest>'; a copy with a different 64-hex 'code_fingerprint', saved under its own SHA-256 -> 'frozen workload inputs changed'; a valid digest with '--fresh-worlds 0' or '11' -> '--fresh-worlds must be between 1 and 10'; '--config d --fresh-worlds 1 --seeds 1' -> 'choose --seeds or --config with --fresh-worlds'; '--config d --fresh-worlds 1 --reader local' -> 'option not allowed with --workloads: --reader' (all prefixed 'error: ', all with --workloads). |
| AC13 | satisfied | 1 | 0 | Given IVIK_LOCAL_LLM_URL unset, or set to http://example.com:8080/v1, or to a loopback port with nothing listening, when 'run-retrieval --workloads --seeds 1 --reader local' runs, then it exits 2 with empty stdout, stderr exactly 'error: local reader unavailable', and no report.json is written. |
| AC14 | satisfied | 2 | 0 | Given a fresh IVIK_HOME, 'freeze-retrieval --workloads --reader local' prints a FROZEN line whose config JSON has reader 'local' and a digest different from the deterministic freeze; 'freeze-retrieval --workloads --reader x' exits 2 with 'error: --reader must be deterministic or local'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 2 | 2 | 1058666 | 27053 | $1.43 | 267s |
| implementer | pi | qwen4-35b-a3b | 4 | 2 | 3926084 | 100033 | $0.00 | 2172s |
| implementer | claude |  | 1 | 1 | 1560197 | 42146 | $1.21 | 453s |
| test_author | codex |  | 2 | 1 | 429488 | 8280 | $0.00 | 231s |
| verifier | verifier |  | 5 | 5 | 0 | 0 | $0.00 | 870s |

## Issues

- **worker_failed** T1 attempt 1 failed: implement task produced no commit
- **worker_failed** T1 attempt 2 failed: implement task produced no commit
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_workloads.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_workload_frozen_config.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_workloads_local_reader.py
