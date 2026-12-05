# Experiment 005D — independent pre-freeze audit (Priority 1)

**Audited implementation:** the Anvil implementation at `83e87af`, preserved
as the annotated tag `005d-anvil-original`. Every audit script ran before any
evaluation world was drawn. Development worlds use the `dev` families only.

**Status labels used in this directory:**

| Label | Meaning |
|---|---|
| *audit* | checks of the benchmark itself |
| *implementation test* | unit tests in `tests/` |
| *development diagnostic* | measurements on development worlds; not evidence for the hypotheses |

| Item | Sub-report | Verdict |
|---|---|---|
| 1. Publication-date confound | this file, §1; `scripts/verify_equivalence.py`, `equivalence-40-studies.log` | **Defect, fixed.** Matched factorial plus a separately labelled delayed realism condition. Independently verified. |
| 2. Equal evidence-token budgets | this file, §2; `../scripts/chronicle.py`, `../scripts/measure.py` | **Implemented**: pinned tokenizer, serialization of what is delivered, oracle ceilings and failure classes. |
| 3. Validator adversarial test | `validator/VALIDATOR.md` | Untouched benchmarks pass. The validator **checks internal consistency only**; see the detection table. |
| 4. Access contract | `contract/CONTRACT.md` | 0 wrong answer keys in 2,792. Eight specification gaps and one generator/validator divergence; none is reachable in the generated benchmarks. |
| 5. Language and distractors | `language/LANGUAGE.md` | The text expresses the annotations. **No accidental claims.** |
| 6. Paraphrases, held-out families, isolation | `language/LANGUAGE.md` | Paraphrases are equivalent and there are no leaks. **Question wording is shared across families.** |
| 7. Preservation | this file, §7 | Original tagged. V3 artifacts untouched. Every change is listed below. |

## 1. Publication-date confound

**Cause.** In the template corpus every timeless fact is in a Year-0
document. In the narrative corpus (narrative-v1), two kinds of document are
published later:
- travel logs (star, `in_system`, planet facts) are dated at a seeded year;
- biographies (occupation and other character facts) are dated after the last
  event.

A question asked at `as_of` earlier than the publication year is answerable
from the template corpus but not from the narrative corpus.

**Size.** Using the original paired layout, I counted questions with a hop
that has no visible narrative support group:

| Families | Seeds | Affected answerable questions | Hops by relation |
|---|---|---|---|
| dev | 1–20 | 77 / 480 | occupation 64/64, system 13/106 |
| heldout | 1–20 | 80 / 480 | occupation 64/64, system 16/106 |

The Anvil document reports 138/929 on its own sample. Every other relation is
unaffected.

**Fix.** The renderer gets a new setting, `NarrativeSettings(publication=...)`:
- **`delayed`** is the default and the original behaviour. Its output is
  byte-identical: this is checked by test, and the seed-1 study tree is
  identical to the one built at `83e87af`.
- **`matched`** dates travel logs and biographies at year 0, and a year-0
  biography states only what holds at year 0. Later claims reach the corpus
  through their own dated documents or the registry supplement.

`generate-benchmark --paired --publication matched` builds the corrected
layout (`ivik/narrative/study.py`), with these conditions:

| Condition | Corpus | Questions | Answer key |
|---|---|---|---|
| `control` | template | V3 | V3 |
| `A` | template | natural paraphrase | V3 |
| `B` | narrative, **matched** | V3 | V3 (identical to control) |
| `C` | narrative, **matched** | natural | V3 |
| `B-delayed` | narrative, delayed (original) | V3 | access contract; `publication_effect` per question |
| `C-delayed` | narrative, delayed | natural | access contract |
| `v4` | narrative, delayed | V4 natural | V4 (unchanged generator) |

The primary factorial is control / A / B / C. The delayed conditions are a
separately labelled realism condition. Questions whose facts are not yet
published at `as_of` become `unknown` there (`publication_effect:
not_yet_published`).

**Verification.**

1. **Build-time check.** `build_study` fails unless every control answer is
   reproduced under the access contract on the matched corpus. 240 builds
   passed:
   - seeds 1–40;
   - both family sets;
   - size/mutations 5/4, 3/4 and 7/6.
