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
