# Experiment 006 artifacts: mutable neural memory pilot

These are preserved historical pilot/rehearsal artifacts. The completed
[continuation](continuation/README.md) contains the matched-acquisition study,
real Weaver measurements, and inference-integrated language-model experiment.

Compact configuration and report artifacts from the Experiment 006
development pilots and the feasible frozen studies, executed on the
recording host: Linux 7.0.14 x86_64, 4 logical CPUs, Python 3.14.4, no GPU
and no torch/transformers runtime (see `docs/experiment-006.md`).

## Files

- `config-cpu.json` — the frozen CPU protocol configuration
  (`freeze-retrieval --neural-memory`), sha256
  `f39be6d8e8769cc4044ef598fe7d0061b4e97d47e1e5b16f4e6dcfc26b2f258a`.
- `config-weaver.json` — the frozen Weaver configuration
  (`freeze-retrieval --neural-memory --profile weaver`), sha256
  `b0d901be81a5695b268ab0a0a747691d41e45755e878ca8467406aaefb3de3c0`.
  Its `models` block pins the BGE-small artifact identity and the served
  local model identity from
  `samples/experiment-005/005g/llm/frozen-heldout-local.json`.
- `report-dev-cpu.json` — development run `nm-0001`
  (`run-retrieval --neural-memory --seeds 1,2`), CPU profile.
- `report-dev-weaver.json` — development run `nm-0002`
  (`run-retrieval --neural-memory --seeds 1 --profile weaver`).
- `report-frozen-cpu.json` — frozen run `nm-0003`
  (`--config f39be6d8… --fresh-worlds 2`, held-out wording).
- `report-frozen-weaver.json` — frozen run `nm-0004`
  (`--config b0d901be… --fresh-worlds 1`, held-out wording).
- `report-replay-weaver.json` — replay run `nm-0005`: the same development
  seed as `nm-0002` after the cache was warm. Its cost blocks show
  `calls_live: 0` for both roles, proving the retained reply cache
  (`$IVIK_HOME/neural-memory/replies/`) replays exactly.
- `mock_local_llm.py` — offline rehearsal tool: a loopback mock of the
  pinned llama.cpp server (`GET /props`, `POST /v1/chat/completions`).

## Honest status of the Weaver arms on this host

No real local model or BGE inference runtime exists on the recording host.
The Weaver runs above therefore used:

- stand-in BGE-small artifacts installed with
  `fetch-model --model bge-small --source DIR` (verified by manifest, but
  the files are placeholders), and
- `mock_local_llm.py` as the loopback endpoint.

Embeddings were computed by the deterministic standard-library stand-in
recorded in each report as
`weaver.embedder.runtime = "stdlib-sign-projection-fallback"`, and every
mocked reader reply was an explicit abstention, so the two Weaver arms
score 0 on supported probes by construction. What the runs prove is the
mechanism: preflight fail-closed behaviour, the trusted loopback-only
mediation, exact-reply caching and offline replay, paired scoring and
resource accounting with zero paid calls. They do not measure real BGE or
local-LLM answer quality; that remains a blocker recorded in
`docs/experiment-006.md`.

## Reproducing

```bash
python3 samples/experiment-006/mock_local_llm.py --port 8765 &
export IVIK_HOME=./.ivik_home IVIK_MODEL_DIR=./.ivik_home/models
export IVIK_EMBED_DEVICE=cpu IVIK_LOCAL_LLM_MODEL=local
export IVIK_LOCAL_LLM_URL=http://127.0.0.1:8765/v1/chat/completions
python3 ivik.py fetch-model --model bge-small --source STANDIN_DIR
python3 ivik.py freeze-retrieval --neural-memory
python3 ivik.py freeze-retrieval --neural-memory --profile weaver
python3 ivik.py run-retrieval --neural-memory --seeds 1,2
python3 ivik.py run-retrieval --neural-memory --seeds 1 --profile weaver
python3 ivik.py run-retrieval --neural-memory --config <DIGEST> --fresh-worlds 2
```
