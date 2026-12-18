#!/bin/bash
# Experiment 008: the one preregistered test run. Do not edit after PREREGISTRATION.md is committed.
#
# Before this script (question-independent, done before the freeze is written):
#   python -m r8.extract --sets thomasmustier-pi-sessions          # claims, shared coder
#   held-out dense indexes for messages and claims (CPU)
#   python -m r8.freeze write; commit PREREGISTRATION.md and freeze.json
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export R8_THREADS=${R8_THREADS:-12}
PY=.venv/bin/python
ARMS=$($PY -c "from r8.confirm import ARMS; print(' '.join(a for a in ARMS if not a.startswith('X-')))")

# 0. nothing frozen has changed: code, models, extraction model and cache, caches, sources, scorer
$PY -m r8.freeze check

# 1. unlock and run every frozen arm on the test split, scored by the official score.py
export R8_UNLOCK_TEST=$(sha256sum PREREGISTRATION.md | cut -d' ' -f1)
$PY -m r8.run --split test --arms $ARMS \
    --sets funes-memory sharegpt-en sharegpt-zh swe-chat-zh swe-chat-pt thomasmustier-pi-sessions
$PY -m r8.external --split test

# 2. the preregistered analysis
$PY -m r8.confirm --split test
echo DONE
