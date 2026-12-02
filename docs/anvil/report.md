# Anvil report: IVIK research laboratory CLI

**Project:** p67bdf7d · **Status:** succeeded · **anvil/p67bdf7d:** `0db3dff6c4f1`

all tasks verified and final acceptance passed

**Intent:** Create the initial research infrastructure for IVIK (Independent Versioned Information and Knowledge), a standalone, architecture-agnostic, local-first knowledge engine intended to serve frontier language models and other intelligent systems. The ultimate knowledge architecture must be selected through reproducible experimental evidence, not predetermined technological preferences. This milestone is exclusively about building a working experimental laboratory, not the production knowledge engine.

Implement a modular Python project containing a seeded deterministic fictional science-fiction universe generator, a natural-language document renderer, a benchmark question generator, an interchangeable knowledge-system adapter interface, an experiment runner, an independent evaluator, and a persistent experiment results registry.

The fictional universe must contain internally consistent star systems, planets, settlements, characters, factions, relationships, and historical events. Generate canonical structured ground truth independently of the natural-language corpus. Support multiple world seeds, configurable world sizes, and chronological knowledge mutations. Use deterministic document templates initially, with an extensible renderer interface for future LLM-generated prose.

Generate benchmark scenarios covering direct factual recall, paraphrased questions, reverse relationships, multi-hop relationships, knowledge correction, and questions whose answers are not available in the supplied corpus. Distinguish objectively true information from information available to the candidate at a given point in time.

Implement initial candidates using Markdown with ripgrep and SQLite full-text search, plus a no-knowledge control. Provide a common optional frontier-LLM adapter for end-to-end evaluation, without requiring external API access for deterministic unit and integration tests. Include an oracle candidate strictly for validating the evaluation infrastructure, excluded from competitive results.

Candidates must receive only the permitted natural-language corpus, queries, and public experiment configuration. Canonical world state, expected answers, held-out seeds, and evaluation logic must remain isolated from candidate execution. Do not allow candidates to generate or modify their own correctness scores.

Record dataset hashes, seeds, configurations, code revisions, candidate versions, model identifiers, raw answers, accuracy by scenario category, ingestion time, query latency, storage usage, token consumption where applicable, and execution failures. Support repeatable experiments from a single CLI command and machine-readable result exports.

Prioritize simple implementations, explicit contracts, deterministic tests, modularity, reproducibility, and documentation. Establish strict dependency boundaries between world generation, benchmarking, candidate implementations, and evaluation. IVIK must have no dependencies on Workbench or its conventions.

