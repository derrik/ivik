# IVIK — Experiment 005D: The Chronicle

## Research objective

Design and implement a substantially more realistic, independently validated knowledge benchmark to determine whether IVIK's successful retrieval and knowledge-composition architectures generalize beyond template-generated factual statements.

IVIK is an independent, local-first, architecture-neutral, mutable knowledge engine intended to serve frontier intelligence.

The objective is not to improve any particular retrieval architecture. It is to build a more demanding scientific instrument capable of exposing weaknesses in all architectures, including our current best-performing Pathfinder candidates and future neural memory systems.

Repository: https://github.com/derrik/ivik

Review:

- Experiment 005 executive summary.
- `samples/experiment-005/005d/SCOPE.md`.
- Experiment 005E executive summary and individual reports.
- The existing V3 world generator, renderer, benchmark generator, validator, scoring contracts, candidate interfaces and isolation mechanisms.

Use commit `0e9ff7a4511ff84511af3eed6837102898f09624` as the historical Pathfinder reference.

## Motivation

Experiment 005E established that:

- Connected-path selection achieves 100% complete-path recall on the V3 benchmark within five evidence lines.
- This performance persists in tested worlds containing up to 100 star systems.
- The hash-ranked Pathfinder achieves 168/168 factual answers and 35/35 multi-hop answers with Claude Sonnet 4.6.
- It matches full-corpus factual accuracy while consuming 8.6 times fewer input tokens.
- Its success depends substantially on lexical concept coverage combined with connectivity.
- Removing lexical coverage dramatically degrades multi-hop recall.
- The graph extractor depends on recognizable relationship templates.
- Entity identity and alias resolution remain limited.
- More complete evidence increases unsupported inference on certain false-premise questions.

These results are encouraging but limited to V3's synthetic linguistic conventions.

We must now establish whether the mechanisms generalize.

## Central research questions

1. Does connected-path selection retain its advantage when knowledge is expressed in realistic natural language?
2. How much do current architectures depend on recurring document and question templates?
3. Can knowledge be recovered when entities are referenced indirectly or ambiguously?
4. Can architectures compose knowledge across documents, historical periods and linguistic styles?
5. Can mutable knowledge remain accurate when corrections are expressed naturally rather than as standardized event statements?
6. Which failures arise from extraction, entity resolution, retrieval, traversal, evidence composition or frontier reasoning?
7. Does realistic prose change the relative advantages of symbolic, lexical and neural architectures?

## Part I — V4 narrative benchmark

Introduce a separately versioned benchmark track, `V4-narrative`.

Preserve V3, all historical configurations, scoring contracts and experimental archives without modification.

Where practical, generate V3 and V4 representations of the same canonical world so differences can be attributed to information presentation rather than underlying world complexity.

### Canonical world

Retain the deterministic procedural science-fiction universe.

Extend it where necessary to support:

- Characters, settlements, planets, star systems and factions.
- Political organizations and institutional roles.
- Personal and institutional relationships.
- Historical events and changing political control.
- Scientific expeditions and discoveries.
- Commercial and diplomatic relationships.
- Migration, travel and changes of residence.
- Multiple independent sources describing the same event.
- Aliases, titles, epithets and alternative names.
- Distinct entities with similar or overlapping names.
- Relationships requiring three, four or more reasoning steps.

Maintain stable internal entity identifiers independent of names and documents.

Canonical simulator data is evaluator-only and must never be exposed to competitive retrieval candidates.

## Part II — Separate truth from information

Explicitly distinguish four layers:

1. Canonical world state: what is objectively true in the simulated universe.
2. Source claims: what a particular document asserts.
3. Available knowledge: what can be established from the documents visible at a given time.
4. Expected answer: what a justified reader should conclude given that available knowledge.

These layers must not be conflated.

A character may know something that has never been documented. A historical record may contain obsolete information. A witness may make an incorrect claim. Two sources may disagree.

Questions must be evaluated against the intended information-access contract, not automatically against omniscient simulator truth.

Distinguish:

- Supported facts.
- Unknown facts.
- Contradictory claims.
- Historical facts.
- Superseded facts.
- Incorrect premises.
- Conclusions requiring unsupported assumptions.

Do not require candidates to know which source is objectively correct unless sufficient evidence or an explicit source-precedence rule permits that conclusion.

## Part III — Narrative document generation

Create a corpus renderer capable of expressing canonical facts in multiple document genres.

Include representative document types such as:

### Historical chronicles

Accounts of political transitions, wars, discoveries, institutional changes and historical figures.

### Biographies

Personal histories, employment, affiliations, relocations and relationships.

### Correspondence

Letters, diplomatic communications, personal messages and institutional memoranda containing relevant information incidentally.

### Administrative records

Census reports, membership registries, appointments, settlement records and commercial documents.

### Travel logs

Expedition records, descriptions of places, encounters and routes.

### Scientific reports

Research observations, discoveries, competing hypotheses and institutional affiliations.

### Journalism and commentary

Reports containing background information, attributed claims, competing accounts and potentially incorrect assumptions.

Documents should generally contain several facts rather than one standardized assertion per line.

Support realistic document lengths, initially approximately 200–600 words, with longer documents as separately measured stress conditions.

Avoid making every document heading correspond to a canonical entity.

An entity may appear only inside another entity's biography, correspondence or historical account.

### Rendering modes

Implement two separate rendering tracks.

#### Track A — Deterministic grammar

The primary benchmark must remain completely reproducible without external inference.

Implement seeded narrative generation with multiple linguistic realizations of each relationship.

Support:

