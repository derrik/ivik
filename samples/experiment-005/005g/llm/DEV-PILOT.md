# 005G.2 development pilot (dev families only)

Everything on this page is **development evidence**:
- Seeds 1–3 were used to revise the extraction prompt.
- Seeds 4–5 were not.
- Confirmatory results come only from the frozen held-out run
  (`RESULTS-LLM.md`).

Each world has 55 documents and 70 questions: 56 answerable and 14
unavailable. World 2 has 69 questions.

## Prompt development (bounded: one predicate-vocabulary version plus two revisions)

Extraction is scored against gold with `validate-benchmark --knowledge`
logic. P is precision and R is recall. UAF counts hedged, disputed, denied
or quoted gold units that were stored as asserted facts.

| Prompt | World | P | R | UAF | False merges | What changed |
|---|---|---|---|---|---|---|
| v2 | 1 | 0.858 | 0.872 | 0 | 2 | First schema-guided version. |
| v3 | 1 | 0.990 | 0.960 | 0 | 0 | Rules for direction, aliases, document remarks, modality and changes; name-grounding check. |
| v3 | 2 | 0.986 | 0.944 | **2** | 0 | Not used for tuning v3. |
| v3 | 3 | 0.958 | 0.929 | 0 | 1 | Not used for tuning v3. |
| **v4** (frozen) | 1 | 0.993 | 0.960 | 0 | 0 | Rules for quotation, dispute and mention-only sentences. |
| v4 | 2 | 0.997 | 0.957 | 0 | 0 | |
| v4 | 3 | 0.993 | 0.946 | 0 | 0 | |
| v4 | 4 (unseen) | 0.979 | 0.963 | 0 | 0 | |
| v4 | 5 (unseen) | 0.990 | 0.973 | 0 | 0 | |

The v2 errors were mostly structural:
- Filler such as "The name X is written in a different hand" was read as
  an alias. One such alias merged two characters and corrupted every claim
  about them.
- Changes of control were marked "denied".
- Some names were copied wrongly ("Graithein" for "Greithein").

v3 fixed most of these. It also showed two safety errors on world 2:
quoted claims (`"X lives in Y," wrote Z`) were stored as asserted facts.
v4 targeted those errors. In the five pilot worlds it had no
hedged-as-fact errors and no false merges.

The deterministic grammar on the same five worlds scores P = 0.982 and
R = 0.524.

## Reader calibration (dev world 1; nothing adopted)

The question was whether the local reader needs a prompt change. In a
one-line toy example it abstained when the only evidence was dated before
the question's year. Three variants were compared over 70 questions, for
two arms:

| Variant | raw-bm25 factual / abstention | connected-oracle factual / abstention | Output tokens per call |
|---|---|---|---|
| A: Chronicle `SYSTEM_PROMPT`, unchanged | 0.411 / 0.429 | 0.804 / 0.786 | 12.5 |
| B: A plus "a statement remains true in later years unless a later document changes it" | 0.429 / 0.429 | 0.821 / 0.786 | 12.8 |
| C: B plus a free-text reasoning field | 0.500 / 0.214 | 0.821 / 0.500 | 60–74 |

A was kept:
- B's gain is small: one question in 56 on each arm.
- C trades correct abstention for answers and costs about 5× more output.
- Keeping A keeps the reader identical to Chronicle's.

## Pilot run (`runs/dev-pilot/`, run ga-0001, seeds 1–5, T = 256, local reader)

