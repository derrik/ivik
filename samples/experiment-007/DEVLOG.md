# Experiment 007 — development log

Entries are in order. Dev numbers that motivate a change are quoted here
before the change is made.

## 2026-12-13 — benchmark and pipeline (CPU only)

- `suite.py` builds 11 minimal-pair cells over v4 paired worlds (size 8,
  14 mutations, conflicts 2, history 2), 8 items per cell.
- `validate.py` re-derives every item from the edited text alone.
  - First version: 2–7 disagreements per world, all on temporal items.
    Two causes: held-out families spell years as words ("the
    sixteenth year", "forty-nine years after the founding"), and "until"
    appears mid-sentence. The text resolver now parses these.
  - After the fix: 0 of 132 disagreements on each of dev 1–4 and
    held-out 901–903.
  - The resolver was then made to read hedging from the text, not from
    the annotation.
  - Mutation tests show the validator can disagree (`test_suite.py`).
- The held-out 007 hedge "It may be that" duplicated the renderer's own
  held-out hedge. It was replaced by "Possibly" before any model run.
- D over the oracle ledger reproduces gold on every item: a consistency
  check, not a result. Capability ablations on it fail exactly the cell
  each capability exists for (dev 1–3):
  - visibility: before 0.08, hedged 0.83;
  - modality: hedged 0.00;
  - supersession: temporal_new 0.00, composition 0.46, true_premise 0.75;
  - conflict: conflict 0.00;
  - premise: false_premise 0.00.
- Mock pipeline run (offline client, numbers meaningless except for the
  oracle arms): with BM25 top-5 retrieval, D-oracle gives 0.104
  unsupported answers. Retrieval misses the rival or the later document,
  so even perfect reasoning over the retrieved set answers stale or one
  side of a conflict.
- The GPU swap (Qwen4-35B-A3B on :8082 via `serve-coder.sh`) was
  postponed: the script refused because a Lisa call was connected.

## 2026-12-13 — dev run A (worlds dev 1–3, Qwen4-35B-A3B on :8082)

- The GPU swap ran at 08:54, after the Lisa call closed. `serve-coder.sh`
  ran without `--force`.
- Model calls took about 3 s each. The 3 worlds took about 45 min.
- Package condition, decision accuracy (world-bootstrap 95% CI):
  - L0 0.746 [0.739, 0.761], unsupported answers 0.347
  - L1 0.845 [0.795, 0.898], unsupported 0.167
  - H-full 0.860, unsupported 0.000, over-abstention 0.283
  - D-ext 0.932, unsupported 0.007
  - D-oracle 1.000
- L1 calibration: mean confidence 0.93 against accuracy 0.75, ECE 0.19,
  AUROC 0.58.
- **Run A is superseded and is not a result.** Inspecting failures found
  three defects, all fixed before run B:
  1. **Alias fairness.** Some support sentences name an entity only by
     an alias (e.g. "the Phoplaind" for the Domoufu Dominion), but the
     document stating the alias was not delivered. Neither a reader nor
     D could link them.
     - Fix: the generator now adds a visible document stating each such
       alias, or drops the item.
     - The validator now resolves over the *delivered documents only*.
       An alias-only mention counts only if a delivered, visible sentence
       names both the entity and the alias. This also checks that each
       package is sufficient.
     - Some temporal cells now hold fewer than 8 items (held-out 902:
       2/5). Counts will be reported.
  2. **Ontology mismatch in D-ext.** The frozen 005G.2 extractor has one
     `member_of` for factions, institutions and expeditions; v4 questions
     distinguish them. The ledger now types names by the predicates they
     occur with (e.g. the object of `sponsored_by` is an institution) and
     splits `member_of` by object type. The extraction prompt is
     unchanged.
  3. **Scoring.** "Kokes, a station on Vreilia controlled by the Pefur
     Compact" was scored wrong for "Kokes". An answer is now also
     accepted when its first comma or parenthesis clause is an accepted
     value.
- The L1 prompt is unchanged (no revision used).

## 2026-12-13 — dev runs B and C (worlds dev 1–3, after the fixes)

- **Run B.** Validator: 0 of 388 generated items dropped; 24 items per
  cell. Package decision accuracy:
  - L0 0.761, unsupported 0.347
  - L1 0.894, unsupported 0.132
  - H-full 0.894, unsupported 0.000, over-abstention 0.233
  - D-ext 0.977, unsupported 0.000
  - D-oracle 1.000
- **L1's confidence is flat.** Mean 0.94 against accuracy 0.81;
  per-world AUROC 0.561 [0.410, 0.643].
- **H-light's visibility gate blocks correct answers.** It rejects 16
  correct L1 answers because L1 cites documents dated after the
  question's year: true facts from documents not yet written.
- **Retrieval.** BM25 top-5 retrieves every key document for only 0.496
  of items. Composition questions fail for every mechanism (≤ 0.04).
  D-oracle over retrieved documents gives 0.090 unsupported answers.
- **D-ext visibility ablation.** It has no significant effect, because
  the extractor dates undated statements at the document's year, so the
  supersession check (time ≤ year) also excludes later documents.
- **New mechanism D-ext-qp** (run C, motivated by the question below).
  D's template grammar parses 100% of the questions, which a V0 could
  not rely on. D-ext-qp has the LLM parse each question into a
  structured query (`QP_SYSTEM`), then applies the same contract.
  - First version: 37 of 264 parses differed from the grammar. The model
    often folded a presupposition ("V, the home of X") into a plain
    chain. Some premise parses were rejected because the model repeated
    the premise relation in the chain.
  - Code fix (prompt unchanged): a repeated premise relation is dropped.
    After it, all 264 questions parse.
  - Result: D-ext-qp 0.939, unsupported 0.062 (false-premise items 0.62
    correct).
- **Frozen for held-out** (`frozen.json`):
  - L1 prompt: 0 revisions.
  - Extraction prompt: 005G.2 v4, same digest as 005G.2.
  - QP prompt: as first written.

## 2026-12-13 — held-out run (seeds 7301–7310)

- Ran 11:25–16:15, exit 0. The code digests equal `frozen.json`. The
  validator dropped 0 of 1,243 generated items; 865 were used.
- Results and verdicts are in `RESULTS.md`, with the archive in
  `runs/heldout/`. The final dev run (C) is archived in `runs/dev-c/`.
