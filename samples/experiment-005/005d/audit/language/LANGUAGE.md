# 005D audit, items 5 and 6: language, distractors, dates, paraphrases, family separation, isolation

**Scope.** These checks fill the gaps the validator audit found (`../validator/VALIDATOR.md`). The validator never checks that text expresses a claim, never reads question text, never scans text outside evidence spans, and does not enforce the family-name rule.

**Data.** 24 corrected studies, built with `generate-benchmark --paired --publication matched`:
- dev and heldout families;
- seeds 1–10 at size 5, mutations 4;
- seeds 31–32 at size 7, mutations 6.

Each study is checked on both narrative corpora: matched (B/C) and delayed (B-delayed/C-delayed/v4).

**Code under test.** The uncommitted 005D working tree on top of `83e87af`. The scripts in `scripts/` import nothing from `ivik.narrative`. The cue lists in `lexical.py` were written from predicate names before reading `families.py`. Raw outputs are in `raw/` and the summary in `results.json`.

Re-run with `python3 scripts/<name>.py OUT.json STUDY_DIR...`. `show.py STUDY matched|delayed DOC...` prints a document with its annotations inline.

## 5a. Do evidence spans express their claims?

The automatic check covered 14,686 support groups (`lexical.py`).

| Check | Result |
|---|---|
| Group names its subject (name or alias) | 14,686 / 14,686. Pronoun and office-title groups always include a naming item. |
| Group names its object (name, alias or literal) | 14,686 / 14,686 |
| Own predicate cue present | 2,856 flags. All are cue-list gaps from paraphrastic family forms, listed below. Each flag was read as a skeleton (`raw/lexical.json` `flagged_unique_texts`), and every one expresses its claim. |
| Non-asserted items carry their modality wrapper | 309 / 309. These are hedged, quoted, disputed and denied items in all four families. |
| Asserted items containing hedge, quote or denial words | 0 / 15,440 |
| Pronoun gender consistent per character | 647 characters, 0 inconsistent. The 13 apparent "it" cases are the expletive "It is in X that…". |
| Office titles used for coreference are unique | Yes: one holder per title per world |

Examples of the paraphrastic forms behind the cue-list gaps:
- "first saw daylight in" (`born_in`);
- "carries the colours of" (`member_of`);
- "is the one wearing the chain of" (`holds_office`);
- "is entered in the rolls by the calling of" (`occupation`);
- "holds a card from" (`member_of_institution`);
- "Look up from X and you will see a red giant" (`star`);
- "Head to X if you want the Y" (`located_in`);
- "are on speaking terms" (`diplomatic_relation`);
- "Plenty of people simply say A when they mean B" (`alias`);
- "swapped A for B" (`lives_in`);
- "handed X over to" (`controlled_by`);
- "took over X from Y" (`led_by`);
- "presided over … until the Nth year" (`led_by`);
- "Among those living in X were …" (`lives_in`);
- "It is possible that" / "Word on the street is that … nobody will swear to it" (hedged);
- "others firmly reject it" / "call that nonsense" (disputed);
- "The rolls refute the claim that" / "it is simply false that" (denied).

**False claims with asserted evidence.** There are 63 `born_in` items, by design: the conflicts level puts an incorrect birthplace in a letter, which drives the contradiction category. The remaining false claims are disputed (96 items) or denied (48 items).

**Manual reading.** I read 12 documents:
- dev-1, matched: biography, travel log, registry extract, chronicle, journalism and letter;
- heldout-1, delayed: archival and gazette biography, gossip, register of offices, institution review, registry supplement and travel log.

Every annotated sentence states its claim with the annotated modality. Change sentences ("A swapped X for Y", "handed X over to Y", "took over F from P", "replaced P as leader") also imply the previous state. That previous state is not annotated on the change sentence. It is always true and has its own evidence elsewhere, so this is a missing alternative support group, not a false claim. For coverage scoring this is conservative: a delivered change sentence does not count as evidence for the old state.

## 5b. Unannotated text

Every sentence outside the evidence spans that names a known entity was scanned (`unannotated.py`, 6,230 sentences). They reduce to 8 skeletons:
- the six distractor templates: "The name `<E>` is written in a different hand…", "Someone has pencilled a question mark beside the name `<E>`.", "The index of this volume lists `<E>` twice.", "The copyist paused over the spelling of `<E>`.", "A later reader underlined the name `<E>` in this copy.", "An old catalogue card refers to `<E>` without further detail.";
- letter salutations "Dear `<E>`," and sign-offs "Yours, `<E>`".

**Accidental claims: 0.** No unannotated sentence contains a claim literal: no occupation, climate, star type, settlement kind or office title (0 hits). Filler sentences such as "the night watch kept their usual hours" name no entity.

**Similar-name distractors.** 106 distractor mentions name `nch-*` similar-name characters, always in the same six metadata templates. They sometimes sit in the same paragraph as claims about a namesake, for example "The copyist paused over the spelling of Kriakroth Griapeith" inside Kriakroth Ploasnoal's biography. This is intended ambiguity pressure, not a claim.

**Titles carry unannotated content.** 306 biography titles of the form "Portrait of a `<occupation>`" or "The years of a `<occupation>`" state the subject's occupation. All 306 are correct, and none is annotated. The 005D token serialization delivers the title header with every selected line, so this is an unannotated occupation channel. 71 of these titles read "a engineer" or "a archivist" (cosmetic).

## 5c. Dates

Script: `dates.py`. Of 15,749 evidence items, 1,260 contain a written date ("year N", "the Nth year", "N years after the founding", "until …").

| Check | Result |
|---|---|
| `effective_from` > document Year | 0 |
| `effective_to` > document Year | 0 |
| `published` ≠ the Year line | 0 |
| Year written in text > document Year | 0 |
| Written date ≠ annotated `effective_from` / `effective_to` | 0 |

