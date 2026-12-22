Approved intent mcp-adapter, revision 1 (approved by Derrik).

Specification (intents/mcp-adapter.md):

---
id: mcp-adapter
title: IVIK V0 — Optional MCP adapter
depends_on: service-readiness
---
# IVIK V0 — Optional MCP adapter

## Goal

Make the independently deployed IVIK V0 knowledge service available to MCP-capable assistants through a small, optional adapter maintained in IVIK's own repository. Lisa/Workbench will be the first intended consumer, but the adapter must be usable by any compatible MCP client. IVIK owns the tool definitions and epistemic contract; clients should not need to reinterpret its native API.

This increment is solely the adapter and its tests/documentation. The knowledge engine and native service remain independently usable without MCP. Installing and configuring the adapter on Weaver and integrating/evaluating Lisa are later operational and client-side work, not part of this intent.

Authoritative inputs:
- Reviewed service baseline: https://github.com/derrik/ivik/commit/ef090698dd42cf3fd0cdbe8e8c79de7a7767be1e
- Native service API and operator guide: docs/v0-service.md
- Assessment contract: docs/v0-assessment.md
- Prior intents: intents/service-readiness.md and intents/assessment-coverage.md
- Deployment context: https://github.com/derrik/project-index/blob/main/intents/ivik-deployment.md (V0 is reported running on Weaver; final operational checks remain separate).

## Constraints

- Keep the adapter a separately runnable, opt-in component of IVIK. Prefer local MCP stdio transport for client-launched use; no new network listener, automatic service installation, model calls, Workbench dependency or modification of Lisa's tools/personas. Justify the simplest compatible implementation, verify the relevant MCP protocol/SDK version, and keep any adapter dependencies isolated and reproducibly installable. The existing standard-library V0 runtime and CLI must continue to work without them.
- Use the authenticated, versioned native HTTP/JSON API over its Unix-domain socket as the only knowledge access path. Do not read or modify the store directly, duplicate the retrieval/assessment engine, launch the service implicitly, or bypass authentication. Resolve endpoint and credential configuration locally; no tool parameter for host paths, tokens, arbitrary HTTP routes or shell commands.
- Provide a small, well-described, namespaced MCP tool surface for source ingestion/revision, listing and historical reads, free-text evidence retrieval and explicit structured assessment; provide service health/availability and a carefully separated deletion capability. Map existing inputs and bounded limits faithfully. Prefer clear read-only versus mutation semantics, with deletion disabled by default or explicitly enabled through local configuration. Document client authorization/confirmation responsibilities; MCP annotations alone are not enforcement. Do not invent an agent permission framework or give the adapter wider access than the native service.
- Preserve exact revision identity, provenance, line spans, temporal scope, budget/truncation and structured results. Evidence retrieval is unassessed; a search miss does not establish absence. Assessment requires a caller-supplied structured bundle and explicit scope; do not extract claims, fabricate complete coverage, turn missing evidence into unknown, or produce a confident natural-language answer. Preserve supported, conflict, unconfirmed, unknown and unassessed as distinct outcomes, and the corrected missing/stale/replacement coverage rules. Tool descriptions should guide a model toward retrieval when structured coverage cannot be justified.
- Preserve native errors and mutation outcomes, including invalid input, unauthorized, conflict, deleted, corrupt, incomplete, busy, unavailable and uncertain commit outcomes. Never silently retry an ambiguous mutation with changed arguments or imply a failed commit did not happen; retain expected_revision and idempotent retry semantics. Bound request size, response size and call duration without silently truncating evidence or misrepresenting results. Use structured tool errors/results compatible with the selected MCP version.
- Keep credentials and private knowledge out of logs, diagnostics, telemetry and protocol stdout except intended MCP result content. Use the existing same-user trust boundary and protected token file; do not log auth headers, raw queries, source content or assessment values. Keep stdout reserved for the MCP transport.
- Validate against a temporary real V0 service with its own store/socket/token, plus isolated fixtures as appropriate. Do not access the live Weaver service, Alpha, personal knowledge, or automatically deploy anything. No retrieval optimization, API redesign, research experiments, Alpha migration, generic tool-discovery system or Lisa integration.

## Acceptance criteria

- From a clean checkout, an operator can install or launch the optional adapter using documented configuration, with the core CLI/service still usable independently. A conforming MCP client can initialize, discover the documented tools and call them over the chosen transport; verify actual protocol interoperability, not only direct Python function calls.
- Integration tests exercise the adapter against an isolated running V0 service: create and revise a source with expected_revision, read both historical and current versions, list sources, retrieve bounded evidence with provenance, and perform explicit structured assessments. Compare the structured outcomes to equivalent native API calls. Confirm missing/stale coverage stays unassessed, valid replacement coverage is recognized, and conflict and complete-scope unknown remain distinct. No-match evidence stays unassessed.
- Test malformed/oversized input, missing or invalid credentials, unavailable service, corrupt source, conflict and ambiguous mutation failures. Preserve meaningful error categories without exposing local secrets or host paths. Demonstrate that credentials and endpoint configuration cannot be supplied or overridden by a tool caller.
- Exercise configured deletion policy, including default denial/absence, explicit opt-in and deletion/idempotent retry through the native API. Ensure read-only operations never mutate knowledge. Confirm no arbitrary filesystem access or new listener.
- Test protocol lifecycle, clean termination, concurrent or repeated calls where supported, bounded timeouts and response handling. Report limitations honestly. Include a client configuration example independent of Workbench and a brief handoff describing how a later Workbench intent can register the adapter with Lisa.
- Independently authored acceptance tests and existing regression gates must pass where runnable. Report actual verification, baseline errors, unavailable dependencies and skipped tests; do not claim hidden acceptance reruns that did not occur.

## Success

A reviewed, tested optional MCP adapter that exposes the existing IVIK V0 service contract faithfully, safely and without coupling IVIK to a particular assistant. The next step is an explicit Workbench integration and evaluation, not an automatic rollout. Leave architecture and task decomposition to Anvil.

