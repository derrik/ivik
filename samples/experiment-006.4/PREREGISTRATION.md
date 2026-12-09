# 006.4 held-out preregistration (2026-12-09)

This file is written and committed **before** any held-out world is drawn.
The development data it relies on (seeds 3, 7 and 11) are archived in
`runs/dev-pilot/`. Defects found in the accepted worker, and their
corrections, are in [AUDIT.md](AUDIT.md).

## Frozen components

| Component | Value |
|---|---|
| Backbone | Qwen2.5-0.5B base, revision `060db6499f32faf8b98477b0a26969ef7d8b9987` |
| `model.safetensors` | `88c142557820ccad55bb59756bfcfcf891de9cc6202816bd346445188a0ed342` (same as the 006 continuation) |
| Parameter digest | `1bdc849ccccb16b57ade1d148e436104163fb3bafecf71878a9f89a302db9eda`, measured before and after every run |
| Worker | `samples/experiment-006.4/weaver_worker.py`, protocol `ivik.neural-worker/v2`, sha256 `9f0041e6f12227397ecd6cfff2f296165c1c4af779de46cc321681f42da6e6ee` |
| Primary neural layers | **8-15**, the middle third of 24 layers. Specified before any real-model data; *not* tuned. |
| Scaffold | sha256 `7ed9dfa15a0738062c8b8770015c2470844b0a10a29981ee6f7ebd076098a5a0` |
| Runtime | CPU, float32, 8 threads, greedy decoding, at most 48 new tokens |
| Protocol config | `e99718b83237a8e7bfbc09390b3c864d123880c12ad8661e733b4a74c9777ee3` (`runs/heldout/frozen-config.json`; code fingerprint `207476a2…ce12`, the same as the development pilot) |
| Held-out worlds | 10 fresh seeds from system entropy, with held-out question templates |

The worker is not part of the config's code fingerprint. Each run's
`config.json` records the worker's full identity: the worker's sha256,
its layers, the file digests and the parameter digest. Any mismatch with
the table above invalidates the run.

## Primary analysis (the CLI)

```
run-retrieval --compiled --config DIGEST --fresh-worlds 10
```

The run uses the worker started with `--neural-layers 8-15`, pinned with
`IVIK_NEURAL_SHA256`.

- **Validity checks.** If any check fails, the comparison it supports is
  reported as invalid, not as a finding.
  - `AGREEMENT prefix-cache text` must be 360/360. The exact prefix cache
    must reproduce text delivery.
  - `AUDIT unchanged=yes`.
  - The worker identity matches the table above.
- **P1 and P2: the capability verdict as frozen.**
  - P1 is neural − text; P2 is neural − prefix-cache.
  - Each is a paired world-cluster bootstrap with 2000 replicates and seed
    20261208.
  - `capability=yes` requires the lower bound to exceed 0 on both lines.
  - `efficiency=yes` requires low > −0.050 and latency ratio < 1 on both
    lines.
- **K1: knowledge dependence.** text − none, with the same bootstrap. The
  lower bound must exceed 0, or the suite cannot detect delivery on this
  backbone at all.
- **Revision.** Correct, stale and other counts per arm. Artifact
  compiles and invalidations, from the COST lines.

The development expectation, stated before the data, is that P1 and P2
fail. On development, neural(8-15) scored 0.019, equal to none. The
held-out run tests whether that holds on unseen worlds and templates.

## Secondary decomposition (same held-out seeds)

```
diagnose.py MODEL_DIR SEEDS OUT --heldout --ranges all,8-15,8-23
analyze.py REPORT OUT
```

Each contrast is computed for two variants: the full delivery bundle, and
the gold documents only.

| Contrast | Definition | What it separates |
|---|---|---|
| S1 | all-layer modular states − text | Cost of encoding documents independently, with no cross-document attention. Layers are not restricted. |
| S2 | 8-15 − all-layer | Cost of restricting injection to intermediate layers |
| S3 | 8-23 − text | A range **selected on development data**. It is the best restricted range on the dev cloze test, so this is the first test of a dev-generated hypothesis on unseen data. It is not part of the frozen verdict. |
| S4 | diagnostic 8-15 answers vs CLI neural answers | Determinism, and that the diagnostics use the worker's code path. 360/360 is expected. |
| Cloze | completion of `RULE pack=P: result = (input *` per range | Whether injected states carry document content at all, with no arithmetic |

All intervals are paired world-cluster bootstraps with the settings
above. An interval that includes 0 is reported as *inconclusive*, never
as equivalence.

## How failures are classified

- **Implementation failure.** The mechanism did not do what it claims:
  - the prefix cache disagrees with text;
  - all-layer injection of a single document is not bit-identical to the
    prefix cache;
  - the diagnostics and the CLI disagree;
  - the parameter digest changes.

  These are checked by K2, S4 and `AUDIT`, and the bit-identity by the
  pre-run equivalence probe (the AUDIT.md corrections).
- **Architectural failure of training-free restricted injection.** The
  implementation checks pass, but S2 is negative: knowledge states read
  at layers 8-15 alone do not change behaviour, while the same states at
  all layers do.
- **Architectural cost of modular encoding.** S1 is negative in the
  delivery variant but not in the gold-only variant. Independently encoded
  documents cannot be disambiguated against confusable twins without
  cross-document attention.

## Deviations from the accepted 006.4 design (8f03dfcc)

1. **Worker protocol v2.** The worker was replaced, not patched: AUDIT.md
   A1–A10 list why.
2. **Prefix-cache artifacts.** There is one artifact per ordered delivery
   bundle, not one per document. A per-document cache cannot be an exact
   prefix cache (A7). The source-hash keying, invalidation and release
   lifecycle is unchanged.
3. **A worked example in every prompt.** It precedes every question in
   all model arms (S2 in AUDIT.md). Without it, every model arm is at
   floor.
4. **Scoring.** The answer is the integer on the reply's `Answer:` line,
   not the whole normalized reply (S1 in AUDIT.md).
5. **Seed shift `seed % 50`** in question inputs (S3 in AUDIT.md). Seeds
   below 50 are unchanged.
6. **Runtime.** CPU, float32. The GPU is held by another service and is
   not stopped for this experiment.
7. **Development diagnostics before freezing.** A layer sweep and a cloze
   probe ran on development worlds; they are archived. The primary layers
   remained 8-15. The range 8-23 enters only as the labelled secondary
   contrast S3.
8. **Mock results.** The v1 mock numbers in `docs/experiment-006.4.md`
   remain infrastructure checks, not model results.
