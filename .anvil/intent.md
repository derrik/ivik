Approved intent service-readiness, revision 1 (approved by Derrik).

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

