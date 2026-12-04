"""Explorer output hashes per (world, explorer), all V3 questions, depth 1000.

Usage: output_hashes.py FIRST_SEED END_SEED OUT.json
Run before and after a code change (git stash) to see which outputs it alters.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ivik.candidates import CANDIDATES  # noqa: E402
from ivik.retrieval.registry import EXPLORERS  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402

out = {}
for seed in range(int(sys.argv[1]), int(sys.argv[2])):
    world = build_world(seed, 5, 4, 5)
    corpus = tempfile.mkdtemp()
    for name, text in world['documents'].items():
        Path(corpus, name).write_text(text)
    for spec in EXPLORERS:
        candidate = CANDIDATES[spec.name]()
        candidate.ingest(corpus, {})
        digest = hashlib.sha256()
        for q in world['questions']:
            digest.update(json.dumps(candidate.search(q['question'], q['as_of'], 1000)).encode())
        out['%d %s' % (seed, spec.name)] = digest.hexdigest()[:16]
Path(sys.argv[3]).write_text(json.dumps(out, indent=1, sort_keys=True) + '\n')
