#!/bin/sh
# Experiment 005B: 10 fresh worlds x 27 retrievers. From the repository root:
#   PY=VENV/bin/python IVIK_MODEL_DIR=DIR samples/experiment-005/005b/scripts/run.sh
set -eu
: "${PY:?set PY}"; : "${IVIK_MODEL_DIR:?set IVIK_MODEL_DIR}"
export IVIK_EMBED_DEVICE=cpu
B=samples/experiment-005/005b
"$PY" samples/experiment-005/005a/scripts/environment.py $B/environment.json
if [ ! -f $B/seeds.txt ]; then
    python3 -c "import secrets; print(','.join(str(secrets.randbelow(2**31)) for _ in range(10)))" > $B/seeds.txt
fi
ALL=$("$PY" ivik.py list-retrievers --all | awk '{print $2}' | paste -sd, -)
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) == 005B seeds $(cat $B/seeds.txt)"
"$PY" $B/scripts/lifecycle.py $B/evaluation "$(cat $B/seeds.txt)" "$ALL"
python3 $B/scripts/summarize.py $B/evaluation > $B/evaluation/summary.txt
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) == done"
