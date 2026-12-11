# 006.6 preregistration: learned modular knowledge delivery at 4B (2026-12-10)

**Question.** On a backbone that reasons well from text, can a learned
compiler make *modular* knowledge delivery work, and is it better than
exact prefix caching? Modular delivery encodes each document once,
independently, and assembles any subset at query time. "Better" means
accuracy and faithfulness no worse than text, with a measurable
efficiency advantage.

This file is committed before the held-out evaluation runs. All
training used train-split worlds only, and all development used dev
worlds 1-6.

**Held-out worlds generated before this file.** Held-out worlds 1001-1008
were generated before this file was written, but no model was run on
them:
- **Leakage audit.** `scripts/leakage.py` generated them to check their
  identifiers against the training pools. Only identifier sets and
  counts were printed.
- **Determinism check.** World 1001's deliveries and counterfactuals
  were generated and hashed, never printed.

These seeds were not reselected after either check.

## Backbone

- **Model.** Qwen/Qwen3-4B-Instruct-2507, revision `cdbee75f…`, bf16, on
  an RTX 4070 Ti SUPER. Selection is described in `SELECTION.md`.
- **Parameter digest:** `88ca120f88eed5bbfc4a95a753e95fae1d8c04a71a6b8733bac717091bd297ed`.
  Every run checks it at start and end.
- **Decoding.** Greedy, max 768 new tokens, non-thinking chat template.
  The system prompt and the `Answer: <integer>` parsing are those of
  `screen.py`.

## Arms

All arms use one token layout (`engine.py`): header, then documents,
then the question.

| Arm | What the reader attends to | Role |
|---|---|---|
| none | header + question | priors floor |
| text | full prefill of header + documents | reference |
| prefix | KV of header + bundle, one pass, keyed by exact bundle | exact-cache control |
| modular | each document encoded alone after the header, re-rotated, concatenated | training-free control |
| **modular-learned** | as modular, documents encoded by the learned compiler `modular.pt` | **primary** |
| modular-wide | as modular-learned, compiler `modular-wide.pt` | secondary, disclosed |
| compressed-learned | 8 learned memory slots per document, `compressed.pt` | descriptive |
| symbolic | regex parse of rendered text, no model | answer-key control |

**The compilers.**
- **What they are.** Each compiler is the frozen backbone plus rank-16
  LoRA on q/k/v/o, active only while a document is encoded. The reader
  is always the unmodified backbone.
- **Training.** Distilled from text delivery, using the teacher's top-32
  log-probs, on train worlds (train names, train templates).

| Compiler | File sha256 | Compiler sha256 | Training |
|---|---|---|---|
| `modular.pt` | `e5a526e8128b46bf920cccfff907fc9b92a40bdbaaa106a926b4089e3bb169eb` | `5a9459d5…` | 1,500 steps, pool of seeds 1-60, 6 docs |
| `modular-wide.pt` | `fadeeb921be71f6ab54726ca8a8e6a6722c7e9036cd59a746c95923543890da6` | `cefb3e07…` | `modular.pt` + 1,000 steps, seeds 61-120, widths 6/12/24 |
| `compressed.pt` | `454b1e3b24f010eb39c6c25a037a99be677ca78db3ac761e4d9b8119a382d70d` | `49e0af40…` | 1,500 steps, pool of seeds 1-60, 6 docs |

**Which compiler is primary** was decided by a rule written in
`DEVLOG.md` before the width-mixed results existed. modular-wide would
be primary only if:
- its 24-document dev contrast had a higher point estimate than −0.133; and
- its 6-document dev contrast was ≥ −0.02.

It failed the second condition (−0.064), so `modular.pt` is primary.

## Development results (disclosed; see `DEVLOG.md`)

Contrasts are with text: paired world-cluster bootstrap, 95%.

| Dev | text | modular | modular-learned | modular-wide | compressed-learned |
|---|---|---|---|---|---|
| 6 docs, n=360, accuracy | 0.983 | 0.239 | 0.981 | 0.919 | 0.344 |
| contrast with text | | −0.744 | −0.003 [−0.019, +0.014] | −0.064 [−0.100, −0.031] | −0.639 |
| CF follow contrast | | | −0.022 [−0.042, −0.006] | −0.076 [−0.097, −0.053] | −0.696 |
| 24 docs, n=180, accuracy | 0.950 | | 0.817 | 0.922 | 0.072 |
| contrast with text | | | −0.133 [−0.250, −0.067] | −0.028 [−0.050, +0.017] | −0.878 |

**Prefix** agrees with text on 356/360 answers. The 4 differing answers
come from bf16 kernel-shape differences, which also changed the wording
of 146 replies.

**Expectations from dev:**
- modular-learned should pass the standard-width criteria and fail the
  24-document ones;
- modular-wide should show the opposite trade-off.

