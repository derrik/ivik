# IVIK Experiment 005D — "The Chronicle": results

Run on weaver, 2026-12-05.
- **Preregistration (freeze):** commit `a5790c8`.
- **Evaluation driver fix:** commit `2601e85` (deviation 1).
- **Follow-up plans:** commit `857cd7c`, written before any evaluation result was read.

The primary evaluation numbers below come from `evaluation/analysis/evaluation.json`, produced by
`scripts/analyze.py`, and are tabulated in `evaluation/analysis/tables-T256.md`.

**Method.**
- **Intervals:** 95% paired world-cluster percentile bootstrap, 5,000
  replicates, seed 20261202, over 20 held-out evaluation worlds.
- **Data:** held-out document families. 480 answerable questions per V3-style
  condition (24 per world).
- **Primary measure:** complete-path recall at a matched serialized
  evidence budget of T = 256 tokens, using the pinned Qwen3 tokenizer.

## Executive summary

**Chronicle (005D) is complete.** Three studies:
- the primary retrieval study: 20 held-out worlds, preregistered;
- the bounded scaling study: sizes 10 and 20, 5 worlds each, descriptive;
- the frontier reader tournament: Claude Sonnet 4.6, 10 worlds,
  preregistered. It cost $8.16 of its $10 ceiling, and every call was
  independently verified (`frontier/RESULTS-FRONTIER.md`).

### Preregistered findings

**Retrieval** (20 worlds, recall@T256, condition C).
- **The frozen Pathfinder lost all of its V3 performance:** 1.000 → 0.000,
  at every budget.
- **Cause:** a retrieval failure. Its entity lexicon is built from document
  headings, and narrative documents do not carry entity names in their
  titles.
- **BGE and MiniLM retain 0.748 and 0.702.** They beat the Pathfinder by
  +0.748 [+0.727, +0.769] and +0.702 [+0.665, +0.735]; "neural methods
  regain an advantage".

**Reading** (Sonnet 4.6, 10 worlds, condition C, strict scoring).

| Contrast | Factual accuracy | Overall |
|---|---|---|
| BGE@T256 package − Pathfinder package | +0.692 [+0.658, +0.721] | +0.521 [+0.490, +0.555] |
| BGE@T1024 − BGE@T256 | +0.117 [+0.079, +0.154] | +0.066 [+0.038, +0.093] |
| BGE@T256 − perfect-evidence oracle (diagnostic) | −0.129 [−0.163, −0.104] | — |

- **The Pathfinder's packages are empty,** so its prompts are identical to
  closed book, and both score factual 0.000.
- **The overall gain from T1024 is smaller than the factual gain** because
  abstention falls from 0.70 to 0.52.

### Exploratory observations

- **Recall predicts answering almost linearly.** Accuracy ≈ 0.94 × recall
  (r = 0.985 over world × arm cells). Factual accuracy is 0.906 with
  complete evidence, 0.149 with partial evidence and 0.008 with none. The
  reader does not compensate for missing evidence.
- **BGE vs BM25.** BGE's small retrieval lead over BM25 (+0.056
  [+0.023, +0.094]) does not appear in answering: +0.029 [−0.017, +0.071],
  no difference detected. That is not evidence of equivalence. The
  retrieval lead was also not detected at world sizes 10 and 20.
- **BGE@T1024 reaches the oracle's level:** −0.013 [−0.038, +0.012] from
  the oracle. It sits 0.083 below the full corpus on 2 worlds, with no
  difference detected, at about 13× fewer tokens.
- **The oracle is a weak ceiling** (0.821). Minimal annotated paths omit the
  alias and coreference links a reader needs. Complete annotated evidence is
  not reader-sufficient evidence.
- **More evidence produces more unsupported answers.** Abstention is 1.0
  closed book, 0.70 at T256, 0.52 at T1024 and 0.50 for the corpus. Most
  unsupported answers come from V3's false-premise "settlement leader"
  template, where the controlling organization is named from the evidence.
  This V3 finding survives.
- **Scaling.** The retrieval pattern holds at 2× and 3.6× corpus size
  (`scaling/RESULTS-SCALING.md`).

### Implementation tests

- **Chronicle harness:** checks the frozen protocol, supports mock execution
  and resume, verifies by offline replay and exports the analysis.
