#!/bin/bash
L=~/.local/share/ivik-research/008/logs
until grep -q "^EXIT" $L/factors2.log; do sleep 30; done
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=4 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1
.venv/bin/python -m r8.run --arms C5+W1 C5+Wp C4+W1 C4+Wp > $L/factors3.log 2>&1
echo "EXIT $?" >> $L/factors3.log
