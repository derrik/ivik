#!/bin/sh
# Experiment 004A neural extension: retrieval-only, no frontier calls.
# Run from the repository root with the embeddings venv's interpreter:
#   PY=VENV/bin/python IVIK_MODEL_DIR=DIR samples/experiment-004/neural/scripts/run.sh HOMEBASE
# HOMEBASE gets three fresh IVIK_HOMEs: dev, dev-repeat, eval.
set -eu
: "${PY:?set PY to the embeddings venv python}"
: "${IVIK_MODEL_DIR:?set IVIK_MODEL_DIR}"
BASE=${1:?usage: run.sh HOMEBASE}
E=samples/experiment-004/neural
ALL=sqlite-fts,sqlite-bm25,dense-hash,dense-minilm,dense-bge-small,dense-qwen3-0.6b,hybrid-hash,hybrid-minilm,hybrid-bge-small,hybrid-qwen3-0.6b
export IVIK_EMBED_DEVICE=cpu
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

echo "$(stamp) == environment"
"$PY" $E/scripts/environment.py $E/environment.json

echo "$(stamp) == development sweep (seeds 1-5, role=development, all ten retrievers)"
IVIK_HOME=$BASE/dev "$PY" ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates $ALL \
    > $E/development-run.log
echo "$(stamp) == development sweep repeated in a fresh IVIK_HOME (determinism check)"
IVIK_HOME=$BASE/dev-repeat "$PY" ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates $ALL \
    > $E/development-repeat-run.log

echo "$(stamp) == frozen evaluation (20 fresh worlds, role=evaluation)"
IVIK_HOME=$BASE/eval "$PY" ivik.py run-retrieval --config $E/config-004a-neural.json \
    --fresh-worlds 20 > $E/evaluation-run.log
echo "$(stamp) == done"
