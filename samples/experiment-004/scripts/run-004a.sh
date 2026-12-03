#!/bin/sh
# Reproduce Experiment 004A (retrieval tournament) end to end.
# Run from the repository root. Requires only Python 3 (stdlib): the
# neural dense candidates are skipped for lack of artifacts/dependencies
# exactly as recorded in the archive.
#
# The evaluation worlds' seeds come from system entropy (by design), so
# re-running reproduces the method, not the archived worlds; the archived
# evaluation report records the seeds and hashes that were actually used.
set -eu
: "${IVIK_HOME:?set IVIK_HOME to a scratch directory first, e.g. IVIK_HOME=$(mktemp -d)}"

echo '== development sweep (seeds 1-5, role=development)'
python3 ivik.py run-retrieval --seeds 1,2,3,4,5

echo '== frozen evaluation (20 fresh worlds, role=evaluation)'
python3 ivik.py run-retrieval --config samples/experiment-004/config-004a.json --fresh-worlds 20

echo 'NOTE: the reports above live under $IVIK_HOME/retrieval/rt-NNNN/.'
echo 'The archived samples/experiment-004/{development,evaluation}/report.json'
echo 'and their analysis.* tables were produced with:'
echo '  python3 samples/experiment-004/scripts/make-tables.py <report.json> <out-prefix>'
echo 'Verify the freeze matches the archived evaluation report:'
python3 - <<'EOF'
import hashlib, json
cfg = hashlib.sha256(open('samples/experiment-004/config-004a.json', 'rb').read()).hexdigest()
rep = json.load(open('samples/experiment-004/evaluation/report.json'))
print('config sha256:', cfg)
print('report config_sha256:', rep['config_sha256'], '| match:', cfg == rep['config_sha256'],
      '| role:', rep['role'], '| worlds:', len(rep['seeds']))
EOF
