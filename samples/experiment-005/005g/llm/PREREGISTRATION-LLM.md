# Experiment 005G.2: LLM-assisted acquisition (preregistration)

Written after the development pilot and **before** any held-out world of
this study was built. The frozen configuration is
`llm/frozen-heldout-local.json`; its sha256 is printed in
`llm/runs/heldout/freeze.txt`. A frozen run refuses to start or resume if
any of these changed:
- the sources;
- the extraction prompt;
- the pinned Qwen3 tokenizer;
- the local model file (sha256 of the GGUF).

## Question

005G.1 showed that the deterministic grammar extracts nothing from held-out
wording. It also showed that gold-quality acquired knowledge, read through
connected retrieval, gives more complete evidence than raw sentence
retrieval.

Can an LLM extractor close that extraction gap on wording it was never
tuned on? If it can, does the learned store improve evidence and answers
over the raw BM25 and BGE baselines? How large is the gap that remains to
the gold store?

## What was tuned, and on what (disclosure)

All tuning used development-family worlds only. No held-out-family text
was read, generated or scored before this freeze.

- **Extraction prompt.** Four versions:
  - **v1** is 005G.1's instruction. It names no predicate vocabulary.
  - **v2** gives the store ontology.
  - **v3 and v4** are error-driven revisions:
    - v3 used dev world 1;
    - v4 used dev worlds 2 and 3.

  The per-version scores are in `DEV-PILOT.md`. v4 is frozen.
- **Name grounding.** A parser check added with v3. A claim whose subject
  or object does not occur in the document is dropped.
- **Reader prompt.** Three variants were compared on dev world 1. The
  unchanged Chronicle `SYSTEM_PROMPT` and answer schema were kept, so there
  is no reader tuning.
- **Pilot worlds.** Seeds 1–3 were seen during tuning; seeds 4–5 were not.

## Design

- **Worlds.** `generate-benchmark --paired --publication matched` worlds,
  exactly as in 005G.1:
  - v4 delayed corpus, 55 documents;
  - 70 questions: 56 answerable and 14 unavailable;
  - held-out families;
  - **10 fresh worlds** drawn from OS entropy after the freeze.
- **Extractors.**
  - `deterministic`: the 005G.1 grammar, unchanged.
  - `local-llm`: Qwen4-35B-A3B Q4_K_M on llama.cpp, greedy decoding,
    thinking disabled, JSON-schema constrained, prompt v4.
  - `oracle`: gold annotations; evaluator only.
- **Reader.** The same local model, with Chronicle's `SYSTEM_PROMPT`, the
  `ANSWER_SCHEMA` and strict scoring (measurement v2).
- **Budget.** T = 256 pinned-Qwen3 tokens of exactly the lines the reader
  receives. T = 1024 is also recorded, for packages only (exploratory).
- **Arms** (10):
  - `none`;
  - `raw-bm25`;
  - `raw-bge`;
  - `oracle-evidence` (diagnostic);
  - `normalized-` and `connected-` for each of:
    - `deterministic`;
    - `local-llm`;
    - `oracle` (diagnostic).
- **Replay.** Every model call is cached by request hash; `--replay`
  re-runs a finished run from the cache only.

## Outcomes

**Extraction**, per extractor:
- precision;
- recall;
- recall on the grammar's own predicates;
- UNCERTAIN_AS_FACT;
- identity accuracy and false merges;
- provenance verified;
- unprovenanced, ungrounded and malformed counts;
- tokens and time.

**Packages**, over answerable questions:
- **complete.** The 005G.1 definition: a whole support group is
  delivered.
- **factual.** Each proof claim's claim-bearing sentence (the last span of
  a visible support group) is delivered.
- **interpretable.** Factual, and the package names every proof entity. If
  the question names that entity, the package must use the question's own
  form.

**Answers:**
- **accuracy** (primary): strict, over answerable questions;
- lenient accuracy, counting any accepted alias;
- abstention, over unavailable questions;
- overall.

## Confirmatory contrasts

All contrasts are on the 10 held-out worlds, using a 95% world-cluster
percentile bootstrap with 5,000 replicates and seed 20261207. A directional
hypothesis is supported only when its whole interval lies on the predicted
side. A two-sided contrast is only described. An inconclusive interval is
not evidence of equivalence.

| # | Name | Metric | Contrast | Prediction |
|---|---|---|---|---|
| H1 | extraction_recall | recall | local-llm − deterministic | > 0 |
| H2 | acquisition_factual | factual | connected-local-llm − raw-bm25 | > 0 |
| H3 | acquisition_interpretable | interpretable | connected-local-llm − raw-bm25 | > 0 |
| H4 | acquisition_answer | accuracy | connected-local-llm − raw-bm25 | > 0 |
| H5 | versus_dense_answer | accuracy | connected-local-llm − raw-bge | two-sided |
| H6 | connection_answer | accuracy | connected-local-llm − normalized-local-llm | > 0 |
| H7 | learned_vs_deterministic_answer | accuracy | connected-local-llm − connected-deterministic | > 0 |
| H8 | residual_gap_answer | accuracy | connected-local-llm − connected-oracle | two-sided |

Local-LLM extraction precision and UNCERTAIN_AS_FACT on held-out worlds
are reported with their intervals. They carry no threshold. They are the
safety conditions under which any recall gain should be read.

## Exploratory (declared now, not confirmatory)

- the T = 1024 package metrics;
- accuracy by evidence class (interpretable, factual only, not factual);
- per-category accuracy;
- abstention;
- costs:
  - extraction time and tokens per document;
  - reader time;
  - amortized cost per question;
- mutability: incremental re-acquisition cost and store equivalence (see
  `RESULTS-LLM.md`);
- extraction on the dev pilot's unseen seeds 4–5.

## Paid arms

Not part of this freeze. Paid frontier extraction and reading are
estimated in `COSTS-LLM.md` and run only after the owner authorizes them.
If authorized, they run under their own frozen configuration on **the same
held-out worlds** (`--worlds-of`), so every contrast stays matched.
