#!/bin/bash
# 006.6 held-out pipeline, corrected run (PREREGISTRATION.md, deviation 1).
#
# The as-run pipeline (scripts/heldout.sh, runs/heldout/) cached a shared
# header carrying modular.pt's LoRA in every process whose first header
# use was a learned compile: the wide evaluation and both replays. The
# standard evaluation and the cost benchmark were not affected and are
# reused unchanged. Only interfaces.py differs from the preregistered
# code (the header is built before the LoRA is switched on).
#
# Run detached:
#   tmux new -d -s exp0066-corrected "scripts/heldout-corrected.sh; echo exit \$? > $H/logs/corrected.exit"
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H=${H:-$HOME/.local/share/ivik/exp0066}
M=$H/models/qwen3-4b-instruct-2507
HERE=$(cd "$(dirname "$0")/.." && pwd)
cd "$HERE"
PY=$H/venv/bin/python
ASRUN=runs/heldout
OUT=runs/heldout-corrected
SEEDS=1001,1002,1003,1004,1005,1006,1007,1008
IFACES=(--interface modular-learned=modular:$H/modular.pt
        --interface modular-wide=modular:$H/modular-wide.pt
        --interface compressed-learned=compressed:$H/compressed.pt)
mkdir -p $OUT/standard $OUT/wide $H/logs

# 0. Frozen inputs: code, artifacts and the reused as-run outputs.
sha256sum -c scripts/heldout-corrected.sha256 > $OUT/digests-check.txt

# 1. Reused unchanged from the as-run pipeline (header was clean there).
cp $ASRUN/standard/evaluate.json $ASRUN/standard/stdout.txt $OUT/standard/
cp $ASRUN/exclusions.json $ASRUN/leakage.txt $ASRUN/costbench.json \
   $ASRUN/costbench.txt $OUT/

# 2. Wide delivery (24 documents per question), rerun.
$PY evaluate.py $M $OUT/wide/evaluate.json --split heldout --seeds $SEEDS --width 24 \
  --arms text,symbolic --cf text "${IFACES[@]}" \
  > $OUT/wide/stdout.txt 2> $H/logs/corrected-wide.err

# 3. Independent replays, rerun.
$PY replay.py $M $OUT/standard/evaluate.json $OUT/replay-standard.json --sample 60 --seed 7 \
  --arms text,prefix,modular-learned --interface modular-learned=modular:$H/modular.pt \
  > $OUT/replay-standard.txt 2> $H/logs/corrected-replay-standard.err
$PY replay.py $M $OUT/wide/evaluate.json $OUT/replay-wide.json --sample 60 --seed 7 \
  --arms text,modular-learned --interface modular-learned=modular:$H/modular.pt \
  > $OUT/replay-wide.txt 2> $H/logs/corrected-replay-wide.err

# 4. The same preregistered analysis.
$PY analyze.py $OUT > $OUT/analysis.txt
date > $H/CORRECTED_DONE
