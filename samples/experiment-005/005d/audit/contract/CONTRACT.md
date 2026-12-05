# 005D audit, Priority 1 item 4: the V4 information-access contract

Commit audited: `83e87afae6e0484866a7c8c1c92e7f6327ba7624`. No code under `ivik/` or `tests/` was changed.

The audit covers three things:

- the generator's contract, `ivik/narrative/contract.py` (`Access.resolve`, `establishing_groups` and `denied`);
- how the answer keys are built from it, `ivik/narrative/benchmark.py`;
- the validator's independent re-implementation, `ivik/validation/narrative.py` (`_Contract`).

**Written contract.** These are the full written rules, from `docs/anvil/spec.md:32`:

> only documents with Year<=as_of count; only asserted or denied evidence establishes/refutes;
> hedged/quoted/disputed alone gives 'unknown'; mutable relations: latest effective_from<=as_of wins;
> two asserted different values with equal effective_from and nothing later: 'unknown', contradictory.

`spec.md:110` adds one more rule for evidence: the same claim_id plus support_group means the items are jointly required, and different groups are interchangeable. `.anvil/intent.md:310` also asks for a "source-precedence contract", but the spec never defines one.

## Method

**Fixtures.** `scripts/fixtures.py` runs 28 hand-built fixtures (40 queries) through both implementations. Each query is compared with two expectations:

- the literal written contract, where it says anything;
- what a careful reader of the visible text would conclude.

Each fixture gets one verdict:

- **PASS**: both implementations agree with the contract and with the careful reader.
- **CONTRACT-GAP**: the implementations agree with each other. The written contract is either silent or produces something a careful reader would not conclude.
- **BUG**: an implementation disagrees with the written contract.
- **DIVERGENCE**: the generator and the validator disagree with each other.

Output: `fixtures.json`.

**Scan.** `scripts/scan.py` builds 40 real paired studies and scans each one's v4 condition:

- seeds 1–20, for each of the two family selections `dev` and `heldout`;
- size 5 and mutations 4, the defaults;
- 2,792 V4 answers and 11,928 support groups in total.

It counts how often each fixture situation actually occurs. Output: `scan.json`. Both outputs are combined in `results.json`.

**Baseline.** The shipped validator reports VALID on all 40 studies.

## Results

**Fixtures: 19 PASS, 8 CONTRACT-GAP, 1 DIVERGENCE, 0 BUG.** The practical frequency column comes from the scan of the 40 studies.

| Case | What it tests | Verdict | Practical frequency |
|---|---|---|---|
| M1 | Two true concurrent values, equal effective_from, such as two institution memberships | **CONTRACT-GAP**: reported as `contradictory` and answered "unknown"; a reader sees a set | 0 answers |
| M2, M3 | Two true concurrent values joined at different times, such as `trades_with` or two memberships | **CONTRACT-GAP**: the later value wins as if the relation were mutable; the earlier value is dropped silently | Corpora contain 32 `trades_with` and 12 `expedition_member` multi-valued pairs; **0 answers** use a multi-valued predicate with a concurrent true rival, and neither predicate appears in any proof |
| K1, K2 | Asserted conflict with equal effective_from (`contradictory`), then a later value wins | PASS | 40 contradictory items; all involve one false claim; none involve two true claims |
| K3 | Conflict on a **non-mutable** predicate (`born_in`) where the false statement carries a later effective_from | **CONTRACT-GAP**: the "latest wins" rule for mutable relations is applied to every predicate, so the later false birthplace becomes `supported`, where a reader sees a contradiction | 42 corpus pairs with differing effective_from; **0 answers** where `resolve` returns `supported` while a visible, undenied asserted rival exists |
| K4, K5, W1 | Hedged, quoted or disputed rivals; weak modality on its own | PASS | — |
| D1, D4 | Denial published after the assertion; a denial does not establish an alternative | PASS | — |
| D2 | Same claim: asserted (year 1), denied (year 4), reasserted (year 6) | **CONTRACT-GAP**: any visible denial outranks every assertion, whenever published, so the result is `unknown` forever. "Dated" denials have no date semantics | **0** claims both asserted and denied |
| D3 | As D2, but the reassertion is a new claim with the same value | **CONTRACT-GAP**: the new claim is `supported`, so the outcome depends on annotation identity, not on the text | 0 |
| D5 | Denial group = a denied sentence (visible) plus a jointly required sentence in a later document | **DIVERGENCE**: `Access.denied` (`contract.py:131`) counts a denial only when its whole group is visible, so it returns `supported`/set-001; the validator's `_Contract.refuted` counts any single visible denied item and returns `unknown` | **0** denial groups with more than one item; 0 mixed-modality groups; 0 multi-document groups |
| R1, R2 | A→B→A reassertion, as distinct claims or as a new group on the original claim | PASS | 10 real A…B…A timelines (8 `controlled_by`, 2 `led_by`); all validated |
| H1, H2 | Historical as_of before a change document; a forward-dated statement inside an early document | PASS | — |
| H3 | Only a past-form statement ("Until year 5, X lived in Y") is visible, and the replacing document is not | **CONTRACT-GAP** (literal contract followed): `effective_to` is ignored, so Y is answered as current at year 7 | 227 past-form groups; **0 answers** rely only on a past form; 0 answers whose value had ended by as_of. In the delayed corpus past forms sit in biographies at the final year, after every change document, so H3 cannot arise there |
| H4, H5 | Past form together with its replacement; a past form published after as_of | PASS | — |
| H6 | Two undated present-tense statements where the *later-published* document carries the *earlier* effective_from | **CONTRACT-GAP**: winner chosen by an annotation (effective_from) the reader cannot see; a reader sees two undated current-tense claims | **0 answers**, counting present-tense groups only. Counting past forms too gives 91, but those are correctly dated in the text ("Until year 8…", "In year 4, control … passed") and are not a defect |
| G1–G5 | Joint groups split across years; interchangeable groups; asserted+quoted mix; mixed effective_from (max used); missing document | PASS | 916 multi-item groups, all within one document |
| A1 | Alias claims; alias questions only when the alias claim is visible | PASS | 200 alias questions |
| — | Accepted answers list *all* aliases of the answer entity, including aliases not documented by as_of | Scoring leniency, not a contract violation: it cannot reward a wrong entity, because no name word is shared across entity types (0) | 757 answers |
| — | `published` field in evidence | Unused by both implementations; a contract gap only if the realism condition starts to rely on it | — |