- **Mock runs:** `cf-0001` and `cf-0002` are implementation tests, not
  evidence.
- **Harness fix:** one execution-blocking defect (missing default endpoint)
  was fixed before any paid call, with a regression test
  (`frontier/DEVIATIONS-FRONTIER.md` F1).

### Next phase (005G — Comprehension)

1. Reader-sufficient evidence annotation, with alias and coreference hops.
2. Narrative multi-hop assembly. Accuracy is 5/50 at T256 and 25/50 at T1024.
3. Controlling abstention as evidence grows.
4. Measurement hygiene: lenient-normalization secondary metric, more worlds,
   more readers.

## Primary evaluation details

**How much of Pathfinder's V3 performance survives? None, at any budget.**
- **Template worlds (control):** every frozen Pathfinder with a path ranker
  reaches recall 1.000 at T256, including multi-hop 1.000.
- **Narrative documents (B, C, delayed and v4):** the same frozen Pathfinders
  score **0.000** in every condition and at every budget from T64 to T2048.
- **P1 verdict:** combined effect C − control = −1.000 [−1.000, −1.000] for
  `graph-h2+hash+path`, `+bm25+path` and `+hop+path`, and −0.998
  [−1.000, −0.994] for `+minilm+path`. All four meet "largely lost".

**Why?** The loss is a document effect, not a question effect.
- **Question wording** (A − control) costs the primary Pathfinder only −0.056
  [−0.073, −0.037].
- **Narrative documents** (B − control) cost −1.000.
- **Failure class:** every answerable B/C question fails as `retrieval`. The
  graph is never seeded: the frozen graph builds its entity lexicon from
  document headings, and narrative documents have generic titles, so no
  question entity is recognized.
- **Projection diagnostics** (S3) split the loss for `graph-h2+hash+path`
  in condition C:

  | Component | Effect |
  |---|---|
  | Entity recognition (C − C-lex): adding one empty heading document per entity | −0.694 [−0.727, −0.658] |
  | Relation extraction (C-lex − C-full): adding canonical V3 relation sentences next to each evidence line | −0.042 [−0.071, −0.010] |
  | Residual (C-full − A) | −0.208 [−0.237, −0.179] |

- **The residual is real.** Even with perfect extraction, multi-hop recall is
  only 0.17, against 1.00 in control. The projections place this residual in
  layout, packaging and token cost (narrative evidence lines are long), but
  they do not separate those three. It is reported as a residual, not as
  extraction.
- **So the document effect is mainly a failure of heading-based entity
  recognition**, plus a sizable multi-hop packaging/traversal loss. It is
  not mainly a failure to extract relations.

**Do neural semantic methods regain an advantage? Yes, against Pathfinder;
but the advantage is not specific to neural semantics.**
- **P3 verdict: "neural methods regain an advantage"**, for both models. In C:
  - `dense-bge-small` − Pathfinder = **+0.748 [+0.727, +0.769]**;
  - `dense-minilm` − Pathfinder = **+0.702 [+0.665, +0.735]**.
- **Difference-in-differences** (C − control)_neural − (C − control)_PF:
  +0.873 [+0.846, +0.902] for BGE and +0.833 [+0.794, +0.871] for MiniLM.
- **Lexical BM25 recovers almost the same ground:** C = 0.692, against BGE
  0.748 and MiniLM 0.702. It also has the smallest document effect of any
  candidate: −0.048 [−0.083, −0.013]. The neural-vs-BM25 comparison is
  exploratory (below): BGE leads BM25 by
  only +0.056 [+0.023, +0.094] in C, and MiniLM does not differ from it.
- **The neural methods also lose ground.** BGE −0.127 and MiniLM −0.167 from
  control to C, mostly in multi-hop: BGE 0.41 → 0.05.
- **No candidate solves narrative multi-hop at T256.** Best is BM25 at 0.13,
  even though oracle feasibility is 1.000.
- **The adapted lexicon-free Pathfinder** (selected on development narrative
  only) reaches C = 0.438. That beats the frozen Pathfinder but is well below
  BGE and BM25.

## Status of each component

