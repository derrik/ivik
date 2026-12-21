# IVIK V0 architectural recommendation

**Proposed scope · Revised after review · 20 December 2026**

[Manuscript](REPORT.md) · [Executive summary](EXECUTIVE-SUMMARY.md) · [Print edition](IVIK-Research.pdf) · [Response](RESPONSE-TO-REVIEWERS.md)

### Decision

Return **versioned evidence by default**. A free-text question gets matching source spans, context, timestamps, scope and a clear indication that its factual status is unassessed. A separate structured operation can determine what the supplied records warrant. The caller must be able to obtain evidence even when a reader or verifier declines an answer.

This is a proposal. No study tested the combined design. The [original recommendation][origv], [Opus §6][opus] and [Carbon §6][carbon] are design inputs. Each table compares their positions in that order. **Every classification is engineering judgment.** Experimental results constrain the decision. Agreement among reviewers carries no evidentiary weight.

## A. Foundations

**Foundational** means every implementation should supply the behavior. The archive supports replaceability across backends. It establishes no exclusive database, graph, model, metric or storage layout. [Mandate][genesis] · [Adapter boundary][adr]

| Capability | Original / Opus / Carbon | Decision, evidence, cost and limit |
|---|---|---|
| Source authority and provenance | Core / core / core | Preserve local text, stable source and revision IDs, exact spans, author and provenance. Rebuild derived views. Valid quotes coexisted with extraction errors in [005G.2][q5l]. Storage, backups and migrations cost space. Provenance does not guarantee truth. |
| Time, revision and deletion | Core / core / core | Track observation time and applicable world time separately. Retain authorized historical versions. Invalidate deleted support, cached copies and affected in-flight answers. [005B][q5b] checks parity. [Alpha][limits] documents a send race and limits on erasure. Invalidation and audit cost grow with dependencies. |
| Search and no match | Core pipeline / lexical first / hybrid first | Require a replaceable, language-aware search path, clear tool semantics, source links, budget and truncation reports. [A0][r8] struggled across scripts. Indexing and segmentation cost resources. No match describes the search scope. |
| Separate outputs | Core / core / core | Expose evidence, assessment scope and status, any prose, assistance and verification independently. Account for ingestion, query and cache costs. [Assistance][bq] hid reader dependence. [Telemetry][tele] adds complexity and requires care with sensitive records. |

## B. Assessment depends on the input

**Workload-dependent.** The original design made assessment a default with a fallback. Opus would assess structured claims and use labels for some rules. Carbon would apply all rules on explicit keys. The revision requires evidence by default. It authorizes a value judgment only under a declared schema and coverage policy. No automatic claim extraction is necessary for V0.

### Entry conditions

The caller supplies authoritative structured records with source references, a subject, relation, relevant times and any required premise or linked keys. A schema can supply these deterministically. Require coverage of every visible version, competing assertion and dependency in the named scope. Report missing partitions and truncation. The result is relative to that scope. An incomplete or ambiguous mapping receives **unassessed** status. A scoped lookup with no support can return **unknown**. A retrieval miss cannot certify absence.

**Evidence and limits.** The extracted ledger scored 0.921 decision accuracy over the whole synthetic store versus 0.731 on five retrieved documents. Model parsing lowered the whole-store result to 0.882. [007][t7] motivates complete lookup. [Alpha][err] required supplied keys. The join between conversation retrieval and assessment remains untested.

| Capability | Original / Opus / Carbon | Decision, evidence, cost and limit |
|---|---|---|
| Visibility and supersession | Both / both / keyed | Use explicit observed and effective dates. Resolve only comparable sources under the declared policy. Track restatements. Extra history scans cost time. [007][t7] supports supersession most consistently. Visibility overlapped with date defaults. [Temporal precedent][bitemp] · [Zep][zep] |
| Conflict | Withhold / show rivals / keyed | Show equally current incompatible values with sources and decline a unique value. This policy requires scanning rivals. The [verified-reader ablations][t7] give weak incremental support. |
| Modality | Decide / label / keyed | Preserve proposal, hedge, assertion, denial and attribution. A caller-labelled proposal cannot establish a decision. [007][r7] tests that contract. Unreliable language-derived labels can suppress valid answers. |
| Premises and linked lookup | Decide / label, join / keyed | Check explicit premise fields and cite each required link. Return false premise only with contradiction. [Pair errors][r7] argue against inferring a premise silently. Multi-step lookup requires scope checks on each key and can fan out. |

