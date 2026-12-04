#!/bin/bash
# 005E.1 development sweep: 7 controls + 80 pathfinders on seeds 1-5.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
. samples/experiment-005/005e/005e1/scripts/environment.sh
D=$OUT/005e1/development
mkdir -p "$D"
git rev-parse HEAD > "$D/commit.txt"
echo "$CONTROLS,$GRID" | tr , '\n' > "$D/candidates.txt"
/usr/bin/time -v "$PY" ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates "$CONTROLS,$GRID" \
  --depths 1,3,5,8,16,32 --token-budgets 32,64,128,256,512 \
  > "$D/development.log" 2> "$D/development.time"
cp "$(awk '/^REPORT /{print $2}' "$D/development.log")" "$D/development-report.json"
echo DONE >> "$D/development.log.done"
