# Anvil report: IVIK Experiment 006.4: neural knowledge compilation on a frozen model

**Project:** p191c582 · **Status:** succeeded · **anvil/p191c582:** `50c60655484a`

all tasks verified and final acceptance passed

**Intent:** IVIK — Experiment 006.4: Neural Knowledge Compilation

Investigate whether knowledge can be compiled into reusable neural representations that participate directly in a frozen language model’s inference, providing advantages over conventional text-based knowledge delivery.

Review Experiments 006 through 006.3 and the relevant KBLaM and KV-cache reuse research. Move beyond associative storage and output-logit injection toward intermediate-layer attention or continuous knowledge representations.

Implement a bounded, genuine neural-interface proof of concept on Weaver. Compare it against text prompting, conventional prefix/KV caching, and appropriate symbolic controls using identical acquired knowledge and the same frozen model.

Use the existing application workloads where useful, but strengthen them to test genuine generalization: varying rules, unseen inputs, independent knowledge packs, revisions and conflicting information. Avoid invariant rules and repeated identical questions.

Investigate accuracy, composition, generalization, compilation cost, inference latency, memory consumption, interference and knowledge invalidation.

Keep conventional storage authoritative during this experiment. Treat neural representations as disposable, reproducible compiled artifacts rather than a second source of truth.

Preserve our scientific methodology, historical results and architectural neutrality. Execute real model inference on Weaver outside the implementation sandbox if necessary, without weakening isolation. Mock results are infrastructure tests only.

Keep the investigation bounded. The objective is to determine whether neural knowledge compilation offers a measurable capability or efficiency advantage.