| Component | Status |
|---|---|
| Pre-freeze audit (Priority 1) | **Completed**, `audit/AUDIT.md`. Implementation tests and audit checks. |
| Corrected factorial, matched publication (`ivik/narrative/study.py`, `--publication matched`) | **Completed**, implementation with 8 unit tests. Full suite: 369 passed, 5 skipped. |
| Development sweeps and configuration selection (seeds 1–10, dev families) | **Development diagnostics** (`development/`). Not evidence. |
| Representation study on 20 held-out worlds: P1–P3, S1–S7 | **Completed experiment** (`evaluation/`) |
| Perfect-extraction oracle projections | **Completed diagnostic** (S3, inside the evaluation) |
| v4 challenge track (S5) | **Completed, descriptive.** Validator caveats below. |
| Exploratory contrasts: neural vs BM25 | **Exploratory**, not preregistered (`evaluation/analysis/exploratory.json`) |
| Frontier reader study, Sonnet 4.6, $10 ceiling | **Completed experiment** (`frontier/RESULTS-FRONTIER.md`). 2,502 live calls, all verified; $8.158677 spent. |
| Bounded scaling check (sizes 10 and 20, 5 worlds each) | **Completed follow-up, descriptive** (`scaling/RESULTS-SCALING.md`). The primary pattern holds at 2× and 3.6× corpus size. The small BGE-over-BM25 lead is not detected. |
| Narrative lifecycle study | **Deferred.** No V4 lifecycle support exists; it needs new renderer and runner code. |
| LLM-rendered prose | **Not done.** Not authorized. |

## Primary estimands

### P1 — survival (frozen Pathfinders, recall@T256)

| Candidate | control | A | B | C | C − control | Verdict |
|---|---|---|---|---|---|---|
| `graph-h2+hash+path` | 1.000 | 0.944 | 0.000 | 0.000 | −1.000 [−1.000, −1.000] | largely lost |
| `graph-h2+bm25+path` | 1.000 | 0.992 | 0.000 | 0.000 | −1.000 [−1.000, −1.000] | largely lost |
| `graph-h2+hop+path` | 1.000 | 0.940 | 0.000 | 0.000 | −1.000 [−1.000, −1.000] | largely lost |
| `graph-h2+minilm+path` | 0.998 | 0.985 | 0.000 | 0.000 | −0.998 [−1.000, −0.994] | largely lost |
| `graph-h2+hop+top` / `graph-id-h2+hop+top` | 0.775 | 0.790 | 0.000 | 0.000 | −0.775 [−0.790, −0.760] | largely lost |

### P2 — attribution (all candidates)

See the factorial table in `tables-T256.md`.
- **Question effects:** small for every candidate, between −0.060 and +0.031.
- **Document effects:**
  - graph family: −0.78 to −1.00;
  - `dense-hash`: −0.404;
  - adapted hybrid: −0.360;
  - MiniLM: −0.188;
  - BGE: −0.146;
  - BM25: −0.048.
- **The Pathfinders' interaction terms** (+0.008 to +0.060) are floor
  artifacts. B and C are both 0, so the interaction equals minus the question
  effect.

### P3 — neural advantage (versus `graph-h2+hash+path`, recall@T256)

| Condition | BGE − PF | MiniLM − PF |
|---|---|---|
| control | −0.125 [−0.146, −0.104] | −0.131 [−0.152, −0.110] |
| A | −0.087 [−0.113, −0.062] | −0.081 [−0.104, −0.060] |
| B | +0.729 [+0.708, +0.752] | +0.681 [+0.646, +0.715] |
| **C** | **+0.748 [+0.727, +0.769]** | **+0.702 [+0.665, +0.735]** |
| B-delayed / C-delayed | +0.775 / +0.779 | +0.683 / +0.689 |
| v4 | +0.704 [+0.688, +0.722] | +0.639 [+0.614, +0.664] |
| DiD (C − control) | +0.873 [+0.846, +0.902] | +0.833 [+0.794, +0.871] |

In V3-style template worlds the Pathfinder leads both neural retrievers by
about 0.13. On narrative documents the ordering reverses.

## Secondary results

