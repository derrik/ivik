cd /home/derrik/Code/ivik
source samples/experiment-005/005e/005e1/scripts/environment.sh
export IVIK_HOME=$HOME/.local/share/ivik/exp005d
S=/tmp/claude-1000/s/874104477772/scratchpad
C=""
for pool in explore-hash-h1 explore-hash-h2 explore-hash-h3 hybrid-graph-hash-h1 hybrid-graph-hash-h2 graph-id-h2 graph-id-h3 adjacency-h2; do
  for r in hash bm25; do C="$C,$pool+$r+path"; done
done
C="$C,explore-hash-h2+bm25+top,hybrid-graph-hash-h2+bm25+top"
$PY samples/experiment-005/005d/scripts/measure.py --role development --out $S/devpools --candidates ${C#,} $S/dev/dev-*
echo FINISHED