All 80 apparent date mismatches are explained:
- 58 are office-title coreference prefixes ("X became First Surveyor in year 6. The First Surveyor lives in …"), whose date is the office claim's start;
- 19 are "before year N" end forms;
- 3 are number words my parser missed ("twenty-two").

## 6a. Paraphrase equivalence

Both wordings were parsed with independent regexes (`paraphrase.py`). All **700 / 700** control↔A pairs are equivalent: same relation chain, same entity, same year, same `as_of` and same category. 0 were unparsed, and 236 pairs are undated, timeless facts. B, C, B-delayed and C-delayed question files are byte-identical to control and A.

**Type constraints loosened, answer unchanged.** Only one value of the dropped type can answer, so the answer is unaffected:
- "under whose control was X" for "which faction" (20 pairs);
- "who had control of the settlement X called home" (22 pairs);
- "where was X making a home" / "where could X be found living" for "in which settlement" (72 pairs).

Dated natural forms use the past tense ("In year N, who was at the head of…"), whereas V3 uses "As of year N: … present tense". The two are equivalent.

## 6b. Held-out family separation

Script: `families_overlap.py`. Sentences were reduced to skeletons by masking entities, literals and numbers.

- **Claim-bearing sentence skeletons:** dev-narrative 102, dev-plain 92, held-archival 61, held-gazette 59. **Shared between dev and held-out: 0.** No held-out evidence item uses a dev template.
- **Filler, distractors and document framing are shared between the families** by design. They come from one pool: 9,335 identical unannotated sentences occur in both. The only family-only sentence with count ≥ 8 is one random filler combination.
- **Titles are shared:** 40 of 40 title skeletons are identical in dev and held-out corpora.
- **Question language is not family-separated:**
  - control: 19/19 forms shared;
  - A/C natural paraphrases: 69/69 forms shared;
  - v4: 310 masked forms shared (dev 391, heldout 383 distinct).

  "Held-out families" therefore means held-out **document claim language** only. Development runs on dev worlds see the exact question wordings used in evaluation. Any configuration choice tuned on dev seeds can fit A/C/v4 question phrasing; it cannot fit held-out document phrasing.

## 6c. Candidate isolation and leakage

Script: `leakage.py`. It scanned 9,913 public files (corpora and question files of all 7 conditions in 24 studies):

| Check | Result |
|---|---|
| Entity or claim ids, and id-shaped tokens (`sys-`, `pla-`, `set-`, `chr-`, `fac-`, `nch-`, `ins-`, `exp-`, `clm-`) | 0 |
| Family labels, annotation vocabulary (`claim_id`, `support_group`, `modality`, `polarity`, `effective_*`, `annotation`, `private`, `renderer`, `narrative-v1`, `family`, `seed`) | 0 |
| Public question keys | Exactly `{id, category, question, as_of}` in every condition |
| Public file names | Only `doc-NNNN.md` and `questions.json`. Numbering follows publication-year order. Names encode neither family nor kind. |
| Worker contents | `CandidateProcess.ingest` copies only `corpus/*.md` (symlinks rejected). `search` and `search_multi` send only the query term and `as_of`; `answer` sends only question and `as_of`. |

**`category` is public, as in V3.** It is an evaluator label. In v4 it names `unanswerable`, `false_premise`, `contradiction` and others, so it reveals answerability if a reader is given it. Retrieval workers never receive it. Any reader or frontier harness must likewise withhold it.

**Titles reveal document kind** ("The life of X", "Register of offices", "Rumours and corrections"). They do not reveal family, because the titles are identical across families. Biography titles also reveal occupation (5b).

**B vs B-delayed are not the same text re-dated.**
- Of 1,424 matched and 1,427 delayed documents, **0 are identical**, even ignoring the Year line.
- Only 2,220 of 7,495 matched evidence items (30%) have the same claim with identical text in the delayed corpus.
- The cause is `ivik/narrative/render.py:619`, which appends `":matched"` to the renderer RNG key. Even without the suffix, the biography unit changes in matched mode would shift the RNG stream.
- Consequently, B-delayed − B (and C-delayed − C) measures **delayed publication plus an independent re-sampling** of forms, packing, filler, distractors and titles. It is not a pure publication-timing contrast.

## Defects and observations

**Real defects (none invalidates the primary factorial):**
1. **B-delayed and B are independent realizations** (6c), so the delayed-vs-matched difference confounds publication timing with rendering variance. Fix options:
   - keep the RNG key and draw each document from its own seeded RNG (for example, keyed by document kind and subject), so that matched and delayed differ only where publication requires;
   - or report the realism condition only as "delayed publication, independent realization", without attributing B-delayed − B to timing alone.
2. **Question language is shared between dev and held-out worlds** (6b). Held-out separation applies to document language only, and the preregistration must say so. A/C question paraphrase forms (69) and v4 frames are seen during development.
3. **Unannotated occupation in biography titles** (306 titles). The title is a second occupation channel delivered with the header. It is invisible to coverage scoring, so it biases coverage downward, never upward. Also 71 "a `<vowel>`" grammar slips.
4. **Change sentences imply the previous state without annotating it** (5a). These are missing alternative groups for old-state claims, again conservative for coverage.

**Benign or by design:**
- every evidence group names its subject and object;
- all modality wrappers are present and asserted items are clean;
- dates are consistent;
- the 0 accidental claims and the 8 distractor templates;
- the similar-name distractors;
- the 700/700 equivalent paraphrases (with loosened type words);
- claim language is fully separated across families (0 shared skeletons);
- no ids or labels reach public files;
- `category` is public, as in V3, and is not sent to workers.
