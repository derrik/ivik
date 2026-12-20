# IVIK V0 architectural recommendation

**Proposed scope · 20 December 2026 · [Evidence snapshot][end]**

[Technical report](REPORT.md) · [Executive summary](EXECUTIVE-SUMMARY.md) · [Print edition](IVIK-Research.pdf)

### Design decision

Make the default response **source evidence plus a bounded assessment**. A client asking for a past discussion needs the original exchange. A client asking which decision currently applies also needs a check for contrary or later evidence. Both should work without generating prose. This is an architectural recommendation derived from [IVIK’s mission][genesis], [007][p7], [Alpha][api] and [008][q8]. The combined design has yet to be evaluated.

## A. Include these capabilities

| Capability | Required behavior | Basis and limits |
|---|---|---|
| Local, durable source history | Keep source text, identity, versions, provenance and observation times. Trace normalized statements back to exact spans. Make derived indexes and caches rebuildable. | [005G.2][r5l] found extraction errors despite valid quotes. [Alpha][alpha] demonstrates one implementation. |
| Revision and forgetting | Separate a correction, a restatement and a deletion. Preserve superseded history while authorized. Remove deleted support from derived views and invalidate affected in-flight answers. Respect independent surviving sources. | [005B][r5b] and [Alpha.1][api] exercise change. [Operational limits][limits] preclude an erasure guarantee. |
| Conventional retrieval | Support multilingual lexical and dense candidates, fusion, content filtering and reranking behind replaceable interfaces. Expose retrieval cost and the active configuration. | [004A][r4n] and [008 controls][q8] motivate a strong reference pipeline. Individual ingredients have unequal evidence. |
| Context within a budget | Retain the hit and show its exchange for conversations. Deduplicate by source identity, preserve order and report truncation. Keep links to the full source. | [008 H2 and H3][q8] directly support exchange framing on the tested pipeline. Transfer to other document types is open. |
| Explicit assessment | Identify the question’s subject, relation and premise where possible. Check all relevant versions and rivals for identified keys. Distinguish unresolved coverage from a supported negative. | [007 H6 and H7][r7] and [Alpha.1 misses][br] expose incomplete retrieval and weak verification without keys. |
| Auditable output | Separate evidence, assessment, optional reader text and verification outcome. Record source versions, scope and failure reasons. Measure ingestion, query and cache costs separately. | [Measurement audit][valid], [memory audit][a6] and [Alpha telemetry][tele] motivate this engineering safeguard. |

These are capability requirements. SQLite, a graph database, an embedding model and a particular reader are independent choices. The archive supports no exclusive choice of backend.

## B. Apply the contract before publishing a value

### Establish the scope

Identify the sources visible to the caller at the requested knowledge time. Separately determine the time in the world that the question concerns. Expand the relevant structured keys to include competing assertions, corrections and dependencies. A short ranked list alone provides no completeness guarantee. State which keys and sources were checked, which were unavailable and whether retrieval was truncated. For free text without a reliable key, return evidence and mark the assessment as unavailable. [007 retrieved condition][t7] · [Alpha’s two time axes][alpha] · [API semantics][api]

### Assess the claim

The following rules each earned inclusion by ablation on the tested contract. The implementation remains open. [Necessity rule][p7] · [Paired changes][t7]

| Rule | Effect on a response |
|---|---|
| Visibility | Exclude evidence unavailable at the requested knowledge time, even if it describes a prior event. |
| Modality | Distinguish assertions, reported speech, proposals, denials and uncertainty. Preserve who said what. |
| Supersession | Apply an explicit effective-time policy to comparable assertions. Preserve historical access. For undated restatements track the latest visible observation. |
| Conflict | Surface equally current incompatible values with sources. Withhold a single definitive value. |
| Premise | Check any assumed relationship before answering a downstream question. Distinguish a contradicted premise from missing evidence. |

Return an established or inferred value only with supporting citations for every required link. Otherwise distinguish uncertain, conflicting, unknown and false-premise outcomes. Keep an unassessed search result, an invalidated response and a service failure distinct. The separate conflict label follows [Alpha][api]. In [007][plan7] conflict was a cause of uncertainty.

### An illustrative decision

Suppose a user proposes a release date, an assistant summarizes it, and the user replies that the date is still tentative. A search should surface the reply alongside the proposal. An assessment should withhold a confirmed date. A later approval can establish a date from then on. A question about what was known earlier must still see the earlier uncertainty. If that approval is deleted, reassess any dependent answers against remaining sources. This example illustrates the proposed policy. It is not an observed benchmark item.

## C. Keep these choices optional

