# Anvil report: IVIK V0: correct assessment coverage semantics

**Project:** pb23ab45 · **Status:** succeeded · **anvil/intent/assessment-coverage/r1:** `621fb5aa02d4`

all tasks verified and final acceptance passed

**Intent:** Approved intent assessment-coverage, revision 1 (approved by Derrik).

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

**Extends existing code** from `f336130ec919`: its tests that passed then (in ivik_alpha/tests, samples/experiment-007, samples/experiment-008/report, samples/experiment-008/tests, tests/anvil/p191463e, tests/anvil/p191c582, tests/anvil/p47bbd65, tests/anvil/p49ec5da, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Merge it: `git merge anvil/intent/assessment-coverage/r1` (from the branch you want it on, e.g. `main`).

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Coverage check and replacement rule in assess | verified | 1 |
| T2 | Integrity of stale citations and contract documentation | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given source rel stored at revision 1 and a complete-coverage bundle with assertions a1 (value 'A', rel, revision 1) and m1 (value 'B', never-stored source ghost, revision 1), assess for launch/date exits 0 with empty stderr and stdout exactly 'ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-', 'REASON coverage-invalid missing-source=m1 stale-revision=-', 'SUPPORT a1 modality=assertion source=rel revision=1 value=A', 'EXCLUDED m1 reason=missing-source source=ghost revision=1'. |
| AC2 | satisfied | 1 | 0 | As AC1, but m1 cites the stored source rel at nonexistent revision 9: status=unassessed value=-, REASON coverage-invalid missing-source=m1 stale-revision=-, and 'EXCLUDED m1 reason=missing-source source=rel revision=9'. The status is also unassessed, not conflict, when a second current assertion a2 with value 'C' is present, and also unassessed when m1 is a proposal or a denial instead of an assertion. |
| AC3 | satisfied | 1 | 0 | Given a complete-coverage bundle whose only relevant records are m1 (source ghost, revision 1) and m2 (deleted source appr, never-stored revision 9), assess prints status=unassessed value=-, 'REASON coverage-invalid missing-source=m1,m2 stale-revision=-' and both EXCLUDED reason=missing-source lines, not status=unknown. This changes the last block of test_ac19_deleted_source_and_missing_source in tests/unit/test_v0_assess.py, which expects unknown. |
| AC4 | satisfied | 1 | 0 | Given source s with revisions 1 (observed 2026-01-01T00:00:00Z) and 2 (observed 2026-02-01T00:00:00Z) and only assertion r1 on revision 1, assess prints status=unassessed value=-, 'REASON coverage-invalid missing-source=- stale-revision=r1', 'EXCLUDED r1 reason=stale-revision source=s revision=1'; with --as-of 2026-01-15T00:00:00Z it prints status=supported and the SUPPORT r1 line with no REASON line. This supersedes old AC20 and changes the first block of test_ac20_stale_revision_and_not_visible, which expects unknown. |
| AC5 | satisfied | 1 | 0 | Given the AC4 store, stale assertion r1 (s revision 1) and a valid current assertion t1 on another source t, assess prints status=unassessed value=-, 'REASON coverage-invalid missing-source=- stale-revision=r1', the EXCLUDED r1 line and the SUPPORT t1 line, whether t1 has the same value as r1 or another value, and also when t1 (observed 2026-03-01T00:00:00Z) lists r1 in supersedes: a record on another source is not replacement coverage. |
| AC6 | satisfied | 2 | 0 | Given the AC4 store, r1 (value 'A', s revision 1) and assertion r2 (value 'B', s revision 2) without supersedes, assess prints status=unassessed with stale-revision=r1; when r2 has supersedes ['r1'] it prints exactly 'ASSESSMENT status=supported subject=launch relation=date as_of=latest value=B', 'EXCLUDED r1 reason=stale-revision source=s revision=1', 'SUPPORT r2 modality=assertion source=s revision=2 value=B'. |
| AC7 | satisfied | 1 | 0 | Given only stale assertion r1 (s revision 1) for launch/date, assess stays status=unassessed with stale-revision=r1 when s revision 2 is a metadata-only revision (same bytes, put with another --author), and when the bundle also holds a record on s revision 2 for another in-scope relation (owner); that other record is not printed. |
| AC8 | satisfied | 2 | 0 | Given s with revisions 1, 2, 3 and records r1, r2, r3 citing them with values 'A', 'B', 'C', r3 superseding ['r2'] and r2 superseding ['r1'], assess prints status=supported value=C with r1 and r2 EXCLUDED reason=stale-revision and no REASON line; when r2 has no supersedes it prints status=unassessed value=- and 'REASON coverage-invalid missing-source=- stale-revision=r1'. |
| AC9 | satisfied | 1 | 0 | Replacement must reach the revision current at the snapshot: given s revisions observed 2026-01-01, 2026-02-01 and 2026-03-01 (T00:00:00Z) and only r1 (revision 1) and r2 (value 'B', revision 2, supersedes ['r1']), assess prints status=unassessed and 'REASON coverage-invalid missing-source=- stale-revision=r1,r2'; with --as-of 2026-02-15T00:00:00Z it prints status=supported value=B, EXCLUDED r1 reason=stale-revision and SUPPORT r2. |
| AC10 | satisfied | 1 | 0 | Given proposal p1 (source prop) and assertion a1 (source appr, then deleted), assess still prints status=unconfirmed with EXCLUDED a1 reason=deleted-source, SUPPORT p1 and no REASON line; after adding assertion m1 citing never-stored revision 9 of the deleted appr, it prints status=unassessed value=-, 'REASON coverage-invalid missing-source=m1 stale-revision=-' and the EXCLUDED a1, EXCLUDED m1 (reason=missing-source) and SUPPORT p1 lines. |
| AC11 | satisfied | 1 | 0 | Given the AC4 store, --as-of 2026-01-15T00:00:00Z, r1 (s revision 1) and r2 (s revision 2), assess still prints status=supported with EXCLUDED r2 reason=not-visible; after adding m1 on never-stored source ghost it prints status=unassessed value=- and 'REASON coverage-invalid missing-source=m1 stale-revision=-', and r2 keeps reason=not-visible and is not in the REASON line. |
| AC12 | satisfied | 2 | 0 | With current assertion r1 (value 'A') and r2 on a never-stored source listing r1 in supersedes, assess prints status=unassessed with missing-source=r2, SUPPORT r1 and EXCLUDED r2 (this changes the 'sup_excl' block of test_ac21_supersession_and_denial_conflict, which expects supported). With r1 on a never-stored source and current r2 (value 'B') superseding it, assess is also unassessed, with missing-source=r1: supersession does not repair a missing reference. |
| AC13 | satisfied | 1 | 0 | Given relevant records z1 and b1 on never-stored sources and stale, unreplaced r1, plus a record o1 for launch/owner on a never-stored source, assess for launch/date prints 'REASON coverage-invalid missing-source=b1,z1 stale-revision=r1' as its second line, then the EXCLUDED lines of b1, r1 and z1 in that order, and no line for o1. |
| AC14 | satisfied | 2 | 0 | Given s revisions 1 and 2, r1 (revision 1) and r2 (revision 2, supersedes ['r1']), when $IVIK_V0_STORE/sources/s/1.txt is altered or removed, assess exits 2 with empty stdout and stderr exactly 'error: source corrupted: s revision 1'. The same error, not an unassessed result, is given when r2 is absent from the bundle or a record on a never-stored source is added. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 678846 | 17190 | $1.34 | 198s |
| implementer | agy | gemini-4-neon-medium | 2 | 2 | 2280750 | 37187 | $0.00 | 686s |
| test_author | codex |  | 1 | 1 | 208268 | 4531 | $0.00 | 157s |
| verifier | verifier |  | 4 | 4 | 0 | 0 | $0.00 | 1088s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_v0_assess.py, tests/unit/test_v0_assess_coverage.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_v0_assess_coverage.py
