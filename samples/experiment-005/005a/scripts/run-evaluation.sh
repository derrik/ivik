#!/bin/sh
# Experiment 005A frozen evaluation: primary (20 fresh worlds) and three scaling
# configurations (5 fresh worlds each), then diagnostics, frozen threshold
# gates and resource measurement. Run from the repository root:
#   PY=VENV/bin/python IVIK_MODEL_DIR=DIR samples/experiment-005/005a/scripts/run-evaluation.sh HOMEBASE
set -eu
: "${PY:?set PY to the embeddings venv python}"
: "${IVIK_MODEL_DIR:?set IVIK_MODEL_DIR}"
BASE=${1:?usage: run-evaluation.sh HOMEBASE}
E=samples/experiment-005/005a
export IVIK_EMBED_DEVICE=cpu
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }
"$PY" $E/scripts/environment.py $E/environment.json
# RUNS selects configurations (default: all four); see deviations/worker-timeout.md.
RUNS=${RUNS:-"005a:20:evaluation 005a-size10:5:scaling-size10 005a-size20:5:scaling-size20 005a-mutations12:5:scaling-mutations12"}
for run in $RUNS; do
    run=$(echo "$run" | tr ':' ' ')
    set -- $run
    mkdir -p $E/$3
    echo "$(stamp) == $1: $2 fresh worlds"
    IVIK_HOME=$BASE/$3 "$PY" ivik.py run-retrieval --config $E/config-$1.json \
        --fresh-worlds $2 > $E/$3/run.log
    cp $BASE/$3/retrieval/rt-0001/report.json $E/$3/report.json
    echo "$(stamp) == $1: diagnostics"
    "$PY" $E/scripts/diagnostics.py $E/$3/report.json $E/$3/diagnostics.json > $E/$3/diagnostics.log
    "$PY" $E/scripts/calibrate_gate.py apply $E/development/gate-thresholds.json \
        $E/$3/report.json $E/$3/gate-thresholds-applied.json > $E/$3/gate-thresholds-applied.log
    python3 samples/experiment-004/scripts/make-tables.py $E/$3/report.json $E/$3/analysis > $E/$3/tables.log
done
echo "$(stamp) == resources (development seed 1, sizes 5 and 20)"
mkdir -p $E/resources
"$PY" $E/scripts/resources.py 1 5 $E/resources/size5.json > $E/resources/size5.log
"$PY" $E/scripts/resources.py 1 20 $E/resources/size20.json > $E/resources/size20.log
echo "$(stamp) == done"
