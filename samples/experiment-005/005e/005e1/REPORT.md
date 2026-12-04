# 005E.1 — evidence composition tournament: report

Retrieval only, offline, V3 benchmark (unchanged), size 5, mutations 4.

## What was run

- **Development sweep.** 87 candidates on seeds 1–5 (`development/`,
  `rt-0001`).
- **Selection.** The documented rule, recorded in `selection.md`.
- **Preregistration and freeze.** `../PREREGISTRATION.md`, `config.json`
  (sha256 `0d4aa457…`), committed in `62948c1a` before any evaluation world
  existed.
- **Evaluation.** `run-retrieval --config config.json --fresh-worlds 20`:
  - `rt-0002`, role=evaluation;
  - 20 worlds drawn by the run itself from `secrets.randbits(63)`;
  - 580 questions: 480 answerable (100 multi-hop) and 100 unanswerable;
  - 22 candidates, none skipped, no worker failure;
  - wall time 4 min 46 s.
- **Archive.** `evaluation/` holds `report.json` (gzip), `evaluation.log`,
  `evaluation.time`, and `analysis.json` / `analysis.txt`
  (`../scripts/analyze_retrieval.py`).
- **World size.** Mean corpus statistics per world (graph-id extraction
  over the whole corpus): 51 documents, 189 content lines, 1,534 words, 50
  entities, 86 relationships, mean neighbourhood 3.2, density 0.035.

Every number below comes from those files. "Multi-hop" means complete-path
recall on the multi-hop category (the primary outcome uses depth 8).
Intervals are 95% world-cluster bootstraps over the 20 worlds, paired by
world. No multiplicity correction is applied.

## Primary outcome: multi-hop complete-path recall at depth 8

| Hypothesis | Contrast | First | Second | Difference [95% CI] | Worlds +/=/− |
|---|---|---|---|---|---|
| **H1** relevance ranking vs hop order | `graph-h2+bm25+top` − `graph-h2+hop+top` | 0.09 | 0.27 | **−0.18 [−0.26, −0.10]** | 0/9/11 |
| **H2** path selection vs individual ranking | `graph-h2+bm25+path` − `graph-h2+bm25+top` | 1.00 | 0.09 | **+0.91 [+0.84, +0.97]** | 20/0/0 |
| **H3** diversity (MMR) vs relevance | `graph-h2+bm25+mmr` − `graph-h2+bm25+top` | 0.21 | 0.09 | **+0.12 [+0.07, +0.18]** | 10/10/0 |
| **H7** deterministic path selection vs neural similarity | `graph-h2+hop+path` − `dense-minilm` | 1.00 | 0.30 | **+0.70 [+0.59, +0.81]** | 20/0/0 |

**H1 is contradicted in this setting.** Ranking the identical graph pool by
BM25 lowers multi-hop recall at depth 8, from 0.27 to 0.09:
- The overall difference is −0.046 [−0.067, −0.025].
- At depths 3, 5 and 16 the multi-hop difference is exactly 0.
- BM25 favours the many lines that repeat the question's entity names over
  the hop-2 line (e.g. "Port Zed is controlled by the Red Guild"), which
  shares few words with the question.
- In the hybrid pool, BM25 versus hop order is −0.20 [−0.26, −0.14].

**H2 is supported, with a very large effect.** Every graph or adjacency
`+path` candidate reaches multi-hop recall **1.00 at depth 5 and beyond**.
At depth 3:

| Candidate | Multi-hop recall @3 |
|---|---|
| `graph-h2+bm25+path` | 1.00 |
| `graph-h2+hash+path` | 1.00 |
| `adjacency-h2+bm25+path` | 0.97 |
| `adjacency-h2+hop+path` | 0.68 |
| `graph-h2+minilm+path` | 0.64 |
| `graph-h2+hop+path` | 0.55 |

All selection-only candidates have multi-hop 0.00 at depth 3, and the
best non-path candidate reaches 0.30 at depth 8. Overall recall@8 is 1.000
for every path candidate. Rule-1 path selection beats the hop-ordered
`graph-h2` by +0.73 [+0.64, +0.81] multi-hop at depth 8.

**H3 is supported at depth 8 and strongly at depth 16.**
- At depth 16, `graph-h2+bm25+mmr` reaches 0.99 against 0.47 for
  `+bm25+top` (+0.52 [+0.42, +0.61]).
- At depths 3 and 5 there is no difference (both 0).
- In the hybrid pool, MMR shows no difference at depth 8 (+0.01
  [0.00, +0.03]).
- Diversity recovers the hop-2 line only once the budget is large enough
  for the redundant person lines to be penalised. It is much weaker than
  connected-path selection.