## C. Retrieval and delivery choices

**Optional** means separable from the minimum service. **Workload-dependent** means the cost and justification depend on the data or latency budget. No specific model is required.

| Capability | Original / Opus / Carbon | Decision, evidence, cost and limit |
|---|---|---|
| Dense candidates and rank fusion | Core / optional / core | **Optional.** Start with a lexical reference such as BM25. In [004A][d4n] fusion helped shallow recall but hurt deep coverage. [C4 vs C1][rerank] added +0.003 [−0.016, +0.022] under reranking, post hoc. Vectors require an encoder, indexing time, memory and reindexing. |
| Prose filtering | Core / ranking / core | **Workload-dependent.** S1 gained +0.057 while also doubling pool depth. Deeper retrieval costs work. [Tool targets][roles] were rare. Keep tool results separately searchable and expose omissions. [S1][q8] |
| Cross-encoder | Core reference / switchable / selective | **Workload-dependent.** A reranker gained +0.109 in [C1 vs C0][rerank], post hoc. At pi-sessions scale cold estimates were 80 ms for lexical search, 11.2 s for C5 with framing and 11.9 s with claims as well. [Times][t8] depend on hardware and [reconstructed batches][cost8]. |
| Exchange frame and window fallback | Core for chat / chat / chat | **Workload-dependent.** Prefer the [funes frame][rel] for decisions and final reports on reliable turns. Keep the hit, deduplicate and expose truncation. A neighbour window is a fallback. [H2 and H3][q8] used a reranked pipeline. More characters than bare hits, mixed [subgroups][strat]. Other documents need their own boundaries. |
| Iterative search | Optional / client / optional | **Optional for clients.** Expose bounded calls with precise matching semantics. [004B][q4b] found gains for accurate tool descriptions and weak abstention for ranked iteration. Each call adds time and tokens. |
| Conventional prefix reuse | Optional / unspecified / optional | **Optional.** Exact or radix caches can save prefill on repeated prefixes. They use memory and require revision-aware eviction. [006.6][report66] found numerical differences. [006.7][sim67] depends on workload and simulation assumptions. |

Use C5 + E as a measured conversation reference. An unreranked fast profile with framing is a proposal. The archive supports no fixed CPU or GPU latency target for it. The familiar [window][small] and [fusion][rrf] methods remain replaceable.

## D. Generation and experimental options

**Experimental** means omitted from the proposed V0 feature set. It records a plausible use with insufficient validation. No new campaign is proposed here.

| Capability | Original / Opus / Carbon | Decision, evidence, cost and limit |
|---|---|---|
| Reader with explicit instructions | Optional / optional / optional | **Optional.** Label prose separately and preserve raw sources. [007 H2][t7] changed rules, reasoning space and token allowance together. Decoding adds cost. Reader understanding on real histories is unmeasured. |
| Verification | Strict checks / agreement / citations, optional strict | **Workload-dependent.** Require visible support for factual assertions and agreement with any scoped assessment. A citation is insufficient by itself. [007][r7] and [replay][gate] expose the coverage cost of vetoing an answer for any late citation. Checking every dependency can be expensive. The proposed policy has no measured error rate. |
| Answer-bearing assistance | Label / optional / optional | **Optional.** Mark the supplied conclusion. The [Alpha.1 control][bq] shows why a high assisted score cannot validate memory. Extra prompts and decoding can also introduce mistakes. Do not assume that [roles alone][br] preserve recency. |
| Claim indexing | Optional / experimental / experimental | **Experimental.** K2 with a window gained +0.042 in [H1][q8]. The [gain weakened][strat] without funes-memory. [Extraction][r8] cost 55.2 GPU-hours and requires updates. [005G.2][corr5] lost corrections in packages. Claims must retain source links. [Prior work][longmem] |
| Free-text assessment | Best effort / omit / experimental | **Experimental.** Query parsing, identity and claim extraction each require validation. Model parsing reached 0.28 false-premise pair accuracy in [007][r7]. [Alpha.1][br] missed unkeyed errors. Extraction accuracy on external conversations is unknown. |
| Path ranking | Optional / omit / structured only | **Experimental.** Even [privileged repairs][t5d] left no clear overall advantage. [Template paths][q5e] helped multi-hop recall. Index maintenance and expansion cost grow with connectivity. Keep exact joins over caller-supplied keys separate. |

