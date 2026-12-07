# Experiment 005G — results

All numbers below come from the archived runs in `runs/`:
- `stdout*.txt` is the program output;
- `report.json` holds the full report;
- `config.json` holds the seeds.

These are deterministic studies only. Nothing here used an LLM or a paid
API.

> **Follow-up, 005G.2 (`llm/RESULTS-LLM.md`).** Finding 1 below, the
> grammar's failure to transfer, was the gap 005G.2 set out to close.
> On 10 fresh held-out worlds, a local LLM extractor recovered 0.911 of
> gold units (precision 0.933, no uncertain statement promoted to fact, no
> false merges). The grammar recovered 0.000. Read by the same local
> model, its connected store answered 0.625 of answerable questions,
> against 0.511 for raw BM25, 0.555 for raw BGE and 0.695 for the gold
> store. All three contrasts have 95% intervals clear of zero. The
> store's advantage comes from how evidence is presented, not from
> delivering more of it. Its factual coverage was not significantly above
> BM25's.
>
> The paid arms add three results:
> - **Frontier extraction** reached precision 0.982 and recall 0.947. Its
>   connected store, read by the local model, scored 0.679, within 1.6
>   points of the gold store.
> - **A frontier reader** raised raw retrieval more than it raised the
>   store. The local store's lead over raw BGE fell to +0.041, with an
>   interval that includes zero.
> - **The store is reader-dependent.** The store's benefit is largest
>   for weaker readers. It is not established for a strong one. Each world has 55 documents and 56 answerable questions, so 10 worlds
give 560 questions per arm.

## Extraction quality (E1–E3, pooled)

| Extractor | Dev precision | Dev recall | Dev identity | Held-out precision | Held-out recall |
|---|---|---|---|---|---|
| deterministic | 0.983 | 0.521 | 0.847 | n/a (0 claims) | 0.000 |
| deterministic-noid | 0.980 | 0.448 | 0.000 | n/a (0 claims) | 0.000 |
| oracle | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

UNCERTAIN_AS_FACT is 0 for every extractor in every run. No hedged,
disputed or quoted gold statement was stored as an asserted fact.

## Evidence packages, development (seeds 1–10, T = 256; `runs/dev-256`)

| Arm | complete | interpretable | multihop_complete | mean_tokens |
|---|---|---|---|---|
| raw-bm25 | 0.743 | 0.743 | 0.389 | 250.5 |
| oracle-evidence | 1.000 | 1.000 | 1.000 | 13.6 |
| normalized-deterministic | 0.479 | 0.479 | 0.074 | 246.5 |
| normalized-deterministic-noid | 0.421 | 0.421 | 0.089 | 247.2 |
| normalized-oracle | 0.691 | 0.691 | 0.184 | 245.4 |
| connected-deterministic | 0.561 | 0.561 | 0.316 | 196.2 |
| connected-deterministic-noid | 0.461 | 0.461 | 0.205 | 180.4 |
| connected-oracle | 0.832 | 0.832 | 0.600 | 229.6 |

Contrasts of interpretable, with 95% world-cluster bootstrap intervals over
5000 replicates:

| Contrast | delta | 95% CI | Hypothesis |
|---|---|---|---|
| acquisition | −0.264 | −0.327, −0.207 | **not supported (reversed)** |
| extraction_gap | +0.212 | +0.164, +0.261 | supported |
| resolution | +0.100 | +0.061, +0.139 | supported |
| connection | +0.082 | +0.055, +0.109 | supported |
| interpretability | +0.000 | +0.000, +0.000 | **not supported** |

At T = 64 (`runs/dev-64`, exploratory), the direction of every contrast is
the same:

| Contrast | delta | 95% CI |
|---|---|---|
| acquisition | −0.148 | −0.198, −0.102 |
| extraction_gap | +0.089 | +0.039, +0.138 |
| resolution | +0.079 | +0.054, +0.102 |
| connection | +0.079 | +0.054, +0.104 |

## Held-out (frozen config, 10 fresh worlds; `runs/heldout-256`, confirmatory)

| Arm | complete | interpretable | multihop_complete | mean_tokens |
|---|---|---|---|---|
| raw-bm25 | 0.693 | 0.693 | 0.311 | 250.4 |
| oracle-evidence | 1.000 | 1.000 | 1.000 | 15.0 |
| normalized-deterministic, -noid | 0.000 | 0.000 | 0.000 | 0.0 |
| normalized-oracle | 0.693 | 0.693 | 0.153 | 246.1 |
| connected-deterministic, -noid | 0.000 | 0.000 | 0.000 | 0.0 |
| connected-oracle | 0.857 | 0.857 | 0.637 | 231.2 |

