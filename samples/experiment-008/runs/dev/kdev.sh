#!/bin/bash
L=~/.local/share/ivik-research/008/logs
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=12 OMP_NUM_THREADS=12 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1
.venv/bin/python -m r8.run --arms C5+K1 C5+K2 C5+K3 C4+K1 C4+K2 C5+K1E C5+K2E C5+K2Wp > $L/kdev.log 2>&1
echo "EXIT $?" >> $L/kdev.log
