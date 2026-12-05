# 005D.S — bounded scaling check (staged follow-up, Priority 4)

**Status.** This plan was written before any scaling world was generated. It
runs after the primary evaluation finishes, so it does not compete with that
evaluation for CPU (latency is a secondary metric there).

**Question.** Do the primary contrasts at T256 hold as the world grows?
- the frozen Pathfinder collapsing on narrative documents;
- the neural and BM25 retention.

**Worlds.** Held-out families, `--publication matched`, mutations 4,
`per_category` 5 (the primary evaluation's settings, except size):
- **5 worlds at size 10** and **5 at size 20**;
- seeds `int(sha256("ivik-005d-scaling|<size>|<i>"), 16) % 2**31`, for
  i = 1–5.

**Candidates.**
- `sqlite-bm25`, `dense-minilm`, `dense-bge-small`;
- `graph-h2+hash+path`, `graph-h2+bm25+path`;
- `hybrid-graph-hash-h2+bm25+top` (adapted);
- `graph-id-h2+hop+top`.

**Measurement and analysis.** Identical to the primary study:
- `measure.py` with the same budgets and tokenizer, plus the `--oracle`
  projections;
- `analyze.py` and `tables.py`.

**Reporting.** Descriptive, with world-bootstrap intervals over the 5 worlds
per size. It is labelled a bounded follow-up and not part of the
preregistered primary estimands.

**Amendment (2026-12-05, before any scaling world was generated).** The
first version said mutations 6. The primary evaluation used size 5 with
mutations 4 (`study.json`), so mutations 6 would have confounded world size
with mutation count. Changed to 4. Size 5 is the primary evaluation itself and
serves as the reference point.

**Out of scope here.**
- **Narrative lifecycle:** V4 lifecycle support does not exist. Implementing
  it would mean new renderer and runner code beyond this study's scope, so it
  is deferred and documented as such.
