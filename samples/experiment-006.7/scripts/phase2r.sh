#!/bin/bash
# 006.7 phase 2, resumed after the summary crash in step 2 (batched-w24
# data were complete). Remaining steps: canonical order, real run, and
# batched agreement for the selected candidate C2 (width 24 first; 6 and
# 48 only if width 24 reaches 0.98). C0 at width 48 is dropped: C0 is
# not the selected candidate and already fails 0.98 at width 24.
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
H6=$HOME/.local/share/ivik/exp0066
H7=$HOME/.local/share/ivik/exp0067
M=$H6/models/qwen3-4b-instruct-2507
PY=$H6/venv/bin/python
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
OUT=runs/phase2
sha256sum *.py scripts/*.py scripts/*.sh > $OUT/code-phase2r.sha256

agree() {  # agreement of answers (original and CF) between two arms
  $PY - "$1" "$2" "$3" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1])); a, b = sys.argv[2], sys.argv[3]
rows = d["questions"]; cf = [r for r in rows if r["counterfactual"]]
n = sum(r["arms"][a]["answer"] == r["arms"][b]["answer"] for r in rows)
m = sum(r["counterfactual"]["arms"][a]["answer"]
        == r["counterfactual"]["arms"][b]["answer"] for r in cf)
print("AGREE %s %s answers %d/%d cf %d/%d all %.4f" % (
    a, b, n, len(rows), m, len(cf), (n + m) / (len(rows) + len(cf))))
PYEOF
}
agree $OUT/batched-w24.json c0 c0b > $OUT/batched-w24-agree.txt

batched_c2() {
  $PY evaluate.py $M $OUT/batched-c2-w$1.json --split dev --seeds 1,2 --width $1 \
    --arms symbolic --cf "" \
    --interface c2=modular:$H7/joint.pt --interface c2b=modular:$H7/joint.pt \
    --batched c2b > $OUT/batched-c2-w$1.txt 2> $H7/logs/p2r-batched-c2-w$1.err
  agree $OUT/batched-c2-w$1.json c2 c2b > $OUT/batched-c2-w$1-agree.txt
}
batched_c2 24
if awk '{exit !($NF >= 0.98)}' $OUT/batched-c2-w24-agree.txt; then
  batched_c2 6; batched_c2 48
fi

for W in 6 24 48; do
  $PY evaluate.py $M $OUT/canonical-w$W.json --split dev --seeds 1,2,3,4 --width $W \
    --arms text,symbolic --cf text --order canonical \
    > $OUT/canonical-w$W.txt 2> $H7/logs/p2-canonical-w$W.err
done

SC='{"stream":"ivik","retriever":"sqlite-bm25","width":24,"mode":"sessions","repeat":0.3,"revise":0.05,"limit":200}'
$PY realrun.py $M $H6/modular.pt $OUT/costmodel.json $H7/traces/ivik.json \
  $OUT/realrun-seq.json --scenario "$SC" --gpu-gb 1 --host-gb 4 \
  > $OUT/realrun-seq.txt 2> $H7/logs/p2-realrun-seq.err
$PY realrun.py $M $H6/modular.pt $OUT/costmodel.json $H7/traces/ivik.json \
  $OUT/realrun-batched.json --scenario "$SC" --gpu-gb 1 --host-gb 4 \
  --batched-compile --arms modular \
  > $OUT/realrun-batched.txt 2> $H7/logs/p2-realrun-batched.err
date > $H7/PHASE2_DONE