**H7 is supported.** The deterministic, non-neural rule-1 candidate
exceeds:
- MiniLM by +0.70;
- bge-small by +0.70 [+0.61, +0.79];
- bm25 by +1.00.

Overall recall@8 is +0.146 [+0.123, +0.169] against MiniLM.

A MiniLM ranker inside path selection (`graph-h2+minilm+path`):
- adds nothing at depth 8 (difference 0.000);
- adds +0.09 [+0.03, +0.16] at depth 3 over hop scores;
- does worse than BM25 or hash scores inside the same selector at depth 3
  (0.64 against 1.00).

## Oracle ceilings and failure attribution

The oracle is computed evaluator-side: could a complete supporting path be
selected from the candidate's own pool within the budget? Over 480
answerable questions:

| Candidate | k = 1 obs / oracle | k = 3 | k = 5 | k = 8 | Failure classes at k = 3 (D/T/B/S) |
|---|---|---|---|---|---|
| `graph-h2+hop+top` (hop order) | .492 / .792 | .721 / 1.000 | .769 / 1.000 | .842 / 1.000 | 0/0/0/134 |
| `graph-h2+bm25+top` | .567 / .792 | .700 / 1.000 | .731 / 1.000 | .796 / 1.000 | 0/0/0/144 |
| `graph-h2+bm25+mmr` | .567 / .792 | .710 / 1.000 | .738 / 1.000 | .821 / 1.000 | 0/0/0/139 |
| `graph-h2+hop+path` (rule 1) | .698 / .792 | .904 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 0/0/0/46 |
| `graph-h2+bm25+path` | .773 / .792 | .996 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 0/0/0/2 |
| `adjacency-h2+bm25+path` | .771 / .792 | .990 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 0/0/0/5 |
| `hybrid-graph-hash-h1+hop+top` | .571 / .792 | .756 / .967 | .802 / .967 | .829 / .967 | 0/16/0/101 |

**How much unlimited-depth recall survives composition?** All of it, from
depth 5, for every graph/adjacency path selector. For hop order, recall
reaches the 1.000 ceiling only at depth 32.

**Failure attribution.**
- The graph and adjacency pools contain a complete path for every
  answerable question. Every failure of a graph-pool candidate at k ≥ 3 is
  a **selection** failure.
- At k = 1, budget infeasibility is the only other class: 100 questions
  need two lines.
- The one-hop hybrid pool has 16 **traversal** failures (path not in the
  pool) at every depth.
- No candidate had a discovery failure.

**Observed–oracle gap at depth 8.**
- 0 for every path selector.
- 0.158 for hop order.
- 0.204 for `bm25+top`.

**Token-budget oracle.**

| Candidate | b = 32 observed / oracle | b = 64 observed |
|---|---|---|
| `graph-h2+bm25+path` | 1.000 / 1.000 | 1.000 |
| `graph-h2+hop+path` | 0.885 / 1.000 | 1.000 |
| `graph-h2+hop+top` | 0.738 | 0.769 |

The pathfinder-to-pathfinder token contrasts:
- `+hop+path` vs `+hop+top` at 64 words: +0.231 [+0.217, +0.248];
- `+bm25+path` vs `+bm25+top` at 64 words: +0.233 [+0.215, +0.252].

Comparisons with non-pathfinder controls at token budgets are descriptive
only, because the budget operation differs (audit §7).

## Adjacency vs typed graph under identical selection (question 4)

| Contrast | Depth 8 multi-hop | Depth 3 multi-hop |
|---|---|---|
| `graph-h2+hop+path` − `adjacency-h2+hop+path` | 0.000 | −0.13 [−0.23, −0.04] (adjacency higher) |
| `graph-h2+bm25+path` − `adjacency-h2+bm25+path` | 0.000 | +0.03 [0.00, +0.06], no difference detected |
| `graph-h2` − `adjacency-h2` (hop order, @8) | +0.03 [0.00, +0.06], no difference detected | — |

**Plain adjacency matches the typed graph once both use path selection.**
The typed graph's advantage is a smaller pool (38.2 against 56.6 lines),
hence cheaper selection:
- p50 selection at depth 8: 0.91 ms against 1.21 ms;
- the 256-path expansion cap binds on 11 of 580 questions against 66–69.

**Source-independent identity (`graph-id-h2+hop+path`) changes nothing on
V3.** It is identical to `graph-h2+hop+path` at every depth. Every V3 entity
has its own document.

## H4: adaptive budgets (secondary)

The adaptive candidate `hybrid-graph-hash-h1+hop-bm25+adaptive` was compared
with the same pool and ranker at a fixed depth.

| Measure | Adaptive − fixed depth 8 |
|---|---|
| Multi-hop recall | −0.06 [−0.10, −0.02] (0.01 against 0.07) |
| Overall recall | −0.062 [−0.088, −0.040] |