The held-out run tests whether these hold on unseen names, templates
and worlds.

## Held-out evaluation

**Worlds.**
- **Split:** `heldout`, with the held-out name inventory and the
  held-out template family. Both are disjoint from train and dev.
- **Seeds:** 1001-1008, 8 worlds of 60 questions, n=480 per condition.
- **Revisions:** in the revision workload, one document is replaced
  between phases.

**Conditions.**
- **standard:** the suite's 6-document deliveries;
- **wide:** every delivery widened to 24 documents with non-gold world
  documents (`suite.widen`). Answers do not change.

**Counterfactual edit** (every question where it changes the answer):
- the gold documents' constants are redrawn and the answer is
  recomputed from specs;
- every CF arm receives identical edited documents within a run.

**The pipeline** is `scripts/heldout.sh`, run detached and verbatim. It:
0. checks every code and artifact digest against `scripts/heldout.sha256`;
1. runs the leakage audit over both training pools and writes
   `exclusions.json`;
2. evaluates standard: arms none, text, prefix, modular and symbolic,
   plus the three compilers. CF runs on text and the three compilers;
3. evaluates wide: arms text and symbolic, plus the three compilers.
   CF runs on text and the three compilers;
4. replays: a seeded sample of 60 questions per condition (seed 7)
   through `replay.py`. Arms are text, prefix and modular-learned
   (standard), and text and modular-learned (wide);
5. runs `costbench.py` on held-out documents (seeds 1001..): sizes
   6/24/96/192/384, and the stream of 400 documents × 1,000 questions
   × 24;
6. runs `analyze.py`, which prints the criteria below.

**Independent evaluation path.** `PLAN.md` proposed an HTTP worker as
the second path. It was not built.

`replay.py` replaces it. It shares the backbone and suite and nothing
else:
- it rebuilds each world and its delivery from the seed;
- it re-derives the answer key twice, by `solve` and by the symbolic
  regex parser;
- it rebuilds each arm's knowledge state from scratch, without the
  evaluator's artifact store;
- it decodes with `transformers` `generate()`, not the engine's greedy
  loop;
- it parses answers with its own regex.

**Exclusions.** A held-out question is excluded from primary analysis
if its question text or delivered documents contain an identifier seen
anywhere in either training pool, including in teacher replies.
`exclusions.json` lists these; the pre-run audit found none. Excluded
questions, if any, are reported separately.

## Criteria

Intervals are paired world-cluster bootstraps: 2,000 replicates, seed
20261210, 95%, over 8 worlds. The non-inferiority margin is −0.05.
- **PASS:** the lower bound is above the margin.
- **FAIL:** the upper bound is below the margin.
- **INCONCLUSIVE:** otherwise. This is never read as equivalence.

| # | Measure | Pass if |
|---|---|---|
| **V1** | backbone unchanged in all 5 held-out runs, one digest | yes |
| **V2** | symbolic answers equal the answer key, standard + wide | 960/960 |
| **V3** | replay: both key derivations agree with the recorded key; each arm's replay answers agree with the recorded answers | keys 120/120; agreement ≥ 0.90 per arm |
| **V4** | prefix answers agree with text (standard) | ≥ 0.95 |
| **H1** | accuracy, modular-learned − text, standard | non-inferior |
| **H2** | CF follow rate, modular-learned − text, standard | non-inferior |
| **H3** | accuracy, modular-learned − text, wide | non-inferior |
| **H4** | CF follow rate, modular-learned − text, wide | non-inferior |
| **H5** | accuracy, modular-learned − modular, standard | lower bound > +0.30 |
| **H6** | share of CF questions answered with the *unedited* value: modular-learned ≤ text + 0.05, in both conditions | yes |
| **E1** | stored artifact bytes per world, modular-learned / prefix, standard | ≤ 0.5 |
| **E2** | compile seconds per world, modular-learned / prefix, standard | ≤ 0.5 |
| **E3** | median TTFT, modular-learned / prefix, standard | ≤ 1.5 |
| **E4** | costbench at 24 documents: hit TTFT, modular-learned / prefix | ≤ 1.5 |

**Verdicts** (`analyze.py`) are claimed only with V1-V4 all PASS:
- **matches text at the training width:** H1, H2 and H6 pass;
- **composes beyond the training width:** additionally, H3 and H4 pass;
- **efficiency advantage over exact prefix caching:** additionally,
  E1-E4 all pass. This claim is conditional on the workload: bundles
  vary per question, as in the suite and the stream;
- **the training effect:** H5 passes.

**Reported without verdict weight:**
- **modular-wide:** the same H1-H4 contrasts, plus its difference from
  modular-learned in each condition;
- **compressed-learned:** accuracy, CF follow, per-workload results,
  bytes and KV length;
