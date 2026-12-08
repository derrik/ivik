# Anvil report: IVIK Experiment 006.3: applying acquired knowledge beyond retrieval

**Project:** p4d372f0 · **Status:** succeeded · **anvil/p4d372f0:** `82219ad9ca62`

all tasks verified and final acceptance passed

**Intent:** IVIK — Beyond Facts continuation

Review Experiment 006.2 at commit 56798daaf7f1143bcc77e6d8110a997e795be559.

The new workload suite is a useful foundation, but the current results primarily demonstrate retrieval failures over explicitly structured relationships using a deterministic reader. They do not yet establish where neural knowledge consumption might offer an advantage.

Execute real local LLM baselines on Weaver and strengthen the conventional controls using our previous research. Preserve the existing deterministic results.

Extend the investigation beyond retrieving rules and relationships to applying newly acquired knowledge and generalizing from examples. Consider synthetic languages, procedural systems, unfamiliar rules, simulated environments and counter-parametric knowledge. Favor workloads with independently verifiable outcomes.

Distinguish retrieval limitations from genuine consumption, reasoning and generalization limitations. Investigate both answer quality and the computational cost of repeatedly delivering acquired knowledge.

Address experimental integrity, including genuine model identity verification, matched token accounting and independently evaluated outcomes.

Identify a small, compelling workload suitable for comparing text-based knowledge delivery against a neural interface such as KBLaM-style attention injection.

Keep the investigation bounded, preserve architectural neutrality, and prioritize local execution.

Our objective is to identify what neural knowledge delivery might uniquely enable, rather than finding weaknesses in conventional retrieval that could be solved conventionally.

