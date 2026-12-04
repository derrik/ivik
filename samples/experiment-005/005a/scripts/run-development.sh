#!/bin/sh
# Experiment 005A development sweep: all 27 retrievers, seeds 1-5, role=development,
# then the identical sweep in a fresh IVIK_HOME (determinism check).
# Run from the repository root:
#   PY=VENV/bin/python IVIK_MODEL_DIR=DIR samples/experiment-005/005a/scripts/run-development.sh HOMEBASE
set -eu
: "${PY:?set PY to the embeddings venv python}"
: "${IVIK_MODEL_DIR:?set IVIK_MODEL_DIR}"
BASE=${1:?usage: run-development.sh HOMEBASE}
E=samples/experiment-005/005a
ALL=$("$PY" ivik.py list-retrievers --all | awk '{print $2}' | paste -sd, -)
export IVIK_EMBED_DEVICE=cpu
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }
echo "$(stamp) == environment"
"$PY" $E/scripts/environment.py $E/development/environment.json
echo "$(stamp) == development sweep (seeds 1-5, 27 retrievers)"
IVIK_HOME=$BASE/dev "$PY" ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates "$ALL" \
    > $E/development/development-run.log
echo "$(stamp) == repeat in a fresh IVIK_HOME"
IVIK_HOME=$BASE/dev-repeat "$PY" ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates "$ALL" \
    > $E/development/development-repeat-run.log
echo "$(stamp) == done"
