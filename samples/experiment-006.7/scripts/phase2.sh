#!/bin/bash
# 006.7 phase 2 (GPU part): cost model, batched-compile agreement,
# canonical-order text accuracy, real-run validation of the simulator.
# Waits for the dev pipeline (DEV_DONE) so timings are not contended.
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
until [ -f $H7/DEV_DONE ]; do
  [ -f $H7/logs/dev.exit ] && { echo "dev pipeline failed"; exit 1; }
  sleep 60
done
OUT=runs/phase2; mkdir -p $OUT
sha256sum *.py scripts/*.py scripts/phase2.sh > $OUT/code.sha256

# 1. Cost model (C0; all candidates share the architecture).
$PY costmodel.py $M $H6/modular.pt $OUT/costmodel.json --scratch $H7/scratch \
  > $OUT/costmodel.txt 2> $H7/logs/p2-costmodel.err

# 2. Batched vs sequential compile: answer agreement (dev 1-2, widths 24, 48).
for W in 24 48; do
  $PY evaluate.py $M $OUT/batched-w$W.json --split dev --seeds 1,2 --width $W \
    --arms symbolic --cf "" \
    --interface c0=modular:$H6/modular.pt --interface c0b=modular:$H6/modular.pt \
    --batched c0b > $OUT/batched-w$W.txt 2> $H7/logs/p2-batched-w$W.err
done

# 3. Text accuracy with canonically ordered bundles (dev 1-4, as the dev eval).
for W in 6 24 48; do
  $PY evaluate.py $M $OUT/canonical-w$W.json --split dev --seeds 1,2,3,4 --width $W \
    --arms text,symbolic --cf text --order canonical \
    > $OUT/canonical-w$W.txt 2> $H7/logs/p2-canonical-w$W.err
done

# 4. Real-run validation of the simulator (IVIK trace, 200 queries).
SC='{"stream":"ivik","retriever":"sqlite-bm25","width":24,"mode":"sessions","repeat":0.3,"revise":0.05,"limit":200}'
$PY realrun.py $M $H6/modular.pt $OUT/costmodel.json $H7/traces/ivik.json \
  $OUT/realrun-seq.json --scenario "$SC" --gpu-gb 1 --host-gb 4 \
  > $OUT/realrun-seq.txt 2> $H7/logs/p2-realrun-seq.err
$PY realrun.py $M $H6/modular.pt $OUT/costmodel.json $H7/traces/ivik.json \
  $OUT/realrun-batched.json --scenario "$SC" --gpu-gb 1 --host-gb 4 \
  --batched-compile --arms modular \
  > $OUT/realrun-batched.txt 2> $H7/logs/p2-realrun-batched.err
date > $H7/PHASE2_DONE
