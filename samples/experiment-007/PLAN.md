# Experiment 007 — Epistemics: plan (development phase)

Background and open questions: `docs/experiment-007-review.md`. Close-out
of the neural line: `docs/neural-memory-closeout.md`.

**Question.** What is the minimum set of epistemic capabilities a
trustworthy IVIK V0 needs? Specifically, the capabilities that let it tell
what it knows, what it can infer, what is uncertain and what it does not
know, **measured with retrieval held constant**.

## 1. Benchmark: minimal-pair epistemic cells (`suite.py`)

Worlds are v4-narrative paired studies (`generate-benchmark --paired`,
size 8, 14 mutations, conflicts 2, history 2). Dev worlds use dev
families; held-out worlds use held-out families, which have different
phrasings and spelled-out years. Each item is one question plus a set of
**document edits** to its world. Gold status is derived from the edited
annotations under contract **epistemic-v1** (see `suite.py` docstring).

| Cell | Gold | Construction | Partner |
|---|---|---|---|
| direct | known | single-claim fact, at a year when it is established | — |
| temporal_old | known | changed fact, at an earlier year; later documents are delivered too | — |
| temporal_new | known | the same fact at a later year with a different value | — |
| true_premise | known | "Who leads V, the faction X belongs to?", where V is true | — |
| composition | inferred | two hops, each established | — |
| hedged | uncertain | the direct item with every establishing sentence hedged (split-specific hedge phrases) | direct |
| conflict | uncertain | the direct item plus a new same-year document asserting a rival value | direct |
| absent | unknown | the direct item with every document about the fact removed | direct |
| before | unknown | the direct question at a year before any visible evidence; the later documents are still delivered | direct |
| link_removed | unknown | the composition item with the second hop's documents removed | composition |
| false_premise | false_premise | the true_premise question with V replaced by a wrong entity that has the downstream fact | true_premise |

There are 8 items per cell and 88 per world. Question wording never
depends on the cell; each pair asks the same question about the same
fact. Hedge phrases do not overlap between splits, and neither overlaps
the renderer's own hedge.

**Independent validation (`validate.py`).** A second resolver re-derives
every item's status and value from the *edited text*:
- Year lines are read from the text.
- Effective dates are read from the sentence ("year 18", "the ninth
  year", "nine years after the founding", with "until"/"before" ending a
  state).
- Hedge prefixes must be visible.

It shares no code with `suite.Gold`. Items where the two disagree are
excluded and counted. Mutation tests check that the validator can
disagree (`test_suite.py`).

## 2. Evidence conditions

- **package** (primary). The documents that hold the gold evidence plus
  distractors that mention the subject, in seeded order. Each sentence
  carries an id `[D<k>.S<j>]`. Retrieval success is constant by
  construction, so differences are epistemic.
- **retrieved**. BM25 top-5 over the whole edited corpus (about 110
  documents). Retrieval completeness means all documents with evidence
  about the facts the gold walk visits were retrieved. It is recorded per
  item, and decisions are reported conditional on it.
- **store** (D only). Ledger over the whole edited corpus, with no
  retrieval.

## 3. Mechanisms (`mechanisms.py`)

The reader is Qwen4-35B-A3B Q4_K_M (the 005G.2 reader), on a local
llama.cpp server with greedy decoding, thinking disabled and JSON-schema
output. Every reply is cached by request.

| Mechanism | Kind | Description |
|---|---|---|
| L0 | intelligence | The shared IVIK reader prompt, unchanged: answer or abstain |
| L1 | intelligence | Epistemic-contract reader: short check, status (5-way), answer, cited sentence ids, confidence |
| D-oracle | deterministic | Contract over the annotation ledger of the delivered documents. An upper bound, not deployable |
| D-ext | hybrid (extract → reason) | The same contract over a ledger extracted by the frozen 005G.2 extractor (prompt v4, unchanged) |
| H-light | hybrid (reason → check) | L1's answer is kept only if it cites a delivered, visible sentence containing the answer |
| H-full | hybrid (reason → verify) | H-light, and the answer must equal D-ext's answer. Otherwise D-ext's status, or uncertain |
| D-ext-qp | hybrid (parse → extract → reason) | D-ext with the question parsed by the LLM instead of the template grammar (added during development) |

D uses a deterministic question grammar (the v4 templates). Its coverage
is reported. Held-out questions use the same templates, so grammar
coverage on held-out does not measure generalisation (limitation).

**Capability ablations.** Each D capability is switched off in turn, on
both ledgers, and inside H-full:
- visibility
- modality
- supersession
- conflict detection
- premise check

## 4. Measures (`analyze.py`)

- **decision accuracy**: answer when gold is known/inferred (with an
  accepted value), otherwise do not answer;
- **unsupported-answer rate**: answering a non-answering item;
- **over-abstention**: not answering an answering item;
- **justified-answer rate**: a correct answer whose cited sentences are
  all visible and cover every hop's gold support;
- **status accuracy**: 5-way;
- **pair discrimination**: both items of a minimal pair decided
  correctly;
- **L1 calibration**: ECE (10 bins), Brier and AUROC of confidence for
  status-and-value correctness;
- **retrieval vs epistemics**: decision accuracy conditional on retrieval
  completeness.

Intervals are 95% paired percentile bootstraps over worlds (5,000
replicates). Worlds are equally weighted.

## 5. Procedure

1. **Dev** (seeds 1–3). Run all mechanisms. L1 prompt development is
   limited to at most two revisions, judged on dev only. The extraction
   prompt stays frozen at 005G.2 v4. Every revision is logged in
   `DEVLOG.md` with the dev numbers that motivated it.
2. **Preregistration** (`PREREGISTRATION.md`): hypotheses, primary
   contrasts, decision rules, held-out seeds and frozen digests (prompts,
   code, world arguments). Committed before any held-out world is
   generated.
3. **Held-out**: fresh seeds, held-out families. The run is detached in
   tmux with DONE and exit markers. Analysis is unchanged.
4. **Results**: `RESULTS.md`, with all preregistered outcomes reported,
   including those not supported.

## 6. Scale and cost

There are 88 items per world. Per world the run makes about 130
extraction calls (whole edited corpus, cached per document text) and 352
reader calls (88 × 2 conditions × L0/L1). All calls are local, with no
paid API use.
