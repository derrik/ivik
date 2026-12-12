#!/bin/bash
# 006.7 phase 2, revision of the cost model after the failed dev real-run
# validation: header-prefix prefill row and per-item move costs.
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
OUT=runs/phase2
sha256sum *.py scripts/*.py scripts/*.sh > $OUT/code-phase2v.sha256
$PY costmodel.py $M $H6/modular.pt $OUT/costmodel-v2.json --scratch $H7/scratch \
  > $OUT/costmodel-v2.txt 2> $H7/logs/p2v-costmodel.err
SC='{"stream":"ivik","retriever":"sqlite-bm25","width":24,"mode":"sessions","repeat":0.3,"revise":0.05,"limit":200}'
$PY realrun.py $M $H6/modular.pt $OUT/costmodel-v2.json $H7/traces/ivik.json \
  $OUT/realrun-v2.json --scenario "$SC" --gpu-gb 1 --host-gb 4 \
  > $OUT/realrun-v2.txt 2> $H7/logs/p2v-realrun.err
date > $H7/PHASE2V_DONE
