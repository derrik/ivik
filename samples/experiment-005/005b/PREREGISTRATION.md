# Experiment 005B — knowledge lifecycle: preregistration

Committed with the harness (`scripts/lifecycle.py`, `scripts/summarize.py`)
before any evaluation world was drawn. Retrieval only: no frontier calls.

## Question

When documents are added, superseded and deleted one at a time, does each
retriever's incrementally maintained state reflect the corpus as it is now?
Does it keep history and unrelated knowledge, and at what update cost?

Earlier work tested this only once: `run-lifecycle` applies one event per
world, with a single add and a single delete. 005B scripts twelve steps per
world and scores evidence, not answer text.

## Harness

For each world and each retriever:
- **One worker.** One sandboxed worker (`CandidateProcess`, the same
  isolation as `run-retrieval`) ingests the base corpus once. Every later
  change goes through `add_document` / `remove_document`; the worker never
  re-ingests.
- **Measurement after every step.** All probes are searched at depth 16.
  The hop explorers are also searched at unlimited depth.
- **Rebuild comparison.** A second worker ingests the visible corpus from
  scratch, and its ranked lists are compared with the incremental worker's.

The script is the one documented at the top of `lifecycle.py`. It covers:
- base;
- A→B, then B→A for one character (repeated relationship change);
- deleting each relocation in reverse order (deletion vs supersession);
- the same relocation in two independent documents, then deleting each in
  turn (multiple supporting sources);
- an alias;
- a new entity;
- a same-year contradiction;
- deleting a settlement's own document (hub deletion).

Historical probes ask about the year before each change. Unrelated probes are
the world's benchmark questions whose supporting paths avoid every entity the
script touches.

**Truth is evidence truth.** `FactIndex` over the documents visible at the
step decides answerability and supporting lines. The harness checks, and
fails loudly, that the visible corpus states exactly the values the script
intends at every step.

The entities, years and documents are chosen from the world by a seeded
generator (`random.Random('005b-<seed>')`), so the script is identical for
every retriever.

## Fixed parameters

- **Worlds.** V3 template worlds: size 5, 4 mutations, per-category 5.
  **10 fresh worlds**, with seeds drawn from system entropy
  (`secrets.randbelow(2**31)`) after this commit and recorded in `seeds.txt`.
  Development seeds 1 and 2 were used only to build the harness.
- **Retrievers.** All 27, as in 005A.
- **Environment.** `IVIK_EMBED_DEVICE=cpu`, with the same model artifacts
  and versions as 005A.
- **K.** 8 and 16 for every retriever; unlimited for the hop explorers.

## Measurements and how they are reported

1. **Change responsiveness:** path recall@16 on *changed* probes (evidence
   truth differs from base), plus stale@16, the rate at which only
   superseded values are in the top 16.
2. **Preservation:** path recall@16 on unchanged scenario probes (including
   every historical probe), and the unrelated probes' path recall change and
   ranked-list identity against base.
3. **Integrity:** ghost lines (a deleted document, or text that differs from
   the visible line) and future-dated lines. Both are expected to be 0 for
   every retriever.
4. **Rebuild consistency:** the share of ranked lists identical to a fresh
   ingest of the same corpus.
5. **Scenario matrix:** path@16 (and @all) for each scenario probe at each
   step. It covers repetition, reactivation, the multiple-source behavior
   after one source is deleted, the alias, the new entity, and the hub
   deletion. It also records the contradiction's visibility: both
   conflicting lines in the top 8 / 16.
6. **Cost:** ingest, median add latency, median remove latency and median
   search latency (all wall time through the worker), rebuild ingest
   latency, and storage bytes at base and at the end.

Results are descriptive: pooled means with per-world values archived. No
hypothesis test is planned, because the probes are designed cases and not a
sample of a population of questions.

## Known limitations, stated in advance

- The scripted corpus is template prose in the forms the graph extractor and
  `FactIndex` both parse. Paraphrased updates are out of scope (005D).
- At K ≤ 16, multi-hop recall of the hop explorers is limited by
  hop-ordered truncation (005A audit). The unlimited-depth figures are
  therefore reported alongside.
- The graph's entity identity comes from document headings. Hub deletion is
  included to measure that dependency, not to test a repair.
- Latency is wall time through the worker's IPC, on a quiet machine. The
  run is sequential, and 005A has finished before it starts.
