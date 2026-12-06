# Anvil failure recovery: design

**Status: design only.** This repository does not contain Anvil, so
nothing here is implemented. The document records how the factory that
builds IVIK should recover when an implementation keeps failing hidden
verification. It was motivated by this experiment, where an implementer
attempt failed one hidden check and the feedback said only "1 of 1 hidden
checks failed".

## Problem

Today a failed verification triggers a retry with the same specification
and the same hidden tests. That works when the implementer is wrong. It
wastes every attempt when the failure is somewhere else:
- **Test defect.** The hidden test asserts something the specification
  does not say.
- **Spec defect.** The specification contradicts itself or is
  unsatisfiable.
- **Intent ambiguity.** More than one reading of the specification is
  reasonable.

Retrying cannot fix these. Independent implementers converge on the same
failure, and the loop burns budget.

## 1. Fingerprint every failure

For each failed hidden check, the verifier records a **failure
fingerprint**:

```
fingerprint = sha256(spec_version, test_id, assertion_kind,
                     normalized_expected, normalized_observed_shape)
```

- `normalized_expected` is the expected value with run-specific
  volatility stripped: run ids, absolute paths, timings and fresh seeds.
- `normalized_observed_shape` classifies what was observed: exit code,
  missing line, extra line, wrong field value, timeout or crash. It keeps
  the observed value itself only when that value is deterministic.

The fingerprint is stored with the attempt id and the implementer
identity. Implementers see the acceptance criterion id and a coarse
category, for example "output line missing", and never the test.

## 2. Detect repeated identical failures across independent implementers

Implementers are independent when they start from fresh context, without
seeing each other's code or feedback. When **two or more independent
implementers** produce the **same fingerprint** for the same spec version,
the scheduler stops retrying that task. It opens a **consistency
adjudication** instead.

Different fingerprints on the same check still count as ordinary
implementation failures. So does a fingerprint that only one implementer
reached. Those still go to the retry budget.

## 3. Spec/test consistency adjudication

An adjudicator is a separate agent with no implementation stake. It
receives:
- the spec version, especially the relevant `interface.usage` and
  constraints;
- the hidden test source;
- the failing implementations' observed outputs for that check, normalized
  as above;
- the implementations' diffs, for reference only.

It returns exactly one verdict, with a written rationale that cites spec
text:

| Verdict | Meaning | Action |
|---|---|---|
| `test-defect` | The test asserts something the spec does not require, or the opposite of what it requires. | Revise the test (new test version). Re-verify the existing attempts without re-implementing. |
| `spec-defect` | The spec contradicts itself, contradicts its acceptance criteria, or cannot be satisfied. | Revise the spec (new spec version) and the affected tests. Re-plan the task. |
| `implementation-defect` | Spec and test agree, and the implementations are wrong. | Resume retries. Feedback gets a sharper, test-free hint derived from the spec clause. |
| `intent-ambiguity` | More than one reading of the spec is reasonable, and the test picked one. | Escalate to the human (section 5). |

The adjudicator may not edit code, tests or the spec. It only issues
verdicts.

## 4. Versioned revisions

- **Versioned artifacts.** Specs and hidden test suites carry monotone
  versions: `spec v1 → v2`, `tests v1 → v2`.
- **Revision records.** Every revision links to the adjudication that
  caused it, the verdict, the rationale and a diff.
- **Fingerprint scope.** Fingerprints are keyed by version. A revision
  resets the identical-failure counter for the affected checks only.
- **Pinning.** Attempts pin the versions they were verified against.
  Re-verification after a `test-defect` revision is recorded as a new
  verification of the old attempt, not as a new attempt.
- **Accepted results.** A result accepted under a superseded version
  stays valid only if it passes the revised tests.
- **No silent edits.** A revision is an append-only record.

## 5. Hidden tests stay hidden

Implementers never see hidden test source, names or literal expected
values, at any stage, including after adjudication. They see:
- the revised spec, when the verdict is `spec-defect`;
- the acceptance criterion id and failure category;
- for `implementation-defect`, a hint the adjudicator derived **from the
  spec text only**.

This keeps the hidden tests independent of the implementations and stops
implementers from fitting the tests instead of the spec.

## 6. Ambiguity escalates to the human

`intent-ambiguity` is never resolved by an agent. The human owner gets a
short brief:
- the clause;
- the competing readings, each with an example of the resulting
  behaviour;
- which reading the test assumes;
- which reading each implementer chose.

The owner's decision becomes a spec revision with clarified wording and
an added acceptance example. The work then resumes from section 4. Until
the owner answers, the task is parked, not retried.

## Budget and termination

- **Adjudication limit.** Each task has at most two adjudications per
  spec version. A third identical fingerprint after a revision escalates
  to the human regardless of verdict.
- **Retry budget.** Retries for `implementation-defect` keep the normal
  per-task budget, so adjudication never extends it indefinitely.
- **Reporting.** Each adjudication is reported to the human in the run
  summary, with its verdict and resulting revision. Spec and test changes
  are never invisible.
