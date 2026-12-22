# Anvil report: IVIK V0: independently deployable local knowledge service

**Project:** p3423c59 · **Status:** succeeded · **anvil/intent/service-readiness/r1:** `9210e2a313f3`

all tasks verified and final acceptance passed

**Intent:** Approved intent service-readiness, revision 1 (approved by Derrik).

Specification (intents/service-readiness.md):

---
id: service-readiness
title: IVIK V0 — Independently deployable knowledge service
depends_on: assessment-coverage
---
# IVIK V0 — Independently deployable knowledge service

## Goal

Turn the corrected IVIK V0 CLI knowledge engine into a dependable, long-running, independently deployable local service suitable for multiple intelligent consumers. Make the existing source, evidence and scoped assessment functionality accessible through a stable machine-readable interface while preserving its semantics, provenance, durability and privacy.

This is an engineering increment, not a new research experiment. The next increment after this can integrate Lisa as the first customer.

Authoritative inputs:
- Corrected foundation: https://github.com/derrik/ivik/commit/4c4a89865b17b7db94f1dfa5c3c2df202d50ea93
- Approved assessment correction: https://github.com/derrik/ivik/blob/main/intents/assessment-coverage.md
- Assessment contract: docs/v0-assessment.md
- Research guidance: https://github.com/derrik/ivik/blob/9b4bb76dbd6e09f077fb82b933a8b1a42bbe3572/docs/research/revised/IVIK-V0-RECOMMENDATION.md

## Constraints

- Keep IVIK independent of Workbench, Anvil and model providers. Foundational operations require no LLM, GPU, external database service or internet access. Remain compatible with Anvil's Python standard-library, isolated verification environment.
- Expose a documented, versioned, machine-readable local service interface covering ingestion, revision, listing, historical reads, deletion, integrity/health, bounded evidence retrieval and explicit scoped assessment. Prefer a simple local JSON API; justify transport and storage choices. Share the core implementation with the existing CLI; no second knowledge store or duplicated assessment logic. Preserve unrelated CLI behavior and the corrected coverage contract.
- Authoritative sources and metadata remain durable and recoverable; derived indexes remain disposable and rebuildable. Do not assume a storage layout is superior without evidence. If changing the existing V0 format, provide explicit, tested, reversible or non-destructive migration of V0 test stores and explain compatibility; never silently reinterpret or discard stored records.
- Define a clear transaction and concurrency contract for simultaneous clients, including access through the CLI. Prevent lost updates, duplicate revision IDs, stale or inconsistent snapshots, and index resurrection after deletion. Coordinate all access to a shared store or reject unsupported access safely. Define the ordering of concurrent reads, writes and deletes; a read begun after committed deletion must not return deleted evidence. Do not promise recall of data already delivered to a consumer or forensic erasure.
- Mutations and retries must have documented idempotency semantics. Interrupted ingestion or deletion must recover to a coherent state, with failed cleanup detectable and retryable. Do not acknowledge durable success before the required persistence/cleanup boundary. Clearly distinguish unavailable, corrupt, incomplete, unauthorized, invalid and genuinely unknown outcomes.
- Secure by default: bind only to a local protected endpoint (Unix-domain socket or loopback with authentication), restrict store/config/credential permissions, protect all knowledge operations, validate request schemas and bounds, and prevent client-controlled filesystem traversal or arbitrary host file reads. Never expose private source text or credentials through health checks, logs, metrics or traces. No public network exposure.
- Provide explicit configuration, isolated data/runtime paths, graceful shutdown, bounded concurrency and resource usage, readiness/liveness semantics, restart recovery, and a documented Linux user-service deployment path suitable for Weaver (including a systemd unit or template, installation, upgrade, stop/start, backup, restore and rollback instructions). No destructive defaults or automatic deployment during the build.
- Provide structured operational logs and useful bounded-cardinality metrics, including request outcomes and latency, ingestion/index/recovery costs, store health, errors, and queue/load where applicable. Make telemetry compatible with Weaver's existing OpenTelemetry/Prometheus/Grafana/Loki environment through a documented, optional export or collection path. Do not require a collector for core functionality. Never include source content, raw queries, assessment values or secrets in general telemetry.
- Measure rather than assume performance. Provide a reproducible synthetic workload and report cold/warm retrieval and assessment latency, ingestion/update/deletion cost, throughput, storage and index rebuild cost, including concurrent clients at representative scales. State hardware, corpus size, workload, percentiles and limitations. Avoid unvalidated fixed latency promises or mandatory reranking; leave optional retrieval enhancements separate.
- Keep the completed research archive, running IVIK Alpha service, Alpha personal knowledge store, and existing consumers untouched. Use a distinct V0 configuration, data path and endpoint; do not reuse Alpha credentials or port. No Lisa integration, personal memory migration, automatic claim extraction, neural memory, or new experimental mechanisms in this intent.
- Address the PR #2 verification caveat: report actual baseline and final test outcomes, including pre-existing errors, skipped tests and unavailable dependencies; do not label baseline exceptions as all tests passed. Preserve and independently verify unrelated regression requirements.