- **costs:** costbench at every size, including decode ms/token and
  where per-document arms run out of memory, and the stream totals;
- **per-workload accuracy and revision recompiles** for every arm.

## Known limitations and threats

- **Scope.** One backbone, one GPU, a synthetic suite. The text teacher
  is the ceiling: the compiler is distilled from it.
- **Dev iteration.**
  - The selection rule picked the compiler that dev already shows
    failing at 24 documents, so H3/H4 are expected to fail.
  - This is reported as found; the secondary arm shows the trade-off.
- **The efficiency criteria depend on the workload.**
  - The stream draws bundles uniformly, so no bundle repeats. That is
    the prefix cache's worst case.
  - With repeated bundles, prefix caching compiles less and hits
    faster.
  - E1-E4 are measured on the suite's real reuse pattern (E1-E3) and at
    a fixed size (E4); the stream is descriptive.
- **Timing.** Single machine, medians over 5 repeats. The workbench API
  holds 472 MB of VRAM throughout. Decode dominates per-question latency
  at these lengths.
- **Prefix vs text** differ in bf16 kernel shapes; agreement is
  measured, not assumed.
- **Counterfactual edits** are deterministic only since the
  `sorted(set(gold))` fix. Dev CF contrasts were valid within run (see
  `DEVLOG.md`).
- **Training.** `modular-wide` training discarded 17 of 1,017 steps,
  which ran out of memory.

## Frozen digests

`scripts/heldout.sha256` lists sha256 for every code file used, plus the
three compilers and both pools. `scripts/heldout.sh` checks it before
anything runs. The commit containing this file is the preregistration.

## Deviation 1: shared-header bug, corrected wide condition (2026-12-10)

Written after the as-run held-out pipeline finished and before the
corrected run below produced any result.

**What was found.** In the as-run results the replay's
`modular-learned` agreement on the standard condition was 54/60, exactly
at the V3 threshold. Text and prefix agreed 60/60, and wide
`modular-learned` agreed 60/60.

**Cause.** `Engine.header_kv()` builds the shared 36-token header KV
lazily and caches it for the life of the process.
`Compiler._encode` called it while the compiler's LoRA was switched on.
So in any process whose *first* header use was a learned compile, every
later assembly reused a header carrying that compiler's LoRA deltas
(K differs from the clean header by up to 12.5). Which arm runs first
decides it:

| Process | First header use | Header |
|---|---|---|
| held-out standard evaluation | untrained `modular` arm | clean |
| held-out wide evaluation | `modular-learned` compile | modular.pt LoRA, for all three interfaces |
| both held-out replays | `modular-learned` compile | modular.pt LoRA |
| cost benchmark | timing only | values irrelevant |
| modular.pt and compressed.pt training | step 0, LoRA `up` = 0 | clean |
| modular-wide training (`--init modular.pt`) | first compile, by the code path | modular.pt LoRA |
| dev-learned | untrained `modular` arm | clean |
| dev-wide, dev-wide-trained (wide and standard) | learned compile | that run's LoRA |

**Confirmation.** With the header restored to the clean one, the replay
reproduced all six disagreeing recorded `modular-learned` replies byte
for byte. After the fix below, a learned compile run first leaves a
header bit-identical to the clean one, for both compiler kinds.

**Fix.** `Compiler.compile_doc` builds the header (no grad) before
switching the LoRA on. That is the only code change (`interfaces.py`).

**Corrected run.** `scripts/heldout-corrected.sh` writes
`runs/heldout-corrected/`, checking `scripts/heldout-corrected.sha256`
first. It:
- reuses the as-run standard evaluation, exclusions, leakage audit and
  cost benchmark unchanged, since none of them is affected;
- reruns the wide evaluation and both replays;
- runs the same `analyze.py`.

Compilers, worlds, seeds, arms, criteria and margins are unchanged.

**Reporting rule.**
- The as-run analysis (`runs/heldout/`) stays committed and is reported
  as computed.
- H1, H2, H5, H6 (standard), V1, V2, V4 and E1-E4 are computed from the
  same files in both runs.
- For V3, H3, H4 and H6 (wide), the corrected run measures the design as
  preregistered; the as-run values measured a different configuration.
  The corrected values are the headline, labelled as following this
  deviation, with the as-run values beside them.

**Disclosures.**
- The corrected run is **not blind**: the as-run wide results had been
  seen when this was written.
- Nothing was tuned. The only change is which header the learned
  compilers see.
- `modular-wide` was trained against a header carrying modular.pt's
  LoRA. It is evaluated with the clean header in both corrected
  conditions (as it already was in the as-run standard condition). It is
  secondary and was not retrained.
- The dev 24-document results and the dev `modular-wide` results (the
  selection rule's input) were measured with an affected header. They
  are not rerun. The selection outcome stands as recorded.
