# Anvil report: IVIK V0: MCP write safety and retry contract correction

**Project:** pb5fc7cc · **Status:** succeeded · **anvil/intent/mcp-write-safety/r1:** `d84bd6bde4e7`

all tasks verified and final acceptance passed

**Intent:** Approved intent mcp-write-safety, revision 1 (approved by Derrik).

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

**Extends existing code** from `ea1276a587fd`: its tests that passed then (in ivik_alpha/tests, samples/experiment-007, samples/experiment-008/report, samples/experiment-008/tests, tests/anvil/p191463e, tests/anvil/p191c582, tests/anvil/p3423c59, tests/anvil/p47bbd65, tests/anvil/p49ec5da, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/p9f3da88, tests/anvil/pa1bf509, tests/anvil/pb23ab45, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Merge it: `git merge anvil/intent/mcp-write-safety/r1` (from the branch you want it on, e.g. `main`).

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Mandatory precondition and put outcome message | verified | 3 |
| T2 | Consistent guidance, operator docs and verification record | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | After initialize, tools/list shows ivik_source_put with inputSchema.required exactly ['id','text','expected_revision'], expected_revision of type integer with minimum 0, the same seven properties as before and additionalProperties false. Supersedes the required-list assertion in tests/unit/test_v0_mcp_tools.py (test_put_retry_guidance_and_spec_annotations) and the matching expectation in test_ac7 there. |
| AC2 | satisfied | 1 | 0 | With a real serve, ivik_source_put without expected_revision returns isError true, code invalid_request, origin adapter, http_status null, mutation_outcome not_applied, message 'missing argument: expected_revision', for a new id and for an existing source. The values null, true, false, -1, 1.5, '0', [] and {} give 'argument expected_revision must be an integer >= 0' in the same envelope. Afterwards ivik_source_list shows no new source and the existing source has the same revision count and text. Supersedes the omitted-precondition append in test_put_intervening_writer_with_and_without_expected_revision. |
| AC3 | satisfied | 1 | 0 | With a peer listening on IVIK_V0_SOCKET that counts connections, puts with expected_revision omitted, null, true or -1 all return invalid_request with mutation_outcome not_applied, and the peer sees zero connections. With the token file absent, a put without expected_revision still returns 'missing argument: expected_revision', not credentials. Supersedes tests in test_v0_mcp_failures.py and test_v0_mcp_delete.py that omit expected_revision and expect credential, transport or service errors; those tests now supply it. |
| AC4 | satisfied | 1 | 0 | Argument errors keep their order: {id:'../x', text:'x'} gives 'missing argument: expected_revision'; the same call with expected_revision 0 gives 'invalid source id: ../x'; {id:'s1'} gives 'missing argument: text'; an extra argument with expected_revision omitted gives 'unknown argument'. All are invalid_request/not_applied. Supersedes the invalid-id and unpaired-surrogate put cases of test_ac14_strict_argument_checking, which omit expected_revision. |
| AC5 | satisfied | 1 | 0 | With a real serve, a put with expected_revision 0 returns stored, revision 1. New text with expected_revision 1 returns stored, revision 2. Repeating that second call identically returns unchanged, revision 2 with the same sha256. The same second call with only expected_revision removed is then rejected with 'missing argument: expected_revision', and ivik_source_get still reports revision 2 of 2 with the second text. |
| AC6 | satisfied | 1 | 0 | Creation race: through a socket relay that forwards the put to a real serve but drops its response, writer A's put with expected_revision 0 returns outcome_unknown with the new put message, although revision 1 was committed. Writer B then stores revision 2 with expected_revision 1 and its own text, author, observed and effective. A's byte-identical arguments sent again return conflict, http_status 409, 'revision conflict: <id> latest 2', mutation_outcome not_applied. ivik_source_get then shows revision 2 of 2 with exactly B's text, author, observed and effective, and revision 1 still holds A's text. |
| AC7 | satisfied | 1 | 0 | Update race: a source is at revision 1. Through a socket relay that forwards the put to a real serve but drops its response, writer A's put with expected_revision 1 returns outcome_unknown with the new put message, although revision 2 was committed. Writer B stores revision 3 with expected_revision 2. A's identical arguments sent again return conflict/409 'revision conflict: <id> latest 3', mutation_outcome not_applied. The latest revision is still 3 of 3 with exactly B's text, author, observed and effective. |
| AC8 | satisfied | 1 | 0 | Through a socket relay that forwards the put to a real serve but drops its response, a put returns isError true, code outcome_unknown, origin adapter, http_status null, mutation_outcome unknown and exactly the new put message from interface.usage. With no other writer, the identical call on a working connection returns unchanged with the committed revision, and the source has exactly one revision more than before the first call. Supersedes the old put message text asserted in test_v0_mcp_failures.py (test_ac17, test_ac18, test_ac20). |
| AC9 | satisfied | 1 | 0 | With IVIK_MCP_TIMEOUT=1 and the store lock held externally (service lock timeout 30), a put with a valid expected_revision returns outcome_unknown, mutation_outcome unknown and the new put message within 5 seconds. After the lock is released and the pending write has finished, the identical call returns unchanged and exactly one revision was added. |
| AC10 | satisfied | 2 | 0 | The put is lost before it reaches serve (a peer reads it and closes without forwarding) and returns outcome_unknown with the new put message. If no other writer acts, the identical call to the real serve returns stored with revision expected_revision+1. If another writer first stores that revision with different text, the identical call returns conflict/409, mutation_outcome not_applied, and no revision of the source contains the first writer's text. |
| AC11 | satisfied | 1 | 0 | Against a peer that closes early, answers 200 with a non-JSON body, or sends a body over IVIK_MCP_MAX_RESPONSE, a put with expected_revision returns outcome_unknown with the new put message after exactly one connection. With IVIK_MCP_ALLOW_DELETE=1, ivik_source_delete against the peer that closes early still returns 'outcome unknown: the change may have been applied; retry with identical arguments'. |
| AC12 | satisfied | 1 | 0 | Against a recording peer that answers 409 conflict 'revision conflict: s1 latest 7', a put of s1 without expected_revision causes no connection. The put with expected_revision 3 causes exactly one connection carrying one PUT /v1/sources/s1 whose JSON body has expected_revision 3 and the caller's other values unchanged, with no GET before or after. The result relays code, message and http_status 409 unchanged with mutation_outcome not_applied. |
| AC13 | satisfied | 1 | 0 | tools/list gives ivik_source_put exactly the description, and expected_revision exactly the property description, stated in interface.usage, with annotations readOnlyHint false, destructiveHint false, idempotentHint true, openWorldHint false. Supersedes the 'strongly recommended' and 'not unconditionally idempotent' phrases asserted by test_put_retry_guidance_and_spec_annotations. The other tools' descriptors are unchanged, including ivik_source_delete when enabled. |
| AC14 | satisfied | 1 | 0 | The initialize instructions end with exactly the put guidance stated in interface.usage and still contain 'a miss does not establish absence' and 'use ivik_evidence_search instead'. The instructions and the ivik_source_put descriptor contain none of the phrases 'strongly prefer', 'strongly recommended', 'was omitted', 'was supplied' or 'without expected_revision', compared case-insensitively. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 657635 | 17526 | $1.39 | 213s |
| implementer | agy | gemini-4-neon-medium | 3 | 2 | 5703741 | 86302 | $0.00 | 1348s |
| implementer | claude |  | 1 | 1 | 1783784 | 20550 | $1.77 | 1076s |
| test_author | codex |  | 2 | 2 | 722863 | 11101 | $0.00 | 339s |
| verifier | verifier |  | 5 | 5 | 0 | 0 | $0.00 | 1859s |

## Issues

- **invalid_output**  test author output rejected
- **worker_failed** T1 attempt 1 failed: agent exited 3
- **verification_failed** T1 attempt 2 failed verification: 695 existing test(s) that passed when the project started no longer pass
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_v0_mcp_delete.py, tests/unit/test_v0_mcp_failures.py, tests/unit/test_v0_mcp_tools.py, tests/unit/test_v0_mcp_write_safety.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_v0_mcp_interop.py, tests/unit/test_v0_mcp_tools.py