2. **Independent verifier.** `scripts/verify_equivalence.py` imports nothing
   from `ivik.narrative` or `ivik.runner`. It re-implements the contract from
   the specification and also checks that each evidence span is present
   verbatim at its address. Results, from `equivalence-40-studies.log` (dev
   and held-out seeds 1–20):
   - **template** support: 960 / 960 answerable questions;
   - **matched narrative**: 960 / 960. The canonical claim is established by
     a complete visible asserted group, and the contract winner equals the
     V3 answer;
   - **delayed narrative**: 803 / 960. The 157 questions without an
     established claim are exactly the 157 that the delayed answer keys mark
     `not_yet_published`. No question has a *different* answer.
3. **No early "until" statements.** No evidence item in any matched or
   delayed corpus describes an ended state in a document dated before the
   end. Likewise, no item has an `effective_from` later than its document's
   year (24,487 items). This closes the risk the contract audit raised for
   matched mode (`contract/CONTRACT.md`, recommendation 1). Matched
   biographies omit the "Until year E" forms.

**Caveat on the realism contrast** (`language/LANGUAGE.md`, defect 1). The
matched and delayed corpora are independent renderings of the same world:
- only about 30% of matched evidence items have the same text in the delayed
  corpus;
- no document is identical between the two.

B-delayed − B therefore combines publication timing with an independent
realization of the surface language. I report it as "delayed publication,
independent realization". It is not used in the primary factorial.

## 2. Equal evidence-token budgets

**Tokenizer.** The pinned Qwen3 tokenizer (`Qwen/Qwen3-Embedding-0.6B`,
revision `97b0c614`, `tokenizer.json` sha256 `def76fb0…b50a`), without
special tokens. This is a real subword tokenizer of a current model family.
Names cost about 2× their word count (for example, "Kriakroth Griapeith"
plus a short clause is 19 tokens for 9 words).

**What is counted.** A selection is serialized as it would be delivered:
- for each distinct document, in order of first appearance, its title line
  and `Year:` line, once;
- then each selected line.

The cost is the sum of the token counts of those pieces, tokenized
separately so that it is additive and the oracle is exact.

**Packaging, identical for every candidate.**
- **Non-Pathfinders:** the longest prefix of the ranked list (depth 300)
  whose cost is ≤ the budget.
- **Pathfinders:** the unmodified selector is asked for its own token-budget
  selections on a fixed ladder of native whitespace-word budgets (4 to
  2048). The delivered selection is the one from the largest native budget
  whose evaluator cost is ≤ the budget. No private information is used.
- **Line depths** (1, 3, 5, 8, 16) are kept only as a diagnostic.

**Budgets.** 64, 128, 256, 512, 1024 and 2048 tokens. The corpus sizes on
dev seed 1:
- template corpus: 3,669 tokens;
- narrative corpora: 21,053 (matched) and 21,723 (delayed).

**Oracle ceilings** (evaluator side, `chronicle.min_cost`). Over all
combinations of one support group per hop, the minimum serialized token cost
and the minimum line count of a complete evidence path:
- **corpus level** is oracle feasibility;
- **reach level** is restricted to the candidate's own pool or depth-300
  list.

Development oracle feasibility on 10 dev worlds:

| Condition | T=64 | T=128 | T=256 |
|---|---|---|---|
| control / A | .983 | 1.000 | 1.000 |
| B / C | .629 | .950 | 1.000 |
| B-delayed / C-delayed | .618 | .942 | 1.000 |
| v4 | .529 | .916 | .993 |

**Failure classes** for an answerable question not completely covered at
budget T (`measure.classify`):

| Class | Condition |
|---|---|
| `infeasible` | no complete path costs ≤ T, even for the oracle |
| `retrieval` | no hop has a complete support group in the candidate's reachable pool |
| `traversal` | some hops, but not all, are reachable |
| `budget` | all hops are reachable, but no reachable complete path costs ≤ T |
| `selection` | a reachable complete path fits in T, but the delivered selection misses it |

For non-Pathfinders, the reachable pool is the depth-300 list, so
`selection` means ranking.

**Extraction** is not inferred from these classes. It is measured directly
by the diagnostic perfect-extraction projections (`../scripts/project.py`;
Priority 3).

## 3. Validator (`validator/VALIDATOR.md`)

54 corruption types were applied, 30 instances each, on dev and held-out
seeds 1–10. The validator reliably detects:
- swapped answer values;
- swapped claim objects;
- span-text edits that are not mirrored in the annotation;
- leaked ids.

It does **not** detect:

