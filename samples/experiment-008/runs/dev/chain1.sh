#!/bin/bash
# After the controls: K pilot (GPU, yields to other clients), then C5 and the L/T/E factor arms on dev (CPU).
L=~/.local/share/ivik-research/008/logs
until grep -q "^EXIT" $L/controls.log; do sleep 30; done
cd ~/Code/ivik/samples/experiment-008
export CUDA_VISIBLE_DEVICES= R8_THREADS=12 OMP_NUM_THREADS=12 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
R8_THREADS=4 OMP_NUM_THREADS=4 .venv/bin/python -m r8.pilot_k > $L/pilot_k.log 2>&1; echo "EXIT $?" >> $L/pilot_k.log
.venv/bin/python -m r8.run --arms C5 C4+L1 C4+L2 C4+L3 C4+T1 C4+T2 C4+E C4+Er C5+L1 C5+L2 C5+L3 C5+T1 C5+T2 C5+E C5+Er > $L/factors1.log 2>&1
echo "EXIT $?" >> $L/factors1.log
