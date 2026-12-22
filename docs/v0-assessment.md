# IVIK V0 Assessment Contract (`assess`)

This document specifies the exact CLI contract for `python3 ivik.py assess`:
its statuses, output lines, coverage semantics, replacement-coverage rule,
expected exclusions, integrity precedence, and the history of superseded
semantics from the original V0 foundation.

## Invocation and Input

```bash
python3 ivik.py assess --records FILE --subject S --relation R [--as-of TS]
```

- **Store**: `$IVIK_V0_STORE` (default `./.ivik_v0`).
- **Exit codes**:
  - `0` with empty `stderr` on every assessment outcome, including `unassessed`.
  - `2` with empty `stdout` and one `stderr` line `error: <message>` on validation,
    I/O, supersession, or integrity errors.
- **Line endings**: all output lines end in LF (`\n`).
- **Records file (`FILE`)**: UTF-8 JSON object:
  ```json
  {
    "scope": {"subjects": ["..."], "relations": ["..."]},
    "coverage": {"complete": true, "missing": []},
    "records": [
      {
        "id": "r1",
        "subject": "launch",
        "relation": "date",
        "value": "2026-03-01",
        "modality": "assertion",
        "source": "rel",
        "revision": 1,
        "supersedes": ["r0"]
      }
    ]
  }
  ```
  - `modality`: one of `assertion`, `denial`, `proposal`, `hedge`, `attribution`.
    `assertion` and `denial` are authoritative; `proposal`, `hedge`, and
    `attribution` are non-authoritative.
  - `revision`: integer `>= 1`.
  - `supersedes`: optional list of record IDs in the same bundle.

## Evaluation Order

`assess` executes these steps in strict order:

1. **Input and static graph validation** (exit `2` on failure):
   - `--as-of` timestamp format (`YYYY-MM-DDTHH:MM:SSZ`) -> `error: invalid time: <value>`.
   - File read / UTF-8 decode -> `error: cannot read file: <path>`.
   - JSON schema and static supersession invariants -> `error: invalid records: <detail>`
     (duplicate IDs, invalid modality/source/revision, self-reference, unknown target,
     cross-key target, non-authoritative record superseding an authoritative record,
     directed cycle of any length).
2. **Scope and caller-declared coverage** (exit `0`, store is **not** consulted):
   - If `S` is not in `scope.subjects` or `R` is not in `scope.relations`:
     return `status=unassessed`, `value=-`, and `REASON outside-scope` (no record lines).
   - Else if `coverage.complete` is `false` or `coverage.missing` is non-empty:
     return `status=unassessed`, `value=-`, and
     `REASON coverage-incomplete missing=<comma-joined missing|->` (no record lines).
3. **Relevant records and preliminary exclusion reasons**:
   - Filter to records with `subject == S` and `relation == R`, sorted by `id`.
     Records for other `(subject, relation)` keys never affect the result and are never printed.
   - Assign the first applicable store-level exclusion reason in fixed order:
     1. `missing-source`: the source was never stored, or the cited revision number
        was never stored (even when the source is deleted).
     2. `deleted-source`: the source is deleted in the ledger.
     3. `not-visible`: `--as-of` is given and the cited revision's `observed` timestamp
        is strictly greater than `TS`.
     4. `stale-revision`: a later revision of the source is visible at the requested snapshot.
     5. `superseded` (applied after integrity and temporal checks): listed in `supersedes`
        of a relevant record that has none of the earlier reasons.
     6. Otherwise the record is **current** (`SUPPORT`).
