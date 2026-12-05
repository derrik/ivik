# 005D pre-freeze audit, item 3: adversarial test of the V4 validator

**What was tested.** `validate_v4` in `ivik/validation/narrative.py` at the
original Anvil commit `83e87af` (`validate-benchmark`, label
`narrative-v1`). The code was run from a detached worktree of that commit;
nothing under `ivik/` was changed.

**Script.** `scripts/corrupt.py CODE_DIR OUT_DIR`.
- **Fixtures:** `build_paired` for seeds 1–10 × families `dev` and
  `heldout`, at size 5, mutations 4, 5 per category and every other
  narrative setting at its default. That is 20 fixtures, each with about
  64–70 V4 questions.
- **Inputs validated:** the v4 condition's questions, answers, corpus and
  annotations.
- **Procedure:** 54 corruption types, each applied independently to a fresh
  copy of a fixture. Each type has 30 instances, cycling through the 20
  fixtures, with a deterministic RNG.
- **Detection rule:** a corruption counts as detected if the validator
  reports any issue that the untouched fixture does not report. The rule is
  generous: some detections are incidental, because another question
  becomes inconsistent.
- **Outputs:** `results.json`, with every instance, its description and the
  new issues, and `results.txt`.

**Baseline.** All 20 untouched fixtures validate:
`issues=0`, `VALID`. No benchmark bug surfaced.

## What the validator actually checks

1. **Evidence spans.** For every evidence item, `line[start:end] == text`
   (`span_mismatch`).
2. **Object names.** For entity-valued claims (alias claims excepted), each
   support group's text contains the object's name or one of its aliases,
   case-insensitive substring (`entity_missing`). Subjects are not checked,
   nor are literal objects, predicates or relation words.
3. **Leaked ids.** No entity id or claim id appears in a document
   (`leaked_id`).
4. **Proof support.** For each available answer, every proof claim has a
   complete, asserted, positive support group whose documents have
   `Year <= as_of` and whose `effective_from <= as_of`
   (`proof_unsupported`).
5. **Answer consistency.** `available` agrees with `expected != 'unknown'`;
   `unanswerable` and `false_premise` items are unavailable; unavailable
   items have no `accepted` names. For available items, every non-alias
   proof claim is the sole contract winner for its (subject, predicate) at
   `as_of`. The final proof claim's object (its subject for `reverse`) must
   equal `expected`, and `accepted` must equal name plus aliases
   (`answer_mismatch`).

**The validator re-derives the answer from the proof it is given.** It never
checks the following:
- the question text, or whether the proof answers the question;
- whether proof claims chain into a connected path;
- whether an unavailable answer is really unavailable;
- whether document text expresses the annotated claim, predicate,
  subject, modality or polarity;
- the `published` field and `claims.json` `valid_from`;
- the public question schema;
- unannotated text: distractors and additional sentences.

## Results: detected / instances (30 each)

### Annotation corruptions: claims.json

| Corruption | Detected | Mechanism / note |
|---|---|---|
| Claim subject swapped (proof claim) | 23/30 | Only when the swap changes the contract winner of some answered (subject, predicate). Not detected when the new subject has the same value, or the claim is unused by any final hop. The proof subject is never compared with the question. |
| Claim object swapped, entity-valued | 30/30 | `entity_missing`: the new object's name is absent from the sentence. |
| Claim object swapped, literal-valued | 29/30 | Only through `answer_mismatch` when the claim is a final hop. Not detected for an intermediate literal (e.g. the `holds_office` title in an `indirect` question). Literal objects are never checked against text. |
| Claim predicate changed | 6/30 | No check that the predicate matches the text. Detected only if the contract outcome of an answered relation changes. |
| Relationship direction reversed (entity–entity) | 27/30 | Not detected when the claim is an intermediate hop: the reversed claim is still the sole winner of its new (subject, predicate), and both names are in the sentence. |
| `valid_from` changed (claims.json) | 0/30 | The validator uses evidence `effective_from`, never claim `valid_from`. |
| Claims of two subjects exchanged (consistent; text and answers unchanged) | 7/30 | Undetected whenever no answer depends on the exchanged relation, e.g. `settlement_kind`. |

### Proof corruptions: answers.json

| Corruption | Detected | Note |
|---|---|---|
| Proof replaced by another question's proof (expected kept) | 28/30 | The final object no longer equals `expected`. |
| **Proof + expected + accepted replaced by another question's** | **12/30** | **18/30 undetected.** E.g. a star-type question's key `binary pair` became `Siasax Collective` with that faction's proof. Any supported proof is accepted for any question. |
| Intermediate proof claim removed | **0/30** | Chain connectivity is not checked. |
| Final proof claim removed | 30/30 | The new final object differs from `expected`. |
| Proof order reversed | 22/30 | Undetected for `alias` questions, whose alias claims are skipped, and where the final claim is unchanged. |

### Question corruptions: public questions.json

| Corruption | Detected | Note |
|---|---|---|
| Entity name in question replaced by another entity of the same type | **0/30** | Question text is never read. |
| Relation wording changed (e.g. "live" → "work", "controls" → "trades with") | **0/30** | |
| `as_of` field changed (text unchanged) | 8/30 | Only when the contract answer at the new year differs or the proof is not yet visible. |
| `as_of` changed in field and text | 5/30 | As above. |
| Category relabelled (in both files) | 2/30 | Only relabelling onto `alias` changes the derivation. |
| Answer appended to the public question text | **0/30** | No leakage check on questions. |
| Extra key (`proof`) in a public question | **0/30** | The public schema is not checked by `validate-benchmark`. AC17 is checked elsewhere, by tests. |

### Answerability and answer-key corruptions

