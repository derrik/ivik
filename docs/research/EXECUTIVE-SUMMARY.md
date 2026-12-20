# IVIK executive summary

**Research close-out · Experiments 000–008 and Alpha · 20 December 2026**

[Technical report](REPORT.md) · [V0 recommendation](V0-RECOMMENDATION.md) · [Print edition](IVIK-Research.pdf) · [Archive][end]

### The decision

Build IVIK around **versioned source evidence and an explicit account of what it supports**. A caller should be able to retrieve the source, see competing statements and understand why an answer was given or withheld. Keep search, extraction and generation replaceable. This follows the [original local-first brief][genesis].

### What earned that recommendation

**Context improved retrieval.** On 388 held-out recall-eval questions, showing a hit with its user request, assistant report and next user turn raised the mean rate of finding an annotated message by 5.5 percentage points over bare hits and 2.0 over a conventional neighbour window. Both comparisons passed the prespecified adjustment across the primary tests. The measure averages fixed character budgets. It says nothing directly about answer correctness. [008 protocol][p8] · [Results][q8]

**A useful answer needs a separate check.** In the synthetic complete-evidence test, a reader given explicit rules reduced unsupported answers from 34.0% to 14.0% of questions requiring restraint. Deterministic verification reduced that to 1.7%, while abstentions on answerable questions rose from 7.9% to 30.6%. Preserve access to the evidence when withholding an answer. [007 paired results][t7]

**Optional claims can improve retrieval.** Claim-assisted ranking gained 4.2 points with neighbour framing on the pooled budget measure. The gain was unresolved on the wholly held-out corpus alone. Extraction took 55.2 GPU-hours overall. Keep claims linked to original messages and make the cost explicit. [008 contrasts][q8] · [Costs and transfer][r8]

### Where the evidence stops

Template-specific paths failed on narrative documents. The learned compiler met a bounded reliability target but missed the caching efficiency criteria. In Alpha, giving the reader an answer-bearing assessment helped even the untrained control. These results support exchange framing for conversations, explicit checks for structured facts and optional assisted wording. They leave neural memory outside V0. [Chronicle][r5d] · [Compiler verdict][q67] · [Alpha.1 controls][br]

The studies do not establish end-to-end reliability on real users’ memories. **The proposed combination remains untested.** No V0 implementation or new experiment is part of this close-out.

[end]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[p8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/PREREGISTRATION.md
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[r5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/RESULTS.md
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
