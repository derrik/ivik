#!/bin/bash
# Factor K: full extraction of the dev corpora (GPU, shared coder; yields to other clients). Resumable.
L=~/.local/share/ivik-research/008/logs
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=4 OMP_NUM_THREADS=4
.venv/bin/python -m r8.extract --sets funes-memory swe-chat-pt sharegpt-en sharegpt-zh swe-chat-zh >> $L/extract.log 2>&1
echo "EXIT $?" >> $L/extract.log