Deliver a complete working vertical slice, including a documented research charter, architecture decisions, CLI usage, automated tests, sample generated corpus, sample benchmark, and an actual successfully executed experiment comparing the initial baselines. Do not fabricate experimental results. Do not implement neural memory, fine-tuning, vector retrieval, or production serving in this milestone. Make reasonable provisional engineering decisions and document them for subsequent human review.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Merge it: `git merge anvil/p67bdf7d` (from the branch you want it on, e.g. `main`).

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | World generator and corpus renderer | verified | 3 |
| T2 | Benchmark generator | verified | 3 |
| T3 | Candidates, evaluator, experiment runner, registry | verified | 3 |
| T4 | Exports, docs, tests, samples | verified | 2 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given generate-world --seed 7 --size 4 --mutations 3 --out D, then exit 0, stdout 'WORLD <hash>' matching sha256 of D/world.json, and world.json has 4 systems, 8 planets, 8 settlements, 16 characters, 2 factions, 3 events with strictly increasing years. |
| AC2 | satisfied | 1 | 0 | Given a generated world, every referenced id (planet.system, settlement.planet, controlled_by, residence, character.faction, faction.leader, event references) resolves, each faction leader is a member of its faction, and all names are unique. |
| AC3 | satisfied | 3 | 0 | Given the same args run twice, world.json is byte-identical; with --seed 8 instead of 7 it differs; omitting --seed, --size 1 or --size 101 exits 2 with 'error:' on stderr and empty stdout. |
| AC4 | satisfied | 1 | 0 | Given a world, render-corpus exits 0 printing 'CORPUS <n> <hash>' where n equals the files in OUT (systems+planets+settlements+characters+factions+events), each file starts with '# ' title and a 'Year: <int>' line, and rendering twice yields the same hash. |
| AC5 | satisfied | 2 | 0 | Given the corpus, no file named world.json or answers.json exists, no entity id string (e.g. file stem) appears in file text, and every character and faction name from world.json appears in the corpus; --renderer bogus or a missing world dir exits 2 with 'error:'. |
| AC6 | satisfied | 2 | 0 | Given generate-benchmark --per-category 3, questions.json has 18 entries with exactly 3 per each of the six categories, keys exactly id,category,question,as_of, and contains no 'expected' or 'answer' key; answers.json has matching ids with keys id,category,expected,true_answer,available. |
| AC7 | satisfied | 1 | 0 | Given answers.json, every non-unanswerable entry has available=true and its expected string occurs in the rendered corpus; every unanswerable entry has available=false, expected 'unknown', and true_answer not equal to 'unknown'; benchmark generation is deterministic across repeats. |
| AC8 | satisfied | 1 | 0 | Given correction questions, expected differs from the pre-mutation value and equals the value after the mutation event whose year <= as_of, and true_answer is the final-world value. |
| AC9 | satisfied | 1 | 0 | list-candidates prints exactly five lines: 'none control', 'grep baseline', 'sqlite-fts baseline', 'llm optional', 'oracle validation'. |
| AC10 | satisfied | 1 | 0 | Given run-experiment --seed 1 with IVIK_HOME=T, the run dir contains corpus/, public/questions.json, private/world.json, private/answers.json and result.json; public/ and corpus/ contain no expected answers file or world.json. |
| AC11 | satisfied | 1 | 0 | Given run-experiment --seed 1 --include-oracle, oracle has accuracy 1.0, competitive false, and is absent from ranking; none has accuracy equal to the unanswerable share (0.167 with defaults) and storage_bytes 0. |
| AC12 | satisfied | 1 | 0 | Given default run-experiment --seed 1, grep and sqlite-fts report status ok, accuracy strictly greater than none's, and sqlite-fts storage_bytes > 0; stdout has lines 'RUN run-0001', one 'CANDIDATE <name> accuracy=<0.000> failures=<n>' per candidate in order, and 'RESULT <path>' of an existing file. |
| AC13 | satisfied | 1 | 0 | Given two identical runs with seed 1, hashes and per-question correctness are identical across runs, run ids are run-0001 and run-0002, and registry.jsonl in IVIK_HOME has two lines equal to the respective result.json contents. |
| AC14 | satisfied | 1 | 0 | result.json contains all listed fields: hashes (world, corpus, benchmark), seed, size, config values, code_revision, python_version, per-candidate version, model, accuracy_by_category with six keys, ingestion_seconds, avg_query_latency_ms, storage_bytes, tokens, failures and raw answers with one entry per question. |
| AC15 | satisfied | 3 | 0 | Given --candidates llm without IVIK_LLM_API_KEY, run exits 0 with 'CANDIDATE llm skipped: <reason>', status 'skipped', no network access attempted; 'oracle' in --candidates exits 2 with 'error: oracle requires --include-oracle'; '--candidates bogus' exits 2 with 'error: unknown candidate: bogus'. |
| AC16 | satisfied | 2 | 0 | Given two runs, list-runs prints two lines like 'run-0001 seed=1 size=5 candidates=none,grep,sqlite-fts'; with an empty IVIK_HOME it prints nothing and exits 0. |
| AC17 | satisfied | 3 | 0 | export-results --format json prints a JSON array of the run records; --run run-0001 prints only that run; --format csv prints the exact header and one row per non-skipped candidate per run; --out FILE writes the file and leaves stdout empty; unknown run id exits 2 with 'error: unknown run: X'. |
| AC18 | satisfied | 1 | 0 | Under the repo, ivik/ packages for world, render, benchmark, candidates and evaluation exist as modules; candidates modules import none of the world, benchmark, evaluation or validation packages; no source file mentions 'workbench' (case-insensitive); only stdlib imports. |
| AC19 | satisfied | 2 | 0 | The repo contains docs/CHARTER.md, docs/decisions/ with at least three ADR .md files, README.md with CLI usage, a tests/ directory runnable via 'python3 -m unittest discover tests' with exit 0 and no network, samples/ with a generated corpus, benchmark questions, and a result.json from a real executed run comparing none, grep and sqlite-fts whose hashes match a regeneration with the documented seed. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 536271 | 21839 | $0.45 | 161s |
| implementer | claude |  | 3 | 3 | 1361458 | 46501 | $1.67 | 392s |
| implementer | pi | qwen3-coder-next | 8 | 4 | 26515911 | 195651 | $0.00 | 7671s |
| test_author | codex |  | 1 | 1 | 233972 | 11267 | $0.00 | 246s |
| verifier | verifier |  | 9 | 9 | 0 | 0 | $0.00 | 185s |

## Issues

- **worker_failed** T1 attempt 1 timed_out: agent exceeded 1200s; sandbox stopped
- **verification_failed** T1 attempt 2 failed verification: 1 acceptance criteria not satisfied
- **worker_failed** T2 attempt 1 timed_out: agent exceeded 1200s; sandbox stopped
- **verification_failed** T2 attempt 2 failed verification: 1 acceptance criteria not satisfied
- **worker_failed** T3 attempt 1 timed_out: agent exceeded 1200s; sandbox stopped
- **worker_failed** T3 attempt 2 timed_out: agent exceeded 1200s; sandbox stopped
- **budget_exceeded** T3 20836082 tokens exceed the budget 20000000
- **verification_failed** T4 attempt 1 failed verification: 1 acceptance criteria not satisfied

## Human decisions

- Budget exceeded before the next paid attempt (T3, implementer #3): 20836082 tokens exceed the budget 20000000 → **raise**
