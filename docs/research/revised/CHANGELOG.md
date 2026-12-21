# IVIK research synthesis · Revision history

**20 December 2026 · Revision after independent review**

This edition supersedes the interpretation in the [first report][orig], [summary][origs], [V0 recommendation][origv] and [print edition][origpdf]. All four remain intact, as do the [Claude Opus review][opus], [Gemini Carbon audit][carbon] and [review calculations][scripts]. The [response](RESPONSE-TO-REVIEWERS.md) records individual dispositions and disagreements.

## What changed

| Revised location | Substantive change |
|---|---|
| Abstract, design, related work | Open with a case where the source supports a different relation. Explain the successive changes of task. Distinguish access, comprehension, inference and justification. Attribute exchange framing to [funes][intro] and describe H2 as a directional replication. |
| Methods and Appendices A–C | Distinguish prospective contrasts, bounded results and exploratory analyses. Document when plans first entered Git, shared model roles, labeling constraints, high-risk comparisons and the limits of retrospective verification. |
| §§1–4 | Reconcile the 002 malformed total with the [arm records][two]. Separate interface effects, negative controls, graph coverage and narrative title dependence. Qualify the no-coverage ablation by ranker. |
| §§5–5.1 | Add [correction errors][corr5], including the oracle control, reader dependence and the distinction between strict and factual scores. Retain the positive aggregate contrasts alongside the negative category results. |
| §§6–8.1 | Identify the rehearsal and the executed continuation. Show the [006.6 correction][r66] beside the original result. Separate agreement thresholds, selection, non-inferiority, wide-bundle failures, [exclusions][ex67], simulated reuse, storage and measured serving costs. |
| §§9–10.1 | Preserve the [007 selection rule][p7]. Add direct comparisons, failure categories, the bundled prompt change, the [date rejection and agreement replay][gate], information access and dependence on the cost of withholding. |
| §§11–11.2 | Separate the withdrawn rescore, archived scoring and model judgments. Report within-world variation, assistance to the untrained control, [sample overlap][bsub], verification gaps and cold versus resident latency. |
| §§12–13.3 | Add the published comparator, [length accounting][charge], question overlap, [omission sensitivities][strat], role and budget effects, and [fusion under a fixed reranker][rerank]. Show all frozen primary and secondary comparisons. The [original decisions][q8] stand. |
| §14, [summary](EXECUTIVE-SUMMARY.md) and [V0](IVIK-V0-RECOMMENDATION.md) | Separate a default evidence response from a restricted structured assessment. Compare the three proposals by capability, state costs and remove unsupported requirements for particular retrieval and memory mechanisms. |

## Reproducibility changes

- Added a [supplement](reproduction/README.md) with recovered 002 records and worlds, 006.7 traces, a derived 008 table and offline checks. Confirmed matching public weight files by digest. Exact conversion history and complete training reconstruction remain unavailable.
- Recomputed selected counts from individual records and checked the reviewers’ calculations against archived outputs. The supplement identifies which operations still depend on external or local-only inputs. The 005E README passes the [archive’s checker][verify5].
- Updated the [print edition](IVIK-Research.pdf) to show the statistical and operational qualifications alongside the results. The response and reproduction details accompany it as separate documents.

These are editorial changes, artifact recovery and analyses of existing outputs. No preregistration, historical decision, scoring rule or experimental record has been overwritten. No model was trained or queried for new experimental results. V0 remains a proposal.

[orig]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/REPORT.md
[origs]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/EXECUTIVE-SUMMARY.md
[origv]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/V0-RECOMMENDATION.md
[origpdf]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/IVIK-Research.pdf
[opus]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/PEER-REVIEW-OPUS.md
[carbon]: https://github.com/derrik/ivik/blob/26a647055e5d1a6bb7d101ef5f233fcb958d0f87/docs/research/PEER-REVIEW-CARBON.md
[scripts]: https://github.com/derrik/ivik/tree/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus
[intro]: https://huggingface.co/blog/recall-eval
[two]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/exp002-investigation.json
[corr5]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/d1_005g2.txt
[r66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/RESULTS.md
[ex67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/runs/heldout/exclusions.json
[p7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PREREGISTRATION.md
[gate]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b2_007_gate.txt
[bsub]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/subset.json
[charge]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a4_chars_overlap.txt
[strat]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a3_recompute.txt
[rerank]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/e1_c4c1.txt
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[verify5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/scripts/manifest.py
