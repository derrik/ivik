# Experiment 004B — frontier tournament: preregistration

Committed before any live evaluation call. The only live call before it is
the credential preflight (`preflight.json`, $0.000285).

## Question

With the same frontier reader and answer contract as Experiment 003, does
better retrieval (ranked lexical, dense, hybrid) improve end-to-end factual
accuracy over exact-phrase retrieval, close the gap to full-corpus inference,
and change what iterative search buys? Does an accurate description of
exact-phrase search semantics alone explain iterative gains?

## Arms (9), in three frozen configurations

| Config (`config-*.json`) | Mode | Candidates | Search description | Cap / run |
|---|---|---|---|---|
| `one-shot` | one-shot | llm-sqlite-fts, llm-corpus, llm-sqlite-bm25, llm-dense-hash, llm-dense-minilm, llm-hybrid-minilm | — | $1.50 |
| `iter-literal` | iterative (≤3 searches) | llm-sqlite-fts | literal | $0.50 |
| `iter-accurate` | iterative (≤3 searches) | llm-sqlite-fts, llm-sqlite-bm25, llm-dense-minilm | accurate | $1.20 |

Shared, identical to Experiment 003: `claude-sonnet-4-6` via
`anthropic-messages`, temperature 0, 256 max output tokens per call, 60 s
timeout, 200,000 max context chars, 3 max searches, V3 benchmark, size 5,
mutations 4, per-category 5, 1 trial, $3 / $15 per MTok, the same system
prompt (byte-identical). Retrieval depth 8 for the ranked retrievers
(one-shot top-8; at most 8 lines per iterative search). Exact-phrase search
is unaffected by depth, so `llm-sqlite-fts` one-shot and iterative-literal
reproduce Experiment 003's arms A and B exactly. Configurations differ only
in mode, candidates, search description and cost cap.

Retriever choice follows the 004A neural extension (`../neural/REPORT.md`):
one representative per architecture at depth 8 — bm25, dense-hash
(stdlib dense), dense-minilm (neural; statistically tied with bge-small at
depth 8, cheaper, better at rank 1) and hybrid-minilm. Iterative arms use
the two strongest non-hybrid architectures plus the exact-phrase control.

Inference for dense-minilm: CPU fp32, `IVIK_EMBED_DEVICE=cpu`, torch
2.15.0+cpu, model revision `1110a243…` (`../neural/environment.json`). The
frontier freeze does not lock model files; the driver records the model
manifest hash before and after execution.

## Worlds, pairing, order

Five seeds drawn from system entropy after freezing (`seeds.json`), each
world built and validated offline with hashes recorded. Every configuration
runs every world with `--config <c> --seed <s> --live`, so all nine arms see
byte-identical worlds, questions and answer keys (145 records per arm,
1,305 in total). The order of the three configurations within each world was
shuffled with `random.Random(order_seed)`, `order_seed` recorded. Explicit
seeds mark runs `role=development`: this is a preregistered paired study on
development-role data, as in Experiment 003.

## Budget

Estimate from measured Experiments 002/003 per-question costs: exact-phrase
one-shot $0.16, full corpus $2.02, four ranked one-shot ≈ $1.0, three
iterative arms ≈ $0.6 each → ≈ $5.0–6.5 in total. Ceiling $10 including the
preflight; caps per world sum to $3.20, and the driver refuses any run whose
cap would push realized spend past $10. No retries; failures count as
incorrect.

## Hypotheses (not acceptance criteria)

- **H1** Ranked one-shot retrieval (bm25, dense, hybrid) beats exact-phrase
  one-shot on factual accuracy, mainly through direct and paraphrase
  questions.
- **H2** dense-minilm one-shot ≥ bm25 one-shot on complete-path recall and
  factual accuracy.
- **H3** Full-corpus inference stays the most accurate arm; better retrieval
  narrows but does not close the gap.
- **H4** Telling the model exact-phrase semantics (iter-accurate fts vs
  iter-literal fts) improves exact-phrase iterative accuracy, especially on
  multihop.
- **H5** Iterative search over ranked retrievers improves multihop over their
  one-shot form.
- **H6** Complete evidence paths continue to predict correctness.

## Analysis plan

Unit of pairing: (world, question_id). Primary metric: factual answer
accuracy (answerable questions); also abstention accuracy, overall
correctness, evidence recall/precision, complete-path recall, outcomes
(malformed, tool_limit, …), latency (retrieval, model, end-to-end), tokens,
calls, searches, cost. Planned paired contrasts (exact McNemar on
discordant pairs, plus world-cluster bootstrap 95% intervals with the
laboratory's `interval`, 5,000 replicates, seed 20261202; five worlds, so
intervals are coarse):

1. fts iter-accurate vs fts iter-literal (H4)
2. fts iter-literal vs fts one-shot (replicates Experiment 003)
3. each ranked one-shot vs fts one-shot (H1)
4. dense-minilm vs bm25, dense-minilm vs dense-hash, hybrid-minilm vs
   dense-minilm, all one-shot (H2)
5. best one-shot retrieval arm vs full corpus (H3)
6. bm25 and dense-minilm: iterative vs one-shot (H5); vs fts iter-accurate
7. path completeness × correctness per arm (H6)

Accuracy–cost and accuracy–latency Pareto fronts are reported over all
nine arms. Malformed answers remain failures; a separate diagnostic counts
malformed responses whose trailing JSON object would have been correct,
without changing any primary score.
