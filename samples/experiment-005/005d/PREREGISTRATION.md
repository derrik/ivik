# Experiment 005D — preregistration of the corrected representation study

**Status: frozen.** This file, `preregistration/frozen.json` and the scripts
in `scripts/` are committed before any evaluation world is generated. The
evaluation seeds are derived from the hash of the commit that adds this file
(see *Worlds*), so they cannot have been known when the file was written.

## What was done before the freeze (not evidence for the hypotheses)

- **Independent audit** (`audit/AUDIT.md`). It found and fixed the
  publication-date confound and implemented equal token budgets. It audited
  the validator, the access contract, the language, the paraphrases, the
  held-out separation and the isolation.
- **Development measurements** on the `dev` families, seeds 1–10 (results in
  `development/DEVELOPMENT.md`):
  - the 12 preregistered candidates;
  - perfect-extraction projections;
  - a pool sweep for one adapted configuration, under
    `development/SELECTION-RULE.md`, which was written before the sweep
    results were read.
- **What development was used for:**
  - debugging the harness (one defect fixed; see `audit/AUDIT.md` §7);
  - choosing the token-budget ladder and the primary budget, from oracle
    feasibility only. T=256 is the smallest budget at which every
    factorial condition is oracle-feasible for 100% of development
    questions;
  - selecting the adapted configuration.
- **What development was not used for:** no candidate algorithm and no
  frozen 005E configuration was changed.

## Worlds

- **20 evaluation worlds**, using the `heldout` families: document language
  never used in development. Size 5, mutations 4, `per_category` 5, every
  narrative level 1, standard document length. Built with
  `generate-benchmark --paired --publication matched` (study version
  `005d-corrected-1`).
- **Seeds:** `seed_i = int(sha256("ivik-005d-evaluation|<C>|<i>"), 16) %
  2**31` for i = 1…20. Here `<C>` is the full hash of the commit that adds
  this file. A seed in 1–40 is replaced by the next index after 20.
- **Every world is used.** No world is excluded after generation, unless the
  build itself fails. A failed build is recorded, and the next index is
  used.
- **Known limitation.** Held-out families separate *document* language only.
  The V3, natural and V4 question wordings are shared with development
  (`audit/language/LANGUAGE.md` §6b), and the development runs saw them.

## Conditions

| Role | Conditions |
|---|---|
| Primary factorial | `control` (template docs, V3 questions), `A` (template, natural), `B` (narrative matched, V3), `C` (narrative matched, natural) |
| Realism (secondary) | `B-delayed`, `C-delayed`: the original delayed-publication corpus, an independent realization; answer keys from the access contract |
| Challenge track (descriptive) | `v4` (delayed corpus, 14 categories) |
| Diagnostic, not competitive | `B-lex`, `C-lex`, `B-full`, `C-full`: perfect entity-lexicon and perfect relation-extraction projections of the matched corpus, built from private annotations (`scripts/project.py`) |

## Candidates (`preregistration/frozen.json`)

- **Controls:**
  - lexical: `sqlite-bm25`, `dense-hash`;
  - neural: `dense-minilm`, `dense-bge-small`;
  - explorers: `adjacency-h2`, `graph-h2`;
  - `graph-id-h2+hop+top` (graph-id);
  - `graph-h2+hop+top`.
- **Frozen Pathfinders** (005E): `graph-h2+hash+path` (primary),
  `graph-h2+bm25+path`, `graph-h2+minilm+path` (semantic ranker),
  `graph-h2+hop+path`.
- **Adapted configuration:** `hybrid-graph-hash-h2+bm25+top`, selected on development worlds by
  `development/SELECTION-RULE.md` and reported separately.

The candidate code is byte-identical to the historical reference
`0e9ff7a4`. Embeddings run on the CPU.

## Measurement

`scripts/measure.py`, as frozen:
- **Token accounting:** pinned Qwen3 tokenizer, with titles and Year lines
  counted once per delivered document.
