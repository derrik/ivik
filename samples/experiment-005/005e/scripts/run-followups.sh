#!/bin/bash
# Experiment 005E follow-up runs after run-local-studies.sh (sequential, offline).
# From the repository root on Weaver:
#   setsid nohup samples/experiment-005/005e/scripts/run-followups.sh > /dev/null 2>&1 &
# Log: $OUT/followups.log
set -u
. samples/experiment-005/005e/005e1/scripts/environment.sh
LOG=$OUT/followups.log
mark() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $* load=$(cut -d' ' -f1-3 /proc/loadavg)" >> $LOG; }
mark "START commit=$(git rev-parse HEAD)"

# 005E.2 stress conditions: descriptive tables (no contrasts; 5 worlds each)
for s in 50 100; do
  $PY $OUT/scripts/analyze_retrieval.py $OUT/005e2/stress-size$s/report.json $OUT/005e2/stress-size$s/analysis \
    > $OUT/005e2/stress-size$s/analysis.out 2>&1
  mark "stress$s analysis exit=$?"
done

# 005E.1 replay verification and depth-8 redundancy
$PY $OUT/scripts/analyze_retrieval.py $OUT/005e1/evaluation/report.json $OUT/005e1/evaluation/analysis \
  $OUT/005e1/contrasts.json --replay > $OUT/005e1/evaluation/analysis-replay.out 2>&1
mark "005e1 replay exit=$?"

# 005E.1 exploratory ablation of the path order's coverage term
$PY $OUT/005e1/scripts/ablation_coverage.py $OUT/005e1/evaluation/report.json \
  $OUT/005e1/evaluation/ablation-coverage.json > $OUT/005e1/evaluation/ablation-coverage.txt 2>&1
mark "005e1 ablation exit=$?"

# Peak memory per candidate (one world each)
C1=$(python3 -c "import json; print(','.join(json.load(open('$OUT/005e1/config.json'))['settings']['candidates']))")
S1=$(python3 -c "import json; print(json.load(open('$OUT/005e1/evaluation/report.json'))['seeds'][0])")
$PY $OUT/scripts/resources.py $S1 5 $C1 $OUT/005e1/resources.json > $OUT/005e1/resources.out 2>&1
mark "005e1 resources exit=$?"
REP=sqlite-bm25,dense-minilm,graph-h2,adjacency-h2,graph-h2+hop+path,graph-h2+hash+path
for s in 5 20; do
  S=$(python3 -c "import json; print(json.load(open('$OUT/005e2/size$s/report.json'))['seeds'][0])")
  $PY $OUT/scripts/resources.py $S $s $REP $OUT/005e2/resources-size$s.json > $OUT/005e2/resources-size$s.out 2>&1
  mark "005e2 resources size$s exit=$?"
done

# 005E.3 designed fixtures
$PY $OUT/005e3/scripts/fixtures.py "$(cat $OUT/005e3/retrievers.txt)" $OUT/005e3/fixtures \
  > $OUT/005e3/fixtures.out 2>&1
mark "005e3 fixtures exit=$?"

# 005E.3 EXPLORATORY: three-hop pools on the same lifecycle seeds (H6 hop-depth diagnosis)
H3=graph-h3+bm25+path,graph-id-h3+bm25+path,graph-id-h3+hop+top,graph-h2+bm25+path,graph-id-h2+bm25+path
$PY samples/experiment-005/005b/scripts/lifecycle.py $OUT/005e3/exploratory-h3 "$(cat $OUT/005e3/seeds.txt)" $H3 \
  > $OUT/005e3/exploratory-h3.out 2>&1
mark "005e3 exploratory-h3 lifecycle exit=$?"
$PY samples/experiment-005/005b/scripts/summarize.py $OUT/005e3/exploratory-h3 > $OUT/005e3/exploratory-h3/summary.txt 2>&1
mark "005e3 exploratory-h3 summarize exit=$?"
echo "$H3" > $OUT/005e3/exploratory-h3/retrievers.txt
$PY $OUT/005e3/scripts/tables.py $OUT/005e3/exploratory-h3 $OUT/005e3/exploratory-h3/retrievers.txt \
  > $OUT/005e3/exploratory-h3/tables.txt 2>&1
mark "005e3 exploratory-h3 tables exit=$?"
mark DONE
