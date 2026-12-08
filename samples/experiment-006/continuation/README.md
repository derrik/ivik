# Experiment 006 continuation artifacts

The [results and decision](../../../docs/experiment-006-continuation.md)
report a matched-acquisition comparison, genuine Weaver inference and a
separate inference-integrated LM proof of concept. The
[audit](../../../docs/experiment-006-audit.md) reviews commit
`b7de1f967384c21f72dea0ee9bbb9d81fb1cf4bb`. Original pilot JSON files one
directory above are preserved byte-for-byte.

| Directory / file | Contents |
| --- | --- |
| `mechanism/` | Ten worlds × local/oracle acquisition, four storage arms, full query/lifecycle traces, bootstrap summaries |
| `capacity/` | 360 cells with per-query outcomes, update/deletion timings, storage accounting |
| `capacity-initial/` | Preserved first capacity pass, before adding richer per-query auditing |
| `runtime/` | Separate warm, arm-local tokenizer-cache timing audit |
| `weaver/` | Real BGE and Qwen4 results, 1,276 observations, 657 exact request/reply entries |
| `lm-poc/` | Real Qwen2.5 forwards, edit keys' hashes, per-token logit/trigger traces, lifecycle and drift diagnostics |
| `*/executed-source.zip` | Exact source snapshot matching that run's config, including original paths before later packaging changes |
| `manifest.json` | Artifact sizes/hashes and unchanged historical pilot hashes |
| `verification.json` | Offline replay and integrity audit result |
| `environment.json` | Hardware, package versions and thread settings |
| `analysis.json` | Capacity aggregates, pooled LM outcomes and reconciled forward accounting |
| `implementation-check.json` | Five real-model generation checks after the decode-limit fix |
| `capacity.png`, `capacity.svg` | Exportable capacity plots; shaded seed ranges are not confidence intervals |

No API credentials or model weights are included. All inference was local
and paid inference cost was $0. The archived 005G.2 acquisition files remain
in their existing location and are addressed by path and SHA-256 in reports.

## Offline verification

From the repository root on Weaver:

```bash
export IVIK_MODEL_DIR=/home/derrik/.local/share/ivik/models
PY=/home/derrik/.local/share/ivik/embeddings-venv/bin/python
$PY samples/experiment-006/continuation/scripts/verify.py
```

This checks all archive hashes, executed source manifests, corpus input
identities recorded in the runs, equal acquired inputs and probes across
arms, token counts, exact cached requests, per-query scores, aggregate
metrics, bootstrap intervals in the recorded world order, and LM token
traces. It makes zero model or network calls. It requires the pinned
005G.2 tokenizer and `tokenizers`; optional experiment libraries are needed
only for running new measurements.

## Repeat measurements without overwriting results

The new runners are trusted research harnesses, separate from the historical
isolated candidate CLI. Use a fresh output directory; they refuse to
overwrite completed reports. NumPy/torch/transformers are available in the
local embeddings environment, with versions recorded in `environment.json`.

```bash
export IVIK_MODEL_DIR=/home/derrik/.local/share/ivik/models
export IVIK_EMBED_DEVICE=cpu
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
PY=/home/derrik/.local/share/ivik/embeddings-venv/bin/python
RUN=.ivik_home/006-reproduction

$PY -m ivik.runner.memory_isolation --out "$RUN" --skip-capacity
$PY -m ivik.runner.memory_isolation --out "$RUN/capacity-audit" --capacity-only
$PY -m ivik.runner.memory_runtime --out "$RUN"

# Local server must match the pinned 005G.2 GGUF/build; no paid client exists.
$PY -m ivik.runner.memory_weaver --out "$RUN" \
  --url http://127.0.0.1:8082/v1/chat/completions

# The original downloaded checkpoint can be reused; loading is offline-only.
$PY -m ivik.runner.lm_edit_poc --out "$RUN" \
  --model .ivik_home/experiment-006-continuation/models/qwen2.5-0.5b
```

If the small checkpoint is absent, its public download is pinned:

```bash
hf download Qwen/Qwen2.5-0.5B \
  --revision 060db6499f32faf8b98477b0a26969ef7d8b9987 \
  --include config.json --include model.safetensors \
  --include generation_config.json --include 'tokenizer*' \
  --include vocab.json --include merges.txt \
  --local-dir .ivik_home/experiment-006-continuation/models/qwen2.5-0.5b
```

Public corpora and oracle stores regenerate from the archived 005G.2 seeds;
every document hash must match the archived learned store before execution.
An error leaves diagnostic inputs/cache but no completed report. New caches
include the verified model identity and distinguish live from replayed work.

`scripts/archive.py` packages the original runtime layout after all runs
complete; it retains the initial capacity pass as well. `scripts/analyze.py`
regenerates tables in `analysis.json`; `--plot` also uses Matplotlib to export
the figures. Exact historical reruns can unpack a run's executed source
archive into a separate checkout with the existing `samples/` artifacts.
The final implementation contains subsequent accounting/packaging fixes;
its recorded five-case real-model check confirms unchanged generated tokens.
