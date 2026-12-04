# Experiment 005D — benchmark realism: scoped follow-up plan

**Status: not executed.** The 005 objective allows 005D to be staged: "If
this track becomes substantial enough to require its own implementation
milestone, deliver a scoped follow-up plan rather than compromising the
integrity of the primary experiments." It does. It needs a new, separately
versioned benchmark generator, a renderer with fidelity verification, and a
validator for free-form evidence. None of these exist in IVIK today. Writing
them inside this experiment would have meant changing `ivik/` after the
005A freeze. The plan below is the follow-up milestone.

## Why 005A–C motivate it

- **The graph explorers depend on template forms.** They extract edges with
  six regular expressions, and identity comes from document headings. On
  the template corpus extraction is exact for every rendered relation
  (005A, 7,200 edge-years). Planet control is the exception: it is wrong
  only because the corpus never re-renders it. Paraphrased relations, or
  entities without their own document, would break extraction. Hub deletion
  in 005B measures the second dependency directly.
- **The V3 namer prevents collisions.** Names never share words or
  substrings, so the alias and nested-name fixes from the audit
  (`../audit/AUDIT.md`) are untested on benchmark data.
- **Scaling may matter.** Similarity retrieval lost multi-hop recall as
  worlds grew, while traversal held (005A scaling, descriptive). A realistic
  corpus with distractors is the natural place to test whether that
  survives contact with prose.

## Deliverables

1. **Benchmark track `V4-narrative`, separately versioned.** V3 is
   unchanged; the existing `benchmark_version` field selects the track.
   - Same world simulator and canonical state, plus:
     - optional aliases (registered names, epithets);
     - similar names for distinct entities, such as shared surnames and
       name prefixes;
     - three- and four-hop question templates, e.g. person → settlement →
       planet → system → star, and person → faction → leader → residence.
   - Questions keep V3's categories and answer keys, plus `alias`,
     `indirect`, `conflict` and `hop3+` categories.
2. **Narrative renderer** (`ivik/render/narrative.py`):
   - multi-fact documents of 200–600 words: chronicles, census extracts,
     travel logs, faction histories;
   - several linguistic forms per relation;
   - historical accounts that state obsolete facts with their dates;
   - plausible distractors about other entities;
   - explicitly hedged or conflicting accounts.

   There are two rendering modes:
   - **(a) Deterministic grammar.** Seeded templates with many paraphrase
     forms. This is the default, fully reproducible mode.
   - **(b) LLM-rendered**, admitted only after fidelity verification (item
     3).
3. **Fidelity verification for LLM-rendered prose.**
   - Every rendered document carries the canonical fact list it was asked
     to express.
   - An independent check, a different model call or a deterministic
     matcher plus a human-audited sample, extracts the asserted facts.
   - A document is admitted only if:
     - it asserts every requested fact;
     - it asserts no unrequested fact about known entities;
     - its stated dates match.
   - Rejected documents are regenerated or replaced by grammar renderings.
     The rejection rate is reported.
4. **Evidence validator for prose.** `FactIndex` parses template lines
   only, so V4 needs per-sentence fact annotations emitted by the renderer:
   `(document, line) → facts`. The validator then checks, as V3 does, that
   every question is answerable from the evidence actually supplied and
   that unanswerable questions have no support.
5. **Robustness comparison.**
   - **Arms:** representative architectures from 005A/005C:
     - bm25;
     - dense-minilm;
     - dense-bge-small;
     - graph-h2;
     - adjacency-h2;
     - hybrid-graph-hash-h1;
     - gated-hash.

     These run retrieval-only over ≥ 20 fresh V4 worlds at the same
     depths.
   - **Optional frontier arms:** a small frontier comparison
     (`json-schema` protocol) under its own budget.
   - **Reporting:** results are reported separately from V3. No pooled
     V3/V4 numbers.

## Questions it should answer

- How much of graph traversal's reachability (100% of paths at unlimited
  depth on V3) survives paraphrase, and how much survives aliases and
  similar names?
- Does dense retrieval's multi-hop deficit widen with distractor prose?
- Can a sufficiency gate detect unanswerable questions when the entities
  exist but the relation is never stated?
- Do historical accounts produce stale retrieval?

## Effort and dependencies

| Part | Estimate |
|---|---|
| Generator and grammar renderer | ≈ 1–2 days |
| Annotation-based validator | ≈ 1 day |
| LLM rendering and fidelity check | ≈ 1 day plus API budget for rendering and verification, estimated separately |
| Retrieval study | runs in under an hour on this machine |

The work needs a decision on whether LLM-rendered documents are in scope, and
if so, their budget. It should also be decided before freezing whether
explorers may use a relation extractor other than the template regexes.
Without one, the result on prose is predictable: extraction fails.
