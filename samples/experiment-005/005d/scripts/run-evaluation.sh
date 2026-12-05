#!/usr/bin/env bash
# 005D evaluation driver (frozen). Usage: run-evaluation.sh PREREG_COMMIT OUT_DIR
# Derives the 20 evaluation seeds from the preregistration commit, builds the
# held-out studies, the diagnostic projections, and runs every frozen
# candidate (normal and --oracle). Analysis is a separate step (analyze.py).
set -euo pipefail
COMMIT=$1
cd "$(dirname "$0")/../../../.."
source samples/experiment-005/005e/005e1/scripts/environment.sh
# environment.sh exports OUT (the 005E directory); set ours after sourcing it.
OUT=$2
export IVIK_HOME=$HOME/.local/share/ivik/exp005d
mkdir -p "$OUT/studies" "$OUT/raw"
python3 - "$COMMIT" > "$OUT/seeds.txt" <<'EOF'
import hashlib, sys
commit = sys.argv[1]
seeds, i = [], 1
while len(seeds) < 20:
    s = int(hashlib.sha256(("ivik-005d-evaluation|%s|%d" % (commit, i)).encode()).hexdigest(), 16) % 2**31
    if not 1 <= s <= 40 and s not in seeds:
        seeds.append(s)
    i += 1
print("\n".join(str(s) for s in seeds))
EOF
CANDIDATES=$(python3 -c "import json; c=json.load(open('samples/experiment-005/005d/preregistration/frozen.json'))['candidates']; print(','.join(c['controls']+c['frozen_pathfinders']+[c['adapted']]))")
while read -r seed; do
  d="$OUT/studies/eval-$seed"
  if [ ! -d "$d" ]; then
    python3 ivik.py generate-benchmark --paired --publication matched --seed "$seed" \
      --families heldout --out "$d" > "$d.build.log"
    python3 samples/experiment-005/005d/scripts/project.py "$d" matched >> "$d.build.log"
  fi
done < "$OUT/seeds.txt"
$PY samples/experiment-005/005d/scripts/measure.py --role evaluation --out "$OUT/raw" \
  --candidates "$CANDIDATES" "$OUT"/studies/eval-*[0-9]
$PY samples/experiment-005/005d/scripts/measure.py --role evaluation --oracle --out "$OUT/raw" \
  --candidates "$CANDIDATES" "$OUT"/studies/eval-*[0-9]
echo FINISHED