**Extends existing code** from `56798daaf7f1`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p47bbd65, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p4d372f0`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Build the application suite, arms, symbolic reader and diagnosis | verified | 1 |
| T2 | Freeze the application protocol and run held-out worlds | verified | 1 |
| T3 | Verified Weaver reader, token accounting and 006.3 findings | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given a fresh IVIK_HOME, when 'run-retrieval --application --seeds 3' runs, then it exits 0 with empty stderr and stdout has exactly 34 lines: 'APPLICATION ap-0001 protocol=development reader=deterministic worlds=1 questions=36', 'WORLD 3 questions=36 corpus_hash=<64 hex> benchmark_hash=<64 hex>', ARM/FAILURES/COST triples for none, bm25, dense-hash, hybrid, iterative, pack, full-context, gold-evidence in that order (ARM keys in workload order, three-decimal rates), six DIAGNOSIS lines in workload order, one CANDIDATE line, and last 'REPORT <IVIK_HOME>/applied/ap-0001/report.json', which exists. |
| AC2 | satisfied | 2 | 0 | Given 'run-retrieval --application --seeds 4, 9' in a fresh IVIK_HOME, then the header reads worlds=2 questions=72, WORLD lines appear for 4 then 9 with differing corpus_hash values, and every ARM rate is a multiple of 1/12 to within 0.0005. |
| AC3 | satisfied | 1 | 0 | Given any successful deterministic --application run with w worlds, then for every arm the five FAILURES counts sum to 36*w and correct equals the sum over workloads of ARM rate*6*w (rounded); the none arm has correct=0, retrieval=36*w and evidence_words=0; gold-evidence has retrieval=0; every COST line has prompt_tokens=- and completion_tokens=-. |
| AC4 | satisfied | 1 | 0 | Given 'run-retrieval --application --seeds 3,7' with the deterministic reader, then the gold-evidence ARM line reads rule-application=1.000 procedural-execution=1.000 synthetic-language=1.000 simulation=1.000 counter-parametric=1.000 induction=0.000 and its FAILURES line reads 'FAILURES gold-evidence correct=60 retrieval=0 consumption=0 reasoning=0 generalization=12'. |
| AC5 | satisfied | 2 | 0 | Given a successful --application run, then each DIAGNOSIS line's best equals the maximum of the bm25, dense-hash, hybrid, iterative, pack and full-context ARM rates for that workload with best_arm the earliest arm attaining it, gold equals the gold-evidence rate, retrieval_gap equals gold-best and consumption_gap equals 1-gold within 0.001, class follows the consumption-limited / retrieval-limited / solved rule with threshold 0.100, pack_words > 0 and repeat_factor >= 1.000; with the deterministic reader and seed 3, rule-application has repeat_factor=3.000. |
| AC6 | satisfied | 1 | 0 | Given 'run-retrieval --application --seeds 3' with the deterministic reader, then the induction line starts 'DIAGNOSIS induction class=consumption-limited' with gold=0.000 and consumption_gap=1.000, and the CANDIDATE line is exactly 'CANDIDATE induction class=consumption-limited'. |
| AC7 | satisfied | 2 | 0 | Given a successful run with seed 3, then report.json has schema 'ivik.application-report/v1', run 'ap-0001', seeds [3], 288 records with the specified fields, stage null exactly when correct is true, per-arm stage counts and correct counts equal the FAILURES line, per-arm evidence_words sums equal the COST line, prompt_tokens and completion_tokens null, prior_answer non-null and different from expected exactly for counter-parametric records, and intervals[arm][workload] = {low, high} with 0<=low<=rate<=high<=1 (1e-9 tolerance) for the exact rate from records. |
| AC8 | satisfied | 1 | 0 | Given a successful run with seed 3, then the run directory holds questions.json and answer-key.json whose SHA-256 values equal report.json's questions_sha256 and answer_key_sha256; questions.json is a list of 36 objects each with exactly the keys seed, question_id, workload, question; answer-key.json has 36 entries with exactly the keys seed, question_id, expected, gold, prior_answer, gold being a non-empty array of {document, line, text} objects, and expected values equal to those of the matching report records. |
| AC9 | satisfied | 1 | 0 | Given a successful run with seeds 3,7, then in report.json every record of bm25, dense-hash, hybrid, iterative and pack has evidence_words <= 256, every full-context record has evidence_words <= 4096, and every none record has evidence_lines 0 and evidence_words 0. |
| AC10 | satisfied | 1 | 0 | Given 'run-retrieval --application --seeds 3,7' run in two different fresh IVIK_HOMEs, then both stdouts are identical except for the IVIK_HOME prefix of the REPORT path, and the records arrays and the questions.json bytes of the two runs are equal. |
| AC11 | satisfied | 1 | 0 | Given one completed --application run, when a second run is made in the same IVIK_HOME, then it prints run ap-0002 and REPORT .../applied/ap-0002/report.json, and the bytes of ap-0001/report.json are unchanged. |
| AC12 | satisfied | 1 | 0 | In a fresh IVIK_HOME each exits 2 with empty stdout, the exact stderr line and no applied directory: 'run-retrieval --application' -> 'error: choose --seeds or --config with --fresh-worlds'; '--application --seeds 1,1', '--seeds 1,2,3,4,5,6' and '--seeds -1' -> 'error: --seeds must contain 1 to 5 distinct integers in 0..2147483647'; '--application --seeds 1 --size 5' -> 'error: option not allowed with --application: --size'; '--application --seeds 1 --reader gpt' -> 'error: --reader must be deterministic or local'. |
| AC13 | satisfied | 3 | 0 | In a fresh IVIK_HOME, 'run-retrieval --workloads --application --seeds 1' and 'freeze-retrieval --workloads --application' each exit 2 with empty stdout, stderr exactly 'error: choose --workloads or --application', and neither an applied nor a beyond-facts directory is created. |
| AC14 | satisfied | 2 | 0 | Given a fresh IVIK_HOME, 'freeze-retrieval --application' exits 0 and prints one line 'FROZEN <IVIK_HOME>/applied/configs/<d>.json sha256=<d>' where d is the SHA-256 of that file, whose JSON has exactly the keys schema, reader, workloads, arms, budgets, bootstrap, code_fingerprint, with schema 'ivik.application-config/v1', reader 'deterministic', budgets and bootstrap as in interface.usage; running it again prints the identical line; with '--reader local' the config has reader 'local' and a different digest; '--reader x' -> 'error: --reader must be deterministic or local'; '--out x' -> 'error: option not allowed with --application: --out' (exit 2). |
| AC15 | satisfied | 1 | 0 | Given a digest d from 'freeze-retrieval --application', when 'run-retrieval --application --config d --fresh-worlds 2' runs, then it exits 0, the header reads 'protocol=frozen reader=deterministic worlds=2 questions=72', the two WORLD seeds are distinct integers in 6..2147483647, and the run's config.json has input_config_digest equal to d. |
| AC16 | satisfied | 3 | 0 | With --application each exits 2 with empty stdout and the exact stderr line: '--config abc --fresh-worlds 1' -> '--config must be a SHA-256 digest'; an unknown 64-hex digest -> 'application config not found: <digest>'; a frozen file edited after freezing -> 'invalid application config: <digest>'; a copy with a different 64-hex code_fingerprint saved under its own SHA-256 -> 'frozen application inputs changed'; a valid digest with '--fresh-worlds 0' or '11' -> '--fresh-worlds must be between 1 and 10'; '--config d --fresh-worlds 1 --reader local' -> 'option not allowed with --application: --reader' (all prefixed 'error: '). |
| AC17 | satisfied | 1 | 0 | Given IVIK_LOCAL_LLM_URL unset, or http://example.com:8080/v1/chat/completions, or a loopback port with nothing listening, when 'run-retrieval --application --seeds 1 --reader local' runs, then it exits 2 with empty stdout, stderr exactly 'error: local reader unavailable', and no applied directory exists. |
| AC18 | satisfied | 3 | 0 | Given a loopback mock serving /v1/models with the single id 'weaver-test' and answering every chat POST with content '42', model 'weaver-test' and usage prompt_tokens 100 / completion_tokens 2, when 'run-retrieval --application --seeds 3 --reader local' runs, then it exits 0, the header has reader=local, every POST body has model 'weaver-test' and temperature 0, all 288 records (none arm included) have answer '42', prompt_tokens 100 and completion_tokens 2, every COST line has prompt_tokens=3600 completion_tokens=72, and config.json model_identity.served_model is 'weaver-test'. |
| AC19 | satisfied | 2 | 0 | With a loopback mock as in AC18, each exits 2 with empty stdout, stderr 'error: local model identity unverified' and no applied directory: /v1/models lists two ids and IVIK_LOCAL_LLM_MODEL is unset; IVIK_LOCAL_LLM_MODEL names an unlisted id; IVIK_LOCAL_LLM_SHA256 is set but /props model_path names a file with a different SHA-256. When IVIK_LOCAL_LLM_SHA256 matches that file, the run exits 0 and config.json model_identity has that model_sha256 and sha256_verified true. |
| AC20 | satisfied | 1 | 0 | With a loopback mock as in AC18 except that chat replies carry model 'other-model', or omit usage, or return HTTP 500, 'run-retrieval --application --seeds 1 --reader local' exits 2 with empty stdout and stderr exactly 'error: local model identity changed', 'error: local reader token usage missing' or 'error: local reader call failed' respectively, and no report.json exists under $IVIK_HOME/applied. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 2 | 2 | 1644180 | 40547 | $2.08 | 378s |
| implementer | pi | qwen4-35b-a3b | 3 | 3 | 7585660 | 107989 | $0.00 | 2553s |
| test_author | codex |  | 2 | 1 | 638787 | 12798 | $0.00 | 315s |
| verifier | verifier |  | 5 | 5 | 0 | 0 | $0.00 | 912s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_application.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_application_frozen.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_application_local_reader.py
