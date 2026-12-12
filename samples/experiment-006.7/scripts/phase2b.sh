#!/bin/bash
# 006.7 phase 2b: batched-compile answer agreement for the selected
# candidate (C2). Phase 2 measured it for C0 only. Waits for PHASE2_DONE.
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
until [ -f $H7/PHASE2_DONE ]; do
  [ -f $H7/logs/phase2.exit ] && grep -qv "exit 0" $H7/logs/phase2.exit && { echo "phase 2 failed"; exit 1; }
  sleep 60
done
OUT=runs/phase2; sha256sum *.py scripts/*.py scripts/*.sh > $OUT/code-phase2b.sha256
for W in 6 24 48; do
  $PY evaluate.py $M $OUT/batched-c2-w$W.json --split dev --seeds 1,2 --width $W \
    --arms symbolic --cf "" \
    --interface c2=modular:$H7/joint.pt --interface c2b=modular:$H7/joint.pt \
    --batched c2b > $OUT/batched-c2-w$W.txt 2> $H7/logs/p2b-batched-w$W.err
done
date > $H7/PHASE2B_DONE