| Arm | Complete | Factual | Interpretable | Multi-hop factual | Accuracy | Lenient | Abstention | Overall |
|---|---|---|---|---|---|---|---|---|
| none | 0 | 0 | 0 | 0 | 0.000 | 0.000 | 1.000 | 0.198 |
| raw-bm25 | 0.650 | 0.650 | 0.650 | 0.211 | 0.486 | 0.511 | 0.609 | 0.510 |
| raw-bge | 0.700 | 0.704 | 0.704 | 0.337 | 0.568 | 0.600 | 0.623 | 0.579 |
| oracle-evidence | 1.000 | 1.000 | 0.968 | 1.000 | 0.643 | 0.675 | 1.000 | 0.713 |
| normalized-deterministic | 0.479 | 0.479 | 0.479 | 0.032 | 0.479 | 0.493 | 0.884 | 0.559 |
| connected-deterministic | 0.550 | 0.550 | 0.550 | 0.242 | 0.543 | 0.557 | 0.855 | 0.605 |
| normalized-local-llm | 0.589 | 0.625 | 0.625 | 0.105 | 0.629 | 0.632 | 0.812 | 0.665 |
| **connected-local-llm** | 0.707 | 0.750 | 0.750 | 0.453 | **0.736** | 0.739 | 0.797 | **0.748** |
| normalized-oracle | 0.611 | 0.611 | 0.611 | 0.095 | 0.632 | 0.636 | 0.783 | 0.662 |
| connected-oracle | 0.746 | 0.746 | 0.746 | 0.474 | 0.750 | 0.754 | 0.768 | 0.754 |

The contrasts below are development estimates (5 worlds, 95%
world-cluster intervals). The pilot ran the preregistered contrast set to
exercise it; these are not confirmatory results.

| Contrast | Delta | 95% CI |
|---|---|---|
| extraction recall, local-llm − deterministic | +0.435 | +0.416, +0.450 |
| factual, connected-local-llm − raw-bm25 | +0.100 | +0.064, +0.146 |
| accuracy, connected-local-llm − raw-bm25 | +0.250 | +0.179, +0.336 |
| accuracy, connected-local-llm − raw-bge | +0.168 | +0.118, +0.225 |
| accuracy, connected-local-llm − normalized-local-llm | +0.107 | +0.075, +0.139 |
| accuracy, connected-local-llm − connected-deterministic | +0.193 | +0.129, +0.236 |
| accuracy, connected-local-llm − connected-oracle | −0.014 | −0.036, +0.014 |

## Observations to test on held-out worlds

1. **Learned stores read better than raw sentences.** This holds even when
   the evidence is equally interpretable by the text measure. Accuracy
   given interpretable evidence was:
   - connected-local-llm: 199/210 (0.95);
   - connected-oracle: 203/209 (0.97);
   - raw BM25: 132/182 (0.73);
   - raw BGE: 150/197 (0.76);
   - minimal gold evidence: 180/271 (0.66).

   Normalized statements name the resolved entity and predicate. The text
   measure does not capture that.
2. **The question-form requirement matters.** Oracle packages that were
   factual but named an entity only by a different name than the question
   were answered 0 of 9 times.
3. **More evidence means less abstention.** Store arms deliver fewer
   distractor sentences, and abstention rises (0.80 against 0.61 for
   BM25). This is the Chronicle pattern in reverse.

## Integrity

- **Replay.** `--replay ga-0001` (run ga-0002, `runs/dev-pilot/replay/`)
  re-ran the pilot from the cache with live calls forbidden. All 3,490
  result rows and every report line are identical. Only the live/cached
  flags and wall times differ.
- **Independent verifier** (`scripts/verify_run.py`, in
  `runs/dev-pilot/verification/`):
  - 3,490/3,490 for each of these checks:
    - prompt contains its question;
    - package hash;
    - package tokens;
    - within budget;
    - strict re-parse;
    - strict and lenient re-scoring;
  - 1,712/1,712 factual rows consistent with the package text;
  - 1,434/1,434 learned claims match the corpus slice and are present in
    the cached model reply;
  - 275/275 extraction replies cached;
  - 0 credential hits.
- **Cost.** $0. Local extraction took about 285 s per world: 55 calls,
  about 83.6k prompt tokens and 16.8k generated tokens. Reading took
  about 0.68 s per call.
