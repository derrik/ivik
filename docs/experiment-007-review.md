# Experiment 007 — review of the epistemic evidence through 006.7

This review starts Experiment 007 (epistemics). It collects what earlier
experiments measured about justified answering, as distinct from
retrieval, and records which questions those experiments left open. Every
number below is copied from the cited report. Nothing was re-run for this
review.

## The claim under review

The 007 brief states: "improved retrieval and complete evidence paths do
not necessarily produce justified answers. Better knowledge delivery
sometimes increases unsupported inference and false-premise acceptance."

**Verdict: supported, but narrower than stated.** Each instance below is
real and measured. Most of them rest on a single question template, one
reader per study, and no measured calibration.

| Experiment | What improved | What got worse | Source |
|---|---|---|---|
| 004B | Iterative ranked search raised multihop (bm25 4→18/25, dense-minilm 8→24/25) | Correct abstention fell to 9/25 and 6/25, against 22/25 and 25/25 one-shot | `samples/experiment-004/004b/REPORT.md` §findings 3, H5 |
| 005C | The full corpus was the most accurate arm on multihop (34/35) | It was the worst abstainer (.743). All nine failures answered "Who leads the settlement X?" with a person, which V3 never states | `samples/experiment-005/005c/REPORT.md` H4 |
| 005E.4 | A complete-path package (`hash+path`) matched the corpus on factual accuracy at 8.6× fewer tokens | Correct abstention 19/35 against 32/35 for `graph-h2`, −.37 [−.49, −.26]. Every extra error was the settlement-leader false-premise template (0/16 abstentions) | `samples/experiment-005/005e/README.md` item 9; `005e/005e4/REPORT.md` |
| 005D.F (frontier) | Unsupported answers out of 50 unavailable questions rose with richer packages: 0 (graph), 7 (hybrid), 15 (BGE/BM25 at T256), 24 (BGE at T1024) | — | `samples/experiment-005/005d/frontier/results/REPORT.md` H4 lines |
| 005G.2 (held-out, local Qwen4 reader) | Dense BGE beat BM25 on answerable accuracy (0.555 against 0.511) | BGE abstained less on unavailable questions (0.657 against 0.750) | `samples/experiment-005/005g/llm/RESULTS-LLM.md`, downstream table |
| 006 / continuation | The matrix memory answered more | Matrix abstention 70.6% against 92.9% for the baseline, −22.35 [−27.08, −17.51] | `docs/neural-memory-closeout.md` |

## What is established

1. **Retrieval success and justified answering separate.** Delivering more
   or better-connected evidence moved answerable accuracy and abstention in
   opposite directions in four independent studies (004B, 005C, 005E.4,
   005D.F). One more (005G.2) moved in the same direction with smaller
   differences.
2. **No retrieval-side signal identified unanswerable questions.** In
   005E.4, no candidate returned an empty package for an unanswerable
   question, and the adaptive selector stopped early on every kind of
   question.
3. **The commonest failure is answering through a nearby path.**
   "Settlement → controlling faction → leader" was answered as "the
   settlement's leader". This is unsupported composition: each link is
   supported, but their composition does not answer what was asked.

## Limitations of that evidence

- **One template dominates.** The 005C and 005E.4 abstention failures
  are all `missing_local_leader` (settlements have no leaders). That is a
  schema gap, not a mistaken premise about a fact. Only the v4
  `false_premise` category contains questions that state a wrong fact.
- **Unknown is templated.** Unanswerable questions come from a few
  generator templates. No study varied *why* something is unknown: absent
  evidence, evidence published later, a missing chain link.
- **Hedging, conflict and provenance were never manipulated.** v4 corpora
  contain few weak statements (in a size-5 world, about 7–29 quoted, 4
  disputed, 1 hedged and 1–4 denied) and two contradictory questions per
  world. Their effect on readers was not measured separately.
- **Calibration was never measured.** No reader was asked for a
  confidence, so there is no ECE, risk-coverage curve or selective
  accuracy for any IVIK reader.
- **One reader per study.** Each answer-side result comes from one reader
  model, with greedy decoding.
- **Abstention was scored as one bucket.** "Uncertain", "unknown" and
  "false premise" were not distinguished. A reader that abstains on
  everything unanswerable scores the same as one that knows why.
- **Gates were calibrated on dev only.** The confidence and margin gates
  belong to the 006 matrix memory and were never applied to acquisition
  readers.

## Open questions that 007 takes up

1. Measured with the evidence held constant, is a reader's epistemic
   failure rate on each kind of non-answer (hedged, conflict, not yet
   written, absent, missing link, false premise) different from zero? Is
   it different between mechanisms?
2. Does an explicit epistemic contract in the prompt (statuses,
   visibility, modality, supersession) reduce unsupported answers, and
   what does it cost in correct answers?
3. Can deterministic checks catch the reader's unsupported answers, with
   or without an extracted ledger? Which checks are necessary?
4. How much of the deterministic advantage survives realistic extraction
   (the frozen 005G.2 extractor) rather than oracle annotations?
5. How does incomplete retrieval change the picture, holding the
   mechanism fixed?
6. Is the reader's stated confidence informative (ECE, AUROC)?

The design is in `samples/experiment-007/PLAN.md`; held-out results are in
`samples/experiment-007/RESULTS.md`.
