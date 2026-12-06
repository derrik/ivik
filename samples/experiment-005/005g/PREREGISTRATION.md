# Experiment 005G — preregistration

Written before the archived held-out run (`runs/heldout-256/`) was executed.
The frozen configuration is `frozen-heldout.json` (its sha256 is printed in
`runs/heldout-256/freeze.txt`). The extractor sources hash
(`extractor_sha256`, over `ivik/knowledge/*.py`) recorded in it is
`7e302822f2020ea4c3d1a5457fa9885f194dcd148189d0243c78f0808a4195b5`. A run
started from that file refuses to start if the extractor changed
(`error: frozen extractor changed`).

**Disclosure.** Before this document was written, the held-out machinery was
exercised once as a pilot (10 fresh worlds, same arms and budget), to check
that `--freeze`, `--config --fresh-worlds`, `--stop-after` and `--resume`
work end to end. That pilot is not archived and is not used for any
decision. Its seeds were fresh and are not reused (fresh worlds draw new
seeds from OS entropy every time). It did show the main held-out outcome
in advance: the deterministic extractor extracts nothing from held-out
wording. We say so here rather than present that outcome as a prediction.
The questions and estimand below are unchanged by it.

## Question

Does turning a corpus into a knowledge store **at ingestion time** make the
evidence for a question more *complete* and more *interpretable* than
retrieving raw sentences? How much of the gap comes from:
- extraction quality;
- identity resolution;
- graph connection?

## Units and data

- **World.** A paired Chronicle study,
  `generate-benchmark --paired --publication matched --families F --seed S`
  (size 5, mutations 4, 5 questions per category). Each world uses the v4
  delayed-publication corpus and the v4 questions and answers, scored
  against the gold `annotations-delayed`.
- **Question.** Answerable v4 questions: `available` and a non-empty
  `proof`. 56 per world at the defaults.
- **Independent unit.** The world. Questions are clustered within worlds.

## Arms (constraint C2), token budget T = 256

Arms are listed in this order:
- `raw-bm25`;
- `oracle-evidence`;
- `normalized-deterministic`;
- `normalized-deterministic-noid`;
- `normalized-oracle`;
- `connected-deterministic`;
- `connected-deterministic-noid`;
- `connected-oracle`.

What each arm delivers is defined in C2 and C3. The program implements them
in `ivik/runner/comprehension.py`.

## Outcomes

- **complete.** Each proof claim has a visible support group whose spans all
  lie inside delivered spans.
- **interpretable.** The package is complete, and its text names each proof
  subject and object, by gold name or alias, or the literal object.
- **Secondary measures:**
  - `multihop_complete`: complete over questions with hops ≥ 2;
  - `mean_tokens`;
  - extraction precision and recall, UNCERTAIN_AS_FACT and identity
    accuracy (E1–E3);
  - timing-based costs.

## Confirmatory contrasts (C4)

Contrasts are of *interpretable*, pooled over questions, with 95%
world-cluster percentile bootstrap intervals (seed 20261206, 5000
replicates).

| Contrast | Definition | Hypothesis |
|---|---|---|
| acquisition | normalized-deterministic − raw-bm25 | > 0 |
| extraction_gap | normalized-oracle − normalized-deterministic | > 0 |
| resolution | connected-deterministic − connected-deterministic-noid | > 0 |
| connection | connected-deterministic − normalized-deterministic | > 0 |
| interpretability | oracle-evidence interpretable − complete | < 0 |

A hypothesis is supported only when its whole interval lies on the
predicted side of zero. Everything else is reported as not supported. That
includes intervals that lie on the opposite side.

## Protocol

1. **Development.** Seeds 1–10, `--families dev` (`runs/dev-256/`). A
   budget sensitivity run at T = 64 (`runs/dev-64/`) is exploratory.
2. **Held-out.** The frozen configuration above, held-out families, 10
   fresh worlds from OS entropy (`runs/heldout-256/`). This is the
   confirmatory result.
3. **No changes after the freeze.** No code or configuration changes
   between the freeze and the held-out run. A change would invalidate the
   run and require a new freeze and new fresh worlds.

## Not measured here

- LLM answering accuracy. This study measures evidence packages only.
- Paid frontier extraction. It is estimated in `COSTS.md` and awaits
  separate authorization.
