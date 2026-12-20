#!/usr/bin/env bash
# Rerun every check behind the dagger figures in ../PEER-REVIEW-OPUS.md and rewrite out/.
# Reads archived results only: no model calls, no training. See README.md for the data it needs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
R8PY="${R8PY:-../../../samples/experiment-008/.venv/bin/python}"
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1
PEER_REVIEW_WORK="$(mktemp -d)"; export PEER_REVIEW_WORK
trap 'rm -rf -- "$PEER_REVIEW_WORK"' EXIT
mkdir -p out
run() { "$1" "$2.py" > "out/$2.txt" && echo "done $2"; }
export -f run
run "$R8PY" a3_recompute   # rebuilds the per-question table that a4, a5, e1 and g1 read
{
  printf "$R8PY %s\n" a1_frames_gold a2_frames_dedupe a4_chars_overlap a5_overlap_excl e1_c4c1 g1_percorpus
  printf 'python3 %s\n' b1_007 b2_007_gate c1_0067 d1_005g2 f1_alpha1 g2_007 g4_gate_detail g5_store g6_abl_exact i1_links_pdf check_citations
} | xargs -P 4 -L 1 bash -c 'run "$@"' _
run python3 check_figures   # reads the other outputs
tail -n 4 out/check_citations.txt out/check_figures.txt
