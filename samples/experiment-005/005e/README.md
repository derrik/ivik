# Experiment 005E (Pathfinder): executive summary

**Question.** Can local evidence composition turn the graph's
unlimited-depth reach into complete, compact evidence packages under fixed
budgets?

**The candidates** are pathfinders: `<pool>+<ranker>+<selector>`, built in
`dcb5f527` (Anvil) and corrected by the pre-freeze audit (`5885942b`).
- **Pool:** what local exploration finds.
- **Ranker:** how pool lines are scored.
- **Selector:** how the package is built.

**Sources.** Every number below is a measurement archived in this
directory. Acceptance tests are not used as measurements. Intervals are 95%
world-cluster bootstraps, paired by world, with no multiplicity
correction. An interval excluding zero is called a difference; otherwise
"no difference detected".

| Part | What | Status | Report |
|---|---|---|---|
| Audit | Pre-freeze audit (11 findings, 4 code fixes, token oracle) | committed `5885942b` | `audit/AUDIT.md` |
| Preregistration | Development sweep (87 candidates), selection, frozen configurations | committed `62948c1a` before any evaluation world | `PREREGISTRATION.md`, `005e1/selection.md` |
| 005E.1 | Evidence composition: 22 candidates, 20 fresh worlds, 580 questions | **done** | `005e1/REPORT.md` |
| 005E.2 | Scaling: 6 representatives, 20 fresh worlds at each of sizes 5/10/20, plus stress at 50/100 (5 worlds each) | **done** | `005e2/REPORT.md` |
| 005E.3 | Lifecycle: 11 retrievers, 10 fresh worlds, plus single-event and fixture checks | **done** | `005e3/REPORT.md` |
| 005E.4 | Frontier (paid): Sonnet 4.6, 7 arms, 7 matched worlds, $7.09 in total | **done** (after credit was restored) | `005e4/REPORT.md` |

The scope is the V3 synthetic benchmark (template corpus) throughout.
Realistic prose (005D) is not covered.

## Hypotheses

Results at the primary outcome, multi-hop complete-path recall at depth 8,
005E.1:

| | Hypothesis | Result |
|---|---|---|
| **H1** | Relevance ranking of the same pool beats hop order | **Contradicted.** bm25+top − hop+top = −.18 [−.26, −.10] (.09 against .27). BM25 prefers lines that repeat the question's names over the hop-2 line. |
| **H2** | Connected-path selection beats individual ranking | **Supported, very large.** bm25+path − bm25+top = +.91 [+.84, +.97]. Every graph/adjacency path selector reaches 1.00 from depth 5. |
| **H3** | Diversity (MMR) beats relevance | **Supported, modest.** +.12 [+.07, +.18] @8 and +.52 @16. No difference at depths 3 and 5. Far weaker than path selection. |
| **H4** | Adaptive budgets keep accuracy with fewer lines | **Not supported.** Adaptive − fixed: multi-hop −.06 [−.10, −.02], overall −.062. It uses 3.5 lines but stops before the second hop. In the lifecycle it also loses knowledge (changed probes .51, historical .77). |
| **H5** | The connectivity advantage grows with corpus size | **Supported for path selection against MiniLM**: +.10 [+.02, +.18] @8 and +.26 [+.14, +.39] @16, from size 5 to 20. **Not detected** for hop-ordered `graph-h2` against MiniLM (+.10 [−.07, +.27]). The growth comes from MiniLM falling (@16: .49 → .23; .08 at size 100). |
| **H6** | Source-independent identity keeps paths after hub deletion | **Partly supported.** Faction path @16 after deletion: `graph-id` 1.00 against `graph` .41, same ranker and selector. System path: 0 for both at h2, because deletion pushes the remaining path to 3 hops. Exploratory h3: graph-id .65, graph .35. |
| **H7** | Deterministic, non-neural path selection beats neural similarity | **Supported.** Rule 1 (`graph-h2+hop+path`) − MiniLM = +.70 [+.59, +.81] (1.00 against .30). The margin over bge-small is +.70. A MiniLM ranker inside the path selector adds nothing at depth 8. |

