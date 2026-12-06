# 005D.F frontier tournament — deviations and operational notes

The frozen protocol is `frozen-frontier.json`; its sha256 is
`e17e3a15c8854af3c1f05cf5c891c8dbdda0fd16d57666e3a0d721f82dab721a`, as
recorded in the ledger and in each run's `protocol.json`. It was not
modified. The preregistration (`PREREGISTRATION-FRONTIER.md`) has been
unchanged since commit `857cd7c`.

## F1 — execution-blocking defect in the harness (code fix, before any paid call)

**Symptom.** The first live preflight attempt failed before any request was
sent:

> `Error: inference broker isolation failed: ProviderError: insecure provider URL`

No run directory was created, no call was made, and nothing was spent.

**Cause.** `ivik/runner/chronicle.py` passed `os.environ.get("IVIK_LLM_URL")`
as the endpoint. With the override unset, the endpoint was `None`, and the
provider classes define no default endpoint, so the broker correctly refused
it. The established frontier harness (`ivik/runner/frontier.py:731`) falls
back to `ENDPOINTS[provider]`.

**Fix.**
- **Code:** a new helper, `live_endpoint(provider)`, returns `IVIK_LLM_URL` if
  set, otherwise `https://api.anthropic.com/v1/messages`. This is the same
  rule the 005E harness uses.
- **Regression test:** `LiveEndpointTest` in
  `tests/unit/test_chronicle_replay.py`.
- **Tests:** full unit suite, 386 tests OK (5 skipped).
- **What did not change:** endpoint validation, credential isolation and the
  budget guards.
- **Protocol hash unaffected:** the hash covers the candidate, Pathfinder and
  retrieval sources, and `chronicle.py` is none of those. `validate-benchmark
  --chronicle` still passes.

## F2 — interpreter (operational)

The brief's commands say `python3 ivik.py …`. The system `python3` on weaver
lacks the `tokenizers` package, which the pinned Qwen3 tokenizer needs; the
main stage needs it for the oracle arm. Every Chronicle command was therefore
run with the 005D/005E embeddings interpreter:
- **Interpreter:** `~/.local/share/ivik/embeddings-venv/bin/python`,
  Python 3.12.3, tokenizers 0.23.3;
- **Environment:**
  - `IVIK_HOME=~/.local/share/ivik/exp005d`, where the Chronicle state, runs
    and ledger live;
  - `IVIK_MODEL_DIR=~/.local/share/ivik/models`;
  - `IVIK_EMBED_DEVICE=cpu`.

The code is the same and no configuration changed.

## F3 — cost estimate low by about 18% (accounting note, not a deviation)

`--estimate` assumes about 3.6 bytes per Claude token. The live preflight
billed $0.3779 against an estimate of $0.3217 (+17.5%); by arm the excess was
+17% to +19%. Claude's tokenizer produces more tokens per byte on this text
than the estimate assumed.

The caps were not changed. The harness reserves each call's worst case
before sending it, against both the stage cap and the cumulative $10 ledger.
As preregistered, the corpus arm runs last, so if the cap is hit it is the
corpus arm that loses calls.

## F4 — independent verifier correction (my script, before any live result was read)

`scripts/verify_live.py` first checked evidence tokens by tokenizing the
whole serialized string. The preregistered budget measure is the evaluator's
additive cost: each document header once, then each line with its newline.
Tested on the mock run, the two methods disagreed by one token on 2 of 1,980
packages. The prompts themselves were byte-identical (hashes matched).

I changed the verifier to recompute the evaluator cost from the archived
references. All checks then agree. The harness was right; my first check was
wrong.

## Execution record

| Run | Stage | Provider | Calls | Billed | Notes |
|---|---|---|---|---|---|
| `cf-0001` | preflight | mock | 174 | $0 | implementation test |
| `cf-0002` | main | mock | 2328 | $0 | implementation test |
| `cf-0003` | preflight | anthropic-messages (live) | 174 | $0.377916 | complete; replay verified |
| `cf-0004` | main | anthropic-messages (live) | 2328 | $7.780761 | complete; replay verified |

**Cumulative live spending:** $8.158677 of the $10.00 ceiling, matching `runs/ledger.json`.
The failed first preflight attempt (F1) cost $0.

**Interruption.** The operator's SSH session dropped while `cf-0004` was
running. The process had been started detached (`setsid nohup`) and
continued unaffected; no resume was needed.
