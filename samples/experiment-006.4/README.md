# Experiment 006.4 artifacts

Compact artifacts of the compiled-knowledge suite (see
[docs/experiment-006.4.md](../../docs/experiment-006.4.md) for the review
of 006–006.3, the KBLaM/KV-reuse design, integrity measures and results).
The 006.3 artifacts are unchanged.

| File | Contents |
| --- | --- |
| `weaver_worker.py` | the trusted harness run on Weaver **outside the sandbox**: torch/transformers over the pinned frozen Qwen2.5-0.5B checkpoint of the 006 continuation (revision `060db6499f32faf8b98477b0a26969ef7d8b9987`), implementing `ivik.neural-worker/v1` (`/v1/identity`, `/v1/compile`, `/v1/generate`, `/v1/release`). `none`/`text` are plain greedy generation; `prefix-cache` reuses each document's exact KV cache across questions; `neural` injects training-free per-document knowledge key/value states into intermediate-layer attention only (KBLaM-style rectangular attention, no prompt text). Artifacts report bytes/SHA-256; compile and generation latency are reported per call. |
| `mock_worker.py` | loopback mock of the same protocol for mechanism checks without a model (fixed reply, fixed usage, configurable identity, `--oracle` mode answering the neural arm from the run's answer key). Prints `MOCK <url>` and serves until killed. **Not a model result.** |
| `README.md` | this file |

## Reproduction

```bash
# Real Weaver run (requires the pinned checkpoint under $IVIK_MODEL_DIR/weaver):
python3 samples/experiment-006.4/weaver_worker.py --port 8090 --model-dir "$IVIK_MODEL_DIR/weaver" &
IVIK_NEURAL_URL=http://127.0.0.1:8090 IVIK_NEURAL_SHA256=<checkpoint SHA-256> \
IVIK_HOME=./.ivik_home python3 ivik.py run-retrieval --compiled --seeds 3,7,11 --backend weaver

# Mechanism check without any model (infrastructure-only):
python3 samples/experiment-006.4/mock_worker.py --port 8090 &
IVIK_NEURAL_URL=http://127.0.0.1:8090 IVIK_HOME=./.ivik_home \
python3 ivik.py run-retrieval --compiled --seeds 3 --backend weaver
```

Weaver was not available on the machine that produced these artifacts; the
mock numbers recorded in the experiment document are labelled
infrastructure-only. The full behavioural contract of the worker client is
tested by `tests/unit/test_compiled_worker.py`.