4. **Source integrity and temporal supersession checks** (exit `2` on failure):
   - Verify revision bytes on disk (see [Integrity Precedence](#integrity-precedence)).
   - Check temporal validity of `supersedes` links from eligible records:
     `observed >= target.observed` and, within the same source, `revision >= target.revision`.
     Violation -> `error: invalid records: record <x> observed ... cannot supersede later record ...`.
5. **Coverage check** (exit `0`):
   - Caller-declared `coverage.complete=true` is necessary but not sufficient.
   - If any relevant record (of any modality) is a coverage gap — either `missing-source`,
     or `stale-revision` without replacement coverage — return `status=unassessed` with
     `value=-`, a `REASON coverage-invalid ...` line, and every relevant record's
     `SUPPORT`/`EXCLUDED` line.
6. **Definitive assessment** (exit `0`, no `REASON` line):
   - Evaluate the remaining current (`SUPPORT`) records to produce `supported`,
     `conflict`, `unconfirmed`, or `unknown`.

## Statuses and Exact Output Lines

### Output Line Formats

Every successful (`exit 0`) invocation prints:

1. **Header line** (always first):
   ```text
   ASSESSMENT status=<status> subject=<S> relation=<R> as_of=<TS|latest> value=<value|->
   ```
   `value` is `-` for every status except `supported`.

2. **Optional reason line** (only when `status=unassessed`):
   - Outside scope:
     ```text
     REASON outside-scope
     ```
   - Caller-declared incomplete coverage:
     ```text
     REASON coverage-incomplete missing=<comma-joined missing|->
     ```
   - Store-detected coverage gap:
     ```text
     REASON coverage-invalid missing-source=<sorted comma-joined ids|-> stale-revision=<sorted comma-joined ids|->
     ```

3. **Record lines** (one per relevant record, sorted by record `id`; omitted for `outside-scope` and `coverage-incomplete`):
   - Surviving (current) record:
     ```text
     SUPPORT <id> modality=<modality> source=<src> revision=<n> value=<val>
     ```
   - Excluded record:
     ```text
     EXCLUDED <id> reason=<reason> source=<src> revision=<n>
     ```
     When `status=unassessed` due to `coverage-invalid`, `SUPPORT` lines still list the
     surviving records for inspection, but they do **not** establish an assessed value.

### Status Definitions

| Status | `value` | Condition (assuming no step 1–4 error and no coverage gap) |
|---|---|---|
| `supported` | `<v>` | Exactly one distinct current `assertion` value `<v>`, and no current `denial` has value `<v>`. |
| `conflict` | `-` | Two or more distinct current `assertion` values, or a current `assertion` value also appears as a current `denial` value. |
| `unconfirmed` | `-` | No current `assertion`, and at least one current `proposal`, `hedge`, or `attribution`. |
| `unknown` | `-` | No current `assertion` and no current `proposal`/`hedge`/`attribution` (e.g., no relevant records, only current `denial` records, or all relevant records excluded by expected exclusions). |
| `unassessed` | `-` | `outside-scope`, `coverage-incomplete`, or `coverage-invalid`. |

## `coverage-invalid` versus `coverage-incomplete`

Both produce `status=unassessed` and `value=-`, but they represent distinct stages and outputs:

- **`REASON coverage-incomplete missing=<items|->`** (step 2):
  - Triggered when the **caller** declares `coverage.complete=false` or a non-empty
    `coverage.missing` list in the records file.
  - The store is **not** consulted and no `SUPPORT`/`EXCLUDED` lines are printed.
  - `outside-scope` takes precedence over `coverage-incomplete`.

- **`REASON coverage-invalid missing-source=<ids|-> stale-revision=<ids|->`** (step 5):
  - Triggered when the caller declared complete coverage (`complete=true`, `missing=[]`),
    but checking the bundle against the store revealed one or more relevant records
    (of any modality) that are `missing-source` or unreplaced `stale-revision`.
  - The `<ids>` fields list the sorted, comma-joined record IDs of the gap records
    for each category, or `-` if none.
  - Stale records that have valid replacement coverage are **not** listed in
    `stale-revision=...`.
  - Every relevant record's `SUPPORT` or `EXCLUDED` line is printed after the `REASON` line.
  - This prevents an unavailable or outdated competing record from silently disappearing
    into a false `supported`, `conflict`, `unconfirmed`, or `unknown` answer.

## Replacement-Coverage Rule

A relevant stale-revision record `X` citing source `Q` has **replacement coverage** if and only if some relevant record `Y` (for the same `(subject, relation)` key) satisfies all three conditions:

1. **(a) Current visible revision of the same source**: `Y` cites the same source `Q`
   at `Q`'s current visible revision at the requested snapshot (the latest revision,
   or with `--as-of TS` the latest revision with `observed <= TS`).
2. **(b) Explicit `supersedes` reachability**: `Y` reaches `X` by following `supersedes`
   links (`Y` lists `X`, or `Y` lists a record that lists `X`, and so on).
3. **(c) Same-source, non-increasing path**: every record on that `supersedes` path
   cites source `Q`, and no link on the path goes from a lower revision number to a
   higher revision number (`target.revision <= current.revision`).

Notes on this rule:
- `Y` may have any modality allowed by the supersession validation rules, and `Y` may
  itself be superseded by another valid record (for example, a later record on another source).
- A stale record with replacement coverage is still printed as
  `EXCLUDED <id> reason=stale-revision ...`, and is omitted from `REASON coverage-invalid`.
- **What does NOT count as replacement coverage**:
  - A newer revision merely being stored in `$IVIK_V0_STORE` (including a metadata-only
    revision with identical bytes and a different `--author`).
  - A record citing `Q`'s current revision without a `supersedes` path to `X`.
  - A record citing `Q`'s current revision for a different `(subject, relation)` key.
  - A record citing a different source `T`, even if it lists `X` in `supersedes`.
  - A surviving assertion on another source.
  - A chain that stops at an intermediate stale revision rather than reaching `Q`'s
    current visible revision at the requested snapshot (for example, `r2` on rev 2
    superseding `r1` on rev 1 when rev 3 is visible — both `r1` and `r2` are gaps at
    `latest`, though `r2` covers `r1` at an `--as-of` snapshot where rev 2 is current).

### Worked Example: Rebuilt Bundle When a Newer Revision Drops a Key

Suppose source `rel` has two revisions:
- Revision 1 (`2026-01-01T00:00:00Z`): `"Launch date is 2026-03-01."`
- Revision 2 (`2026-02-01T00:00:00Z`): `"Release checklist updated."` (no longer states a launch date).

If the bundle still contains stale record `r1` citing `rel` revision 1:

```json
{
  "scope": {"subjects": ["launch"], "relations": ["date"]},
  "coverage": {"complete": true, "missing": []},
  "records": [
    {
      "id": "r1",
      "subject": "launch",
      "relation": "date",
      "value": "2026-03-01",
      "modality": "assertion",
      "source": "rel",
      "revision": 1
    }
  ]
}
```

`assess` cannot infer from revision 2's text whether the launch date was dropped or
changed, so it returns `unassessed`:

```text
ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-
REASON coverage-invalid missing-source=- stale-revision=r1
EXCLUDED r1 reason=stale-revision source=rel revision=1
```

**How the caller resolves this**:
- If revision 2 states a new (or confirmed) value for `launch/date`, the caller adds
  `r2` citing `rel` revision 2 with `"supersedes": ["r1"]` (establishing replacement
  coverage).
- If revision 2 genuinely no longer states `launch/date`, the caller **rebuilds the
  bundle without the stale record** (leaving `"records": []` for `launch/date` once
  re-extraction against revision 2 is complete):

```json
{
  "scope": {"subjects": ["launch"], "relations": ["date"]},
  "coverage": {"complete": true, "missing": []},
  "records": []
}
```

Assessing the rebuilt bundle against `latest` now succeeds with `unknown`:

```text
ASSESSMENT status=unknown subject=launch relation=date as_of=latest value=-
```

(If another intact source `t` still asserts `launch/date`, the rebuilt bundle retains
`t`'s record and assesses as `supported` without `r1`.)

## Expected Exclusions

Three exclusion reasons represent authorized, expected exclusions and are **never**
coverage gaps:

- `deleted-source`: the source was explicitly deleted via `source delete`. For example,
  a `proposal` plus an `assertion` on a deleted source continues to assess as
  `status=unconfirmed`.
- `not-visible`: `--as-of TS` excludes a revision observed after `TS`.
- `superseded`: a current record is explicitly superseded by another valid current record.

Expected exclusions never hide or repair a missing reference:
- Citing a never-stored revision number on a deleted source is `missing-source` (not
  `deleted-source`) and invalidates coverage.
- Superseding a `missing-source` record does not repair the gap; the bundle remains
  `unassessed` with that record listed under `missing-source=...`.
- A `missing-source` record that lists a current record in `supersedes` does not
  supersede it, and still invalidates coverage.

## Integrity Precedence

Before step 5 (coverage check) or step 6 (status determination), `assess` verifies
stored revision files on disk (byte length, SHA-256 digest, and UTF-8 decoding):

1. For every relevant record whose preliminary reason is `None` (current): verify the
   bytes of its cited revision.
2. For every relevant record whose preliminary reason is `stale-revision`: verify the
   bytes of **the record's own cited revision first**, and then the bytes of the
   source's current visible revision at the requested snapshot.
3. Records with preliminary reason `missing-source`, `deleted-source`, or `not-visible`
   are **not** read from disk.

If any verified file is missing or altered on disk, `assess` fails closed:
- Exit code `2`, empty `stdout`, and `stderr` exactly:
  ```text
  error: source corrupted: <id> revision <n>
  ```
- Both this integrity error and temporal supersession errors
  (`error: invalid records: record <x> observed ... cannot supersede later record ...`)
  take precedence over any `unassessed` result from step 5. Even if a stale record has
  replacement coverage, lacks replacement coverage, or appears alongside a
  `missing-source` record, corruption of its cited revision exits `2` with
  `error: source corrupted: <id> revision <n>`.

## Superseded Parts of Original AC19/AC20 and Changed Regression Tests

This contract implements the corrective intent `assessment-coverage`, which fixes the
epistemic coverage defect identified during review of the IVIK V0 foundation while
preserving the original intent and review history in Git:

- Foundation merge: [`7ceeec47b6b31211472f098381eb0554b48c783e`](https://github.com/derrik/ivik/commit/7ceeec47b6b31211472f098381eb0554b48c783e)
- First review: [PR #1 review 6449508293](https://github.com/derrik/ivik/pull/1#pullrequestreview-6449508293)
- Anvil response: [PR #1 comment 7928726616](https://github.com/derrik/ivik/pull/1#issuecomment-7928726616)
- Canonical research guidance: [`docs/research/revised/IVIK-V0-RECOMMENDATION.md`](https://github.com/derrik/ivik/blob/9b4bb76dbd6e09f077fb82b933a8b1a42bbe3572/docs/research/revised/IVIK-V0-RECOMMENDATION.md)

### Superseded Specification Clauses

- **Original AC19**: superseded the reading under which a `missing-source` record was
  merely excluded while a definitive status (`unknown`, `supported`, etc.) was still
  returned. The `EXCLUDED ... reason=missing-source` line format and the
  deleted-approval (`status=unconfirmed`) result remain valid.
- **Original AC20**: superseded the clause stating that a bundle whose only record
  cites a stale revision returns `status=unknown`. The `EXCLUDED ... reason=stale-revision`
  and `EXCLUDED ... reason=not-visible` line formats and the historical `--as-of`
  results remain valid.

### Three Changed Regression Expectations in `tests/unit/test_v0_assess.py`

No other existing test expectations were modified:

1. **`test_ac19_deleted_source_and_missing_source` (last block)**:
   - *Previous*: bundle with only `m1` (`ghost` rev 1) and `m2` (deleted `appr` rev 9)
     expected `status=unknown`.
   - *Now*: expects `status=unassessed value=-`,
     `REASON coverage-invalid missing-source=m1,m2 stale-revision=-`, and both
     `EXCLUDED ... reason=missing-source` lines.
2. **`test_ac20_stale_revision_and_not_visible` (first block)**:
   - *Previous*: bundle with only stale `r1` (`s` rev 1 when rev 2 is visible)
     expected `status=unknown`.
   - *Now*: expects `status=unassessed value=-`,
     `REASON coverage-invalid missing-source=- stale-revision=r1`, and
     `EXCLUDED r1 reason=stale-revision source=s revision=1`.
3. **`test_ac21_supersession_and_denial_conflict` (`sup_excl` block)**:
   - *Previous*: bundle with current `r1` and `r2` on `missing-src` superseding `r1`
     expected `status=supported value=A`.
   - *Now*: `r2` still does not supersede `r1`, and the `missing-source` gap produces
     `status=unassessed value=-`,
     `REASON coverage-invalid missing-source=r2 stale-revision=-`, `SUPPORT r1 ...`,
     and `EXCLUDED r2 reason=missing-source source=missing-src revision=1`.