- **Budgets:** 64, 128, 256, 512, 1024 and 2048 tokens.
- **Primary budget:** 256 tokens.
- **Packaging:**
  - non-Pathfinders: the longest fitting prefix of the depth-300 ranked list;
  - Pathfinders: the largest native-ladder selection that fits.
- **Line depths:** 1, 3, 5, 8 and 16, as a diagnostic only.
- **Archived for every candidate, condition and question:**
  - the deep list;
  - every budget-specific and depth-specific selection;
  - the Pathfinder pool;
  - the oracle and reach-oracle costs;
  - the failure class;
  - latency, plus per-corpus ingest time and peak RSS.

## Estimands and analysis (`scripts/analyze.py`)

**Common method.**
- **Metric:** complete-path recall, the share of answerable questions whose
  every proof hop has a complete support group inside the delivered
  selection. It is question-macro within a world and equal-weighted over
  worlds.
- **Uncertainty:** paired world-cluster percentile bootstrap,
  `ivik.evaluation.uncertainty.interval`, 5,000 replicates, seed 20261202,
  95% intervals. Questions are never resampled.
- **No multiplicity adjustment.** Every preregistered estimand is reported,
  whatever its sign.

**Primary.** All at recall@T256 on the 20 evaluation worlds.

- **P1 (survival).** For each frozen Pathfinder: recall in control, A, B and
  C, and the combined effect C − control.
  - **"V3 performance survives"** if C − control has a 95% CI lower bound
    above −0.10.
  - **"Largely lost"** if the upper bound is below −0.50.
  - Anything else is reported as partial.
- **P2 (attribution).** For every candidate:
  - question effect A − control;
  - document effect B − control;
  - combined effect C − control;
  - interaction C − A − B + control.
- **P3 (neural advantage).** For each of `dense-minilm` and
  `dense-bge-small` against `graph-h2+hash+path`: neural − Pathfinder in each
  condition, and the difference-in-differences (C − control)_neural −
  (C − control)_Pathfinder.
  - **"Neural methods regain an advantage"** if neural − Pathfinder in C has
    a 95% CI entirely above 0.
  - **"Pathfinder retains its advantage"** if it is entirely below 0.
  - Otherwise, "no difference detected".

**Secondary.**
- **S1.** Multi-hop recall@T256, with the same contrasts.
- **S2.** Recall curves over T64–T2048, oracle feasibility per budget, and the
  share of failures in each class.
- **S3 (mechanism, diagnostic).** For each candidate:
  - B − B-lex: the entity-recognition component;
  - B-lex − B-full: the relation-extraction component;
  - B-full − control: the residual of layout, packing and token cost.

  The same decomposition is reported for C.

  The document effect is described as "extraction" only to the extent that
  the projection contrasts show it.
- **S4 (realism).** B-delayed − B and C-delayed − C over the questions
  answerable in both conditions, plus the count of questions lost to
  publication delay. This is labelled "delayed publication, independent
  realization".
- **S5 (challenge track).** v4 recall@T256 for each of the 14 categories,
  with oracle feasibility and the number of questions. Descriptive only:
  - v4 is validated to the validator's level (`audit/validator/VALIDATOR.md`);
  - unavailable categories have no answerable questions and are reported as
    n = 0.
- **S6.** The adapted configuration, on the same estimands as P1–P3. It is
  labelled "configuration selected on dev narrative".
- **S7.** Resources: ingest time, query latency and peak RSS by corpus.

**Line-depth results** (recall@d8 and others) are diagnostics. Their
token cost differs between representations and is reported next to them.

## Deviations

Any deviation from this file is recorded in `RESULTS.md` under
"Deviations", with its reason. Frozen criteria are not changed after any
evaluation world has been generated.

## Out of scope for this preregistration

- the frontier tournament (Claude Sonnet 4.6, $10 ceiling): needs its own
  preregistration and cost estimate;
- the scaling and lifecycle studies;
- LLM-rendered prose.

Each is staged separately, if it is run at all.
