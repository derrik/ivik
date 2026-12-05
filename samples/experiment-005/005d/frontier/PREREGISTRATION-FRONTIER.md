# 005D.F — frontier reader study (separate preregistration; NOT executed until authorized)

**Status:** prepared. The harness has run only on the mock provider. A paid
run needs explicit authorization from the operator.

**Question.** Does a frontier reader's factual accuracy on narrative
documents with natural questions (condition C) follow the retrieval
differences of the primary study? Specifically: does answer accuracy from
the frozen Pathfinder's T256 package collapse as its complete-path recall
does, and how close do neural or BM25 packages get to an oracle evidence path
and to the full corpus?

**Model and settings** (`scripts/frontier.py`):

| Setting | Value |
|---|---|
| Model | `claude-sonnet-4-6` (platform pricing checked 2026-12-05: $3 / $15 per MTok input / output) |
| Transport | ivik inference broker (`anthropic-messages`) |
| System prompt | the shared V3 system prompt |
| Answer format | JSON answer schema |
| Temperature | 0 |
| Max output tokens | 256 |
| Calls | one-shot, no tools |

**Worlds.** The first 10 evaluation worlds in `evaluation/seeds.txt` order.
The full-corpus arm runs only on the first 2, because of cost.

**Arms** (condition C, all 29 questions per world unless noted):
- `none`: closed book;
- `oracle@T256`: a minimum-cost complete evidence path. Answerable
  questions only. Diagnostic: perfect retrieval;
- `pkg:graph-h2+hash+path@T256`: the frozen primary Pathfinder;
- `pkg:hybrid-graph-hash-h2+bm25+top@T256`: the adapted configuration;
- `pkg:dense-bge-small@T256`;
- `pkg:sqlite-bm25@T256`;
- `pkg:dense-bge-small@T1024`;
- `pkg:graph-h2+hash+path@T1024`;
- `corpus`: the full permitted narrative corpus, first 2 worlds only.

Packages are the archived delivered selections from the frozen evaluation
measurement, serialized exactly as costed.

**Cost.** The ceiling is **$10.00 including preflight**:
- **Preflight:** 1 world, every package arm, no corpus. Estimated about
  $0.35, capped at $0.50.
- **Main run:** cap $9.00, enforced before every call with a worst-case
  reservation (`ivik.runner.frontier.Budget`). Estimated about $4.5 for the
  package arms plus about $3.6 for the corpus arm (2 worlds).
- **Order:** the corpus arm runs **last**, so a cap hit cuts it rather than
  the package arms.

**Metrics.**
- Factual accuracy on answerable questions;
- abstention accuracy on unavailable questions;
- overall correctness, scored by `ivik.evaluation.strict.score_answer`
  (exact canonical name);
- input tokens and cost per question;
- 95% world-paired bootstrap intervals (seed 20261202) for these contrasts:
  - `pkg:dense-bge-small@T256` − `pkg:graph-h2+hash+path@T256`;
  - `pkg:dense-bge-small@T256` − `oracle@T256`;
  - `pkg:graph-h2+hash+path@T256` − `none`;
  - T1024 − T256 for each candidate that has both.

**Not claimed.** With 10 worlds and one model this is a bounded check, not a
model comparison. LLM-rendered prose is not used.
