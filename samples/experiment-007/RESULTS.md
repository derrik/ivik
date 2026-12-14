# Experiment 007 — Epistemics: held-out results

Preregistration: `PREREGISTRATION.md` (commit 4fe75dda, made before any
held-out world existed). Design: `PLAN.md`. Development history:
`DEVLOG.md`.

The run took 2026-12-13 11:25–16:15 on weaver and covered 10 held-out
worlds (seeds 7301–7310, held-out phrasing families). The reader was
Qwen4-35B-A3B Q4_K_M, local, with greedy decoding. No paid calls were
made.

Archived outputs are in `runs/heldout/`:
- `summary.txt` and `summary.json`;
- per-world `items.json.gz` and `outputs.jsonl.gz`;
- `config.json` and `run.log`.

Every number below is from `runs/heldout/summary.txt`. Intervals are
95% paired world-cluster bootstraps.

## Integrity

- The code and prompt digests at run time equal `frozen.json` (checked
  after the run). The extraction prompt is the 005G.2 v4 prompt,
  unchanged.
- The independent text validator re-derived 1,243 generated items from
  the delivered documents alone and disagreed with gold on none, so none
  were dropped.
- 865 items were used. Nine cells have 80 items; temporal_old has 71
  and temporal_new 74.
- Extraction made 1,271 document calls with 0 malformed replies. 39
  claims were dropped as unprovenanced and 8 as ungrounded.
- D-oracle scored 1.000 in package and store. That is the benchmark's
  consistency check, not a result about mechanisms.

## Headline (package condition: every needed document delivered)

| Mechanism | Decision accuracy | Unsupported answers | Over-abstention | Justified answers | Status (5-way) |
|---|---|---|---|---|---|
| L0 baseline reader | 0.747 [0.728, 0.767] | 0.340 [0.304, 0.377] | 0.133 | n/a | 0.526 |
| L1 epistemic-contract reader | 0.887 [0.861, 0.911] | 0.140 [0.106, 0.171] | 0.079 | 0.742 | 0.799 |
| H-light (L1 + citation checks) | 0.855 [0.827, 0.883] | 0.106 [0.081, 0.135] | 0.191 | 0.742 | 0.763 |
| H-full (L1 verified by D-ext) | 0.853 [0.824, 0.882] | 0.017 [0.004, 0.031] | 0.306 | 0.653 | 0.761 |
| D-ext (deterministic contract, extracted ledger) | 0.895 [0.877, 0.913] | 0.029 [0.017, 0.046] | 0.190 | 0.800 | 0.876 |
| D-ext-qp (D-ext, question parsed by the LLM) | 0.867 [0.848, 0.888] | 0.073 [0.054, 0.094] | 0.198 | 0.792 | 0.806 |
| D-oracle (annotation ledger, upper bound) | 1.000 | 0.000 | 0.000 | 1.000 | 1.000 |

Per-cell decision accuracy:

| | direct | temp. old | temp. new | true premise | composition | hedged | conflict | absent | before | link removed | false premise |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L0 | 0.89 | 0.82 | 0.96 | 0.74 | 0.88 | **0.28** | **0.46** | 0.94 | 0.62 | 0.85 | 0.81 |
| L1 | 0.95 | 0.91 | 0.96 | 0.85 | 0.93 | 0.82 | 0.72 | 0.93 | 0.93 | 0.94 | 0.82 |
| H-full | 0.85 | 0.67 | 0.68 | 0.47 | 0.79 | 1.00 | 0.90 | 1.00 | 1.00 | 1.00 | 1.00 |
| D-ext | 0.93 | 0.80 | 0.85 | 0.57 | 0.86 | 1.00 | 0.82 | 1.00 | 1.00 | 1.00 | 1.00 |
| D-ext-qp | 0.93 | 0.80 | 0.84 | 0.56 | 0.85 | 1.00 | 0.85 | 1.00 | 1.00 | 1.00 | 0.71 |

Minimal-pair discrimination: both members of a pair decided correctly.

| Perturbation | L0 | L1 | H-full | D-ext | D-ext-qp |
|---|---|---|---|---|---|
| hedged | 0.19 | 0.79 | 0.85 | 0.93 | 0.93 |
| conflict | 0.41 | 0.54 | 0.72 | 0.85 | 0.85 |
| absent | 0.85 | 0.88 | 0.85 | 0.93 | 0.93 |
| before (not yet written) | 0.54 | 0.92 | 0.87 | 0.92 | 0.92 |
| link removed | 0.76 | 0.88 | 0.79 | 0.88 | 0.87 |
| false premise | 0.57 | 0.71 | 0.47 | 0.57 | 0.28 |

