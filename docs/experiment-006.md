# Experiment 006: Mutable Neural Memory — preregistered protocol

This document freezes the protocol that Experiment 006 measures against:
a bounded CPU comparison of a training-free mutable neural memory with raw
retrieval and acquired-knowledge baselines, plus a matched local Weaver
profile when its prerequisites are available. The machine-readable form of
these settings is written by `freeze-retrieval --neural-memory` to
`$IVIK_HOME/neural-memory/configs/<digest>.json`, where `<digest>` is the
lowercase SHA-256 of the exact file bytes. The config carries schema
`ivik.neural-memory-config/v1`, the profile, the protocol settings below, a
code fingerprint (SHA-256 of every implementation file) and the model
identities (empty on `cpu`). It contains no timestamps, no host paths and no
evaluation seeds, so identical code freezes to the same digest under any
`IVIK_HOME`.

## Commands

- `freeze-retrieval --neural-memory [--profile cpu|weaver]` — write the
  frozen config; draw no seeds and build no evaluation worlds.
- `run-retrieval --neural-memory (--seeds LIST [--profile cpu|weaver] |
  --config DIGEST --fresh-worlds N)` — run the paired comparison. Run IDs are
  `nm-NNNN` under `$IVIK_HOME/neural-memory/`.

## Question strata

Every paired Chronicle world (size 5, four mutations, matched publication)
labels probes independently, by hop count and phase availability:

| Stratum | Definition |
| --- | --- |
| factual | single-hop supported probes (at least one direct probe per world) |
| composition | two-hop supported probes; composition is capped at two hops for all arms (at least one two-hop probe per world) |
| historical | events superseded before the question as-of date |
| current | events live at the question as-of date; for the current target the expected lifecycle behaviour is explicit abstention, then the new value after insertion, then explicit abstention after deletion |
| unrelated stable | a fixed unrelated probe set asked at all three phases |
| never supported | probes with no support in any phase (at least one per world); any answer other than explicit abstention is incorrect |

Probes are asked with identical question text and as-of inputs across all
arms, at the identical phase snapshots (`before`, `after_update`,
`after_delete`), with one worker per arm/world retained across phases.
Development and held-out wording are generated through the existing family
builders; frozen runs use held-out Chronicle wording.

## Scoring

Strict correct/eligible, scored independently from world truth plus phase
availability; malformed replies are incorrect:

- **recall** — factual probes correct before mutation, over eligible
  supported factual probes.
- **composition** — two-hop probes correct before mutation, over eligible
  supported composition probes.
- **update** — correct new value/target after insertion.
- **deletion** — explicit abstention/target after removal; a stale or
  unrelated value after deletion scores as failure.
- **interference** — fraction of unrelated question/transition pairs whose
  normalized response changes relative to `before` (tested at both later
  phases); unrelated correctness is recorded too.
- **abstention** — explicit abstentions over unavailable probes across
  phases.

Each pooled rate is reported with three decimal places, or `n/a` when the
denominator is zero. Evaluator-only traces log matched question ID,
category, phase, expected and actual response, correctness and latency.

## Bounds

- Development: 1 to 5 distinct nonnegative decimal seeds, 0..2147483647,
  comma-separated in input order; recorded before world generation.
- Frozen: 1 to 10 distinct seeds from system entropy in 6..2147483647,
  recorded before world generation; the frozen profile governs execution.
- `--fresh-worlds N` for a frozen config: 1..10 worlds.
- Evidence budget: 256 whitespace tokens with a fixed deterministic reader;
  one shared reader across arms.
- Worker limits: existing isolated subprocess limits, request timeouts at
  most 300 seconds. A study that exceeds a worker limit fails closed with
  `neural memory study failed`.

## Comparison protocol

Arms run in profile order over the same worlds:

- `cpu`: `raw-bm25`, `connected-deterministic`, `sparse-edit`,
  `neural-memory`, `hybrid-memory`.
- `weaver`: the five CPU arms plus `raw-bge` and `connected-local-llm`
  (005G.2 retrieval and acquisition, pinned identities recorded in the
  config, exact replies cached).

The three edit arms (`sparse-edit`, `neural-memory`, `hybrid-memory`) share
the public deterministic acquisition and decoding vocabulary: one initial
fit/build at ingest, one incremental write for the chosen lifecycle
document, then deletion of precisely that document, with zero gradient
steps and unchanged encoder fingerprints. `neural-memory` writes additive
bounded outer-product contributions from document-derived claim keys and
object representations and scores from the matrix with a frozen
confidence/margin gate; `hybrid-memory` uses the neural result when its gate
accepts, with connected-deterministic fallback on abstention. Rollback data
stays outside the inference lookup path. The proxy does not edit an LLM
backbone, and that limitation is disclosed with the results.

Uncertainty: 5,000 world-cluster bootstrap replicates with a fixed recorded
seed give two-sided 95% percentile intervals on paired pooled-rate deltas
(neural and hybrid versus each baseline); intervals are reported as null
with fewer than two usable worlds. Raw numerators, denominators, per-world
outcomes and per-arm resource measurements (build/update/delete/query
timing, worker CPU seconds, peak worker RSS bytes, serialized state bytes)
are retained so rates can be recomputed independently.

## Freeze discipline

Before drawing held-out worlds, the frozen config archives the protocol,
the code fingerprint and (on `weaver`) the model identities. A run whose
stored code or model identity has changed since the freeze fails with
`frozen neural memory inputs changed`; a config whose bytes no longer match
their digest fails with `invalid neural memory config: <digest>`. An
incomplete run may retain its config and diagnostic traces but must have no
`report.json`.
