cd /home/derrik/Code/ivik
source samples/experiment-005/005e/005e1/scripts/environment.sh
export IVIK_HOME=$HOME/.local/share/ivik/exp005d
S=/tmp/claude-1000/s/874104477772/scratchpad
while ! grep -q FINISHED $S/devrun.log; do sleep 10; done
$PY samples/experiment-005/005d/scripts/measure.py --role development --oracle --out $S/devrun \
  --candidates sqlite-bm25,dense-hash,dense-minilm,dense-bge-small,adjacency-h2,graph-h2,graph-id-h2+hop+top,graph-h2+hop+top,graph-h2+hop+path,graph-h2+bm25+path,graph-h2+hash+path,graph-h2+minilm+path \
  $S/dev/dev-*
echo FINISHED