**Note 1, on D5.** The claim has two groups:

- group 1: an asserted year-0 item, which is visible and establishing;
- group 2: a denied year-2 item plus a jointly required asserted item from year 6.

At as_of 3 the implementations disagree:

- **Generator**: requires the whole denial group to be visible, and answers `supported`.
- **Validator**: treats the lone visible "denied" sentence as a refutation, and answers `unknown`.

A careful reader sees an explicit denial, which favours the validator. The contract is silent. This scenario does not occur in any generated benchmark, because every denial group has one item, so it is latent. It still means the validator would reject, or wrongly accept, a future generator that emits multi-item denial groups.

## Validator coverage of the contract

**What it checks.** For available items only, `_derive` checks that every non-alias proof claim is the unique winner at as_of.

**What it does not check:**

- **Unavailable items.** For "unknown" answers (contradiction-unknown, disambiguation-ambiguous, composition near-misses, unanswerable, false premise), it checks only that `accepted` is empty. It never re-derives *why* they are unknown.
- **Contradiction.** It never verifies that the rival claims of a contradiction item are visible at as_of.

The scan confirms these items by direct re-derivation:

- all 40 unavailable contradiction items re-resolve to `contradictory`;
- no available answer has a false claim in its proof.

## Practical verdict

None of the gaps changes an answer key in the 40 generated studies. The current generator never produces:

- a question on a multi-valued predicate with concurrent values;
- a reasserted denial;
- a multi-item denial group;
- an undated out-of-order present-tense pair;
- a conflict on a non-mutable predicate where the dates differ.

For the generator and corpora at this commit, the contract is **adequate as implemented**. It is **under-specified for any change to publication timing or to the predicate set**.

## Recommended fixes, before freezing and before the publication-matched mode

1. **Mutability (K3, M1–M3).** Declare predicate mutability and cardinality in the contract and in both implementations:
   - mutable single-valued: `lives_in`, `controlled_by`, `led_by`;
   - set-valued: `trades_with`, `expedition_member`, `member_of_institution`;
   - immutable: everything else.
   
   Apply "latest effective_from wins" only to mutable single-valued predicates. An immutable predicate with two asserted values should be `contradictory`. A set-valued predicate should either be excluded from questions (true today) or answered as a set. At minimum, add an assertion in `benchmark.py` that no question is built on a set-valued predicate.
2. **Past forms (H3).** Make both implementations honour `effective_to`: a group whose items all carry `effective_to <= as_of` should establish only historical facts, not the current value.
   
   This is **required for the publication-matched corpus** if past-form sentences ("Until year E …") move to earlier documents, or if change documents move later than the biographies that summarise them. Otherwise H3 becomes reachable.
   
   Also, a year-0 document must not contain "Until year E" text for E > 0: the prose would be anachronistic. If biographies are re-dated to year 0, their past/current residence and office lines must be dropped or moved to supplements dated ≥ E.
3. **Dated denials (D2, D3).** Order denials and assertions of the same claim by publication year, or state in the contract that any visible denial is permanent. The generator never reasserts after a denial today, so stating the rule is enough for 005D.
4. **Denial groups (D5).** Specify whether a denial needs its whole group visible (the generator's rule) or any visible denied item (the validator's rule), and make `Access.denied` and `_Contract.refuted` share it. Or assert that denial groups have exactly one item (true today).
5. **Validator coverage.** Extend the validator to re-derive unavailable items: contradiction requires two or more visible asserted rivals, and ambiguity requires two or more distinct supported values. This is the main gap that the adversarial-validator audit (P1.3) should expect to find.
6. **Source precedence and `published`.** Either define them or delete them from the intent. A realism condition with delayed publication needs `published` (or the document Year) to be the single source of visibility.
7. **Aliases.** Optionally restrict `accepted` to aliases documented by as_of. This makes no difference to correctness today.

## Reproduction

Run from the repository root:

```
python3 samples/experiment-005/005d/audit/contract/scripts/fixtures.py samples/experiment-005/005d/audit/contract/fixtures.json
python3 samples/experiment-005/005d/audit/contract/scripts/scan.py <WORKDIR> samples/experiment-005/005d/audit/contract/scan.json
```

`<WORKDIR>` receives `contract-<family>-<seed>` paired studies, which are built if missing.