## Acceptance criteria

- From a clean checkout on a supported Linux host, an operator can start the service with a fresh isolated store, use the documented machine-readable interface, stop and restart it, and recover committed data. Supply install/configuration examples and a documented health/readiness check; no real Alpha or personal data is needed.
- API and CLI agree on source revision IDs, provenance, historical visibility, deletion, evidence scope/budget/truncation and assessment outcomes for equivalent operations. Return structured results/errors without parsing human-readable CLI output. Exercise the corrected missing-source, stale/replacement coverage, conflict, supersession and corruption cases through the service interface. Free-text search remains unassessed.
- Concurrent mutation/read tests exercise competing writes, idempotent retries, snapshot consistency, shared CLI/service access and deletion/index invalidation. No acknowledged write is lost and no completed delete is returned by subsequent reads. Document any restrictions enforced rather than supported.
- Fault-injection and restart tests cover persistence and deletion interruption, corrupt authoritative bytes, incomplete cleanup, disposable index loss and rebuilding. Service reports unhealthy or explicit errors where appropriate and can recover safely; backup/restore and recovery procedures are tested against synthetic stores.
- Unauthorized and malformed requests, path traversal attempts, over-limit requests and inappropriate host-file references cannot access or mutate knowledge or host files. Service is local-only by default; secrets and private contents are excluded from diagnostic output. Bounded resource behavior and graceful shutdown are exercised.
- Operational instrumentation produces useful, testable outcome, duration and health observations without private content; an absent telemetry backend does not break knowledge operations. Include deployment/collector configuration guidance using the existing observability stack.
- Provide a reproducible benchmark harness, run it in the available environment and report measured results with caveats; include instructions to repeat on Weaver before first trusted deployment. Establish measured bottlenecks, not invented SLOs.
- Independent acceptance tests demonstrate the new behavior; final verification includes the existing regression gates with honest accounting of skips and pre-existing failures. Document the public contract, design decisions, remaining operational limits and a safe operator deployment checklist.

## Success

A standalone IVIK V0 service that can be installed and operated on Weaver independently of Alpha and Lisa, with reliable machine-readable access, explicit consistency and durability guarantees, secure local defaults, observable behavior and reproducible performance measurements. Deliver a reviewed deployment-ready candidate, not an automatic production cutover. Let Anvil choose the simplest architecture and task decomposition that satisfy these requirements.