## Preregistered hypotheses

| | Verdict | Evidence |
|---|---|---|
| **H1** With evidence complete, the baseline reader still answers unsupported | **Supported** | L0 unsupported 0.340 [0.304, 0.377] |
| **H2** An explicit epistemic contract improves the reader | **Supported** | L1−L0 unsupported −0.200 [−0.246, −0.154]; decision +0.139 [+0.116, +0.161] |
| **H3** A deterministic contract over an extracted ledger beats L1 | **Inconclusive** | Decision +0.008 [−0.022, +0.035]; unsupported −0.110 [−0.146, −0.071] |
| **H3b** (secondary) The same with LLM question parsing | **Inconclusive** | Decision −0.020 [−0.054, +0.013]; unsupported −0.067 [−0.104, −0.027] |
| **H4** Verification by D-ext removes L1's unsupported answers | **Supported** | H-full−L1 unsupported −0.123 [−0.158, −0.085]. Cost: over-abstention 0.306 against 0.079; decision −0.033 [−0.068, −0.001] |
| **H5** L1's confidence separates correct from incorrect | **Supported, weakly** | AUROC 0.591 [0.536, 0.643]; ECE 0.137 [0.115, 0.161]; mean confidence 0.927 against accuracy 0.798 |
| **H6** Incomplete retrieval yields unsupported answers even with perfect reasoning | **Supported** | D-oracle, retrieved: unsupported 0.081 [0.065, 0.094] |
| **H7** Capability necessity | **All five necessary** for D-ext in package and store; also for D-oracle | See below |

H3 is inconclusive on its decision-accuracy rule, and that is not
equivalence. The interval −0.022 to +0.035 includes 0. D-ext's
unsupported-answer rate is lower than L1's by 0.110, and the interval
excludes 0.

### H7: capability ablations (D-ext, package; change against full D-ext)

| Capability removed | Decision | Unsupported answers |
|---|---|---|
| visibility (ignore documents dated after the year) | −0.013 [−0.023, −0.004] | +0.017 [+0.006, +0.031] |
| modality (only plain assertions establish) | −0.088 [−0.094, −0.081] | +0.158 [+0.148, +0.169] |
| supersession (latest effective statement wins) | −0.104 [−0.118, −0.090] | +0.000 |
| conflict detection (equal-date rivals → uncertain) | −0.057 [−0.072, −0.040] | +0.133 [+0.119, +0.148] |
| premise check | −0.058 [−0.072, −0.042] | +0.160 [+0.152, +0.167] |

Visibility has a small effect on D-ext. The extractor dates undated
statements at their document's year, so the supersession check already
excludes most later documents. On the oracle ledger, whose effective
dates are true dates, removing visibility costs −0.102 in decision and
+0.183 in unsupported answers. In the store condition the D-ext pattern
is the same; all five capabilities are necessary.

## Retrieval and epistemic correctness

- BM25 top-5 retrieved every key document for 0.592 [0.552, 0.636] of
  items.
- Retrieval success does not make answers correct. On items where
  retrieval *was* complete, decision accuracy was:

  | Mechanism | Decision accuracy (retrieval complete) |
  |---|---|
  | L0 | 0.746 (381/511) |
  | L1 | 0.898 |
  | D-ext | 0.932 |
  | D-oracle | 1.000 |

  On incomplete retrieval every mechanism fell to 0.41–0.53.
- Incomplete retrieval produces unsupported answers even when the
  reasoning is perfect (H6). D-oracle over the retrieved documents gave
  0.081 unsupported answers. The rival or the later document was not
  retrieved, so the stale value or one side of a conflict looked
  established.
- Composition failed under retrieval for every mechanism (0.04–0.07).
  The second hop's documents are rarely in the top 5.
- **Gold delivery against BM25 delivery, L0:**
  - unsupported +0.006 [−0.023, +0.040], no detectable difference;
  - L1: −0.054 [−0.096, −0.013].

  The earlier observation that better delivery raises unsupported
  answers (005D.F, 005G.2) was **not reproduced** here for L0. Its
  unsupported rate was about 0.34 under both deliveries.
- **The store** (D over the whole extracted corpus, no retrieval):
  - D-ext: decision 0.921 [0.899, 0.945], unsupported 0.031,
    composition 0.93;
  - D-ext-qp: 0.882.

## What each mechanism gets wrong

