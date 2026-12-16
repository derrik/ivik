#!/bin/bash
# Reproduce recall-eval's official baseline (BM25 and BM25 + bge-reranker-v2-m3), CPU only.
set -o pipefail
D=$HOME/.local/share/ivik-research/008
cd $D/src/huggingface_recall-eval
export CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=12 HF_HUB_DISABLE_TELEMETRY=1
start=$(date +%s)
/usr/bin/time -v uv run --python 3.11 --with sentence-transformers==6.3.0 --with transformers==5.25.1 \
  baseline.py --out $D/runs/official-baseline/hits > $D/runs/official-baseline/tables.md 2> $D/runs/official-baseline/log.txt
echo "EXIT $? $(( $(date +%s) - start ))s" >> $D/runs/official-baseline/log.txt
echo DONE >> $D/runs/official-baseline/log.txt
