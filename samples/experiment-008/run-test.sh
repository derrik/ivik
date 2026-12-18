#!/bin/bash
# Experiment 008: the one preregistered test run. Do not edit after PREREGISTRATION.md is committed.
# Prerequisites: held-out corpus ingested (step 1 below runs it; ingestion never reads questions).
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES= HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false R8_THREADS=${R8_THREADS:-12}
PY=.venv/bin/python
ARMS=$($PY -c "from r8.confirm import ARMS; print(' '.join(a for a in ARMS if not a.startswith('X-')))")

# 0. nothing frozen has changed
$PY -m r8.freeze check

# 1. ingest the held-out corpus (question-independent; resumable; GPU extraction yields to other clients)
$PY -m r8.extract --sets thomasmustier-pi-sessions
$PY -c "from r8.arms import Ctx; Ctx('thomasmustier-pi-sessions').dense"

# 2. unlock and run every frozen arm on the test split, scored by the official score.py
export R8_UNLOCK_TEST=$(sha256sum PREREGISTRATION.md | cut -d' ' -f1)
$PY -m r8.run --split test --arms $ARMS --sets funes-memory sharegpt-en sharegpt-zh swe-chat-zh swe-chat-pt thomasmustier-pi-sessions
$PY -m r8.external --split test

# 3. the preregistered analysis
$PY -m r8.confirm --split test
echo DONE
