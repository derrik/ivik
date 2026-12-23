Approved intent mcp-write-safety, revision 1 (approved by Derrik).

Specification (intents/mcp-write-safety.md):

---
id: mcp-write-safety
title: IVIK V0 — MCP write safety and retry contract correction
depends_on: mcp-adapter
---
# IVIK V0 — MCP write safety and retry contract correction

## Goal

Correct the MCP adapter's write contract before autonomous assistants use it. PR #4 delivered the optional adapter and hardened credential loading, but its approved implementation specification required an unconditional idempotency annotation and retry message while allowing source PUT without a revision precondition. An intervening writer can make a blind replay without that precondition append stale knowledge. Documentation alone does not eliminate this risk.

This corrective intent supersedes conflicting MCP PUT schema, annotation and retry requirements from the previous mcp-adapter intent and its generated acceptance contract. Preserve the historical approved intent and report; establish fresh acceptance criteria for this correction.

Authoritative baseline: https://github.com/derrik/ivik/commit/406e271f11441ae5c6cedb7b96ce96f94cd12e7d
Prior intent: intents/mcp-adapter.md
Native contract: docs/v0-service.md
Adapter contract: docs/v0-mcp.md
Review: https://github.com/derrik/ivik/pull/4#pullrequestreview-6469794474

## Constraints

- Require an explicit nonnegative integer expected_revision for every ivik_source_put call, including creation (0) and revision of an existing source (its current revision). Reject absent, null, boolean, negative or otherwise invalid preconditions before contacting the native service. Advertise the requirement in MCP input schema and tool instructions. Never infer, fetch or refresh a precondition on the caller's behalf.
- Make the tool annotation, description, server instructions, error messages and operator documentation consistent with the actual conditional write guarantee. An identical replay with the same precondition must not append stale content after an intervening writer; it may return unchanged or a conflict according to the native contract. Do not suggest that a conflict proves the original ambiguous request never committed. Explain that the caller must inspect and reconcile current source state before deciding whether a new write with a new precondition is appropriate.
- Preserve native mutation outcomes, including uncertain commits, and do not automatically retry or change arguments. Distinguish a rejected current attempt from uncertainty about an earlier attempt. Ensure any advice on ambiguous PUT outcomes is consistent with the mandatory precondition. Preserve deletion's existing opt-in policy and native retry semantics; this correction concerns source PUT, not a new revision precondition for DELETE.
- Keep the native service API, CLI, data format, knowledge and assessment semantics, authentication, credential-loading hardening, local stdio transport and independent optional adapter unchanged except for the necessary MCP contract correction. No Workbench/Lisa integration, live deployment or new runtime dependency.
- Update affected existing MCP tests only where they embody the intentionally superseded contract; retain unrelated regression coverage. Record which historical assertions were superseded and why. Preserve historical intent/review records. Let Anvil derive a new specification and independently authored acceptance tests from this intent rather than modifying previous hidden acceptance artifacts.

## Acceptance criteria

Demonstrate through actual MCP subprocess calls to isolated V0 instances:
- Schema requires expected_revision; invalid or omitted preconditions produce a structured invalid_request/not_applied outcome, make no native request, and create no source or revision.
- Creation and revision with valid preconditions work; identical replay of the latest committed write returns unchanged with the same revision.
- Exact replay of writer A's original request after writer B commits a newer revision produces a conflict and leaves B's text, provenance and revision intact. Test the actual identical request, not a reconstructed request with a different timestamp or arguments. Exercise both creation and update cases as appropriate.
- A lost response or timed-out mutation is reported as unknown rather than not_applied. Identical retry with the original precondition either converges safely or conflicts if another writer intervened; never overwrite the newer revision. Assert meaningful structured outcomes and authoritative store state, not just HTTP status.
- Tool metadata and all retry/error guidance accurately express the guarantee; no contradictory unconditional advice or automatic refresh/retry. Existing read tools, assessment parity, deletion gating, privacy and FIFO credential-loading regressions remain intact.
- Run fresh independent acceptance and runnable regression suites. Run the official MCP SDK interoperability test if available, using isolated test-only dependencies; otherwise report it as unrun and provide a command for the owner to rerun on Weaver. The prior successful SDK run was against the original PR #4 revision, not this corrected revision. Report all failures, baseline errors and skips accurately.

The deliverable is a safe, documented MCP PUT contract ready for a subsequent, separate Lisa integration intent. Leave implementation design and task decomposition to Anvil.

