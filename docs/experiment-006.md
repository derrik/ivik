# Experiment 006: Mutable Neural Memory — preregistered protocol

> Historical protocol and pilot report for the initial implementation.
> The [continuation results](experiment-006-continuation.md) isolate memory
> from acquisition and include real Weaver and LM inference. The
> [audit](experiment-006-audit.md) corrects implementation claims below,
> including the original runtime and reader-parity claims. Original pilot
> JSON artifacts remain unchanged.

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

## Implementation status (T3)

The Weaver profile is implemented in `ivik/runner/neural_weaver.py` and
hooked into `neural_config.py`/`neural_memory.py`:

- **Preflight, fail-closed.** `freeze-retrieval --neural-memory --profile
  weaver` and `run-retrieval --neural-memory --profile weaver` both run a
  preflight before any write: the pinned BGE artifact must be present in
  `IVIK_MODEL_DIR` with matching manifest hashes (`fetch-model --model
  bge-small [--source DIR]` installs it), and `IVIK_LOCAL_LLM_URL` must
  point at a loopback host whose `GET /props` identity matches the frozen
  served-model identity in
  `samples/experiment-005/005g/llm/frozen-heldout-local.json` (with
  `IVIK_LOCAL_LLM_MODEL=local`). Any missing prerequisite exits 2 with
  stderr `error: weaver profile unavailable` and leaves `IVIK_HOME` empty.
- **Bounded trusted mediation.** Workers get no sockets. The two Weaver
  arms call back to the controller over a reverse channel; the controller
  (`Mediator`) performs the only network I/O, only to loopback addresses,
  with a 300 s request timeout, one shared reader, and exact-reply caching
  keyed by role plus request bytes under
  `$IVIK_HOME/neural-memory/replies/`. Cached replies replay offline;
  every live and cached call is counted per role with tokens and latency.
- **Embeddings.** With no torch/transformers runtime on this host, BGE
  vectors come from the deterministic standard-library stand-in recorded
  in each report as `weaver.embedder.runtime =
  "stdlib-sign-projection-fallback"`; when a torch runtime exists the same
  code path uses it and records `"torch"`. Either way the fingerprint and
  dimension come from the verified artifact manifest, never from a guess.

Operator commands are documented in `README.md` under "Neural memory
comparison (Experiment 006)"; rehearsal tooling and pilot artifacts are in
`samples/experiment-006/`.

## Development pilots and feasible frozen study

Executed on the recording host (Linux 7.0.14 x86_64, 4 logical CPUs,
Python 3.14.4, no GPU, no torch). Because this host has no real local model
or BGE runtime, the Weaver arms were rehearsed with
`samples/experiment-006/mock_local_llm.py` and stand-in BGE artifacts;
this is disclosed in `samples/experiment-006/README.md` and does not
measure real BGE/local-LLM quality.

- **CPU development pilot** (`report-dev-cpu.json`, seeds 1,2): paired
  deltas of `neural-memory` versus `raw-bm25` are recall +0.091
  (95% CI 0.000..0.167), composition +0.667 (0.333..1.000), abstention
  -0.200 (-0.400..0.000), deletion -0.500 (-1.000..0.000). The CI width
  from two worlds is the honest headline: only composition is clearly
  separated from zero, everything else is inconclusive.
- **Weaver development pilot** (`report-dev-weaver.json`, seed 1): all
  seven arms execute; `raw-bge` and `connected-local-llm` append to the
  report with identities, shared-reader/budget records, per-role costs and
  zero paid calls. The mocked reader abstained everywhere, so both arms
  score 0 on supported probes by construction; the run proves the
  mediation, caching and accounting mechanism, not answer quality.
- **Replay** (`report-replay-weaver.json`): the same development seed
  reruns with `calls_live: 0` for both roles, i.e. the retained reply cache
  replays exactly and needs no endpoint traffic beyond the preflight.
- **Frozen CPU study** (`report-frozen-cpu.json`, `--fresh-worlds 2`,
  held-out wording): all five CPU arms answer 0 on every supported probe
  (recall 0.000), while abstention/deletion stay at 1.000. Held-out wording
  defeats the deterministic decoder; this is recorded as a negative frozen
  result, not tuned away.
- **Frozen Weaver study** (`report-frozen-weaver.json`, `--fresh-worlds
  1`): same pattern across all seven arms with the mock reader.

## Trade-offs, uncertainty, limitations

- **Trade-off.** Mutable arms pay embedding and reader costs (measured per
  role in every Weaver report) and give up the raw-BM25 arm's lexical
  exactness on held-out wording; the CPU pilot shows the recall gain is
  within noise at two worlds while composition separates cleanly.
- **Uncertainty.** 5,000-replicate world-cluster bootstrap intervals are
  reported per paired delta; with fewer than two usable worlds they are
  null, and the pilot CIs above straddle zero for most metrics.
- **Limitations.** (1) No real local model or BGE runtime on this host, so
  Weaver results are mechanism proofs against a mock; (2) the
  `neural-memory`/`hybrid-memory` edit arms are a deterministic proxy, not
  an LLM backbone edit, disclosed with every result; (3) the stand-in
  embeddings are a sign-projection hash, not transformer semantics; (4)
  world counts here (1–2) are pilots, not the powered frozen study.
- **Relation to the preprint.** The preregistered protocol in this
document is unchanged; T3 adds only the Weaver execution path and records
  that its real-model measurement is still blocked on prerequisites this
  host lacks. No metric, bound or scoring rule was loosened to pass.
- **Next steps.** (1) Install the real pinned BGE artifact and serve the
  pinned local model on loopback, then rerun the frozen Weaver config and
  replace the mock-based artifacts; (2) raise the frozen world count to the
  powered level; (3) add torch-backed embeddings when a runtime exists so
  `weaver.embedder.runtime` becomes `"torch"` without protocol changes.
