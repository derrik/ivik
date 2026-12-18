#!/bin/bash
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=12 OMP_NUM_THREADS=12 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
.venv/bin/python -m r8.run --arms A0 C2 C3 C1 C4
echo "EXIT $?"