| Contrast | delta | 95% CI | Hypothesis |
|---|---|---|---|
| acquisition | −0.693 | −0.718, −0.670 | not supported (reversed) |
| extraction_gap | +0.693 | +0.680, +0.705 | supported (trivially: the deterministic store is empty) |
| resolution | +0.000 | +0.000, +0.000 | not supported |
| connection | +0.000 | +0.000, +0.000 | not supported |
| interpretability | +0.000 | +0.000, +0.000 | not supported |

The run was interrupted after 4 worlds (`--stop-after 4`) and finished with
`--resume cg-0003`. This exercised the resumable path on the real study.

## Findings

1. **The deterministic grammar does not transfer.** This is the main
   negative result. It was written from dev-family wording only, as the
   specification requires. Held-out families use different wording, for
   example "X is presided over by Y" and "Sworn to X are …". On that wording
   the grammar extracts **zero claims**. On dev wording it is precise
   (0.98) but recovers only about half of the gold units. A hand-written
   grammar is not a viable acquisition layer for unseen phrasings. This is
   the case for the LLM-assisted extractors (`COSTS.md`).
2. **Normalizing with an imperfect extractor hurts.** This is also
   negative. In development, normalized-deterministic is 26 points less
   interpretable than raw-bm25. The reason is missing claims (recall
   0.52): no budget can deliver evidence that was never extracted.
3. **The extraction gap explains the deficit.** With gold extraction,
   normalized-oracle (0.691) roughly matches raw-bm25 (0.743). Connected
   retrieval over the gold store, connected-oracle, is the best
   non-oracle arm on both families. Its multi-hop completeness is 0.600
   on dev and 0.637 on held-out, against 0.389 and 0.311 for raw-bm25.
   On held-out worlds connected-oracle beats raw-bm25 by 16 points. That
   comparison is descriptive: it is not a preregistered contrast.
4. **Identity resolution and graph connection help when there is
   something to connect.** The dev effects are +0.100 and +0.082, with
   intervals clear of zero. On held-out worlds both are exactly zero
   because the stores are empty. They are not evidence against the
   mechanisms.
5. **Hedging safety held.** No uncertain statement was promoted to a fact
   by any extractor (UNCERTAIN_AS_FACT = 0).
6. **The interpretability contrast is structurally zero.** This is a
   negative result about the measurement, not about the data. Gold support
   groups for pronoun claims already include the antecedent sentence, for
   example "Maefu Faemiar has a settled home." + "He lives in Feina." (25
   of 297 groups in world 1). So every complete oracle package also names
   its subject. In every arm, interpretable equals complete. The C4
   interpretability contrast therefore cannot detect an
   interpretability-without-completeness gap on this generator. Measuring
   one needs support groups that exclude the antecedent, or a reader study.

## Costs (timing, this machine)

All arms cost well under 1 ms of amortized CPU time per question
(`COST` lines):
- deterministic ingestion: about 0.5 ms per document;
- oracle store construction: about 0.11 ms per document;
- package assembly: under 0.1 ms per question for store arms and about
  0.33 ms for raw BM25 over about 1,000 sentences.

These timings are not a cost argument either way at this scale. LLM
extraction cost dominates and is estimated in `COSTS.md`.

## Limitations

- **Packages, not answers.** Completeness and interpretability are
  properties of evidence packages. No reader answered questions here.
  Earlier Chronicle work showed that answering accuracy tracks
  completeness, but that is not re-verified here.
- **Static BM25 statistics.** BM25 statistics are computed over all items
  of an arm. Visibility (`as_of`) filters candidates but does not
  re-weight IDF.
- **Name matching.** Interpretability uses a case-folded substring match
  of gold names and aliases. It can credit an accidental mention.
- **Entity matching in questions.** Connected arms find question entities
  by exact case-folded name or alias matches. If the question names no
  entity, they fall back to the normalized ranking.
- **One generator.** Every world comes from the same narrative generator
  (size 5, 4 mutations). The results do not establish behaviour on
  natural text.
- **Timings are wall-clock** from one machine and one process. They are
  descriptive only.
