#!/usr/bin/env bash
# 005D bounded scaling check (scaling/PLAN-SCALING.md). Usage: run-scaling.sh OUT_DIR
set -euo pipefail
cd "$(dirname "$0")/../../../.."
source samples/experiment-005/005e/005e1/scripts/environment.sh
OUT=$1   # after sourcing: environment.sh exports OUT
export IVIK_HOME=$HOME/.local/share/ivik/exp005d
CANDIDATES=sqlite-bm25,dense-minilm,dense-bge-small,graph-h2+hash+path,graph-h2+bm25+path,hybrid-graph-hash-h2+bm25+top,graph-id-h2+hop+top
mkdir -p "$OUT/studies" "$OUT/raw"
for size in 10 20; do
  for i in 1 2 3 4 5; do
    seed=$(python3 -c "import hashlib;print(int(hashlib.sha256(b'ivik-005d-scaling|$size|$i').hexdigest(),16)%2**31)")
    echo "$size $i $seed" >> "$OUT/seeds.txt"
    d="$OUT/studies/s$size-$seed"
    if [ ! -d "$d" ]; then
      python3 ivik.py generate-benchmark --paired --publication matched --seed "$seed" \
        --size "$size" --mutations 4 --per-category 5 --families heldout --out "$d" > "$d.build.log"
      python3 samples/experiment-005/005d/scripts/project.py "$d" matched >> "$d.build.log"
    fi
  done
done
for size in 10 20; do
  $PY samples/experiment-005/005d/scripts/measure.py --role evaluation --out "$OUT/raw/s$size" \
    --candidates "$CANDIDATES" "$OUT"/studies/s$size-*[0-9]
  $PY samples/experiment-005/005d/scripts/measure.py --role evaluation --oracle --out "$OUT/raw/s$size" \
    --candidates "$CANDIDATES" "$OUT"/studies/s$size-*[0-9]
done
echo FINISHED
