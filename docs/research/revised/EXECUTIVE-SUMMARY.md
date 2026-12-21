# IVIK executive summary

**Revised technical report · Experiments 000–008 and Alpha · 20 December 2026**

[Manuscript](REPORT.md) · [V0 recommendation](IVIK-V0-RECOMMENDATION.md) · [Print edition](IVIK-Research.pdf) · [Response](RESPONSE-TO-REVIEWERS.md)

### What should a knowledge system return?

A search for a decision can find the proposal and miss the reply that rejected it. IVIK set out to keep a local, versioned history that different readers could use. Its experiments asked when to show a source, when to draw a conclusion and when to withhold one. [Founding brief][genesis]

### What held up

**Context helped locate sources.** On 388 test questions, showing the request, assistant report and next user turn around a hit improved the chance of finding an annotated message by 5.5 percentage points over bare hits and 2.0 over a neighbour window, averaged across character budgets. This replicates a [funes finding][intro]. The smaller gain depended on the corpus mix. The test measured retrieval only. [008 results][q8] · [Sensitivity][strat]

Extracting claims added 4.2 points over a window in the pooled comparison. The gain was uncertain without one collection, funes-memory. Extraction cost 55.2 GPU-hours. [Comparison][q8] · [Costs][r8] · [Sensitivity][strat]

**Checks can prevent errors and hide correct answers.** On complete synthetic evidence, giving the reader clearer rules and more room to reason cut unsupported answers from 34.0% to 14.0% of questions requiring restraint. A verifier cut that to 1.7%, but withholding on answerable items rose from 7.9% to 30.6%. A date check rejected 43 correct values. An exploratory replay requiring only agreement with a claim store withheld 22.8%. The replay does not validate a replacement. [007][t7] · [Rejections and replay][gate]

### What failed to transfer

Path search broke when document titles changed. A store of extracted statements helped one reader on average but missed many corrections even with perfect input claims. Learned document encoding missed its efficiency targets and lost ground on prose. Giving readers the assessed answer also helped an untrained control. [Narratives][t5d] · [Corrections][corr5] · [Reuse][q67] · [Alpha][rescoredata] · [Assistance][bq]

### What to build first

Return versioned evidence by default. Mark ordinary conversation search **unassessed**. Reserve a current-value judgment for explicit, structured questions with a defined set of sources and rivals. Keep generation optional, extraction experimental and the tested neural memory mechanisms out of V0. This is engineering judgment. The combined design has not been tested on real users’ histories.

[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[intro]: https://huggingface.co/blog/recall-eval
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[strat]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a3_recompute.txt
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[gate]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b2_007_gate.txt
[t5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[corr5]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/d1_005g2.txt
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[rescoredata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/rescore.json
[bq]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/report.json
