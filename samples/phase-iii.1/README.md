# Phase III.1 pilot record

**Status: the live fresh-world pilot has NOT been executed.** The build
environment for this phase had no `IVIK_LLM_API_KEY`, so no call was made to
any provider and no live results exist here. Nothing in this directory is a
live result, and nothing produced by the deterministic mock is presented as
one.

## What is here

- `pilot-config.json` — the frozen pilot configuration, produced with

  ```bash
  python3 ivik.py freeze-frontier --out samples/phase-iii.1/pilot-config.json \
      --size 5 --mutations 4 --per-category 5 --trials 1 \
      --provider openai-chat --model gpt-4o --max-output-tokens 256 --timeout 60 \
      --max-cost-usd 0.25 --input-price-per-mtok 2.5 --output-price-per-mtok 10.0
  ```

  sha256 `c1852c8ecb7307526423e56a83bfada963c41c43961a494372fa389ed70fa515`.
  It pins all four frontier candidates (one-shot), the shared system prompt
  and the implementation source hashes, with a hard cost cap of USD 0.25.

- `mock-validation.txt` — the pipeline validation on development seeds 401–403
  and a fresh-worlds (`role=evaluation`) run, **all with the deterministic
  mock provider** (`provider=mock model=mock-1`). It shows freeze, run,
  fresh worlds and offline replay (`MATCH yes`) working end to end. These
  numbers characterize the mock and the measurement pipeline, not any model.

- `live-attempt.txt` — the live pilot attempt at the frozen configuration:

  ```
  LIVE unexecuted: IVIK_LLM_API_KEY not set
  exit=3
  ```

  No `fr-NNNN` directory was created and nothing was written; this is the
  specified behavior when the credential is absent.

## Running the live pilot later

With a credential available (and optionally `IVIK_LLM_MODEL` /
`IVIK_LLM_URL`):

```bash
python3 ivik.py run-frontier --config samples/phase-iii.1/pilot-config.json \
    --fresh-worlds 2 --live
python3 ivik.py replay-frontier --run fr-NNNN   # offline re-check of the live run
```

Archive the resulting `$IVIK_HOME/frontier/fr-NNNN/` artifacts here, keep the
`result.json` verbatim (it records `config_sha256`, the world hashes, raw
responses and the artifact hashes), and clearly separate live artifacts from
`mock-validation.txt`. If the implementation changed since the freeze, the
run will refuse to start; freezing a new pilot configuration is then the
first step, not an afterthought.