- Active and passive constructions.
- Reordered clauses.
- Synonymous predicates.
- Embedded and subordinate clauses.
- References through titles and aliases.
- Pronouns and local coreference.
- Facts stated across multiple sentences.
- Distractor information.
- Dates expressed in different natural forms.
- References to historical rather than current conditions.

Example canonical relationship:

`person_A lives_in settlement_B`

Possible narrative realizations:

- A currently resides in B.
- Following her appointment, A established a permanent home in B.
- B has been A's home since the end of the expedition.
- After leaving C, A settled in B.
- The expedition leader returned to B, where she has lived ever since.

These examples are illustrative, not an exhaustive grammar or required extraction vocabulary.

Use multiple independently authored linguistic families.

Hold out entire rendering families from development to test generalization beyond known templates.

#### Track B — Optional LLM-rendered narrative

Implement an optional mechanism for rendering canonical source claims into more natural prose using a language model.

LLM rendering is not required for the primary deterministic benchmark.

Any generated document must undergo fidelity validation before admission.

Archive:

- Rendering prompts.
- Model identifiers and settings.
- Source claims supplied to the renderer.
- Raw generated documents.
- Validation results.
- Rejection reasons.
- Regeneration attempts.
- Token consumption and financial cost.

Once admitted, the exact rendered documents become immutable benchmark artifacts.

Do not require live model calls to replay an archived benchmark.

Do not execute paid rendering or inference automatically from the Anvil implementation environment.

## Part IV — Information provenance and independent validation

Implement evaluator-side evidence annotations that establish which textual passages support each claim.

Annotations must identify:

- Document identifier.
- Text span or sentence range.
- Canonical claim identifier.
- Assertion polarity.
- Source attribution.
- Effective time or validity interval.
- Publication or availability time.
- Whether the claim is asserted, denied, quoted, hedged or disputed.

Allow several passages to jointly support a single claim.

Allow multiple alternative passages to independently support the same claim.

Distinguish jointly required evidence from interchangeable supporting evidence.

The evidence oracle must account for these distinctions.

### Independent validation

Do not treat the renderer's declared intent as proof that its output actually expresses the intended claims.

For deterministic rendering:

- Independently validate rendering rules using fixtures and automated tests.
- Verify exact entity references and temporal semantics.
- Include an independently authored validation corpus.
- Test for accidental assertions introduced by distractors or linguistic composition.

For LLM rendering:

- Use an independent fidelity-verification procedure.
- Detect omitted claims, added claims, incorrect names, dates and relationships.
- Reject ambiguous passages when they cannot be reliably annotated.
- Report validation and rejection rates.
- Prepare a human-audit procedure for representative documents.

An LLM verifier is fallible. Its agreement must not be described as a mathematical proof of semantic fidelity.

Keep annotations, canonical identifiers, supporting paths and expected answers in the evaluator's private environment.

Candidates receive only permitted corpus text, ordinary public document metadata and the query.

No hidden claim identifiers, synthetic generator metadata, annotation maps or benchmark-specific answer hints may be supplied.

## Part V — V4 question generation

Retain the V3 question categories where applicable:

- Direct recall.
- Paraphrase.
- Reverse lookup.
- Correction.
- Multi-hop.
- Unanswerable.

Add separately reported categories for:

### Alias resolution

Questions refer to an entity using a title, nickname, historical name or alternative spelling.

### Entity disambiguation

Multiple entities have similar names, and the question supplies contextual information identifying the intended one.

Include genuinely ambiguous questions for which clarification or abstention is appropriate.

### Indirect reference

Questions identify entities through their roles, relationships or prior descriptions rather than their canonical names.

### Long-distance evidence composition

Questions require evidence from multiple documents and several relationships.

Include two-, three-, four- and optional five-hop questions.

### Temporal reasoning

Questions ask about different historical states, repeated changes, corrections and current knowledge.

### Cross-document coreference

The necessary evidence refers to an entity differently across documents.

### Contradictory evidence

Sources disagree.

Expected behavior must be explicitly defined by the benchmark's information-access and source-precedence contract.

### False-premise and unsupported-inference questions

Include plausible questions that cannot be justified by available evidence.

Construct difficult near-miss cases where a plausible connected path exists but does not establish the requested relationship.

For example, a faction controls a settlement and a person leads the faction, but nothing establishes that the person personally leads the settlement.

Include both answerable and unanswerable examples with similar surface forms and relationship structures.

Avoid letting a particular question template, entity type or vocabulary trivially reveal whether the question is answerable.

The more extensive epistemic treatment of these cases belongs to a subsequent experiment, but V4 must provide the necessary benchmark foundations.

## Part VI — Controlled difficulty and causal attribution

Realism introduces many variables simultaneously. Do not change all of them and then attribute a performance difference vaguely to realism.

Implement independently configurable difficulty dimensions:

1. Linguistic variation in evidence.
2. Linguistic variation in questions.
3. Document length.
4. Distractor density.
5. Entity-name ambiguity.
6. Alias and coreference frequency.
7. Relationship depth.
8. Historical complexity.
9. Contradictory or incomplete information.

Create a paired representation study using the same underlying worlds, facts and equivalent questions:

| Condition | Documents | Questions |
|---|---|---|
| Control | V3-style factual statements | V3-style |
| A | V3-style factual statements | Natural paraphrases |
| B | Narrative documents | V3-style |
| C | Narrative documents | Natural paraphrases |

This factorial design is essential for distinguishing extraction failures from failures caused by question-language variation.

Run additional ambiguity, distractor, relationship-depth and temporal stress conditions separately.

Preserve an immutable mapping between corresponding questions across representations.