## The ten questions

1. **How much unlimited-depth recall survives composition?** All of it from
   depth 5, for every graph/adjacency path selector. Overall recall is
   1.000 at depth 8, the line and token oracle gaps at depth 8 are 0, and
   it holds at every size up to 100 systems. Hop order reaches the same
   ceiling only at depth 32.
2. **Paths or individual ranking?** Paths, by +.91. **But** the
   exploratory ablation shows the mechanism is connectivity **plus lexical
   coverage of the question's words**:
   - Removing the coverage term from the path order drops multi-hop
     recall @8 from 1.00 to 0.00–0.57, below plain top-k.
   - The connectivity constraint alone ("consecutive lines share an
     entity") is satisfied by the person's own lines.
   - Lexical relevance without connectivity (bm25+top) reaches only .09.
   - On V3 the template words recur verbatim in the supporting lines.
   Transfer to freely worded questions is untested.
3. **Does diversity recover facts?** Partly. MMR recovers the hop-2 line
   once the budget is large (.99 @16), not at small budgets.
4. **Adjacency or typed graph under equal selection?** No difference at
   depth 8 (both 1.00):
   - Adjacency is higher at depth 3 with the hop ranker (+.13).
   - The typed graph's advantage is cost: a 38-line pool against 57,
     selection 0.91 ms against 1.21 ms, and the expansion cap hit on 11
     questions against 66–69.
   - At size 100, `adjacency-h2` queries take 2.3× as long as `graph-h2`
     (512 ms against 219 ms).
5. **Connectivity against corpus size?** Quality: see H5. Path selection
   holds its ceiling from 5 to 100 systems while similarity falls.
   Computation runs the other way:
   - Pathfinder exploration grows about quadratically: 1.4 ms at size 5,
     12.3 ms at 20, 66 ms at 50 and 248 ms at 100.
   - The graph is rebuilt from parse caches at every query.
   - Selection stays flat (pool about 35 lines; 0.9 → 5.2 ms).
   - MiniLM grows about linearly (4.0 → 33.8 ms).
6. **Hub deletion?** See H6. Identity solves it while the remaining
   assertions are within the hop limit, and not otherwise.
7. **Distance to the oracle?**
   - Path selectors: gap 0 at depth ≥ 5.
   - Hop order: .158 @8. bm25+top: .204 @8.
   - Every failure at k ≥ 3 in the graph pools is a **selection** failure.
     There were no discovery failures. The one-hop hybrid pool has 16
     traversal failures.
   - Token oracle: bm25+path is at its ceiling from 32 words; hop+path
     .885 / 1.000 at 32 words.
8. **Full-corpus accuracy at lower token cost?** **Yes, for factual
   answers on V3** (005E.4, Sonnet 4.6, 7 worlds):
   - `graph-h2+hash+path` answers 168/168 answerable questions, like the
     full corpus, and 35/35 multi-hop questions.
   - It uses 545 against 4,681 input tokens per question: **8.6× fewer
     tokens, 7.5× lower cost, 25% lower median latency**.
   - Rule 1 (`+hop+path`) scores .958 under the strict scorer. All 7 misses
     are answers like "Foukou on the planet Krosheth" for "Foukou", with
     complete evidence.
   - Hop-ordered `graph-h2` answers 16/35 multi-hop questions and MiniLM
     12/35.
   - On overall correctness including abstention, neither path arm shows a
     difference from the corpus (−.025 [−.049, .000]; −.030 [−.064,
     .000]). `hash+path` beats `graph-h2` by +.034 [+.010, +.054].
   - The packages are still not compact: about 78 words, about 5 of 8
     lines irrelevant.
9. **Abstention?** **Complete-path packages lower it.**
   - `hash+path` abstains correctly on 19 of 35 unanswerable questions,
     against 32 for `graph-h2` (−.37 [−.49, −.26]) and 24 for the corpus.
   - Every extra error is the false-premise template "Who leads the
     settlement X?" (settlements have no leaders):

     | Arm | Correct abstentions (of 16) |
     |---|---|
     | `hash+path` | 0 |
     | `hop+path` | 6 |
     | corpus | 6 |
     | `graph-h2` | 13 |

   - The path package assembles settlement → controlling faction → leader,
     and the reader answers with the faction's leader.
   - Retrieval side: no candidate returns an empty package for an
     unanswerable question, and the adaptive selector (not admitted to
     005E.4) stops early on every kind of question. **No retrieval-side
     signal separates unanswerable questions.** Hop-ordered packages
     "abstain" only because they lack the leader line.
10. **Simplest architecture on the accuracy–cost–latency frontier?** On
    V3 at sizes 5–20, `graph-h2+bm25+path` (or `+hash+path`):
    - standard library only, deterministic, no stored index;
    - about 25 MiB peak RSS, against about 500 MiB for any neural
      candidate;
    - multi-hop 1.00 from depth 3;
    - about 2.4–2.8 ms for one depth-8 package at size 5.
    In 005E.4, `graph-h2+hash+path` is the only arm on both the
    factual-accuracy/cost and the accuracy/latency fronts. The full corpus
    is dominated on factual accuracy, but remains the most accurate on
    overall correctness including abstention (.946 against .921, no
    difference detected), at 7.5× the cost.
    The best accuracy–latency trade-off is not what rule 1 selected,
    because rule 1 broke a ceiling tie by sub-millisecond latency. Above
    about 20 systems, the per-query graph rebuild makes it slower than
    MiniLM, and at 100 systems about 7–9× slower.

## Implications for the architecture

1. **Evidence composition should be path selection over a typed-graph
   pool**, not relevance re-ranking. Re-ranking the same pool by BM25 made
   things worse (H1). Diversity helps only at large budgets (H3).
2. **The path order's lexical concept coverage is load-bearing.** Before
   the result is generalized, test it on non-template questions:
   - 005D realism;
   - paraphrase stress;
   - a non-lexical coverage signal (e.g. matching the question's relation
     type to edge predicates).
3. **Add a stop-when-complete rule.**
   - Packages still carry about 5 irrelevant lines out of 8.
   - The tested adaptive rule stops too early. A rule that stops once a
     connected path covers every query concept is the obvious next
     candidate.
   - It must not abstain on unanswerable questions by accident.
4. **Materialize the graph incrementally.**
   - Per-query rebuild dominates the cost and grows about quadratically.
   - Incremental updates are already exact (005E.3: rebuild equality
     3,960/3,960 for every retriever).
   - A persistent graph index is the main computational lever. It was not
     built or measured here.
5. **Use source-independent identity**, and set the hop limit with
   deletion in mind. Identity costs about nothing on V3 (identical results)
   and fixes faction paths after hub deletion. System paths need a third
   hop, which enlarges the pool.
6. **Keep neural models out of the retrieval path for this benchmark.**
   - They add about 0.5 GB and ingest time.
   - They lose multi-hop recall as the corpus grows.
   - Inside the path selector, they add nothing at depth 8.
7. **Reader correctness follows retrieval recall; abstention does not.**
   - Complete paths give full-corpus factual accuracy at about one ninth
     of the tokens (005E.4).
   - The same completeness assembles plausible chains for false-premise
     questions.
   - Answerability needs its own mechanism. Candidates are a premise check
     against the graph's schema (settlements have no `leader` edge) or a
     reader instruction tested for it. A retrieval package cannot signal
     it alone.

## Deviations, incomplete parts and blockers

- **005E.4 ran a day late.**
  - The first paid preflight (2026-12-04) found the API account's credit
    exhausted: HTTP 400, `invalid_request_error: Your credit balance is too
    low`.
  - After the owner restored credit, a second preflight ran on development
    seed 1 ($0.476145). Its five non-corpus one-shot arms ran from flags
    equal to the frozen settings rather than from the configuration file.
  - The preflight was committed (`a2a3663f`) before the seven worlds were
    drawn.
  - Total spend **$7.089858** of $10.
  - The runs record code revision `a2a3663f`. `ivik/` is unchanged since
    the freeze, and the source hashes match the frozen configurations.
  - A cosmetic log label in `execute.py` ("experiment-005c") was corrected
    before execution.
- **Change after the paid preflight.** `ivik/llm/http_provider.py` now
  records the provider's error type and message, which is how the blocker
  was diagnosed. All configurations were frozen after this change
  (`62948c1a`).
- **Selection tie-break.** At the 1.000 ceiling, rules 1 and 2 were decided
  by p50 latency differences under 0.6 ms (`005e1/selection.md`). Rule 3
  (adaptive) did not meet the admission rule and was not admitted to
  005E.4.
- **Audit fixes before the freeze** (`audit/AUDIT.md`):
  - restatement dedup;
  - future-dated pool lines;
  - adaptive rejection accounting;
  - the token-budget oracle;
  - the year-3/year-2 documentation correction.
  - V3 outputs were identical before and after (1,015/1,015 ranked lists).
- **Token budgets.** Controls and pathfinders apply budgets differently
  (prefix against skip-and-continue). Token comparisons between them are
  descriptive only.
- **Machine.** Runs shared Weaver with the owner's llama-server
  (GPU-resident, about 2 CPU cores). All embedding ran on the CPU. The
  expensive local studies ran sequentially, with no other study in flight
  (`local-studies.log`, `followups.log`).
- **Drivers.** `scripts/run-local-studies.sh` and `scripts/run-followups.sh`
  ran from the working tree after `62948c1a` and are committed with the
  results. They contain no configuration; the frozen configurations come
  from `62948c1a`.
- **005E.4 scorer strictness.** Results use the strict scorer of the
  scoring contract. The post-hoc lenient (prefix) diagnostic is reported
  separately and is not used for any decision.
- **Not preregistered and labelled exploratory:**
  - the coverage ablation (`005e1/evaluation/ablation-coverage.*`);
  - the h3 lifecycle (`005e3/exploratory-h3/`);
  - the `hub-deleted` fixture;
  - redundancy and minimum-depth measures.
- **Single-event classification.** `run-lifecycle`'s CLASSIFY verdicts
  score answers by exact match and are uninformative for retrieval
  candidates (all "fail"). Path recall from the same files is reported
  instead.
- **Not covered:**
  - relationship density independent of size (the generator has no
    control for it);
  - realistic prose;
  - a materialized graph index.
- **Sample variability.** `graph-h2` multi-hop @8 at size 5 was .27 in
  005E.1 and .44 in 005E.2 (different worlds). Compare within-study paired
  differences, not absolute levels across studies.

## Layout

```
audit/            pre-freeze audit, probes, V3 output identity
PREREGISTRATION.md
005e1/            config.json, contrasts.json, development/, selection.md, evaluation/, resources.json, REPORT.md
005e2/            config-size*.json, stress-size*.json, size*/, stress-size*/, analysis.*, resources-size*.json, REPORT.md
005e3/            seeds.txt, retrievers.txt, evaluation/, single-event*, fixtures/, exploratory-h3/, REPORT.md
005e4/            frozen configurations, budget.json, preflight/, scripts/, OPERATOR.md
scripts/          analyze_retrieval.py, analyze_scaling.py, resources.py, manifest.py, run drivers
MANIFEST.sha256   sha256 of every archived file (.gz: compressed and decompressed)
```

Large `report.json` files are stored as `report.json.gz`. The manifest
records both hashes. The analysis scripts read `.gz` directly.