An assessment describes what support exists at a given time. A reader can summarize it. If that reader fails to cite a necessary link, withhold the unsupported prose and preserve the evidence and the assessment. These are proposed semantics.

## E. Exclusions and remaining risks

**Excluded** means the tested approach lacks a defensible role in V0. Negative results apply to these implementations, tasks and comparators. A neural encoder that ranks source text is independent of neural storage or compiled memory.

| Mechanism | Original / Opus / Carbon | Decision, evidence, cost and limit |
|---|---|---|
| Learned modular key/value delivery | Exclude / exclude / research only | **Excluded.** [006.7][q67] passed the loss margin at 6 and 24 documents. Conflict errors concentrated at 48. Sequential encoding, cache size and misses hurt reuse. [Alpha][rescoredata] found a prose transfer gap. Keep this [line closed][close]. |
| Training-free injection and compression | Exclude / exclude neural memory / exclude | **Excluded.** [Injection][q64] and [compression][report66] lost accuracy. Smaller artifacts alone cannot justify model-specific serving code. |
| Associative store and logit edits | Exclude / exclude neural memory / exclude | **Excluded.** [Interference][q6] weakened abstention and forgetting. [Triggers][q6p] misfired across relations. Rollback metadata and routing remain necessary. |
| Claim-only search | Exclude / retain messages / exclude | **Excluded.** [S4][q8] lost annotated sources. Extraction and maintenance still cost work. |
| Pre-ranking exchange links or draft replacement | Exclude / omit paths / exclude | **Excluded.** [S6–S8][q8] show unresolved link gains and a loss for replacement. Expansion costs candidate slots. Retain searchable versions. Semantic updates are separate. |
| Structural absence gates and adaptive stopping | Exclude / no match / exclude | **Excluded.** [005A][r5a] and [005E][r5e1] missed absence and later hops. A fitted threshold needs domain-specific calibration. |
| Confidence, rank or a citation as sufficient warrant | Exclude / exclude / exclude | **Excluded.** [Calibration][q7] was weak and [citation replay][replay] found wrong support. Skipping checks saves work at an unknown error cost. |

### Example of the proposed boundary

A transcript records a proposed launch date and later approval. Ordinary search shows both turns, marked unassessed. A structured lookup can establish the date only if the approval, authority and relevant competing versions are in scope. Deleting that approval invalidates dependent answers. If only the proposal survives, the date is unconfirmed. This illustration is a design judgment.

[origv]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/V0-RECOMMENDATION.md
[opus]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/PEER-REVIEW-OPUS.md
[carbon]: https://github.com/derrik/ivik/blob/26a647055e5d1a6bb7d101ef5f233fcb958d0f87/docs/research/PEER-REVIEW-CARBON.md
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[adr]: https://github.com/derrik/ivik/blob/40529185c12ab292aacd0cefb232930a1bbb70cf/docs/decisions/003-interchangeable-candidates.md
[q5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/report.json
[q5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation/summary.json
[limits]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/NEXT.md
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[bq]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/report.json
[tele]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/TELEMETRY.md
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[err]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/RESEARCH.md
[bitemp]: https://homes.cs.aau.dk/~csj/Papers/Files/1994_jensenTR2051.pdf
[zep]: https://arxiv.org/abs/2501.13956v1
[r7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md
[d4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/analysis.depths.csv
[rerank]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/e1_c4c1.txt
[roles]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a1_frames_gold.txt
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[t8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.txt
[cost8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/neural.py
[rel]: https://github.com/huggingface/funes/releases/tag/v1.12.0
[strat]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a3_recompute.txt
[q4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/comparison.json
[report66]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.6/runs/heldout/analysis.txt
[sim67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/reuse.json
[small]: https://arxiv.org/abs/2407.01219v1
[rrf]: https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf
[gate]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b2_007_gate.txt
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
[corr5]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/d1_005g2.txt
[longmem]: https://arxiv.org/abs/2410.10813v1
[t5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[q5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/analysis.json
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[rescoredata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/rescore.json
[close]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/neural-memory-closeout.md
[q64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/runs/heldout/analysis-primary.txt
[q6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/mechanism/report.json
[q6p]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/lm-poc/report.json
[r5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/REPORT.md
[r5e1]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/REPORT.md
[q7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.json
[replay]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/VERIFY-REPLAY.md