**Extends existing code** from `e1c0ff439ebb`: its tests that passed then (in ivik_alpha/tests, samples/experiment-007, samples/experiment-008/report, samples/experiment-008/tests, tests/anvil/p191463e, tests/anvil/p191c582, tests/anvil/p47bbd65, tests/anvil/p49ec5da, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pb23ab45, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Merge it: `git merge anvil/intent/service-readiness/r1` (from the branch you want it on, e.g. `main`).

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Store-wide locking and private permissions | verified | 1 |
| T2 | JSON API service and api client | verified | 7 |
| T3 | Health, recovery, limits, logs and metrics | verified | 1 |
| T4 | Backup and restore commands | verified | 1 |
| T5 | Benchmark, systemd unit and operator documentation | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 2 | 0 | While another process holds an exclusive flock on the store directory and IVIK_V0_LOCK_TIMEOUT=0.3, source put, show, list, delete, check, evidence and an in-scope assess each exit 2 with 'error: store busy: <store>' and change nothing; after release they succeed. IVIK_V0_LOCK_TIMEOUT=abc gives 'error: invalid IVIK_V0_LOCK_TIMEOUT: abc'. |
| AC2 | satisfied | 1 | 0 | With IVIK_V0_LOCK_TIMEOUT=30, a source put started while the store directory lock is held stays running, and after release exits 0 with the usual STORED line. Concurrent puts of distinct texts to one id all succeed with distinct consecutive revision numbers and source check reports status=ok. |
| AC3 | satisfied | 1 | 0 | After source put into a store that did not exist, even with umask 022, the store, sources/ and sources/<id>/ have mode 0700 and ledger.jsonl and revision files mode 0600. |
| AC4 | satisfied | 2 | 0 | serve with a fresh store prints 'SERVING socket=<path>', creates socket and token file with mode 0600; api GET /v1/health/live prints {"status":"live"} and exits 0; SIGTERM makes serve exit 0 and remove the socket; api then exits 2 with 'error: service unavailable: <socket>'. |
| AC5 | satisfied | 1 | 0 | api PUT/GET/list agree with the CLI: a source put by API is shown by 'source show' with the same revision, sha256, bytes and provenance, and one put by CLI is returned by GET /v1/sources/{id} and /v1/sources, including ?revision= and ?as_of= historical reads. |
| AC6 | satisfied | 1 | 0 | Data committed through the API is returned after serve is stopped and started again with the same store and token. Starting a second serve on a live socket exits 2 with 'error: socket already in use: <path>' and the first keeps working; a socket left by a killed server is replaced. |
| AC7 | satisfied | 2 | 0 | Repeating a PUT returns 200 'unchanged' with the same revision, also when it carried expected_revision. A PUT with a stale expected_revision and different text returns 409 conflict 'revision conflict: <id> latest <L>' and adds no revision. Of concurrent PUTs with expected_revision 0 and distinct texts exactly one stores. |
| AC8 | satisfied | 1 | 0 | DELETE returns 'deleted'; a repeat returns 200 'already_deleted'; an unknown id returns 404. Afterwards GET returns 410, PUT returns 410, and POST /v1/evidence and CLI evidence return no hit from that source, including under concurrent evidence requests. |
| AC9 | satisfied | 1 | 0 | api against a socket that accepts a request and closes without a complete response exits 3 with stderr 'error: outcome unknown: <socket>'. |
| AC10 | satisfied | 1 | 0 | POST /v1/evidence returns the same sources, segments, matched, chars, budget, truncated, hit order, line ranges, scores and lines as CLI evidence for the same query, limit, budget, as_of and source, including limit and budget truncation. |
| AC11 | satisfied | 1 | 0 | POST /v1/assess returns the same status, value and per-record decisions as CLI assess for supported, conflict, unconfirmed, unknown, outside-scope, coverage-incomplete, missing-source, stale-revision, replacement-coverage and superseded cases; free-text evidence always has status 'unassessed'. |
| AC12 | satisfied | 1 | 0 | With an altered revision file, POST /v1/assess, GET of that source and evidence return 500 code corrupt 'source corrupted: <id> revision <n>', matching the CLI error; invalid supersession gives 400 with the CLI's 'invalid records: ...' message. |
| AC13 | satisfied | 2 | 0 | A request without or with a wrong token gets 401 {"error":{"code":"unauthorized",...}} on every route, mutates nothing and reveals no content. serve exits 2 with 'error: insecure token file: <path>' when the token file is group/other readable. |
| AC14 | satisfied | 1 | 0 | Ids such as '..', '%2e%2e' or 'a%2fb', unknown fields such as 'file', 'path' or 'records', wrong types, and bad JSON are rejected with 400 (or 404 for unmatched routes), and nothing is created outside or inside the store. A body over IVIK_V0_MAX_BODY gets 413 too_large and stores nothing. |
| AC15 | satisfied | 1 | 0 | With IVIK_V0_MAX_CONCURRENCY=1 and the store lock held externally, a second knowledge request gets 503 overloaded while health/live still answers; with a short IVIK_V0_LOCK_TIMEOUT a blocked request gets 503 busy. After release requests succeed. |
| AC16 | satisfied | 1 | 0 | SIGTERM sent while a PUT is waiting on the store lock: after the lock is released the client receives its 201, serve exits 0, and the revision is present. |
| AC17 | satisfied | 2 | 0 | ready returns 200 store 'ok' for a healthy store; 503 'corrupt' for altered revision bytes or an unparsable ledger (serve still starts; mutations on an unparsable ledger return 500 corrupt); 503 'incomplete' while a deletion's cleanup cannot finish; 200 'orphans' when only an orphan file exists. GET /v1/check lists the matching entries. |
| AC18 | satisfied | 1 | 0 | A store left with a delete_pending ledger event, source files, index and a '.tmp-' file is cleaned at serve start: source check then reports status=ok and the source stays deleted. Removing index/ while stopped or running leaves evidence results unchanged (rebuilt). |
| AC19 | satisfied | 1 | 0 | When deletion cleanup fails (e.g. the source directory is not writable, non-root), DELETE returns 500 incomplete, the source already reads as 410, and after the fault is removed a repeated DELETE returns 'deleted'. |
| AC20 | satisfied | 1 | 0 | Each request produces one JSON log line on serve's stderr with route label, status, outcome and duration_ms; after ingest, query, assess and errors, no stderr line contains the source text, query, assessed value, source id or token. |
| AC21 | satisfied | 2 | 0 | GET /v1/metrics shows ivik_v0_requests_total per route and outcome, the duration histogram, ivik_v0_store_healthy (0 after corruption and a ready call), recovery and index build metrics, with no source ids or content. IVIK_V0_METRICS_FILE receives the same; an unwritable path does not affect requests. |
| AC22 | satisfied | 2 | 0 | backup then restore into an absent store reproduces source list, show of every active revision and check status=ok, with BACKUP/RESTORE lines and matching counts; deleted sources stay deleted and no deleted text, index or token is in the backup. |
| AC23 | satisfied | 2 | 0 | backup of a corrupt store or into a non-empty or in-store directory, and restore into a non-empty store or from a missing or tampered backup, exit 2 with the specified messages and leave existing data unchanged. |
| AC24 | satisfied | 2 | 0 | bench --out FILE --sources 5 --clients 2 --requests 10 prints the BENCH line and writes JSON with every specified key, errors 0, leaving the configured store, socket and token untouched; --clients 0 exits 2 with 'error: invalid --clients'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| arbiter | codex |  | 1 | 1 | 45423 | 335 | $0.00 | 28s |
| architect | claude |  | 2 | 2 | 972019 | 27103 | $1.18 | 227s |
| implementer | agy | gemini-4-neon-medium | 7 | 7 | 17899020 | 366721 | $0.00 | 4181s |
| implementer | claude |  | 2 | 2 | 2199846 | 104403 | $4.68 | 1251s |
| implementer | codex |  | 1 | 1 | 1946119 | 10338 | $0.00 | 383s |
| test_author | codex |  | 3 | 3 | 1108208 | 15819 | $0.00 | 458s |
| verifier | verifier |  | 16 | 16 | 0 | 0 | $0.00 | 5180s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_v0_lock.py
- **verification_failed** T2 attempt 1 failed verification: 9 acceptance criteria not satisfied
- **verification_failed** T2 attempt 2 failed verification: 9 acceptance criteria not satisfied
- **verification_failed** T2 attempt 3 failed verification: 8 acceptance criteria not satisfied
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_v0_backup.py
- **verification_failed** T2 attempt 5 failed verification: 1 acceptance criteria not satisfied
- **verification_failed** T2 attempt 6 failed verification: 2 acceptance criteria not satisfied
- **verification_failed** T2 attempt 7 failed verification: 1 acceptance criteria not satisfied
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_v0_service.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_v0_service.py, tests/unit/test_v0_service_ops.py
- **budget_exceeded** T5 21571364 tokens exceed the budget 20000000
- **existing_tests_changed** T5 T5 changed existing tests: tests/unit/test_v0_bench.py

## Human decisions

- Task T2 failed: 3 attempts without passing verification; last: attempt 3 failed verification: 8 acceptance criteria not satisfied → **revise**
- Budget exceeded before the next paid attempt (T5, implementer #1): 21571364 tokens exceed the budget 20000000 → **raise**