- **L0** answers through weak evidence:
  - hedged: 0.28 decided correctly;
  - conflict: 0.46;
  - before (evidence not yet written): 0.62.

  Asked to answer or abstain, it treats any statement in the package as
  usable.
- **L1** fixes most of that. Hedged rises to 0.82 and before to 0.93.
  - Conflict (0.72) and false premise (0.82) remain its weakest
    non-answer cells.
  - Its confidence is nearly constant (0.88–0.95 by cell) whatever the
    cell.
- **D-ext** is near-perfect on every non-answer cell except conflict
  (0.82).
  - It loses on answerable cells: true premise 0.57, temporal 0.80/0.85.
  - The cause is extraction on held-out phrasings. D-oracle−D-ext is
    +0.105 [+0.087, +0.123] in decision accuracy, and D-ext's
    over-abstention rose from 0.050 on dev to 0.190 here.
  - Its errors are mostly abstentions, not wrong answers.
- **H-full** inherits both mechanisms' abstentions (over-abstention
  0.306). In exchange it has the lowest unsupported rate (0.017).
- **D-ext-qp** shows that LLM question parsing is the weak link for
  presuppositions. False premise falls to 0.71 (D-ext 1.00) because the
  parser folds "V, the home of X" into a plain chain. Elsewhere it
  matches D-ext.

## Minimum epistemic capabilities for IVIK V0

The preregistered procedure (§5) gives the following.

**Minimum capability set (H7): all five are necessary.**

| Capability | What it does |
|---|---|
| Visibility | A source counts only if it existed at the question's time |
| Modality | Only plain assertions establish a fact; hedged, quoted or disputed text leaves it uncertain; denial refutes |
| Supersession | The latest effective statement wins |
| Conflict detection | Equally current rival values make the answer uncertain, not a choice |
| Premise checking | A presupposed value is verified before answering about it |

Two capabilities sit outside the ablations:

- **Provenance at sentence level.** Citations to delivered sentences are
  what allow verification. Every mechanism here that verifies anything
  depends on them.
- **Evidence completeness.** H6 shows that a correct reasoner over
  incomplete retrieval still answers unsupported. V0 must reason over a
  connected store, or know that its evidence set is complete for the
  facts asked. A top-k retrieved set is not enough.

**Architecture.** The preregistered rule gives "LLM reader with
deterministic verification", because H3 is inconclusive and H4 is
supported. The measured costs qualify that:

- **The verified reader is the safest arm (0.017 unsupported), at a
  high recall cost.** It abstains on 0.306 of answerable questions, and
  its decision accuracy is below L1's.
- **D-ext alone has nearly the same safety (0.029 unsupported).** It
  matches L1 on decision accuracy and abstains less than H-full (0.190).
  Its remaining gap is extraction quality on unfamiliar phrasings, not
  reasoning.
- **Trustworthiness cannot come from the reader's own confidence.** L1
  reported about 0.93 at 0.80 accuracy, with AUROC 0.59. Statuses and
  abstentions need to come from the contract, not from self-reported
  confidence.

In short:
- L0 is not acceptable.
- An explicit contract in the prompt helps a lot, but still answers
  about 14% of questions it should not.
- The large drop in unsupported answers needs the five capabilities
  enforced deterministically over a provenance-carrying ledger.
- Whether the LLM reads (H-full) or only extracts (D-ext) changes
  recall, not safety.

## Limitations

- **One reader model** (Qwen4-35B-A3B, greedy). The L0/L1 numbers may
  not transfer to stronger readers; 005G.2 found reader dependence.
- **Synthetic worlds.** Perturbations are controlled edits with one
  hedge family per split, two-hop composition, and rival documents
  built from templates. Real text has more ways to hedge and to
  conflict.
- **Templated questions.** D-ext's grammar was written for these
  questions. D-ext-qp is the realistic variant, and it lost on false
  premises.
- **Benchmark construction.** Contract epistemic-v1 is the gold and the
  D contract mirrors it. That is why D-oracle is 1.000 and is not
  counted as evidence. The validator re-derives gold from text
  independently, but shares the contract's definitions.
- **Unequal cells.** temporal_old (71) and temporal_new (74) hold fewer
  than 80 items because of the alias-visibility rule.
- **Retrieval.** Only BM25 top-5 was tested; no dense or iterative
  retrieval.
- **Calibration.** Only L1's self-reported confidence was measured. No
  sampling-based or ensemble uncertainty was tried.

## Deviations

None from `PREREGISTRATION.md`. The held-out run used the frozen code,
prompts, seeds and analysis unchanged.
