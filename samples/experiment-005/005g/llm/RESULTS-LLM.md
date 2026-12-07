# Experiment 005G.2: LLM-assisted acquisition (results)

**Question.** Can an LLM extractor close the 005G.1 extraction gap? The
hand-written grammar extracted nothing from held-out wording. Does a
learned store then deliver the retrieval and answering gains that gold
(oracle) acquisition showed?

**Run.**
- Frozen run `ga-0003`, archived in `runs/heldout/`.
- 10 fresh held-out worlds; 560 answerable and 140 unavailable questions
  per arm.
- T = 256 tokens.
- Extractor and reader: the local Qwen4-35B-A3B (Q4_K_M, GGUF sha256
  `064e8f1c…`).
- Prompt `005g2-extract-v4`.
- Frozen config sha256 `aa38f7a9…`, committed in 9fb091f3d before any
  held-out world existed.

Intervals are 95% world-cluster percentile bootstraps (5,000 replicates,
seed 20261207). The local study cost $0. The paid frontier arms (P0–P2,
$11.47, authorized by the owner) are reported in
[Paid frontier arms](#paid-frontier-arms-p0p2-authorized-1147) below.

Dev-pilot results and prompt development are in `DEV-PILOT.md`. Deviations
from the 005G.1 protocol are in `DEVIATIONS-LLM.md`.

## Confirmatory results (preregistered H1–H8)

| # | Contrast | Delta | 95% CI | Prediction | Verdict |
|---|---|---|---|---|---|
| H1 | recall, local-llm − deterministic | +0.911 | +0.895, +0.927 | > 0 | **Supported** |
| H2 | factual, connected-local-llm − raw-bm25 | +0.032 | −0.004, +0.068 | > 0 | **Not supported** (inconclusive) |
| H3 | interpretable, connected-local-llm − raw-bm25 | +0.032 | −0.004, +0.068 | > 0 | **Not supported** (inconclusive; equals H2, see limitations) |
| H4 | accuracy, connected-local-llm − raw-bm25 | +0.114 | +0.061, +0.170 | > 0 | **Supported** |
| H5 | accuracy, connected-local-llm − raw-bge | +0.070 | +0.021, +0.116 | two-sided | Described: learned store higher |
| H6 | accuracy, connected − normalized local-llm | +0.079 | +0.050, +0.105 | > 0 | **Supported** |
| H7 | accuracy, connected-local-llm − connected-deterministic | +0.625 | +0.559, +0.673 | > 0 | **Supported** |
| H8 | accuracy, connected-local-llm − connected-oracle | −0.070 | −0.123, −0.025 | two-sided | Described: learned store lower |

In plain terms:
1. **The extraction gap is largely closed.** The grammar recovered 0 of
   2,963 held-out gold units. The local LLM recovered 2,700, with
   precision 0.933 [0.923, 0.942] and recall 0.911 [0.895, 0.927].
2. **The learned store answers better than raw retrieval.** Against BM25
   the gain is +11.4 points (H4). Against dense BGE it is +7.0 points
   (H5). Connecting the graph adds +7.9 points over the same store
   without connection (H6).
3. **It does not deliver significantly more evidence than BM25.** H2 is
   inconclusive. The answer gain does not come from evidence coverage; see
   "Why the store answers better" below.
4. **A residual gap to gold acquisition remains.** It is −7.0 points
   (H8). On the dev pilot the same contrast was −1.4 [−3.6, +1.4]. The gap
   appears on held-out wording, where extraction is weaker.
5. **Paid arms (below) qualify both findings.**
   - Frontier extraction nearly closes the residual gap: −1.6 points, an
     inconclusive interval.
   - A frontier reader shrinks the store's answer advantage over raw
     retrieval to a non-significant +4.1 to +7.3 points.

## Extraction quality (held-out, pooled over 10 worlds)

| Extractor | Precision | Recall | Recall, grammar predicates | Identity | False merges | UNCERTAIN_AS_FACT | Provenance verified |
|---|---|---|---|---|---|---|---|
| deterministic | n/a (0 claims) | 0.000 | 0.000 | n/a | 0 | 0 | 0/0 |
| **local-llm** | **0.933** | **0.911** | 0.922 | 0.967 | **0** | **0** | 2,894/2,894 |
| oracle | 1.000 | 1.000 | 1.000 | 1.000 | 0 | 0 | 2,963/2,963 |

On dev worlds the same prompt scored P 0.990 and R 0.959. The held-out
drop is about 6 points of precision and 5 of recall. Per world, recall
ranged from 0.866 to 0.943 and precision from 0.899 to 0.954.

**Safety conditions held.**
- No hedged, disputed, denied or quoted gold statement was stored as an
  asserted fact. UNCERTAIN_AS_FACT = 0 over 60 uncertain gold units.
- No two distinct entities were merged.
- Every one of the 2,894 learned claims quotes a verbatim sentence of its
  document, and that sentence appears in the cached model reply.
- Validation rejected 22 proposed claims before storage: 7 cited a
  sentence that is not in the document, and 15 named an entity that is
  not in it.

The model errs toward caution:
- It labelled 28 claims "hedged" where gold has 10.
- It **missed** 11 of the 20 quoted claims rather than asserting them.

**Where extraction fails** (exploratory, `runs/heldout/analysis/`):
- **Unfamiliar predicate wording.** Most misses and false claims come
  from held-out phrasings mapped to the wrong predicate:
  - "You will find [settlement] down on [planet]" became `lives_in`
    instead of `located_on`;
  - "X is sworn to Y" became `holds_office` instead of `member_of`;
  - "X is in charge of Y" was not read as leadership.

  Misses by predicate: `lives_in` 62, `located_on` 36, `holds_office` 35,
  `member_of` 34, `in_system` 25. False claims: `trades_with` 66,
  `lives_in` 41.
- **Symmetric relations.** 45 of the 83 unmatched `trades_with` and
  `diplomatic_relation` claims restate a correctly matched claim with the
  two parties reversed. These duplicates cost precision but not facts.
- **Canonical-name drift.** In 6 of 10 worlds, an entity was stored under
  its alias rather than its gold name. There were 15 such entities. The
  cause is a held-out alias construction ("Plenty of people simply say
  Slaiphoark when they mean the Kuhoveis Concord") extracted with the
  alias as the subject.

  Every claim is kept, but answers then use the alias. Strict scoring
  counts those as wrong; lenient scoring accepts them. In world
  2034816713 the drift renamed the most-asked faction. That world's
  connected-local-llm accuracy was 0.357 strict and 0.500 lenient, against
  0.625 for the gold store. Pooled, the lenient-minus-strict gap is
  +0.023 to +0.025 for local-llm arms and +0.004 to +0.005 for oracle arms.

## Downstream: packages and answers (held-out, T = 256, local reader)

Accuracy is strict, over answerable questions. Abstention is over
unavailable questions.

| Arm | Factual | Multi-hop factual | Accuracy | Lenient | Multi-hop accuracy | Abstention | Overall |
|---|---|---|---|---|---|---|---|
| none | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.200 |
| raw-bm25 | 0.666 | 0.232 | 0.511 | 0.557 | 0.253 | 0.750 | 0.559 |
| raw-bge | 0.723 | 0.321 | 0.555 | 0.596 | 0.305 | 0.657 | 0.576 |
| oracle-evidence | 1.000 | 1.000 | 0.557 | 0.596 | 0.547 | 1.000 | 0.646 |
| normalized-deterministic | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.200 |
| connected-deterministic | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.200 |
| normalized-local-llm | 0.588 | 0.095 | 0.546 | 0.570 | 0.142 | 0.879 | 0.613 |
| **connected-local-llm** | 0.698 | 0.411 | **0.625** | 0.650 | 0.421 | 0.900 | **0.680** |
| normalized-oracle | 0.609 | 0.079 | 0.604 | 0.607 | 0.174 | 0.879 | 0.659 |
| connected-oracle | 0.729 | 0.416 | 0.695 | 0.700 | 0.458 | 0.893 | 0.734 |

How to read this table:
- **Complete and interpretable are omitted.** They equal factual in every
  arm except oracle-evidence (complete 1.000, interpretable 0.973). The
  values are in `runs/heldout/report.json`.
- **The deterministic arms equal the `none` arm.** Their stores are
  empty.
- **Per world,** connected-local-llm beat raw-bge in 8 of 10 worlds, tied
  in 1 and lost in 1 (world 2034816713, the alias-drift world).

### Exploratory contrasts (not preregistered; descriptive)

| Contrast | Delta | 95% CI |
|---|---|---|
| lenient, connected-local-llm − raw-bm25 | +0.093 | +0.045, +0.139 |
| lenient, connected-local-llm − raw-bge | +0.054 | +0.013, +0.096 |
| lenient, connected-local-llm − connected-oracle | −0.050 | −0.086, −0.018 |
| factual, connected-local-llm − raw-bge | −0.025 | −0.055, +0.005 |
| accuracy, raw-bge − raw-bm25 | +0.045 | +0.021, +0.068 |
| accuracy, normalized-local-llm − raw-bm25 | +0.036 | −0.016, +0.084 |
| accuracy, oracle-evidence − connected-oracle | −0.138 | −0.188, −0.084 |

### Why the store answers better without delivering more evidence (exploratory)

Here is accuracy conditional on the package being interpretable, that is,
on the claim sentence and its named endpoints actually being delivered:

| Arm | Accuracy given interpretable evidence |
|---|---|
| connected-oracle | 375/408 = 0.919 |
| connected-local-llm | 337/391 = 0.862 |
| normalized-local-llm | 290/329 = 0.881 |
| raw-bge | 293/405 = 0.723 |
| raw-bm25 | 262/373 = 0.702 |
| oracle-evidence (minimal gold sentences) | 312/545 = 0.572 |

The gain therefore comes from **how evidence is presented**, not how much
is presented. The same fact is answered correctly about 14 to 16 points
more often when it arrives as a normalized statement:
- it names the resolved subject, predicate and object;
- it carries a year;
- it comes with connected neighbours.

Raw sentences come with pronouns and distractors.

Minimal gold evidence is the extreme case. The supporting sentences
alone, without context, lead the reader to abstain 174 times out of 233
failures. The text measures (factual, interpretable) do not capture this
difference. That is why H2 and H3 can be inconclusive while H4 and H5 are
clearly positive.

A matching dev observation (`DEV-PILOT.md`) was recorded before the
held-out run and replicated here.

### Where stores are weak (exploratory, per category, strict correct out of 50)

| Category | raw-bm25 | raw-bge | connected-local-llm | connected-oracle |
|---|---|---|---|---|
| alias | 14 | 15 | 31 | 34 |
| coreference | 17 | 20 | 38 | 40 |
| indirect | 21 | 20 | 38 | 36 |
| direct | 33 | 38 | 40 | 48 |
| temporal | 30 | 32 | 34 | 44 |
| **correction** | 36 | **42** | 23 | 24 |
| multihop | 7 | 14 | 10 | 13 |
| composition | 14 | 16 | 11 | 14 |

- **Stores win** on alias, coreference and indirect questions: identity
  and connection at work.
- **Stores lose on corrections, even the gold store.** These are
  questions about a relation that a later document changed. The
  normalized package often lacks the superseding claim at T = 256. In 24
  of 50 gold-store cases the package was not factual. This is a
  packaging or selection weakness, not an extraction one, and it is
  shared by the gold store.
- **Multi-hop answering stays low everywhere** (at most 0.46), even with
  complete gold evidence (0.55).

### T = 1024 (exploratory, packages only, no reading)

| Arm | Factual | Multi-hop factual |
|---|---|---|
| raw-bm25 | 0.768 | 0.442 |
| raw-bge | 0.866 | 0.663 |
| connected-local-llm | 0.830 | 0.637 |
| connected-oracle | 0.852 | 0.647 |

With a fourfold budget, dense raw retrieval delivers as much evidence as
the stores. Any T = 1024 answer advantage would again have to come from
presentation. It was not measured.

## Mutability (exploratory; dev world 4; `runs/mutability/dev-world-4.json`)

- **Streaming ingestion.** The world was ingested year by year in 12
  steps, re-acquiring only new documents (55 extractions in total). The
  resulting store is **identical** to the batch build.
- **One-document edit.** One sentence of one document was changed: the
  residence "Kaesum" became "Danun".
  - Re-acquisition detected 1 changed and 54 unchanged documents and made
    **1** model call (9.9 s).
  - The old claim from the edited document disappeared, and the new claim
    appeared with its provenance.
  - A year-15 document independently restating "She lives in Kaesum" was
    unaffected. It remains, correctly, the current value.
- **Incremental maintenance cost** is one extraction per added or edited
  document. Nothing is re-extracted.

## Provenance

- Every learned claim carries document, line, character span and the
  verbatim sentence.
- The independent verifier (`scripts/verify_run.py`, in
  `runs/heldout/verification/`) re-derived all 2,894 claims from the
  corpus slice and confirmed each in the cached model reply.
- No stored claim lacks provenance. The 7 proposed claims without
  provenance and the 15 ungrounded ones were rejected before storage.

## Costs (measured, local; paid estimates in `COSTS-LLM.md`)

| Item | Held-out measurement |
|---|---|
| Local extraction | 5.5 s per document. 1,516 prompt and 323 generated tokens per document. About 304 s per 55-document world. |
| Amortized over the world's 70 questions | about 4.3 s of GPU time per question, falling with every further question asked of the same store |
| Local reading | about 0.70 s per question for store and raw arms; 0.53 s with no evidence |
| Deterministic extraction, BM25, connected assembly | milliseconds; negligible |
| BGE (CPU) | about 2 s per world to embed |
| Paid spend | **$0** |

## Integrity

- **Freeze.** The configuration (prompt, schema, model hash, tokenizer,
  arms, contrasts and decision rules) was committed before any held-out
  world was generated. `_check_frozen` matched at launch.
- **Replay.** `--replay ga-0003` (run ga-0004) re-ran all 10 worlds from
  the cache with live calls forbidden. All 7,000 result rows and every
  report line are identical. Only the live/cached flags and wall times
  differ.
- **Independent verifier.**
  - 7,000/7,000 rows pass each of these checks:
    - cached reply;
    - prompt contains its question;
    - package hash;
    - package tokens;
    - within budget;
    - strict re-parse;
    - strict and lenient re-scoring.
  - 2,807/2,807 factual rows are consistent with the package text.
  - 2,894/2,894 claims pass the provenance check.
  - 550/550 extraction replies are cached.
  - 0 credential hits.
- **Archive.** `runs/heldout/replies.jsonl.gz` holds every model reply
  the run used (5,681). `scripts/archive_run.py restore` puts them back
  into a cache, so the run can be replayed on another machine without the
  model.

## Limitations

- **One generator.** All worlds come from the same narrative generator.
  The held-out families vary wording, not world structure. Nothing here
  establishes behaviour on natural text.
- **The local model is also the reader.** The extractor and the reader
  are the same model. P2 tested a stronger reader: the store's answer
  advantage shrank and lost significance (see the paid arms).
- **The prompt was tuned on dev worlds.** Seeds 1–3, three revisions,
  disclosed in the preregistration. Held-out wording was never seen. The
  dev-to-held-out drop (about 5 points of recall) is the honest
  generalization estimate for this prompt.
- **Text measures saturate.** Interpretable equals factual for every
  retrieval arm, so H3 adds nothing beyond H2 (D2 in
  `DEVIATIONS-LLM.md`). The revised measure separated only
  oracle-evidence (0.973 against 1.000). Accuracy given interpretable
  evidence shows that the text measure misses most of what makes evidence
  usable. A reader-based interpretability measure would be needed.
- **Name-match approximations.** Factual and interpretable use
  case-folded substring matching of gold names. Strict scoring penalizes
  correct answers given under an alias. This is why lenient accuracy is
  reported.
- **Directional extraction scoring.** Symmetric predicates are scored
  directionally. Order-insensitive scoring would credit no additional
  gold units here. It would, however, reclassify 45 false claims as
  harmless duplicates.
- **Budget.** Readers saw T = 256 packages only. T = 1024 is
  package-level and exploratory.
- **Frontier arms are smaller.** P2 read only three arms. The frontier
  reader was not run on the gold-store or frontier-store arms, so
  extractor quality is compared only under the local reader.
- **The frontier extractor used a prompt tuned for the local model.**
  The prompt was not adapted to it. That gives it no advantage, but it
  may understate it.

## Paid frontier arms (P0–P2; authorized; $11.47)

These were preregistered in `PREREGISTRATION-PAID.md` and frozen and
committed (7c7018b70) before any held-out paid call.

- **Model:** `claude-sonnet-4-6`, temperature 0, structured output.
- **Prompt:** the same frozen v4 extraction prompt, and the same Chronicle
  reader prompt.
- **Worlds:** both held-out stages reuse the 10 worlds of ga-0003, so
  every row is paired with the local run's row for the same question.
- **Archives:** `runs/paid-p0-dev/`, `runs/paid-p1-extract/`,
  `runs/paid-p2-read/`, `runs/paid-analysis/`.

### P1: frontier extraction, read by the local reader (run ga-0006)

| Extractor | Precision | Recall | Identity | False merges | UNCERTAIN_AS_FACT | Provenance | Name drift |
|---|---|---|---|---|---|---|---|
| local-llm (ga-0003) | 0.933 [0.923, 0.942] | 0.911 [0.895, 0.927] | 0.967 | 0 | 0 | 2,894/2,894 | 15 entities in 6 worlds |
| **frontier** | **0.982** [0.978, 0.987] | **0.947** [0.936, 0.957] | 1.000 | 0 | 0 | 2,856/2,856 | none |

| Arm (local reader) | Factual | Multi-hop factual | Accuracy | Lenient | Abstention | Overall |
|---|---|---|---|---|---|---|
| normalized-frontier | 0.602 | 0.079 | 0.595 | 0.598 | 0.864 | 0.649 |
| **connected-frontier** | 0.714 | 0.395 | **0.679** | 0.682 | 0.850 | 0.713 |
| connected-local-llm (ga-0003) | 0.698 | 0.411 | 0.625 | 0.650 | 0.900 | 0.680 |
| connected-oracle (ga-0003) | 0.729 | 0.416 | 0.695 | 0.700 | 0.893 | 0.734 |

| # | Contrast | Delta | 95% CI | Prediction | Verdict |
|---|---|---|---|---|---|
| F1 | recall, frontier − local-llm | +0.036 | +0.024, +0.049 | two-sided | Described: frontier higher |
| F2 | precision, frontier − local-llm | +0.050 | +0.040, +0.059 | two-sided | Described: frontier higher |
| F3 | accuracy, connected-frontier − connected-local-llm | +0.054 | +0.020, +0.096 | two-sided | Described: frontier higher |
| F4 | accuracy, connected-frontier − connected-oracle | −0.016 | −0.037, +0.000 | two-sided | Inconclusive (not evidence of equivalence) |
| F5 | accuracy, connected-frontier − raw-bge | +0.123 | +0.087, +0.159 | > 0 | **Supported** |

**Extraction errors.** The frontier extractor fixed most of the local
model's held-out errors:
- no reversed aliases, so no name drift;
- no reversed duplicates of symmetric relations (2 false `trades_with`
  claims, against 66);
- almost no `located_on`/`member_of` confusions.

What remains:
- `lives_in` (58 missed, 29 false) and `holds_office` (39 missed);
- 30 claims labelled "denied" where gold has 10.

No uncertain statement was stored as a fact. The local reader answered
365 of 400 interpretable frontier packages correctly (0.913), against
0.919 for the gold store.

**Under the local reader, a frontier-extracted store comes within 1.6
points of gold acquisition.** F4's interval reaches zero but does not
cross it: it is not evidence that the two are equal. With local
extraction the gap was 7.0 points.

### P2: frontier reader on raw retrieval and the local store (run ga-0007)

| Arm (frontier reader) | Factual | Accuracy | Lenient | Multi-hop accuracy | Abstention | Overall | Local reader accuracy (ga-0003) |
|---|---|---|---|---|---|---|---|
| raw-bm25 | 0.666 | 0.602 | 0.654 | 0.342 | 0.743 | 0.630 | 0.511 |
| raw-bge | 0.723 | 0.634 | 0.686 | 0.374 | 0.629 | 0.633 | 0.555 |
| connected-local-llm | 0.698 | **0.675** | 0.700 | 0.442 | 0.814 | 0.703 | 0.625 |

| # | Contrast (frontier reader) | Delta | 95% CI | Prediction | Verdict |
|---|---|---|---|---|---|
| R1 | accuracy, connected-local-llm − raw-bm25 | +0.073 | −0.005, +0.152 | > 0 | **Not supported** |
| R2 | accuracy, connected-local-llm − raw-bge | +0.041 | −0.021, +0.105 | two-sided | Inconclusive |

**The learned store's answer advantage depends on the reader.** With the
local reader it was +11.4 points over BM25 (H4) and +7.0 over BGE (H5),
both clear of zero. With the frontier reader it is +7.3 and +4.1, and
both intervals include zero. That is not evidence that the store and raw
retrieval are equivalent under this reader: the intervals also allow
gains of up to 15 and 10 points.

Exploratory, matched rows (`runs/paid-analysis/`):

| Reader effect (frontier − local), accuracy | Delta | 95% CI |
|---|---|---|
| raw-bm25 | +0.091 | +0.059, +0.125 |
| raw-bge | +0.079 | +0.052, +0.100 |
| connected-local-llm | +0.050 | +0.039, +0.061 |

| Accuracy given interpretable evidence | Local reader | Frontier reader |
|---|---|---|
| raw-bm25 | 0.702 | 308/373 = 0.826 |
| raw-bge | 0.723 | 333/405 = 0.822 |
| connected-local-llm | 0.862 | 363/391 = 0.928 |

- **The stronger reader gains more from raw sentences than from
  normalized statements.** It resolves pronouns and distractors that the
  local reader could not. The presentation advantage narrows from about
  14 to about 10 points but does not vanish.
- **The store's remaining weaknesses are in what it delivers.** Corrections
  scored 23/50, against 44/50 for raw BGE, and composition 11/50 against
  18/50. These do not improve with the reader.
- **Both upgrades together still beat a stronger reader alone.** The
  frontier-extracted store, read by the *local* model, against raw BGE
  read by the *frontier* model: +0.045 [+0.005, +0.084] (exploratory,
  cross-reader).

### Paid cost against estimate

| Stage | Calls | Estimate | Actual | Per unit |
|---|---|---|---|---|
| P0, dev world 4 extraction | 55 | $0.73 | $0.641 | $0.0117 per document |
| P1, 10 held-out worlds extraction | 550 | $7.46 | $6.478 | $0.648 per world; 2,080 input and 369 output tokens per document; 4.35 s per document |
| P2, 3 arms × 700 questions | 2,100 | $4.74 | $4.348 | $0.145 per arm-world; 614 input and 15 output tokens per call; 0.91 s per call |
| **Total** | 2,705 | $12.93 | **$11.47** | ceiling $15.00, never approached |

No call failed, was retried, was refused by the budget guard, or was
truncated. All 2,100 reader replies parsed.

### Paid-arm integrity

- **Cache replays.** Each paid run was replayed from the cache with
  `IVIK_LLM_API_KEY` removed from the environment (ga-0008, ga-0009,
  ga-0010).
  - Every result row and report line is identical. Only the live/cached
    flags and wall times differ.
  - The ledger was unchanged by the replays.
- **Independent verifier.**
  - P1: 1,400/1,400 rows and 2,856/2,856 frontier claims, each found in
    its own cached reply.
  - P2: 2,100/2,100 rows.
  - 0 credential hits in the runs, the cache or the archive.
- **Verifier fix.** The verifier first checked frontier claims against
  the *local* model's cached replies, a bug in the script. 2,796 of the
  2,856 claims happened to match. It now rebuilds each store's own
  request. `archive_run.py` had the same gap and now archives frontier
  extraction replies. The local runs re-verify unchanged.
