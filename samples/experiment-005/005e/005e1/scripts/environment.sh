# Shared environment for Experiment 005E runs on Weaver (sourced).
export IVIK_HOME="$HOME/.local/share/ivik/exp005e"
export IVIK_MODEL_DIR="$HOME/.local/share/ivik/models"
export IVIK_EMBED_DEVICE=cpu
export PY="$HOME/.local/share/ivik/embeddings-venv/bin/python"
export OUT=samples/experiment-005/005e
CONTROLS=sqlite-bm25,dense-hash,dense-minilm,dense-bge-small,adjacency-h2,graph-h2,hybrid-graph-hash-h1
GRID=$(for p in graph-h2 adjacency-h2 graph-id-h2 hybrid-graph-hash-h1; do
  for r in hop bm25 hash minilm hop-bm25; do
    for s in top mmr path adaptive; do echo "$p+$r+$s"; done; done; done | paste -sd, -)
export CONTROLS GRID
