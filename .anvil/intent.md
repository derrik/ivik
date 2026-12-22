Approved intent assessment-coverage, revision 1 (approved by Derrik).

Specification (intents/assessment-coverage.md):

---
id: assessment-coverage
title: IVIK V0 — Correct assessment coverage semantics
---
# IVIK V0 — Correct assessment coverage semantics

## Goal

Correct the epistemic coverage defect discovered during review of IVIK V0 PR #1. The merged foundation is valuable, but the original specification (especially AC19/AC20) permitted definitive assessment after excluding missing or stale evidence despite the caller's declaration of complete coverage. That contract is incorrect: an unavailable competing assertion can change the conclusion.

This is a new corrective intent, explicitly superseding the conflicting assessment semantics in the original specification; preserve the original intent and review history in Git.

References:
- Foundation merge: https://github.com/derrik/ivik/commit/7ceeec47b6b31211472f098381eb0554b48c783e
- First review: https://github.com/derrik/ivik/pull/1#pullrequestreview-6449508293
- Anvil response: https://github.com/derrik/ivik/pull/1#issuecomment-7928726616
- Canonical research guidance: https://github.com/derrik/ivik/blob/9b4bb76dbd6e09f077fb82b933a8b1a42bbe3572/docs/research/revised/IVIK-V0-RECOMMENDATION.md

## Constraints

- Caller-declared complete coverage is necessary but not sufficient. An assessment must remain relative to the explicit subject/relation, scope, and observation-time snapshot. Never confuse incomplete coverage with absence.
- Intentional authorized deletion, records not yet visible at the requested snapshot, and valid supersession are expected exclusions; they do not by themselves invalidate coverage.
- A missing required source or referenced revision invalidates coverage. A stale revision invalidates coverage unless the bundle establishes replacement coverage for the corresponding current visible revision and key under an explicit, documented rule. Do not infer completeness from the existence of newer source bytes, an unrelated replacement, or a surviving assertion.
- Missing or corrupted bytes for an existing required revision remain an explicit integrity error, not an unknown answer. Preserve the first review round's integrity, deletion recovery, metadata revision and supersession safeguards.
- Return unassessed, without a definitive value, for incomplete coverage; expose the cause and relevant exclusions in the assessment contract. Unknown is reserved for a genuinely complete scoped assessment with no supported value.
- Keep this a bounded change to the existing standard-library CLI core. Preserve evidence retrieval as unassessed by default, all unrelated CLI behavior, the research archive and the running Alpha service and its store. No network service, migration, model dependencies or new research.
- Update the new specification, documentation and tests consistently. Explicitly identify superseded assertions in old AC19/AC20 and any existing regression tests requiring legitimate changes; do not weaken unrelated requirements. Independently generate acceptance tests and rerun the full available regression and final acceptance gates. Report any tests that cannot run.

## Acceptance criteria

- Two competing assertion records for the same key, one citing a missing source or nonexistent revision: even with coverage.complete=true, assessment is unassessed, not supported or conflict resolved; the unavailable record and coverage reason are visible. A bundle containing only such unavailable support is not unknown.
- A record pointing at a stale revision with no adequate replacement coverage at the requested snapshot is unassessed, whether or not another valid assertion survives. A valid, explicitly established replacement for the same source/current visible revision and key permits assessment; unrelated records or metadata alone do not. Include a historical as-of case where the older revision is still current.
- Deliberate deletion, future visibility and valid supersession retain their intended exclusion behavior when the remaining scope is complete; the previous proposal-plus-deleted-approval example remains unconfirmed. Missing revisions must not masquerade as authorized exclusions.
- Missing or altered bytes for a known required revision fail closed with an explicit integrity error, preserving the existing integrity contract. Invalid supersession links cannot manufacture support or absence.
- Complete, intact scoped evidence continues to distinguish supported, conflict, unconfirmed and unknown; incomplete or outside-scope requests remain unassessed. Document the exact output and replacement-coverage contract.
- Add independently authored failing-before/fixed-after acceptance coverage and regression tests for the mixed valid/unavailable cases above. Demonstrate final acceptance and preserve unrelated regressions.

## Success

A small, independently verified correction that prevents false certainty from incomplete evidence, with the original foundation and its history intact. Do not deploy as a trusted service or integrate Lisa as part of this intent.

