#!/usr/bin/env bash
# Run 007 on a split detached from the terminal, with DONE/EXIT markers.
#   scripts/run-detached.sh NAME SPLIT SEED...      (starts tmux session 007-NAME)
# Output: $IVIK_EXP007_HOME/runs/NAME/{run.log,DONE,EXIT,summary.*}
set -euo pipefail
NAME=$1; SPLIT=$2; shift 2
HOME8=${IVIK_EXP007_HOME:-$HOME/.local/share/ivik/exp007}
OUT=$HOME8/runs/$NAME
HERE=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$OUT"
rm -f "$OUT/DONE" "$OUT/EXIT"
CMD="cd '$HERE' && export IVIK_EXP007_HOME='$HOME8' IVIK_EXP007_WORKERS=\${IVIK_EXP007_WORKERS:-2}; \
( python3 run.py --split $SPLIT --seeds $* --out '$OUT' && python3 analyze.py '$OUT' ) \
>> '$OUT/run.log' 2>&1; echo \$? > '$OUT/EXIT'; date -Is > '$OUT/DONE'"
tmux new-session -d -s "007-$NAME" "bash -c \"$CMD\""
echo "started tmux session 007-$NAME -> $OUT"