The adaptive selector uses far fewer lines: 3.5 lines at a 512-word
budget, against 43.8. It stopped on `low-marginal-value` for 569 of 580
questions at depth 8.

**H4 is not supported for this selector.** Its stopping rule ends before
the second hop's line and never recovers multi-hop evidence (124 answerable
questions never complete at any depth). As preregistered, it was not
admitted to 005E.4.

## Unanswerable questions

No candidate returns an empty selection for any of the 100 unanswerable
questions (`unanswerable_empty` = 0 at every depth). Every selector except
adaptive stops on `line-budget` at depth 8 for all 100. The adaptive
selector stops early (98 `low-marginal-value`), but on unanswerable and
answerable questions alike.

**No retrieval-side signal separates unanswerable questions in this
tournament.** Abstention remains the reader's job (005E.4).

## Cost

All costs are wall time through the isolated worker. The machine was shared
with the owner's llama-server processes, which used about 2 cores
throughout; the load average was 0.3–6 during the run.

| Candidate | Ingest | Warm query p50 / p95 | Explore p50 | Rank p50 | Select (d8) p50 | Pool | Storage |
|---|---|---|---|---|---|---|---|
| `graph-h2` | 2.3 ms | 1.16 / 1.22 ms | — | — | — | — | 0 |
| `dense-minilm` | 1.75 s | 3.98 / 4.71 ms | — | — | — | — | 0.58 MB/world |
| `graph-h2+hop+path` | 2.3 ms | 11.8 / 19.6 ms* | 1.40 ms | 0.04 ms | 0.91 ms | 38.2 | 0 |
| `graph-h2+bm25+path` | 2.3 ms | 12.1 / 20.3 ms* | 1.40 ms | 0.42 ms | 0.90 ms | 38.2 | 0 |
| `graph-h2+hash+path` | 2.4 ms | 12.5 / 20.1 ms* | 1.41 ms | 0.35 ms | 0.91 ms | 38.2 | 0 |
| `adjacency-h2+bm25+path` | 1.7 ms | 16.7 / 25.4 ms* | 2.37 ms | 0.44 ms | 1.21 ms | 56.6 | 0 |
| `graph-h2+minilm+path` | 2.4 ms | 18.5 / 85.4 ms* | 1.45 ms | 5.07 ms | 0.93 ms | 38.2 | 0 |

\* A pathfinder's warm query performs **11 selections** (6 depths and 5
token budgets) from one exploration, so it is not one query. The cost of
one depth-8 package is roughly explore + rank + select(d8), about 2.4–2.8
ms for the graph path selectors.

Graph pools are rebuilt at every query from per-document parse caches. They
are not materialized incremental indexes.

**Peak memory** (`resources.json`). Each candidate ran in a fresh child
interpreter on one evaluation world: ingest, then all 29 questions with
every depth and budget, in-process and on the CPU. The values are peak RSS
from `os.wait4`. A child that only builds the world peaks at 22.7 MiB.

| Candidate group | Peak RSS |
|---|---|
| bm25, dense-hash, every graph / adjacency / hybrid explorer and every non-neural pathfinder | 23.8–26.8 MiB |
| `dense-minilm` | 506.7 MiB |
| `dense-bge-small` | 538.4 MiB |
| `graph-h2+minilm+path` | 496.4 MiB |

- **A non-neural pathfinder adds at most about 4 MiB** over building the
  world. Every neural candidate costs about half a gigabyte, because the
  model runtime is loaded.
- No VRAM was used.

## Replay verification (`evaluation/analysis-replay.out`)

Every world was rebuilt from its seed, and every pathfinder was re-run in
process, outside the worker.

**All 15 pathfinders × 580 questions reproduced the report's ranked list
exactly** (`all_identical=True`). The worker boundary, sandbox and
serialization change nothing.

## Redundancy at depth 8 (descriptive)

The values are means per answerable question, from the replayed depth-8
selections:
- **Irrelevant:** lines supporting no hop of the supporting path.
- **Redundant support:** lines supporting a hop that an earlier selected
  line already supports.

| Candidate | Lines | Irrelevant | Redundant support | Words |
|---|---|---|---|---|
| `sqlite-bm25` | 8.00 | 6.06 | 0.99 | 74.3 |
| `dense-minilm` | 8.00 | 6.01 | 0.93 | 65.5 |
| `graph-h2` (hop order) | 8.00 | 5.63 | 1.32 | 81.8 |
| `graph-h2+bm25+top` | 8.00 | 5.56 | 1.43 | 79.8 |
| `graph-h2+bm25+mmr` | 8.00 | 5.60 | 1.37 | 81.4 |
| `graph-h2+hop+path` | 8.00 | 5.29 | 1.50 | 78.3 |
| `graph-h2+bm25+path` | 8.00 | 5.18 | 1.61 | 78.0 |
| `graph-h2+hash+path` | 8.00 | 5.24 | 1.55 | 79.2 |
| `hybrid-graph-hash-h1+hop-bm25+adaptive` | 3.47 | 2.01 | 0.55 | 35.5 |

