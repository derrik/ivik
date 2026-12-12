#!/bin/bash
# 006.7 held-out pipeline, as preregistered in PREREGISTRATION.md.
# Run detached:
#   tmux new -d -s exp0067-heldout "scripts/heldout.sh; echo exit \$? > $H7/logs/heldout.exit"
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
source scripts/heldout.env          # SELECTED, SELECTED_PT, REFERENCE_PT, SEEDS, TRACE_WORLDS, BATCHED
OUT=runs/heldout
mkdir -p $OUT $H7/logs
IFACES=(--interface selected=modular:$SELECTED_PT)
if [ -n "$REFERENCE_PT" ]; then IFACES+=(--interface c0=modular:$REFERENCE_PT); fi
REF=$([ -n "$REFERENCE_PT" ] && echo '"c0"' || echo null)
echo "{\"selected\": \"selected\", \"selected_id\": \"$SELECTED\", \"reference\": $REF}" > $OUT/meta.json

# 0. Frozen inputs.
sha256sum -c scripts/heldout.sha256 > $OUT/digests-check.txt

# 1. Leakage audit (pools vs held-out worlds and their donors).
MODEL_DIR=$M CUDA_VISIBLE_DEVICES= $PY scripts/leakage.py $H6/pool.pt $H6/pool-wide.pt \
  --heldout-seeds $SEEDS --widths 6,24,48 --exclusions $OUT/exclusions.json > $OUT/leakage.txt \
  || echo "leakage audit exit $?" >> $OUT/leakage.txt   # V5 reads the verdict; keep going

# 2. Reliability: every width.
for W in 6 24 48; do
  mkdir -p $OUT/w$W
  [ -f $OUT/w$W/DONE ] && continue
  $PY evaluate.py $M $OUT/w$W/evaluate.json --split heldout --seeds $SEEDS --width $W \
    --arms text,symbolic --cf text "${IFACES[@]}" \
    > $OUT/w$W/stdout.txt 2> $H7/logs/heldout-w$W.err
  touch $OUT/w$W/DONE
done

# 3. Independent replays.
for W in 6 24 48; do
  $PY replay.py $M $OUT/w$W/evaluate.json $OUT/replay-w$W.json --sample 60 --seed 7 \
    --arms text,selected --interface selected=modular:$SELECTED_PT \
    > $OUT/replay-w$W.txt 2> $H7/logs/heldout-replay-w$W.err
done

# 4. Efficiency: fresh IVIK traces, fresh cost model, simulation, validation.
CUDA_VISIBLE_DEVICES= $PY scripts/ivik_traces.py $H7/traces/heldout.json --worlds $TRACE_WORLDS \
  --size 50 --model-dir $M > $OUT/traces.txt 2> $H7/logs/heldout-traces.err
sha256sum $H7/traces/heldout.json > $OUT/traces.sha256
$PY costmodel.py $M $SELECTED_PT $OUT/costmodel.json --scratch $H7/scratch \
  > $OUT/costmodel.txt 2> $H7/logs/heldout-costmodel.err
COST=$OUT/costmodel.json
if [ "$BATCHED" != "1" ]; then
  $PY -c "import json,sys; d=json.load(open('$COST')); d['fits'].pop('compile_batched',None); json.dump(d,open('$OUT/costmodel-used.json','w'),indent=1)"
else
  cp $COST $OUT/costmodel-used.json
fi
$PY reuse.py $OUT/costmodel-used.json $H7/traces/heldout.json $OUT/reuse.json \
  > $OUT/reuse.txt 2> $H7/logs/heldout-reuse.err
SC='{"stream":"ivik","retriever":"sqlite-bm25","width":24,"mode":"sessions","repeat":0.3,"revise":0.05,"limit":200}'
BFLAG=$([ "$BATCHED" = "1" ] && echo --batched-compile || true)
$PY realrun.py $M $SELECTED_PT $OUT/costmodel-used.json $H7/traces/heldout.json \
  $OUT/realrun.json --scenario "$SC" --gpu-gb 1 --host-gb 4 $BFLAG \
  > $OUT/realrun.txt 2> $H7/logs/heldout-realrun.err

# 5. Preregistered analysis.
$PY analyze.py $OUT > $OUT/analysis.txt
date > $H7/HELDOUT_DONE
