# Experiment 005G — Comprehension: ingestion-time knowledge acquisition

> **005G.2 status.** On 10 fresh held-out worlds, where the grammar
> extracted nothing:
> - **Local extraction** (Qwen4-35B-A3B, $0) recovered 91% of gold units at
>   0.93 precision.
> - **Frontier extraction** (Sonnet 4.6) recovered 95% at 0.98 precision.
> - **With the local reader**, connected learned stores beat raw BGE by 7.0
>   points (local extraction) and 12.3 points (frontier extraction). The
>   frontier store is within 1.6 points of the gold store.
> - **With a frontier reader**, the local store's advantage over raw
>   retrieval shrank and lost significance (+4.1 [−2.1, +10.5] over BGE).
>
> Paid spend: $11.47 of the authorized $15. See `llm/RESULTS-LLM.md`.

**Question.** Does building a knowledge store once, at ingestion time,
make evidence for questions more complete and more interpretable than
retrieving raw sentences?

A knowledge store holds claims with modality, provenance and resolved
identity. The study separates three sources of the effect:
- extraction quality;
- identity resolution;
- graph connection.

| File | Content |
|---|---|
| `PREREGISTRATION.md` | Hypotheses, contrasts and protocol. Written before the archived held-out run. |
| `RESULTS.md` | Findings, including negative results and limitations. |
| `COSTS.md` | Measured local costs, the Weaver local-LLM estimate, and the frontier estimate within $15. **Frontier runs await authorization.** |
| `ANVIL-RECOVERY.md` | Design for factory failure recovery: fingerprints, adjudication, versioned revisions. |
| `frozen-heldout.json` | The frozen held-out configuration. |
| `runs/dev-256/` | Development seeds 1–10, T = 256. |
| `runs/dev-64/` | Development seeds 1–10, T = 64 (exploratory). |
| `runs/heldout-256/` | Frozen held-out run: 10 fresh worlds, interrupted after 4 and resumed. |
| `llm/` | **005G.2: LLM-assisted acquisition.** `PREREGISTRATION-LLM.md`, `DEVIATIONS-LLM.md`, `DEV-PILOT.md`, `RESULTS-LLM.md`, `COSTS-LLM.md`, the frozen config `frozen-heldout-local.json`, archived runs with every model reply, and verification scripts. |

Each `runs/*/` directory contains:
- `config.json`, which holds the seeds;
- `state.json`;
- `report.json`;
- the exact program output in `stdout*.txt`.

The per-world study directories and stores are not archived. They
regenerate deterministically from the seeds in `config.json`.

## Design

### Worlds (C1)

Each world is
`generate-benchmark --paired --publication matched --families F --seed S`,
built inside the run directory. The study uses:
- the delayed-publication v4 corpus;
- the v4 questions;
- answers that are answerable (`available` with a non-empty proof);
- the gold `annotations-delayed`.

Development worlds use dev families and explicit seeds. Held-out worlds
are reachable only through a frozen config and fresh seeds from OS
entropy. Those seeds are saved in `config.json` before any world is built.

### Stores

The study builds up to three stores per world:
- **deterministic.** The G1–G6 grammar with pronoun and alias identity.
- **deterministic-noid.** The same grammar with identity disabled.
- **oracle.** Built from gold. It is evaluator-only.

Each store is scored with `validate-benchmark --knowledge` logic. The
`EXTRACT` lines report precision, recall, UNCERTAIN_AS_FACT, identity and
ingest time.

### Arms (C2)

There are eight evidence-package arms per question, each packed by BM25
rank into a T-token budget:

| Arm | Delivers |
|---|---|
| raw-bm25 | Body sentences. |
| oracle-evidence | The first visible gold support group of each proof claim. |
| normalized-X | Store claims, ranked by `<subject> <predicate> <object> (<modality>)`. |
| connected-X | Claims touching entities named in the question, then claims touching entities reached through them. |

### Metrics (C3)

- **complete.** Every proof claim has a visible support group inside the
  delivered spans.
- **interpretable.** The package is complete and also names every proof
  subject and object.

### Contrasts (C4)

The five contrasts use 95% world-cluster bootstrap intervals with seed
20261206.

## Operator commands

Run from the repository root. `IVIK_HOME` defaults to `./.ivik_home`.

```bash
# Development study (deterministic, free, about 2 s)
python3 ivik.py run-retrieval --comprehension --seeds 1,2,3,4,5,6,7,8,9,10
python3 ivik.py run-retrieval --comprehension --seeds 1,2,3,4,5,6,7,8,9,10 --token-budget 64

# Freeze, then run fresh held-out worlds (confirmatory)
python3 ivik.py run-retrieval --comprehension --freeze frozen.json --families heldout
python3 ivik.py run-retrieval --comprehension --config frozen.json --fresh-worlds 10

# Subsets of arms
python3 ivik.py run-retrieval --comprehension --seeds 1 --arms raw-bm25,connected-deterministic
```

### Resumable commands

Every run writes `$IVIK_HOME/comprehension/cg-NNNN/state.json` after each
world. An interrupted run is finished with the settings it started with:

```bash
python3 ivik.py run-retrieval --comprehension --config frozen.json --fresh-worlds 10 --stop-after 4   # STATUS partial
python3 ivik.py run-retrieval --comprehension --resume cg-0003                                         # STATUS complete
```

`--resume` accepts no settings: they are fixed by the run's `config.json`.
A run whose config was frozen against different extractor sources refuses
to start (`error: frozen extractor changed`).

### Knowledge-store commands used by the study

```bash
python3 ivik.py render-corpus --acquire --corpus <corpus> --out <store> [--extractor deterministic|deterministic-noid]
python3 ivik.py render-corpus --acquire --corpus <corpus> --out <store> --extractor oracle --annotations <gold>
python3 ivik.py search-corpus --knowledge <store> --entity "<name>" [--as-of N] [--via lives_in,controlled_by]
python3 ivik.py validate-benchmark --knowledge <store> --annotations <gold> --corpus <corpus>
```

### LLM-assisted acquisition (005G.2)

Local extraction and reading run through `run-acquisition` against the
owner's llama.cpp server. They are free; a held-out world takes about 10
minutes. Paid frontier stages (estimated and actual costs in `llm/COSTS-LLM.md`)
need `--live`, `--max-cost-usd` and the owner's authorization. They run on
the local run's worlds with `--config llm/frozen-heldout-paid-*.json
--worlds-of ga-0003`.

```bash
export IVIK_LOCAL_LLM_URL=http://127.0.0.1:8082/v1/chat/completions
python3 ivik.py run-acquisition --seeds 1,2,3,4,5                         # dev pilot (dev families)
python3 ivik.py run-acquisition --config samples/experiment-005/005g/llm/frozen-heldout-local.json --fresh-worlds 10
python3 ivik.py run-acquisition --replay ga-0003                           # from cache, no model calls
python3 ivik.py run-acquisition --estimate-paid ga-0003                    # offline paid estimate
```

`llm/scripts/archive_run.py restore llm/runs/heldout <IVIK_HOME>` restores
the archived replies, so a run can be replayed without the model.
