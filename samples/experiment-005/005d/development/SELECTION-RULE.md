# Adapted-configuration selection rule (written 2026-12-05T16:26Z, before any pool-sweep result was read)

The frozen V3 Pathfinders use `graph-h2` pools, whose entity lexicon comes
from document headings. On the development narrative worlds they reach about
5% recall@T256. This rule picks one **adapted configuration** from existing,
unmodified components, so the study can tell an architecture-level failure
from a pool-lexicon failure. It is a configuration choice on development
worlds, not a new algorithm. It is reported as **"Pathfinder, configuration
selected on dev narrative"**, separately from the frozen Pathfinders, and it
is never described as the V3 Pathfinder.

**Candidates.** The 18 configurations of `run-pools.sh`:
- {explore-hash-h1, h2, h3; hybrid-graph-hash-h1, h2; graph-id-h2, h3;
  adjacency-h2} × {hash, bm25} rankers × path selector;
- explore-hash-h2+bm25+top;
- hybrid-graph-hash-h2+bm25+top.

**Data.** Development worlds dev-1 to dev-10 (families dev, matched
publication).

**Rule.**
1. Highest mean complete-path recall@T256 in condition C (narrative
   documents, natural questions), equal-weighted over worlds.
2. Ties within 0.005 are broken by mean recall@T256 in B, then by multi-hop
   recall@T256 in C, then by name.

No other criterion is used, and no held-out family or evaluation world is
consulted.
