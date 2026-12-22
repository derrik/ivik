# Anvil report: IVIK V0: optional MCP adapter

**Project:** p9f3da88 · **Status:** succeeded · **anvil/intent/mcp-adapter/r1:** `fa23f56abd5c`

all tasks verified and final acceptance passed

**Intent:** Approved intent mcp-adapter, revision 1 (approved by Derrik).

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

**Extends existing code** from `06ec922b5898`: its tests that passed then (in ivik_alpha/tests, samples/experiment-007, samples/experiment-008/report, samples/experiment-008/tests, tests/anvil/p191463e, tests/anvil/p191c582, tests/anvil/p3423c59, tests/anvil/p47bbd65, tests/anvil/p49ec5da, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pb23ab45, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Merge it: `git merge anvil/intent/mcp-adapter/r1` (from the branch you want it on, e.g. `main`).

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | MCP stdio protocol core and health tool | verified | 1 |
| T2 | Source, evidence and assessment tools | verified | 1 |
| T3 | Failure mapping, bounds and isolation | verified | 1 |
| T4 | Opt-in deletion, operator documentation and handoff | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given mcp started with no service running, initialize with protocolVersion 2025-11-25 returns that version, capabilities.tools, serverInfo.name 'ivik-v0' and non-empty instructions; 2025-06-18 is returned when requested; an unsupported version such as 1999-01-01 gets 2025-11-25. notifications/initialized gets no reply and ping returns {}. Every stdout line is one JSON-RPC 2.0 message and stderr is empty. |
| AC2 | satisfied | 1 | 0 | Before initialize, ping succeeds, tools/list gives error -32600 and server/discover gives -32601. After initialize, a second initialize gives -32600 and an unknown method gives -32601. An unknown notification gets no reply. The server still answers ping afterwards. |
| AC3 | satisfied | 2 | 0 | After initialize, a line of invalid JSON gives -32700 with id null; a JSON array, and a request whose id is null, each give -32600 with id null; jsonrpc '1.0' gives -32600 with the request's id; tools/call with array arguments or an unknown tool gives -32602 (message 'Unknown tool' for the latter). A following ping on the same process succeeds. |
| AC4 | satisfied | 2 | 0 | When a client writes initialize and several requests with string and integer ids and then closes stdin, mcp answers all of them in order with ids of the same value and type, then exits 0. When idle, SIGTERM makes it exit 0 with empty stderr. |
| AC5 | satisfied | 1 | 0 | IVIK_MCP_ALLOW_DELETE=yes, IVIK_MCP_TIMEOUT=0, IVIK_MCP_TIMEOUT=abc and IVIK_MCP_MAX_RESPONSE=10 each make mcp exit 2 with empty stdout and stderr 'error: invalid <NAME>: <value>'. |
| AC6 | satisfied | 1 | 0 | With a healthy service, ivik_health returns isError false and structuredContent equal to the body of api GET /v1/health/ready. With altered revision bytes it returns isError false with status 'unready' and store 'corrupt'. With no service it returns isError true, code 'unavailable', origin 'adapter', http_status null; when a service is then started, the same mcp process succeeds. |
| AC7 | satisfied | 1 | 0 | With default configuration tools/list returns exactly ivik_health, ivik_source_list, ivik_source_get, ivik_evidence_search, ivik_assess and ivik_source_put, each with a description and the specified properties, required list, additionalProperties false and annotations. The search description contains 'unassessed' and 'does not establish absence'; the assess description contains 'coverage' and 'ivik_evidence_search'. |
| AC8 | satisfied | 1 | 0 | ivik_source_put with expected_revision 0 returns result 'stored', revision 1; new text with expected_revision 1 returns revision 2; repeating that second call unchanged returns 'unchanged', revision 2. Text (non-ASCII and multi-line included), kind, author, observed and effective are then shown by the native API exactly as given. |
| AC9 | satisfied | 1 | 0 | ivik_source_get without options returns the latest revision; revision 1, and as_of between the two observed times, return the old text with its own sha256, observed and author. ivik_source_get and ivik_source_list structuredContent equals the matching native GET body, and content[0].text parses to the same object. |
| AC10 | satisfied | 1 | 0 | ivik_evidence_search structuredContent equals the native POST /v1/evidence body for the same query, limit, budget, as_of and source, including line spans, revision, and a budget small enough to set truncation. A query matching nothing returns isError false, status 'unassessed' and empty hits. |
| AC11 | satisfied | 1 | 0 | ivik_assess structuredContent equals the native POST /v1/assess body for bundles giving supported, conflict, unconfirmed and unknown (complete scope, no records), which are four distinct statuses with isError false and a non-null value only for supported. |
| AC12 | satisfied | 1 | 0 | ivik_assess returns status 'unassessed', isError false, with reason code outside-scope, coverage-incomplete (missing items kept), or coverage-invalid listing the missing-source and stale-revision record ids. When a record on the current revision supersedes the stale one, the result is 'supported' with the stale record still shown as excluded, as in the native API. |
| AC13 | satisfied | 1 | 0 | Native errors keep category and message with origin 'service': get of an unknown id is not_found/404; put with a stale expected_revision and new text is conflict/409 'revision conflict: <id> latest <L>' with mutation_outcome 'not_applied' and adds no revision; an evidence limit of 51 and an assess bundle with an invalid modality are invalid_request/400 with the native message. |
| AC14 | satisfied | 2 | 0 | Tool calls with an extra argument such as socket, token, token_file, path, url or store return isError true, code 'invalid_request', origin 'adapter', message 'unknown argument', and neither change knowledge nor redirect the call. Missing or wrongly typed arguments give the specified message. Ids '../x', 'a/b', 'a?revision=1' and '' give 'invalid source id: <id>'. |
| AC15 | satisfied | 2 | 0 | An absent token file gives code 'credentials' 'cannot read token file'; a token file of mode 0644 gives 'insecure token file'; a well-formed wrong token gives 'unauthorized', origin 'service', http_status 401. A put in each case has mutation_outcome 'not_applied' and stores nothing. After the right token is restored the same process succeeds. |
| AC16 | satisfied | 1 | 0 | With an altered revision file, ivik_source_get and an ivik_assess citing that revision return isError true, code 'corrupt', http_status 500 and message 'source corrupted: <id> revision <n>'. While the store lock is held longer than the service's IVIK_V0_LOCK_TIMEOUT, ivik_source_put returns 'busy', http_status 503, mutation_outcome 'not_applied'. |
| AC17 | satisfied | 2 | 0 | Against a socket peer that reads the request and closes without a complete response, ivik_source_put returns 'outcome_unknown', origin 'adapter', mutation_outcome 'unknown', having opened exactly one connection; ivik_source_list returns 'unavailable' without mutation_outcome. A 500 error with code 'unknown' from the peer is relayed for put with mutation_outcome 'unknown'. |
| AC18 | satisfied | 1 | 0 | With IVIK_MCP_TIMEOUT=1 and the store lock held externally (service lock timeout 30), ivik_source_put returns 'outcome_unknown' within 5 seconds. After the lock is released and the write has finished, repeating the call with identical arguments returns 'unchanged' and the source has exactly one new revision. |
| AC19 | satisfied | 2 | 0 | With IVIK_MCP_TIMEOUT=1, against a peer that never answers, or that keeps sending single bytes slowly, ivik_source_list returns code 'timeout' within 5 seconds, and a following ping succeeds. |
| AC20 | satisfied | 2 | 0 | With IVIK_MCP_MAX_RESPONSE=1024, reading a source of 5000 characters returns isError true, code 'response_too_large' and none of the source text, while a short source is returned whole. A peer answering 200 with a non-JSON body gives 'bad_response' for ivik_source_list and 'outcome_unknown' for ivik_source_put. |
| AC21 | satisfied | 2 | 0 | An input line over 8388608 bytes gives -32600 with id null, and the next request on the same process succeeds. A put whose text exceeds the service's IVIK_V0_MAX_BODY but fits the line limit returns 'too_large', http_status 413, mutation_outcome 'not_applied', and stores nothing. |
| AC22 | satisfied | 2 | 0 | Across successful calls and each kind of failure, mcp's stderr stays empty, no stdout byte is outside a JSON-RPC message, and no output contains the token or the socket, token file or store path. With IVIK_V0_STORE naming an absent directory in mcp's own environment, all tools work, that directory is not created, and mcp creates no files and has no listening socket. |
| AC23 | satisfied | 1 | 0 | After a source exists, calling ivik_health, ivik_source_list, ivik_source_get, ivik_evidence_search and ivik_assess, including failing calls, leaves the store's ledger.jsonl and sources/ files byte-identical. |
| AC24 | satisfied | 1 | 0 | With IVIK_MCP_ALLOW_DELETE unset, empty or 0, ivik_source_delete is not listed, and calling it gives error -32602 'Unknown tool' with the source still readable. With 1 it is listed as a seventh tool with readOnlyHint false, destructiveHint true and idempotentHint true. |
| AC25 | satisfied | 1 | 0 | With IVIK_MCP_ALLOW_DELETE=1, ivik_source_delete returns result 'deleted' with the revision count; repeating it returns 'already_deleted'; an unknown id gives not_found. Afterwards ivik_source_get and ivik_source_put on that id return 'deleted' with http_status 410, evidence has no hit from it, and ivik_source_list shows status 'deleted'. |
| AC26 | satisfied | 2 | 0 | With IVIK_MCP_ALLOW_DELETE=1, ivik_source_delete against a peer that closes without a response returns 'outcome_unknown' with mutation_outcome 'unknown' after one connection. A native 500 'incomplete' response to delete is relayed with code 'incomplete' and mutation_outcome 'unknown'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 713582 | 21550 | $1.44 | 230s |
| implementer | agy | gemini-4-neon-medium | 4 | 4 | 7165482 | 128799 | $0.00 | 1813s |
| test_author | codex |  | 1 | 1 | 874988 | 12205 | $0.00 | 352s |
| verifier | verifier |  | 6 | 6 | 0 | 0 | $0.00 | 2216s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_v0_mcp_protocol.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_v0_mcp_tools.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_v0_mcp_failures.py
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_v0_mcp_delete.py, tests/unit/test_v0_mcp_interop.py