**Path selection does not make the package smaller.**
- After placing its paths, the path selector fills the rest of the line
  budget in rank order (`select_path`), so a depth-8 package still holds
  about 5 irrelevant lines out of 8.
- The complete path needs 1–3 lines. Minimum recovering depth is 1, 3 or 5
  for every path candidate.
- A compact package would need a stopping rule after the path is complete.
  The only stopping rule tested (adaptive) stops too early (H4).

## Exploratory: what drives path selection? (`evaluation/ablation-coverage.*`)

*Not preregistered.* The path order is:
1. query concepts covered (descending);
2. length (ascending);
3. summed score (descending).

Concept coverage is **lexical**: a query token, or its 4-character prefix,
appears in a line of the path.

The ablation re-ran five path candidates in-process on the 20 evaluation
worlds, changing only the path order:
- **`original`:** reproduces the report exactly (e.g. `graph-h2+hop+path`
  multi-hop @3 = .55, `adjacency-h2+hop+path` .68).
- **`no_coverage`:** length ascending first.
- **`longest_first`:** the longest connected path first, with no lexical
  term.

| Candidate | Variant | mh@3 | mh@5 | mh@8 | mh@16 | all@8 |
|---|---|---|---|---|---|---|
| `graph-h2+hop+path` | original | .55 | 1.00 | 1.00 | 1.00 | 1.000 |
| | no coverage | .00 | .00 | .00 | .01 | .719 |
| | longest first | .00 | .00 | .00 | .01 | .719 |
| `graph-h2+bm25+path` | original | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 |
| | no coverage | .00 | .00 | .15 | .61 | .823 |
| | longest first | .00 | .00 | .15 | .61 | .823 |
| `graph-h2+hash+path` | original | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 |
| | no coverage | .00 | .00 | .42 | .82 | .879 |
| | longest first | .07 | .29 | .57 | .82 | .910 |
| `adjacency-h2+bm25+path` | original | .97 | 1.00 | 1.00 | 1.00 | 1.000 |
| | no coverage | .00 | .00 | .12 | .56 | .817 |

**Without lexical concept coverage, path selection is worse than plain
top-k on the same pool.** For example, `graph-h2+hop+path` without coverage
scores 0.00 multi-hop @8, against 0.27 for `graph-h2+hop+top`.

**Mechanism** (checked on a single question):
- The connectivity constraint is "consecutive lines share an entity".
- Two lines of the query person's own document always satisfy it.
- Without coverage, the highest-scoring "paths" are therefore pairs of the
  person's own lines, and the budget fills with them (e.g. `chr-018.md`
  lines 4, 5, 6).
- Coverage makes the selector prefer a path that adds the lines containing
  the question's other words ("system", "controls"). On V3, those are the
  hop-2 and hop-3 lines.

**Interpretation.**
- The V3 path-selection result is **connectivity plus lexical coverage of
  the question template**, not connectivity alone.
- Connectivity still matters: lexical relevance alone (`+bm25+top`) reaches
  only .09 @8, because without the connectivity constraint the lines that
  match the question's words are not on the person's path.
- Neither component is sufficient alone on V3.
- Whether lexical coverage transfers to freely worded or realistic
  questions is untested. On V3 the template words recur verbatim in the
  supporting lines.

## What this does and does not show

- **The scope is V3.** On V3's template corpus, connected-path selection
  turns the graph's unlimited reach into complete evidence at 3–5 lines.
- **The mechanism may be template-dependent.**
  - The path order puts **lexical coverage of the query's words** first.
  - V3 questions are templates whose words ("controls", "lives",
    "system") recur in the supporting lines.
  - The exploratory ablation above shows that the effect **depends
    entirely on that term** in combination with connectivity.
  - Realistic prose (005D), and questions worded beyond V3's own
    paraphrase templates, are untested.
- **Ceiling effects.** The depth-8 primary metric is at its ceiling (1.00)
  for every path candidate. The informative depths are 1–5, where the
  ranker inside the path selector matters (bm25 > hop at depth 3).
- **Candidate selection.** Ties at the ceiling were broken by p50 latency
  differences under 0.6 ms (`selection.md`). Rule 1's `graph-h2+hop+path`
  is not the best path candidate at depth 3.
