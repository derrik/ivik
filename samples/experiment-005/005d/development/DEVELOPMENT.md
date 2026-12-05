# 005D development diagnostics (dev families, seeds 1–10)

**Development only — not evidence for the preregistered hypotheses.**

These runs used the `dev` linguistic families. The evaluation uses the
held-out families on fresh seeds. The runs served to:
- debug the harness;
- fix the token-budget ladder;
- apply the adapted-configuration rule (`SELECTION-RULE.md`).

No candidate algorithm was changed.

**Contents of this directory:**

| Path | Contents |
|---|---|
| `raw/main` | The 12 preregistered candidates, normal and `--oracle` (projections), per world and candidate |
| `raw/pools` | Pool sweep: 18 Pathfinder configurations |
| `studies/*/study.json` | Corpus and benchmark hashes. Studies are regenerated with `generate-benchmark --paired --publication matched --seed N --families dev` |
| `analysis/` | `analyze.py` outputs (1,000 bootstrap replicates) and `tables-T256.md` |
| `run-*.sh` | The commands used |

The main sweep ran on top of tag `005d-anvil-original` with the working-tree
changes listed in `audit/AUDIT.md` §7. The manifests record both.

## Complete-path recall at T=256 tokens (10 worlds, 240 answerable factorial questions)

| Candidate | control | A | B | C | v4 |
|---|---|---|---|---|---|
| `graph-h2+hash+path` (frozen, primary) | 1.000 | .958 | .054 | .062 | .007 |
| `graph-h2+bm25+path` | .996 | .979 | .062 | .058 | .007 |
| `graph-h2+minilm+path` | .996 | .992 | .062 | .067 | .007 |
| `graph-h2+hop+path` | 1.000 | .938 | .033 | .037 | .005 |
| `dense-bge-small` | .854 | .871 | .733 | .746 | .725 |
| `dense-minilm` | .867 | .871 | .717 | .713 | .673 |
| `sqlite-bm25` | .783 | .762 | .746 | .700 | .661 |
| `dense-hash` | .829 | .804 | .471 | .500 | .429 |
| `graph-id-h2+hop+top` | .767 | .783 | .212 | .208 | .111 |
| `graph-h2`, `adjacency-h2`, `graph-h2+hop+top` | .77–.83 | .78–.84 | .04–.05 | .04 | ≤.005 |

Oracle feasibility at T256 is 1.000 in every factorial condition. The full
tables are in `analysis/tables-T256.md`.

**Failure classes.** The frozen Pathfinders fail on B and C by `retrieval`
in 91% of answerable questions: no proof hop is in the explored pool. The
neural and BM25 candidates never fail by retrieval. Their failures are
`selection` (ranking).

## Mechanism (perfect-extraction projections, diagnostic)

**What the projections add** (`scripts/project.py`):
- `lex`: one empty document per annotated entity, titled with its name.
  This gives heading-based lexicons every name.
- `full`: `lex` plus canonical template sentences for every asserted claim.

Evaluation is always on the original narrative lines and token costs.

| recall@T256 | control | B | B-lex | B-full | A | C | C-lex | C-full |
|---|---|---|---|---|---|---|---|---|
| `graph-h2+hash+path` | 1.000 | .054 | .700 | .821 | .958 | .062 | .708 | .750 |
| `graph-h2+bm25+path` | .996 | .062 | .754 | .838 | .979 | .058 | .733 | .779 |
| `graph-h2+minilm+path` | .996 | .062 | .762 | .850 | .992 | .067 | .746 | .779 |
| `graph-h2` | .829 | .042 | .604 | .637 | .838 | .042 | .667 | .688 |
| `dense-minilm` | .867 | .717 | .717 | .821 | .871 | .713 | .713 | .804 |
| `dense-bge-small` | .854 | .733 | .733 | .808 | .871 | .746 | .746 | .817 |
| `sqlite-bm25` | .783 | .746 | .746 | .771 | .762 | .700 | .700 | .725 |

**Multi-hop recall@T256**, control / B / B-lex / B-full:

| Candidate | control | B | B-lex | B-full |
|---|---|---|---|---|
| `graph-h2+hash+path` | 1.00 | .00 | .10 | .28 |
| `graph-h2+bm25+path` | .98 | .02 | .10 | .34 |
| `dense-minilm` | .36 | .00 | .00 | .16 |

**Development reading** (to be tested on held-out families, not concluded
here):

1. **Entity recognition.** Most of the graph Pathfinders' loss on narrative
   documents is entity recognition. Their lexicon is built from document
   headings. The template corpus has one document per entity, titled with its
   name; narrative documents have generic titles. Supplying the names alone
   (`lex`) restores .64–.76 of recall on B.
2. **Relation extraction.** Perfect relation extraction (`full`) adds
   .08–.12.
3. **The remainder** (`full` − control: about −.15 overall, −.65 to −.72
   multi-hop) is not explained by extraction. In B-full, the Pathfinders'
   multi-hop failures at T256 are traversal (9%) and selection (7–9%). Many
   selection failures are packaging failures: a native selection large
   enough to contain the path costs more than 256 tokens, because narrative
   lines are multi-sentence paragraphs. Multi-hop recall rises to .54–.56 at
   T1024.
4. **Neural and BM25 retrievers** have no entity-recognition component,
   since `lex` adds nothing for them. Their loss is .1–.15 overall, and
   multi-hop is near 0 at T256 in every narrative condition.

## Adapted configuration (`SELECTION-RULE.md`)

The rule was written before the sweep results were read. Recall@T256 in C
(top of the ranking):

| Configuration | C | B | C multi-hop | control |
|---|---|---|---|---|
| `hybrid-graph-hash-h1+bm25+path` | .463 | .471 | .08 | .792 |
| `hybrid-graph-hash-h2+hash+path` | .463 | .463 | .08 | 1.000 |
| `hybrid-graph-hash-h1+hash+path` | .463 | .458 | .08 | .796 |
| **`hybrid-graph-hash-h2+bm25+top`** | **.462** | **.475** | .06 | .758 |
| `explore-hash-h2+bm25+top` | .462 | .467 | .06 | .775 |
| `explore-hash-h2+bm25+path` | .458 | .467 | .08 | .917 |
| `graph-id-h2/h3` (path) | .23 | .22–.25 | .02–.04 | .99–1.00 |
| `adjacency-h2` (path) | .05–.07 | .05 | .02 | 1.00 |

Eight configurations lie within .005 of the best C score. The B tie-break
selects **`hybrid-graph-hash-h2+bm25+top`**. The choice would be the same if
the .005 window were read as strict.

Note: the best lexicon-free Pathfinder configurations reach about .46 on C,
below BM25 (.70) and the neural retrievers (.71–.75).