| Corruption | Detected |
|---|---|
| Question entity or relation wording changed | 0/30 |
| Answerable question relabelled unknown | 0/30 |
| Intermediate proof claim removed | 0/30 |
| Consistent rewrites of text plus annotation (negation, relation, subject, literal) | 0/30 each |
| Unannotated false sentences | 0/30 |
| Family-name leaks | 0/30 |
| Re-dating a document to year 0 | 0/30 |
| Predicate changed in claims | 6/30 |

**Conclusion.** `VALID` certifies internal consistency between answers,
proofs, annotations and span addresses. It does not certify that the text
expresses the claims or that a key answers its question. For the paired
factorial, those gaps are closed by three independent checks:
- the equivalence verifier (§1), which parses each question with the V3
  parser and re-derives the answer from the world;
- the language audit (item 5);
- the paraphrase audit (item 6).

**v4 remains certified only to the validator's level, plus the language
audit.** No independent v4 question parser exists. Its category results are
reported as a challenge track with that caveat.

## 4. Access contract (`contract/CONTRACT.md`)

- 28 hand-built fixtures: 19 PASS, 8 CONTRACT-GAP, 1 DIVERGENCE, 0 BUG.
- On 40 generated benchmarks: **0 wrong answer keys among 2,792**.

The gaps are:
- multi-valued predicates under "latest wins";
- "latest wins" also applied to immutable predicates;
- whether a reassertion overrides a denial;
- "Until year E" with the replacing document not yet visible;
- undated present-tense conflicts.

The divergence is whether a partially visible multi-item denial refutes a
claim. The generator says no; the validator says yes.

None of these cases occurs in a generated answer key. The relevant `valid_to`
case cannot arise in matched mode (§1.3). The recommendations are recorded
for a future contract version and are **not** applied: changing the contract
now would alter v4 answer keys after the audit.

## 5–6. Language, paraphrases, held-out separation, isolation (`language/LANGUAGE.md`)

**What holds:**
- Every support group (14,686) names its subject and object, and every
  modality wrapper is present.
- 6,230 entity mentions fall outside evidence spans. They reduce to 8
  benign templates (copyist/index distractors and letter salutations). There
  are **no accidental claims**.
- Written dates agree with annotated dates.
- All 700 control/natural question pairs are semantically equivalent.
- Claim-bearing sentence templates are disjoint between dev and held-out
  families.
- No ids, family labels or annotation vocabulary appear in 9,913 public
  files.
- Workers receive only the corpus `.md` files, the question text and
  `as_of`.

**Limitations carried into the preregistration:**
- **Question wording is shared** across dev and held-out families: the 19
  V3 forms, the 69 natural forms and the V4 forms. Held-out families test
  unseen *document* language only.
- Filler, distractors and titles come from a shared pool.
- 306 biography titles name an occupation ("Portrait of a navigator") without
  annotation. Change sentences imply the previous state without annotating
  it. Both can only make coverage scores conservative, because they are
  unscored extra support.
- `category` is a public field, as in V3. Candidates never receive it.

## 7. Preservation and changes

- Tag `005d-anvil-original` → `83e87af`. `ivik/narrative/paired.py`,
  `benchmark.py`, `contract.py`, `families.py`, `overlay.py`,
  `validation/narrative.py` and the runner are **unchanged**.
- V3 artifacts and the historical candidate algorithms are untouched.

Changes:

| File | Change |
|---|---|
| `ivik/narrative/render.py` | `publication` setting (`delayed` by default, byte-identical; `matched`) |
| `ivik/narrative/study.py` (new) | corrected study layout; contract-derived delayed answer keys; build-time matched-equivalence check |
| `ivik/cli.py` | `--publication matched` for `generate-benchmark --paired`; without it the original five-condition layout is built unchanged |
| `tests/unit/test_narrative_study.py` (new) | 8 implementation tests |
| `samples/experiment-005/005d/scripts/` | evaluator, measurement, projection and analysis scripts; these are not part of `ivik` |

**Harness defect found and fixed during development, before any evaluation
world existed.** In `measure.run_candidate`, a per-question local variable
named `oracle` shadowed the `oracle` flag. In `--oracle` runs, every group
after the first therefore ingested the unprojected corpus. Normal runs were
unaffected, because the flag was false and the public corpus was always used.
This was confirmed by direct worker tests. The parameter is now named
`projection`, and the affected development oracle runs were repeated.