| Corruption | Detected | Note |
|---|---|---|
| **Available answer → `unknown`, available false, accepted `[]`** | **0/30** | Unavailability is never re-derived. Any answerable question can be silently turned into an abstention item. |
| `unanswerable` / `false_premise` → available, plausible value | 30/30 | The category rule. |
| Other unavailable item (disambiguation, composition near-miss, contradiction) → available, proof kept | 30/30 | `proof_unsupported`, or a mismatch with the old proof. |
| Other unavailable item → available, with a supported proof from another question | 10/30 | 20/30 undetected, e.g. a composition near-miss given `outpost`. |
| Expected and accepted changed to another entity (AC14) | 30/30 | `answer_mismatch`. |
| Expected changed, accepted left | 30/30 | |

### Evidence corruptions: evidence.json and the Year line

| Corruption | Detected | Note |
|---|---|---|
| Hedged / quoted / disputed item relabelled `asserted` | 13/30 | Text such as `"Kigoun is governed by the Glulucli," X once wrote` is accepted as an assertion. Detected only if an answer changes. |
| Denied item relabelled `asserted` | 4/30 | Same. |
| All asserted items of a proof claim → `hedged` (text unchanged) | 30/30 | `proof_unsupported`, through the contract and not the text. |
| One asserted item → `hedged` | 21/30 | Undetected when another group still supports the claim. |
| Polarity flipped | 27/30 | Through the contract. |
| `effective_from` of a proof item increased | 4/30 | Mostly irrelevant because `as_of` is later. |
| `effective_from` of a random item changed | 1/30 | |
| `published` field changed | **0/30** | Never read. It is not compared with the document's Year line. |
| Year line of a proof document moved after `as_of` | 24/30 | `proof_unsupported`. Undetected when another visible group supports the claim. |
| Year line of a random document changed | 9/30 | |
| Year line of a later document set to 0 | **0/30** | A year-7 chronicle re-dated to year 0 passes, because the evidence `effective_from` still gates the contract. Dates in the text and the Year line are not cross-checked. |

### Text and annotation corruptions (document and annotation changed consistently)

| Corruption | Detected | Note |
|---|---|---|
| Document sentence changed, annotation not updated (control, AC13) | 30/30 | `span_mismatch`. |
| **Sentence rewritten to deny the relation** ("It was never true that …"), annotation text and offsets updated, still `asserted` | **0/30** | |
| **Sentence replaced by a different relation between the same names**, annotation updated | **0/30** | E.g. "X once wrote a short essay that mentions Y in passing." is accepted as `lives_in` evidence. |
| Object name in the sentence replaced by another entity (annotation updated; claim unchanged) | 30/30 | `entity_missing`. |
| **Subject name in the sentence replaced by another entity** | **0/30** | Subjects are not name-checked. |
| **Literal object in the sentence replaced** (e.g. occupation, climate) | **0/30** | Literals are not checked. |
| Support groups of a claim merged (alternatives become jointly required) | 6/30 | |
| A multi-item support group split into singletons | 27/30 | Incidental `entity_missing`: a singleton without the object's name, e.g. a coreference opener sentence. A split whose items all name the object would pass. |
| Alias renamed in entities.json only | 14/30 | Detected only where the entity is an expected answer (`accepted`) or the object of a claim. The alias claim's literal is not compared with the entity table. |
| Aliases of two entities swapped consistently (entities, alias claims, accepted lists) | 14/30 | Incidental `entity_missing`. |

### Unannotated text and leakage

| Corruption | Detected | Note |
|---|---|---|
| **Unannotated sentence asserting a false fact about known entities** ("X lives in Y.") | **0/30** | Text outside evidence spans is not scanned. |
| **Unannotated sentence contradicting a proof claim**, in the earliest document | **0/30** | The answer key keeps the old value. A reader of the corpus would see a contradiction. |
| Claim id in a document (control) | 30/30 | `leaked_id`. |
| Entity id in a document (control) | 30/30 | `leaked_id`. |
| Family name (`dev-plain`, …) in a document | **0/30** | The spec forbids family names in documents, but the validator does not check for them. |

### Consistent but wrong: claims.json and answers.json agree with each other but not with the text

| Corruption | Detected | Note |
|---|---|---|
| **Literal claim object and every dependent answer changed together** | **0/30** | |
| Entity claim object and dependent answers changed together | 30/30 | Only through the name check: the new object's name is not in the sentence. |
| The same, choosing a new object that is named in the same sentence | 29/30 | Detected because other support groups of the claim lack the name. The one undetected instance had every group naming the new object. |

## Conclusion

The validator detects **internal inconsistency** in four places:
- between answer keys and the proof claims they cite;
- between proof claims and the access contract over the annotations;
- between annotation spans and document bytes;
- between entity-valued objects and the names in their spans.

It also detects leaked ids.

It does **not** establish semantic fidelity. Specifically, it cannot detect:
- a sentence that does not express its annotated relation, subject, literal
  object, modality or polarity, when annotation and text are edited
  together;
- an answer key that answers a different question, provided its proof is
  supported, and any change to question text;
- an answerable question relabelled unknown;
- a broken (disconnected) proof chain;
- claim `valid_from`, the evidence `published` field, and the
  plausibility of document dates;
- unannotated claims introduced by distractors or added text;
- family-name leakage and public-schema violations.

Several detections above are incidental: they occur only because another
question in the fixture depends on the corrupted relation. `VALID` should
therefore be read as **"internally consistent with its own annotations"**.
It is not evidence that the documents express those annotations, nor that
each question is answered by its key. Those properties need:
- independent text-level checks (e.g. an independent extractor for the
  deterministic grammar, or the human audit);
- a question-side check that parses the question back to (entity,
  relation, as_of) and compares it with the proof's first subject and
  relations.
