#!/bin/bash
# Experiment 005E local studies, run sequentially after the preregistration
# commit (62948c1a). Each step logs to its own directory; a failing step is
# recorded and the driver continues (no silent drops: the failure is in the log).
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
. samples/experiment-005/005e/005e1/scripts/environment.sh
mark() { echo "$(date -u +%FT%TZ) $*" >> "$OUT/local-studies.log"; }
mark "START commit=$(git rev-parse HEAD) load=$(cut -d' ' -f1-3 /proc/loadavg)"

copy_report() {  # LOG DEST
  local r; r=$(awk '/^REPORT /{print $2}' "$1")
  if [ -n "$r" ]; then cp "$r" "$2"; mark "report $1 -> $2"; else mark "NO REPORT in $1"; fi
}

# 005E.1 evaluation: 20 fresh worlds
mkdir -p $OUT/005e1/evaluation
/usr/bin/time -v $PY ivik.py run-retrieval --config $OUT/005e1/config.json --fresh-worlds 20 \
  > $OUT/005e1/evaluation/evaluation.log 2> $OUT/005e1/evaluation/evaluation.time
mark "005e1 exit=$?"; copy_report $OUT/005e1/evaluation/evaluation.log $OUT/005e1/evaluation/report.json

# 005E.2 primary sizes: 20 fresh worlds each
for size in 5 10 20; do
  mkdir -p $OUT/005e2/size$size
  /usr/bin/time -v $PY ivik.py run-retrieval --config $OUT/005e2/config-size$size.json --fresh-worlds 20 \
    > $OUT/005e2/size$size/run.log 2> $OUT/005e2/size$size/run.time
  mark "005e2 size$size exit=$?"; copy_report $OUT/005e2/size$size/run.log $OUT/005e2/size$size/report.json
done

# 005E.3 lifecycle: 10 fresh worlds through the unchanged 005B harness
mkdir -p $OUT/005e3
LC=graph-h2,adjacency-h2,graph-h2+hop+top,graph-h2+bm25+path,graph-h2+hop+path,graph-h2+hash+path,graph-id-h2+hop+top,graph-id-h2+bm25+path,graph-id-h2+hop+path,adjacency-h2+bm25+path,hybrid-graph-hash-h1+hop-bm25+adaptive
SEEDS=$(python3 -c "import secrets; print(','.join(str(secrets.randbelow(2**31)) for _ in range(10)))")
echo "$SEEDS" > $OUT/005e3/seeds.txt
echo "$LC" > $OUT/005e3/retrievers.txt
$PY samples/experiment-005/005b/scripts/lifecycle.py $OUT/005e3/evaluation "$SEEDS" "$LC" \
  > $OUT/005e3/lifecycle.out 2>&1
mark "005e3 lifecycle exit=$?"
$PY samples/experiment-005/005b/scripts/summarize.py $OUT/005e3/evaluation > $OUT/005e3/summary.txt 2>&1
mark "005e3 summarize exit=$?"

# 005E.3 single-event checks (seeds 1-5, events 1-4)
for seed in 1 2 3 4 5; do for event in 1 2 3 4; do
  $PY ivik.py run-lifecycle --seed $seed --event $event \
    --candidates "graph-h2+hop+top,graph-h2+bm25+path,graph-id-h2+bm25+path,adjacency-h2+hash+mmr,graph-h2+hop+path,graph-h2+hash+path"
  echo "EXIT seed=$seed event=$event status=$?"
done; done > $OUT/005e3/single-event.log 2>&1
mark "005e3 single-event done"

# 005E.2 stress conditions (5 fresh worlds), reported separately
for size in 50 100; do
  mkdir -p $OUT/005e2/stress-size$size
  /usr/bin/time -v $PY ivik.py run-retrieval --config $OUT/005e2/stress-size$size.json --fresh-worlds 5 \
    > $OUT/005e2/stress-size$size/run.log 2> $OUT/005e2/stress-size$size/run.time
  mark "005e2 stress$size exit=$?"; copy_report $OUT/005e2/stress-size$size/run.log $OUT/005e2/stress-size$size/report.json
done
mark "DONE load=$(cut -d' ' -f1-3 /proc/loadavg)"
