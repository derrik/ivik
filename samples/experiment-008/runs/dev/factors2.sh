#!/bin/bash
L=~/.local/share/ivik-research/008/logs
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=4 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1
.venv/bin/python -m r8.run --arms C6 C7 C5+L1E C5+L1Er C7+E C7+Er C7+L1 C7+L1E > $L/factors2.log 2>&1
echo "EXIT $?" >> $L/factors2.log
