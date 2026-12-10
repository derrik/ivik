#!/bin/bash
# 006.6 held-out pipeline, as preregistered in PREREGISTRATION.md.
# Run detached:  tmux new -d -s exp0066-heldout "scripts/heldout.sh; echo exit \$? > $H/logs/heldout.exit"
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H=${H:-$HOME/.local/share/ivik/exp0066}
M=$H/models/qwen3-4b-instruct-2507
HERE=$(cd "$(dirname "$0")/.." && pwd)
cd "$HERE"
PY=$H/venv/bin/python
OUT=runs/heldout
SEEDS=1001,1002,1003,1004,1005,1006,1007,1008
IFACES=(--interface modular-learned=modular:$H/modular.pt
        --interface modular-wide=modular:$H/modular-wide.pt
        --interface compressed-learned=compressed:$H/compressed.pt)
mkdir -p $OUT/standard $OUT/wide $H/logs

# 0. Frozen inputs: code and artifact digests must match the preregistration.
sha256sum -c scripts/heldout.sha256 > $OUT/digests-check.txt

# 1. Leakage audit over both training pools; writes the exclusion list.
MODEL_DIR=$M CUDA_VISIBLE_DEVICES= $PY scripts/leakage.py $H/pool.pt $H/pool-wide.pt \
  --heldout-seeds $SEEDS --exclusions $OUT/exclusions.json > $OUT/leakage.txt

# 2. Standard delivery (6 documents per question).
$PY evaluate.py $M $OUT/standard/evaluate.json --split heldout --seeds $SEEDS \
  --arms none,text,prefix,modular,symbolic --cf text "${IFACES[@]}" \
  > $OUT/standard/stdout.txt 2> $H/logs/heldout-standard.err

# 3. Wide delivery (24 documents per question).
$PY evaluate.py $M $OUT/wide/evaluate.json --split heldout --seeds $SEEDS --width 24 \
  --arms text,symbolic --cf text "${IFACES[@]}" \
  > $OUT/wide/stdout.txt 2> $H/logs/heldout-wide.err

# 4. Independent replay of a seeded sample through transformers generate().
$PY replay.py $M $OUT/standard/evaluate.json $OUT/replay-standard.json --sample 60 --seed 7 \
  --arms text,prefix,modular-learned --interface modular-learned=modular:$H/modular.pt \
  > $OUT/replay-standard.txt 2> $H/logs/heldout-replay-standard.err
$PY replay.py $M $OUT/wide/evaluate.json $OUT/replay-wide.json --sample 60 --seed 7 \
  --arms text,modular-learned --interface modular-learned=modular:$H/modular.pt \
  > $OUT/replay-wide.txt 2> $H/logs/heldout-replay-wide.err

# 5. Cost benchmark on held-out documents.
$PY costbench.py $M $OUT/costbench.json --split heldout --first-seed 1001 \
  --sizes 6,24,96,192,384 --interface modular-learned=modular:$H/modular.pt \
  --interface compressed-learned=compressed:$H/compressed.pt \
  > $OUT/costbench.txt 2> $H/logs/heldout-costbench.err

# 6. Preregistered analysis.
$PY analyze.py $OUT > $OUT/analysis.txt
date > $H/HELDOUT_DONE