**Generated answers.** When a client requests prose, use a text reader with the explicit contract and deterministic verification where the claim can be checked. Check the conclusion, subject, time, cited support and conflicts. Expose failures and disagreements and withhold unsupported conclusions. Preserve access to the sources. Label assistance whenever the reader received the assessed value. [007’s prespecified answering rule][p7] supports verification. Its [measured recall cost][t7] and [Alpha.1 controls][br] argue for a separate evidence response.

**Claim-assisted indexing.** Make extraction an opt-in, versioned index over the text. Preserve message search independently. On conversations, K2 with a conventional window passed its pooled comparison. K2 with exchange framing was secondary. Gains varied by corpus and extraction consumed 21.6 GPU-hours for the wholly held-out corpus alone. A domain with supplied structured claims can use them directly, with provenance and scope checks. [008 tests][q8] · [Costs][r8] · [Reader dependence][q5p]

**Retrieval profiles.** Use the tested C5 pipeline with exchange framing as a quality reference for conversations. A lighter lexical path is reasonable where latency or resources dominate. Label that trade-off. The cold estimates were about 9.8 seconds for C5 with framing and 9 milliseconds for BM25 in this environment. The effect of adding the frame to a lighter pipeline is unmeasured here. Preserve tool outputs even when a prose filter omits them from ranking. [Timing data][t8] · [Estimator][cost8] · [Arms][arm8]

**Specialized search and caching.** Allow connected path selection when relations and identities are dependable. Allow bounded iterative search with clear tool semantics, and exact or partial-prefix caching where reuse warrants it. No particular traversal, cache or database needs to define the knowledge interface. [004B][r4b] · [005E][r5e] · [005D][r5d] · [006.7][r67]

## D. Leave these mechanisms out of V0

| Mechanism | Reason to withhold integration |
|---|---|
| Associative matrix as authority, hidden-state edit trigger | Interference, mistaken relations and answers after removal in the [matched continuation][r6]. The tested sparse controls were stronger. |
| Intermediate-layer injection, learned modular KV, compressed neural artifacts | [Injection][r64] and [adapter][r65] missed their joint goals. [C2][q67] passed the reliability margin at 6 and 24 documents, remained inconclusive at 48 and failed efficiency. [Alpha][rescore] exposed a transfer gap. Keep the line [closed][close]. |
| Claim-only retrieval | The [grammar][r5g] missed held-out wording. Claim-only ranking lost 0.104 on the [008 budget curve][q8], a secondary estimate. Retain the sources. |
| Heading-dependent graph as the universal retriever, structural sufficiency gate or automatic early stopping | [Narrative titles][r5d] broke graph entry. [Gating][r5a] missed absence and [early stopping][r5e1] discarded needed hops. |
| Default exchange-link expansion or replacement of earlier drafts with near-duplicates | [008 secondaries][q8] showed no clear gain from links and a loss from draft replacement. Preserve original versions. Exchange framing and factual supersession serve separate purposes. |
| Autonomous answers based on rank, confidence or citation presence alone | [007][r7] found weak calibration and failures with missing rivals. [Alpha replay][replay] found correct answers citing irrelevant delivered records. |

### Decision boundary

A neural encoder or reranker scores source material. It can be replaced without changing the historical record. The decision to exclude the tested neural memory mechanisms leaves neural ranking available. [Retrieval evidence][r4n] · [Memory close-out][close]

The strongest evidence supports exchange framing **on the tested conversation pipeline** and the assessment capabilities **within a controlled epistemic contract**. Source authority, explicit scope, versioning and inspectability are engineering judgments informed by observed failures. No experiment established that the proposed combination is production-ready. The [original mandate][genesis] remains the criterion for future substitutions. A mechanism should earn its place against a credible alternative on the same sources, reader, budget, lifecycle obligations and cost accounting.

[end]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[p7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PREREGISTRATION.md
[api]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/API.md
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[r5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/RESULTS-LLM.md
[alpha]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/README.md
[r5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/REPORT.md
[limits]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/NEXT.md
[r4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/REPORT.md
[r7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
[valid]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/docs/phase-ii.1-validity.md
[a6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-audit.md
[tele]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/TELEMETRY.md
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[plan7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PLAN.md
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[q5p]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/paid-analysis/paired-preregistered.json
[t8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.txt
[cost8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/neural.py
[arm8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/arms.py
[r4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/REPORT.md
[r5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/README.md
[r5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/RESULTS.md
[r67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/RESULTS.md
[r6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-continuation.md
[r64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/RESULTS.md
[r65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/RESULTS.md
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[rescore]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/RESCORE.md
[close]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/neural-memory-closeout.md
[r5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/RESULTS.md
[r5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/REPORT.md
[r5e1]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/REPORT.md
[replay]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/VERIFY-REPLAY.md
