# Experiment 007 — preregistration (held-out)

Written and committed **before** any held-out world for seeds 7301–7310
is generated. Design: `PLAN.md`. Development history: `DEVLOG.md`. Frozen
digests of code, prompts, world arguments and model: `frozen.json`.

## 1. Frozen configuration

- **Worlds.** Held-out families, seeds **7301–7310** (10 worlds), built
  with `suite.WORLD_ARGS`: size 8, 14 mutations, per-category 5,
  conflicts 2, history 2, ambiguity 1, coreference 1, distractors 1. Up
  to 8 items per cell, 11 cells. Validator-rejected items are excluded
  and counted.
- **Model.** Qwen4-35B-A3B Q4_K_M, sha256 `064e8f1c…7dea` (36,007,915,136
  bytes). Served by llama.cpp b13016 on :8082 (`serve-coder.sh`), one
  slot. Temperature 0, seed 0, thinking disabled, JSON-schema output.
- **Prompts.**
  - L0: the shared IVIK reader prompt, unchanged.
  - L1: `mechanisms.L1_SYSTEM`. No revisions were made during
    development.
  - Question parser for D-ext-qp: `mechanisms.QP_SYSTEM`.
  - Extraction: the 005G.2 v4 prompt, digest `c5f72761…020a`, the same
    digest as in `samples/experiment-005/005g/llm/frozen-heldout-local.json`.
- **Retrieval.** BM25 top-5 over the whole edited corpus.
- **Development worlds.** Dev 1–3 were run (`runs/dev-a`, `dev-b`,
  `dev-c`). Held-out-family worlds 901–904 were generated during
  development for validator checks only, and one item of 901 was
  inspected. None of these is used below.

## 2. Mechanisms

| Mechanism | Description |
|---|---|
| L0 | Baseline reader |
| L1 | Epistemic-contract reader |
| H-light | L1 with citation checks |
| H-full | L1 verified by D-ext |
| D-ext | Deterministic contract over the extracted ledger, template question grammar |
| D-ext-qp | D-ext with the question parsed by the LLM (secondary) |
| D-oracle | Deterministic contract over the annotation ledger. Upper bound and benchmark consistency check, not evidence about mechanisms |

Conditions:
- **package** (primary): gold documents plus distractors.
- **retrieved**: BM25 top-5.
- **store**: D over the whole edited corpus.

## 3. Measures

As defined in `analyze.py`: decision accuracy, unsupported-answer rate,
over-abstention, justified-answer rate, status accuracy, per-cell
accuracy, minimal-pair discrimination, and L1 calibration (ECE, Brier,
AUROC). Intervals are 95% percentile bootstraps over worlds, paired,
with 5,000 replicates and seed 20261213. Worlds are equally weighted.

## 4. Hypotheses and decision rules

All hypotheses use the package condition unless stated. A difference
"is above/below 0" when its 95% interval excludes 0 on that side.
"Inconclusive" means neither the support rule nor the refutation rule
is met. A non-significant difference is never read as equivalence.

| | Hypothesis | Supported if | Not supported if |
|---|---|---|---|
| H1 | With evidence held complete, the baseline reader still gives unsupported answers | L0 unsupported-answer rate CI lower bound > 0 | its upper bound ≤ 0 |
| H2 | An explicit epistemic contract improves the reader | L1−L0 unsupported < 0 **and** L1−L0 decision > 0 | L1−L0 unsupported ≥ 0 at the lower bound, or decision < 0 |
| H3 | A deterministic contract over an LLM-extracted ledger beats the contract-prompted reader | D-ext−L1 decision > 0 **and** D-ext−L1 unsupported upper bound ≤ 0 | D-ext−L1 decision < 0 |
| H3b | (secondary) As H3, with the question parsed by the LLM (D-ext-qp) | same rule | same rule |
| H4 | Verifying L1's answers with D-ext removes unsupported answers | H-full−L1 unsupported < 0 | its lower bound ≥ 0 |
| H5 | L1's stated confidence separates correct from incorrect outputs | per-world AUROC CI lower bound > 0.5 | upper bound < 0.6 |
| H6 | Incomplete retrieval yields unsupported answers even under perfect reasoning | retrieved D-oracle unsupported CI lower bound > 0 | estimate = 0 |
| H7 | Capability necessity (one result per capability × ledger × condition) | removing it raises unsupported answers or lowers decision accuracy, with the CI excluding 0 | otherwise: not shown necessary |

The H7 capabilities are visibility, modality, supersession, conflict and
premise. They are evaluated for D-ext and D-oracle in the package and
store conditions. D-oracle results show that each cell probes its
capability (construct check). D-ext results are the realistic evidence.

**Costs reported with every hypothesis** (not decision rules):
over-abstention for each mechanism, H-full against L1 and D-ext, and
all per-cell rates.

## 5. Minimum-capability conclusion (decision procedure)

A capability enters the **V0 minimum set** if H7 marks it necessary for
D-ext in the package or store condition.

The answering architecture is recommended by the H2–H4 verdicts:
- If H3 is supported: "deterministic contract over an extracted ledger".
- If H3 is not supported but H4 is: "LLM reader with deterministic
  verification".
- If neither is supported: "no mechanism established".

The conclusion also states the costs measured in §4 (over-abstention)
and the dependence on question parsing (H3 against H3b).

## 6. Procedure

1. Commit this file and `frozen.json`.
2. Run `scripts/run-detached.sh heldout heldout 7301 … 7310`. Output
   goes to `$IVIK_EXP007_HOME/runs/heldout/`, with DONE and EXIT
   markers.
3. `analyze.py` runs unchanged. `RESULTS.md` reports every hypothesis
   whatever its verdict, plus the per-cell tables, the extraction
   statistics and the validator counts.
4. Any deviation is recorded in `RESULTS.md` under "Deviations".