- **S1 multi-hop@T256.**

  | Candidate | control | C |
  |---|---|---|
  | Pathfinder | 1.000 | 0.000 |
  | BGE | 0.410 | 0.050 |
  | MiniLM | 0.370 | 0.050 |
  | BM25 | 0.000 | 0.130 |
  | adapted | 0.000 | 0.020 |

  Combined effect C − control: Pathfinder −1.000; BGE −0.360 [−0.460, −0.260];
  BM25 +0.130 [+0.070, +0.200].

- **S2 budgets and failure classes.**
  - **Oracle feasibility at T256** is 1.000 in every condition (v4 0.992), so
    the budget is never what makes a question impossible.
  - **Frozen Pathfinders on C:** 0.000 from T64 to T2048.
  - **BGE on C:** 0.281 at T64, 0.748 at T256, 0.908 at T2048.
  - **BM25 on C:** 0.935 at T2048, the highest C value at that budget.
  - **Adapted hybrid:** plateaus at 0.446 from T512 up. Its pool is exhausted.
  - **Pathfinder failures on B/C:** 100% `retrieval`.
  - **Neural and BM25 failures:** almost all `selection`. The path is in the
    pool, but not inside the budget-fitting prefix.

- **S3 mechanism (diagnostic).**
  - **Pathfinder:** see the executive summary.
  - **Dense and BM25 retrievers:** the entity-heading projection changes
    nothing, as expected (+0.000).
  - **Relation sentences help them modestly:**

    | Candidate | Relation component (B) |
    |---|---|
    | BGE | −0.065 |
    | MiniLM | −0.110 |
    | dense-hash | −0.298 |
    | BM25 | −0.067 |

  - **Their residuals are small:**

    | Candidate | Residual (C-full − A) |
    |---|---|
    | BGE | −0.058 |
    | MiniLM | −0.065 |
    | BM25 | −0.008 |

  - **Under perfect extraction (C-full), BGE still leads the Pathfinder** by
    +0.062 [+0.027, +0.098]. Repairing extraction would not restore the
    Pathfinder's lead at T256, because of the residual.

- **S4 realism (delayed publication, independent realization).**
  - 80 of 480 matched-answerable questions are not yet published in the
    delayed corpus.
  - On the questions answerable in both, delayed − matched is within ±0.06
    for every candidate.
  - Most intervals include 0. Exceptions: BGE on B-delayed, +0.048
    [+0.000, +0.097]; dense-hash on C-delayed, +0.058 [+0.002, +0.109].
  - Delay did not change the conclusions.

- **S5 v4 challenge track** (descriptive). There are 14 categories;
  `unanswerable` and `false_premise` have no answerable questions (n = 0).
  - **Frozen Pathfinders:** 0.000 in all 12 answerable categories.
  - **BGE is strongest on** contradiction 0.975, correction 0.970,
    reverse 0.940, coreference 0.920 and temporal 0.920.
  - **BM25 is strongest on** disambiguation 0.983, direct 0.970 and
    alias 0.350.
  - **Every candidate is weak on** composition (≤ 0.138, oracle 0.887),
    multihop (≤ 0.250) and alias (≤ 0.350).
  - **Validator caveat:** v4 is validated only to the validator's level. For
    example, only 6/30 injected predicate changes were detected
    (`audit/validator/VALIDATOR.md`).

- **S6 adapted configuration** (`hybrid-graph-hash-h2+bm25+top`, selected on
  development narrative).
  - **Scores:** control 0.762; C 0.438.
  - **Combined effect:** C − control = −0.325 [−0.379, −0.275], which is
    **partial** under the P1 rule.
  - **Versus the frozen Pathfinder in C:** +0.438 [+0.394, +0.479].
  - **Versus BGE in C:** BGE leads by +0.310 [+0.267, +0.360].
  - **Under perfect extraction:** its residual vanishes (C-full − A = −0.008),
    but it still loses −0.244 to entity recognition.

- **S7 resources** (mean per world, CPU):

  | | Frozen Pathfinder | BGE-small | MiniLM | BM25 |
  |---|---|---|---|---|
  | Narrative ingest | 30 ms | 3.9 s | 2.8 s | 43 ms |
  | Query | 3.6 ms | 10.0 ms | 8.3 ms | 1.0 ms |
  | Peak RSS | 21 MiB | 624 MiB | 573 MiB | 15 MiB |