**Extends existing code** from `8bf67eb835ae`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p47bbd65, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p191c582`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Offline compiled-knowledge suite with authoritative store | verified | 3 |
| T2 | Freeze the compiled protocol and run held-out worlds | verified | 1 |
| T3 | Neural worker client, compiled artifact lifecycle, Weaver harness and findings | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given a fresh IVIK_HOME, when 'run-retrieval --compiled --seeds 3' runs, then it exits 0 with empty stderr and stdout has exactly 9 lines: 'COMPILED nc-0001 protocol=development backend=offline worlds=1 questions=36', one line matching 'WORLD 3 questions=36 packs=<p> revisions=<r> corpus_hash=<64 hex> benchmark_hash=<64 hex>' with p >= 12 and r >= 1, ARM/FAILURES/COST lines for none then symbolic (ARM keys in workload order plus overall, three decimals), and last 'REPORT <IVIK_HOME>/compiled/nc-0001/report.json', which exists. |
| AC2 | satisfied | 2 | 0 | Given 'run-retrieval --compiled --seeds 3,7' in a fresh IVIK_HOME, then the header reads worlds=2 questions=72, WORLD lines appear for 3 then 7 with different corpus_hash values, the symbolic lines read 'ARM symbolic rule-application=1.000 procedural-execution=1.000 composition=1.000 revision=1.000 conflict=1.000 induction=1.000 overall=1.000' and 'FAILURES symbolic correct=72 abstained=0 stale=0 interference=0 wrong=0', the none lines have every rate 0.000 and 'FAILURES none correct=0 abstained=72 stale=0 interference=0 wrong=0', and both COST lines end 'compiles=0 invalidated=0 compile_ms=0.000 peak_artifact_bytes=0 prompt_tokens=- completion_tokens=- latency_ms=-'. |
| AC3 | satisfied | 1 | 0 | Given a successful 'run-retrieval --compiled --seeds 3,7', then questions.json is a list of 72 objects with exactly the keys seed, question_id, workload, phase, question; each seed has 6 questions per workload; no two questions of one seed have the same question text; per seed exactly 3 questions have phase 'revised', all of workload revision, and every other question has phase 'initial'. |
| AC4 | satisfied | 1 | 0 | Given a successful 'run-retrieval --compiled --seeds 3,7', then answer-key.json has 72 entries with exactly the keys seed, question_id, expected, gold, delivery, stale_answer, sibling_answer; every delivery lists at least 2 distinct documents and contains every gold document; every composition entry's gold spans at least 2 documents; every conflict entry and every revised-phase entry has a string stale_answer whose normalized form differs from expected; each gold line's text has no LF. |
| AC5 | satisfied | 1 | 0 | Given separate successful runs with seeds 1, 2 and 3, then the sets of gold line texts of the rule-application entries are pairwise disjoint between the three worlds, and so are those of the induction entries. |
| AC6 | satisfied | 1 | 0 | Given a successful 'run-retrieval --compiled --seeds 3', then $IVIK_HOME/compiled/nc-0001/store/3/ holds exactly p files (p from the WORLD line), every gold document of every answer-key entry is one of them, and for every revised-phase entry each gold {document, line, text} equals line <line> (1-based) of the current store file, i.e. the store holds the revised version while symbolic answers those questions correctly. |
| AC7 | satisfied | 1 | 0 | Given a successful run with seed 3, then report.json has schema 'ivik.compiled-report/v1', run 'nc-0001', backend 'offline', seeds [3], arms ['none','symbolic'], model_identity null, artifacts [], comparison null and 72 records with the specified fields; stage is null exactly when correct is true; per-arm stage and correct counts equal the FAILURES lines; prompt_tokens, completion_tokens and latency_ms are null; questions_sha256 and answer_key_sha256 equal the SHA-256 of the two files' bytes; intervals[arm][workload] = {low, high} with 0 <= low <= rate <= high <= 1 (1e-9 tolerance) for the exact rate from records. |
| AC8 | satisfied | 1 | 0 | Given 'run-retrieval --compiled --seeds 3,7' run in two different fresh IVIK_HOMEs, then both stdouts are identical except for the IVIK_HOME prefix of the REPORT path, and the records arrays, the questions.json bytes and the answer-key.json bytes of the two runs are equal. |
| AC9 | satisfied | 1 | 0 | Given one completed --compiled run, when a second run is made in the same IVIK_HOME, then it prints run nc-0002 and 'REPORT .../compiled/nc-0002/report.json', and the bytes of nc-0001/report.json are unchanged. |
| AC10 | satisfied | 2 | 0 | In a fresh IVIK_HOME each exits 2 with empty stdout, the exact stderr line and no compiled directory: 'run-retrieval --compiled' -> 'error: choose --seeds or --config with --fresh-worlds'; '--compiled --seeds 1,1', '--seeds 1,2,3,4,5,6' and '--seeds -1' -> 'error: --seeds must contain 1 to 5 distinct integers in 0..2147483647'; '--compiled --seeds 1 --size 5' -> 'error: option not allowed with --compiled: --size'; '--compiled --seeds 1 --reader local' -> 'error: option not allowed with --compiled: --reader'; '--compiled --seeds 1 --backend gpu' -> 'error: --backend must be offline or weaver'. |
| AC11 | satisfied | 1 | 0 | In a fresh IVIK_HOME, 'run-retrieval --compiled --application --seeds 1' and 'run-retrieval --compiled --workloads --seeds 1' exit 2 with empty stdout and stderr exactly 'error: choose only one of --workloads, --application or --compiled'; 'run-retrieval --seeds 1 --backend weaver' exits 2 with stderr exactly 'error: option requires --compiled: --backend'; none of them creates a compiled, applied or beyond-facts directory. |
| AC12 | satisfied | 2 | 0 | Given a fresh IVIK_HOME, 'freeze-retrieval --compiled' exits 0 and prints one line 'FROZEN <IVIK_HOME>/compiled/configs/<d>.json sha256=<d>' where d is the SHA-256 of that file, whose JSON has exactly the keys schema, backend, workloads, arms, bootstrap, code_fingerprint with schema 'ivik.compiled-config/v1', backend 'offline', arms ['none','symbolic'] and bootstrap {replicates 2000, seed 20261208}; rerunning prints the identical line; with '--backend weaver' the arms are ['none','text','prefix-cache','neural','symbolic'] and the digest differs; '--backend x' -> 'error: --backend must be offline or weaver'; '--out x' -> 'error: option not allowed with --compiled: --out'; '--compiled --workloads' -> 'error: choose only one of --workloads, --application or --compiled' (exit 2, empty stdout). |
| AC13 | satisfied | 1 | 0 | Given a digest d from 'freeze-retrieval --compiled', when 'run-retrieval --compiled --config d --fresh-worlds 2' runs, then it exits 0, the header reads 'protocol=frozen backend=offline worlds=2 questions=72', the two WORLD seeds are distinct integers in 6..2147483647, the symbolic ARM line has overall=1.000, and the run's config.json has input_config_digest equal to d. |
| AC14 | satisfied | 1 | 0 | With --compiled each exits 2 with empty stdout and the exact stderr line (prefixed 'error: '): '--config abc --fresh-worlds 1' -> '--config must be a SHA-256 digest'; an unknown 64-hex digest -> 'compiled config not found: <digest>'; a frozen file edited after freezing -> 'invalid compiled config: <digest>'; a copy with a different 64-hex code_fingerprint saved under its own SHA-256 -> 'frozen compiled inputs changed'; a valid digest with '--fresh-worlds 0' or '11' -> '--fresh-worlds must be between 1 and 10'; '--config d --fresh-worlds 1 --backend weaver' -> 'option not allowed with --compiled: --backend'. |
| AC15 | satisfied | 1 | 0 | Given IVIK_NEURAL_URL unset, or http://example.com:8090, or a loopback port with nothing listening, when 'run-retrieval --compiled --seeds 1 --backend weaver' runs, then it exits 2 with empty stdout, stderr exactly 'error: neural worker unavailable', and no compiled directory exists. |
| AC16 | satisfied | 2 | 0 | With a loopback mock worker whose /v1/identity is {model 'weaver-test', model_sha256 <64 hex>, interface 'ivik.neural-worker/v1', methods ['none','text','prefix-cache','neural']}, each of these makes '--compiled --seeds 1 --backend weaver' exit 2 with empty stdout, stderr 'error: neural worker identity unverified' and no compiled directory: interface 'other/v1'; methods lacking 'neural'; IVIK_NEURAL_SHA256 set to a different digest. With IVIK_NEURAL_SHA256 equal to model_sha256 the run exits 0 and config.json model_identity has model 'weaver-test', that model_sha256 and sha256_verified true. |
| AC17 | satisfied | 1 | 0 | Given the AC16 mock whose compile returns a new artifact id with bytes 1000 and compile_ms 5 and whose generate returns text '42', prompt_tokens 100, completion_tokens 2, latency_ms 10, when '--compiled --seeds 3 --backend weaver' runs, then it exits 0 with 21 stdout lines: header with backend=weaver, the WORLD line, ARM/FAILURES/COST for none, text, prefix-cache, neural, symbolic, two COMPARE lines, VERDICT, REPORT; every generate body has model 'weaver-test', temperature 0 and method equal to its arm; none and neural/prefix-cache bodies have context ''; text bodies have non-empty context and artifacts []; symbolic still has overall=1.000; COST of none, text, prefix-cache and neural shows prompt_tokens=3600 completion_tokens=72 latency_ms=360.000. |
| AC18 | satisfied | 1 | 0 | With the AC17 mock and run, where p and r come from the WORLD line, the prefix-cache and neural COST lines each show compiles=<p+r> invalidated=<r> compile_ms=<5*(p+r)>.000 peak_artifact_bytes=<1000*p>; the mock receives exactly 2*(p+r) compile and 2*(p+r) release calls, each artifact released once; no generate call names an artifact before it was compiled or after it was released; report.json artifacts has 2*(p+r) entries, exactly 2*r with invalidated true; each non-invalidated entry's source_sha256 equals the SHA-256 of its store file at the end of the run. |
| AC19 | satisfied | 2 | 0 | With the AC17 mock and run, the output contains 'COMPARE neural text delta=0.000 low=0.000 high=0.000 prompt_tokens_ratio=1.000 latency_ratio=<(360+5*(p+r))/360 to three decimals>', 'COMPARE neural prefix-cache delta=0.000 low=0.000 high=0.000 prompt_tokens_ratio=1.000 latency_ratio=1.000' and 'VERDICT capability=no efficiency=no'; report.json comparison is non-null and model_identity.model is 'weaver-test'. |
| AC20 | satisfied | 2 | 0 | Given a mock as in AC17 except that for method 'neural' generate returns the expected answer of the matching question (looked up through the run's questions.json and answer-key.json by question text) with latency_ms 1, and 'ABSTAIN' for every other method, when '--compiled --seeds 3 --backend weaver' runs, then the neural ARM line has overall=1.000, the text and prefix-cache FAILURES lines have abstained=36, both COMPARE lines have delta=1.000 low=1.000 high=1.000, and the last two lines are 'VERDICT capability=yes efficiency=yes' and the REPORT line. |
| AC21 | satisfied | 1 | 0 | With a mock as in AC17 except that generate replies carry model 'other-model', or compile returns HTTP 500, or generate replies omit prompt_tokens, '--compiled --seeds 1 --backend weaver' exits 2 with empty stdout and stderr exactly 'error: neural worker identity changed', 'error: neural worker call failed' and 'error: neural worker call failed' respectively, and no report.json exists under $IVIK_HOME/compiled. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 1149015 | 38346 | $1.80 | 355s |
| implementer | pi | qwen4-35b-a3b | 4 | 2 | 14923644 | 202945 | $0.00 | 4847s |
| implementer | claude |  | 1 | 1 | 361165 | 4720 | $0.45 | 199s |
| test_author | codex |  | 1 | 1 | 562148 | 14411 | $0.00 | 335s |
| verifier | verifier |  | 5 | 5 | 0 | 0 | $0.00 | 1020s |

## Issues

- **worker_failed** T1 attempt 1 failed: implement task produced no commit
- **worker_failed** T1 attempt 2 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_compiled.py, tests/unit/test_explorer_audit.py, tests/unit/test_graph_candidates.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_compiled_frozen.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_compiled_worker.py
