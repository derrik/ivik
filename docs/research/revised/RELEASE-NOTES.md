# IVIK research report · Publication edition 1.0

**From retrieving a source to justifying an answer**

**By Derrik Sakima** · 21 December 2026 · `ivik-research-v1.0`

[Canonical report](REPORT.md) · [Print edition](IVIK-Research.pdf) · [Executive summary](EXECUTIVE-SUMMARY.md) · [Reproduction guide](reproduction/README.md)

This openly available, AI-assisted technical research report closes the initial IVIK research program. It covers Experiments 000–008, the neural-memory continuations and IVIK Alpha. The two AI review rounds do not constitute formal academic peer review.

## Scope of this edition

[Claude Opus](../FINAL-REVIEW-OPUS.md) and [Gemini Carbon](../FINAL-REVIEW-CARBON.md) both accepted the [20 December revision](https://github.com/derrik/ivik/tree/75bdcc473d63f5604834ed8535bf6a9ec816f869/docs/research/revised) for open publication. The final reviews refer to that snapshot. The publication edition addresses the two editorial points in §7 of the Opus review.

- Section 9.1 clarifies that all three false-premise scores measure pairs. A pair counts as correct only when both decisions are correct. The [recorded scores](https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md) are unchanged.
- Appendix C replaces an editorial instruction to the owner with the contribution and AI-use disclosures. The report links both rounds of review.

The scientific conclusions, historical results, [V0 recommendation](IVIK-V0-RECOMMENDATION.md) and reproduction artifacts are unchanged. V0 remains a proposal. This edition adds no experiments, training runs or V0 implementation.

## Contributions and review

**Human contribution.** Derrik Sakima conceived and directed the IVIK research program, set its goals and scope, supervised the AI-assisted work, and approved this report for open publication. He takes responsibility for the published report.

Appendix C documents AI assistance with research design, software implementation, testing, evaluation, analysis, writing and review. Anvil coordinated development work by Claude, Qwen and Codex. Claude-family models supplied the Alpha judgments. OpenAI Codex prepared the synthesis, revision, response and publication files. Claude Opus and Gemini Carbon conducted both rounds of review. The archive does not establish independent human validation of the Alpha labels.

## Archive

The [original manuscript](../REPORT.md), [Opus review](../PEER-REVIEW-OPUS.md), [Carbon audit](../PEER-REVIEW-CARBON.md), [review calculations](../peer-review-opus/README.md), [response to reviewers](RESPONSE-TO-REVIEWERS.md) and [revision history](CHANGELOG.md) remain available. The response records the state of the evidence and the open questions at the time of revision.

## Verification

The 43-page PDF passed rendering and navigation checks. Its source links and reported decimals were checked against the Markdown documents. The review record and the underlying archive remain available at the linked Git revisions.

The offline checks passed from a clean export of tracked files. They verified the supplement checksums, selected counts, the 005E manifest and the 006.7 trace digest. The 002 reconstruction matched the archived investigation byte for byte. The full 008 replay reproduced the primary decisions and secondary comparisons from saved outcomes.

The [reproduction guide](reproduction/README.md) distinguishes offline replay from rebuilding derived outcomes or regenerating model outputs. Some source caches, model training inputs and checkpoints remain outside the repository. Replaying the statistics does not provide independent replication.

## Identifying and checking the release

The annotated Git tag `ivik-research-v1.0` identifies this research edition. Record the full commit ID when citing it. Git tags can move, while the commit ID identifies the exact snapshot. The release manifest covers the publication files and the supplement’s checksum list. The supplement verifies its own scripts and compressed records.

Run these commands from the repository root at the release revision.

```bash
git rev-parse 'refs/tags/ivik-research-v1.0^{commit}'
git rev-parse HEAD
(cd docs/research/revised && sha256sum -c SHA256SUMS)
(cd docs/research/revised/reproduction && sha256sum -c SHA256SUMS)
```

The commit IDs should match. For a source archive without Git metadata, run just the two checksum commands. See the [offline instructions](reproduction/README.md) for the statistical replay.