- **Line-depth diagnostic** (recall@d8). A line-count budget costs different
  numbers of tokens: BGE uses about 190 tokens in control and 432 in C. That
  is why token-matched budgets are the primary measure.

## Exploratory (not preregistered)

These contrasts were chosen after the primary results were seen. They are
hypothesis-generating only. Recall@T256, same bootstrap:

| Contrast | control | B | C | v4 |
|---|---|---|---|---|
| BGE − BM25 | +0.106 [+0.077, +0.138] | +0.008 [−0.017, +0.035] | +0.056 [+0.023, +0.094] | −0.009 [−0.035, +0.017] |
| MiniLM − BM25 | +0.100 [+0.075, +0.127] | −0.040 [−0.079, −0.000] | +0.010 [−0.042, +0.065] | −0.073 [−0.097, −0.047] |
| `graph-h2+bm25+path` − `graph-h2+hash+path` | 0 | 0 | 0 | 0 |

**Readings.**
- **Neural vs BM25.** On template worlds the neural retrievers lead BM25 by
  about 0.10. On narrative documents:
  - BGE keeps a small lead in C only;
  - MiniLM has none;
  - on v4, BM25 ties BGE and beats MiniLM.

  The neural "regained advantage" in P3 is therefore an advantage over the
  frozen Pathfinder, not over lexical retrieval.
- **Pathfinder ranker.** Changing the Pathfinder's ranker does nothing: it
  never receives a seed.

The exploratory JSON keeps only these contrasts; everything else in it
duplicated `evaluation.json`.

## Limitations

- **Generated narrative.** The narrative is template-generated prose from a
  closed family grammar, not LLM-rendered or human prose. Held-out families
  separate document language only. Question wording is shared across
  families (`audit/language/LANGUAGE.md`, defect 2).
- **Unannotated true statements.** 306 biography titles and the implicit
  prior states in change sentences are true but unannotated. This makes
  recall scores conservative and does not change any answer key.
- **Delayed corpus.** The delayed corpus is an independent realization of
  the matched one, not a re-dating of it. S4 is therefore realism plus
  realization noise.
- **One tokenizer.** The token budget is measured with a single pinned
  tokenizer (Qwen3). Claude-tokenizer costs differ.
- **Retrieval vs answering.** Recall measures retrieval, not answering.
  Answering was measured afterwards in the frontier study (10 worlds, one
  reader); see `frontier/RESULTS-FRONTIER.md` for its limitations.
- **Scope of the Pathfinder verdict.** The P1 collapse comes from one design
  decision: heading-derived lexicons. It shows what the frozen V3
  Pathfinders depend on. It does not show that graph retrieval cannot work
  on narrative documents.

## Reproducibility and archive

- **Evaluation seeds:** `evaluation/seeds.txt`, derived from the freeze
  commit by `scripts/run-evaluation.sh`.
- **Studies are regenerable.** Each per-world `study.json` is committed. The
  full studies are not (59 MB), because they regenerate deterministically: on
  2026-12-05, world `eval-943788608` was rebuilt from its seed and matched
  the evaluated copy byte for byte (`diff -r`).
- **Raw measurements:** every delivered selection for every candidate,
  condition, budget and depth, with latency and RSS, is in
  `evaluation/raw/<world>/<candidate>[.oracle].json.gz`.
- **Run log:** `evaluation/run.log` (520 candidate-world runs, `FINISHED`).
- **Unchanged code:** candidate, Pathfinder, retrieval and worker code is
  byte-identical to `0e9ff7a4`. V3 artifacts are unchanged.

## Deviations

1. **Driver output path.** The first launch wrote into `005e/` because
   `environment.sh` exports `OUT`. That output was deleted unread, the driver
   was fixed, and the run was relaunched with the same seeds
   (`evaluation/DEVIATIONS.md`, commit `2601e85`).
2. **Presentation-only additions to `tables.py`** after the freeze, made
   before any result was read. `analyze.py` is unchanged.
3. **Pre-freeze bug fix** (documented in `audit/AUDIT.md` §7). An
   oracle-flag shadowing bug in `measure.py` was fixed and the development
   oracle sweep rerun before the freeze. It did not affect the evaluation.

No frozen criterion, candidate, budget or estimand was changed.
