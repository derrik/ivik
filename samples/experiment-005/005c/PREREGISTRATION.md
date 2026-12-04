# Experiment 005C — frontier exploration tournament: preregistration

Committed with both frozen configurations before any evaluation world was
drawn and before any live evaluation call. The only live calls before it are
the four development runs of the response-format investigation
(`format-investigation/`, $0.460785). They confirmed the credential, model
and broker, so no separate preflight is made.

## Question

The 005A explorers are the strongest local exploration candidates. With the
same frontier reader and answer contract as Experiments 003/004B, do they
improve end-to-end correctness, abstention or multi-hop accuracy over the
004 controls, and at what latency and cost?

## Arms (9), in two frozen configurations

| Config | Mode | Arms | Cap / run |
|---|---|---|---|
| `config-one-shot.json` | one-shot, top-8 | llm-corpus, llm-dense-minilm, llm-dense-hash, llm-gated-hash, llm-explore-hash-h1, llm-adjacency-h2, llm-graph-h2, llm-hybrid-graph-hash-h1 | $1.50 |
| `config-iterative.json` | iterative (≤3 searches), accurate description | llm-sqlite-fts | $0.60 |

**Controls (required by the 005 objective):**
- full corpus;
- one-shot MiniLM;
- one-shot dense-hash;
- iterative exact-phrase FTS with the accurate search description.

**Explorer arms** follow the selection rule fixed in `../005a/PLAN.md`: per
family, the variant with the highest overall complete-path recall at K = 8
on the 20-world 005A evaluation, ties going to the fewest hops.

| Family | Selected arm | Path recall@8 | Notes |
|---|---|---|---|
| exploration | explore-hash-h1 | .819 | h1–h4 identical |
| adjacency | adjacency-h2 | .835 | h2–h4 identical |
| typed graph | graph-h2 | .844 | h2–h4 identical |
| hybrid graph | hybrid-graph-hash-h1 | .810 | h1–h4 identical |
| gated | gated-hash | | the only gated variant |

**Shared settings, identical to 004B:**
- `claude-sonnet-4-6` via `anthropic-messages`;
- temperature 0, 256 max output tokens, 60 s timeout, 200,000 max context
  characters, 3 max searches;
- V3 benchmark: size 5, mutations 4, per-category 5, 1 trial;
- $3 / $15 per MTok, and the byte-identical system prompt;
- retrieval depth 8 (explorers return hop-ordered top 8).

The one deliberate difference from 004B is **`response_format: json-schema`**
in both configurations. The answer contract is sent as a provider output
schema, so free-format reasoning prose can no longer make an answer
malformed (`format-investigation/README.md`).

**Scoring:**
- the strict parser, scorer and metrics are unchanged;
- a schema-conforming abstention with a non-null value is still malformed;
- 004B's archived scores are not re-scored. Comparisons with 004B are
  descriptive only, because the worlds and format differ.

**Inference:** CPU fp32 (`IVIK_EMBED_DEVICE=cpu`), with the same MiniLM
artifact as 004B (manifest hashed before and after execution).

## Worlds, pairing, order

- **7 worlds.** Seeds are drawn from system entropy after this commit
  (`scripts/draw_seeds.py`, `seeds.json`). Each world is built and validated
  offline, and its hashes are recorded.
- **Matching.** Both configurations run every world with
  `--config <c> --seed <s> --live`, so all nine arms see byte-identical
  worlds, questions and answer keys: 29 questions per world, 203 per arm,
  1,827 records.
- **Order.** Configuration order within each world is shuffled with a
  recorded `order_seed`.
- **Role label.** As in 004B, explicit seeds label the runs
  `role=development`. The seeds are nonetheless fresh, and no 005C seed was
  seen during development.

## Budget

Estimate, from the development probe's measured cost per question with the
schema:

| Arm(s) | Per world |
|---|---|
| full corpus | ≈ $0.43 |
| each top-8 one-shot arm | ≈ $0.05 |
| iterative FTS | ≈ $0.22 |
| **total** | **≈ $1.00** |

That gives ≈ $7.0 for seven worlds, plus $0.46 already spent: **≈ $7.5 of
the $10 ceiling**.
- The driver (`scripts/execute.py`) starts from the spend recorded in
  `budget.json`.
- It refuses any run whose cap would push realized spend past $10. A refused
  run is reported as skipped, and the world is then incomplete.
- No retries; failures count as incorrect.

## Hypotheses (not acceptance criteria)

- **H1** No explorer arm beats one-shot MiniLM on overall correctness. 005A
  measured MiniLM's path recall@8 at or above every explorer.
- **H2** End-to-end, typed graph traversal (graph-h2) and untyped adjacency
  (adjacency-h2) do not differ detectably. 005A found +.04 multi-hop path
  recall@8 for graph.
- **H3** gated-hash trades factual accuracy (path recall@8 .67 vs .85) for no
  abstention gain. Its gate never judges unanswerable questions absent in
  005A, and the reader's abstention is unaffected.
- **H4** The full corpus remains the most accurate arm.
- **H5** On multi-hop questions, iterative FTS (accurate) is compared with
  the best one-shot explorer.
- **H6** Complete evidence paths continue to predict correctness.

## Analysis plan

The analysis script is `scripts/analyze.py`, adapted from 004B's. The unit of
pairing is (world, question_id).
- **Primary metric:** overall correctness, where answerable questions are
  scored by the strict scorer and unanswerable ones by correct abstention.
- **Also reported:**
  - factual accuracy;
  - abstention accuracy;
  - multi-hop accuracy;
  - complete-path recall;
  - outcomes (malformed, tool_limit, …);
  - latency (retrieval, model, end-to-end);
  - tokens, calls, searches and cost.

Each planned contrast reports exact McNemar tests on discordant pairs for the
overall, answerable, unanswerable and multi-hop subsets. It also reports
world-cluster bootstrap 95% intervals for overall, factual, abstention and
multi-hop accuracy and for path recall. The bootstrap uses the laboratory's
`interval` (5,000 replicates, seed 20261202). Seven worlds give coarse
intervals, and no multiplicity correction is applied: contrasts are
reported, not used to declare winners.

1. Each explorer arm vs dense-minilm (H1).
2. Each explorer arm vs dense-hash: the same hashing embedding underlies
   explore-hash, hybrid-graph and gated (H1, H3).
3. graph-h2 vs adjacency-h2 (H2).
4. hybrid-graph-hash-h1 vs graph-h2: semantic entry points.
5. corpus vs dense-minilm, and corpus vs graph-h2 (H4).
6. iterative FTS vs graph-h2, and iterative FTS vs dense-minilm (H5).
7. dense-minilm vs dense-hash: a replication of 004B contrast 4.

Accuracy–cost and accuracy–latency fronts are reported over all nine arms.
Verification is the same as 004B's:
- offline replay of every run;
- identical worlds across arms;
- frozen configuration and source hashes;
- broker isolation;
- recomputed metrics equal to those recorded;
- a credential scan of the logs.
