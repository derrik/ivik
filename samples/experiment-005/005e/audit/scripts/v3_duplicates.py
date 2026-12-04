import sys, tempfile, sys as _s
sys.path.insert(0, '.')
from ivik.runner.frontier import build_world
from ivik.render import write_corpus
from ivik.pathfinder.pool import make_pool
from ivik.evaluation.oracle import question_oracle
from ivik.candidates.lexicon import tokens
from collections import Counter
stats = Counter()
for pool_name in ('graph-h2', 'adjacency-h2', 'graph-id-h2', 'hybrid-graph-hash-h1'):
  for seed in (1,2,3,4,5):
    w = build_world(seed, 5, 4, 5)
    d = tempfile.mkdtemp()
    write_corpus(w['documents'], d)
    p = make_pool(pool_name); p.ingest(d, {})
    for q in w['questions']:
        if not w['truth'][q['id']]['available']: continue
        path = w['proofs'][q['id']]['path']
        raw = p.explorer.search(q['question'], q['as_of'], depth=_s.maxsize)
        full = {(h[1], h[2]) for h in raw}
        ex = p.explore(q['question'], q['as_of'])
        kept = {(l.document, l.line) for l in ex.lines}
        o_full = question_oracle(w['facts'], path, q['as_of'], full)['minimum']
        o_kept = question_oracle(w['facts'], path, q['as_of'], kept)['minimum']
        stats[(pool_name, 'q')] += 1
        stats[(pool_name, 'dups')] += ex.duplicates
        if (o_full is None) != (o_kept is None):
            stats[(pool_name, 'lost_path')] += 1
        elif o_full is not None and o_kept != o_full:
            stats[(pool_name, 'min_changed')] += 1
for k,v in sorted(stats.items()): print(k, v)
