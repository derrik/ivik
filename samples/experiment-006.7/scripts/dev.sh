#!/bin/bash
# 006.7 phase 1: train candidates C1, C2 (clean header) and evaluate C0-C2 on dev.
# Run detached:  tmux new -d -s exp0067-dev "scripts/dev.sh; echo exit \$? > $H7/logs/dev.exit"
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
mkdir -p runs/dev $H7/logs
sha256sum *.py scripts/*.py scripts/dev.sh > runs/dev/code.sha256
sha256sum $H6/modular.pt $H6/pool.pt $H6/pool-wide.pt > runs/dev/inputs.sha256

[ -f $H7/wide-clean.pt ] || $PY train.py train $M $H6/pool-wide.pt $H7/wide-clean.pt \
  --kind modular --steps 1000 --init $H6/modular.pt --grad-docs 6 \
  --log $H7/logs/train-c1.jsonl > $H7/logs/train-c1.out 2> $H7/logs/train-c1.err
[ -f $H7/joint.pt ] || $PY train.py train $M $H6/pool.pt,$H6/pool-wide.pt $H7/joint.pt \
  --kind modular --steps 2500 --grad-docs 6 --save-every 500 \
  --log $H7/logs/train-c2.jsonl > $H7/logs/train-c2.out 2> $H7/logs/train-c2.err
sha256sum $H7/wide-clean.pt $H7/joint.pt > runs/dev/artifacts.sha256

for W in 6 24 48; do
  mkdir -p runs/dev/w$W
  [ -f runs/dev/w$W/DONE ] && continue
  $PY evaluate.py $M runs/dev/w$W/evaluate.json --split dev --seeds 1,2,3,4 --width $W \
    --arms text,symbolic --cf text \
    --interface c0=modular:$H6/modular.pt \
    --interface c1=modular:$H7/wide-clean.pt \
    --interface c2=modular:$H7/joint.pt \
    > runs/dev/w$W/stdout.txt 2> $H7/logs/dev-w$W.err
  touch runs/dev/w$W/DONE
done
mkdir -p runs/dev/train-logs
cp $H7/wide-clean.pt.json runs/dev/train-logs/c1.json; cp $H7/joint.pt.json runs/dev/train-logs/c2.json
cp $H7/logs/train-c1.* $H7/logs/train-c2.* runs/dev/train-logs/
date > $H7/DEV_DONE
