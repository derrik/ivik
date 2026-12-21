# Final acceptance review: revised IVIK research report

**Reviewer.** Claude Opus 5.5, the reviewer the response calls "Opus". 20 December 2026.

**Reviewed.** The [revised manuscript](revised/) at commit `75bdcc47`: the [report](revised/REPORT.md), [response to reviewers](revised/RESPONSE-TO-REVIEWERS.md), [V0 recommendation](revised/IVIK-V0-RECOMMENDATION.md), [executive summary](revised/EXECUTIVE-SUMMARY.md), change log, PDF and [reproduction supplement](revised/reproduction/README.md).

**Measured against.** My [first review](PEER-REVIEW-OPUS.md): major concerns C1–C10 (O1–O10 in the response) and minor concerns 1–12 (OM1–OM12).

**Line references.** "L71" is line 71 of `revised/REPORT.md`. "V0 L9", "Summary L17" and "Response L18" are lines in the other revised files.

## 1. Verdict

**As an openly available technical report: accept.**
- No publication blocker remains.
- Nine major concerns are resolved. The tenth is resolved except for a personal byline, which only the project owner can decide.
- Every consequential revision I checked matches the primary evidence.
- The reproduction supplement works as described.
- I found no new material error.

**For formal academic peer review: not ready to submit as it stands.** The evidence would support a submission. Authorship and form would not. A venue would need named human authors who take responsibility for the work, with an AI-use statement in its required form. The 43-page report would also have to become a paper. Some venues would ask for more (§8).

| Concern in my first review | Status |
|---|---|
| C1. The exchange frame repeats a published result | Resolved |
| C2. The answering design lacks the comparisons that bear on it | Resolved |
| C3. The rules did not "earn inclusion by ablation" | Resolved |
| C4. Negative results that bear on V0 are missing | Resolved |
| C5. The benchmark's answer definition favours the frame | Resolved |
| C6. V0's default depends on a component V0 leaves off | Resolved |
| C7. No related work | Resolved |
| C8. The baseline reader was not told all the rules | Resolved |
| C9. Two confirmatory results depend on one or two corpora | Resolved |
| C10. Authorship, labelling and registration | Partially resolved. AI use, the missing human check and registration are disclosed. The personal byline is deferred to the project owner |

All twelve minor concerns are resolved (§5).

## 2. Independence

I wrote the first review, so I may be inclined to see my own concerns as answered. To guard against that, I checked the revision against archived files rather than against the response's account of them.

I am also not independent of the work:
- Claude Opus 5.5 is credited as co-author on all 16 commits that touch 007, 008 or Alpha.
- Claude-family models labelled the Alpha replies (L674).

Appendix C says that OpenAI Codex prepared this revision (L676). Git cannot confirm this, because the revision commit names only the project owner as author. As the revision itself notes, agreement among AI reviewers is not independent replication (L676).

## 3. What I checked

I ran the supplement's offline scripts and made read-only checks. No model, GPU or new experiment was used. `git status` was clean after every check.

| Check | Result |
|---|---|
| `sha256sum -c SHA256SUMS` in `reproduction/` | 7 of 7 files match |
| `counts.py` | Every assertion passes |
| `replay.py --full`: 100,000 permutations, 10,000 bootstrap draws, seed 8008, through the unmodified `r8/confirm.py` | 15 arms, 388 questions, 338 clusters. H1 +0.0423, H2 +0.0552, H3 +0.0201. "Frozen Holm decisions reproduced." S1–S12 match `confirm-test.json` |
| `export_008.py` against the original 008 caches | "Reconstructed outcomes match" |
| 002 reconstruction | Output is byte-identical to `samples/experiment-003/exp002-investigation.json` |
| 005E `manifest.py --check` | Passes over 1,498 files |
| Registration table (L661–668) | Each listed commit adds its plan or configuration together with its results |
| Links in the five revised documents and the supplement README | All 447 GitHub links, across 55 commits, resolve locally to the right kind of object. Every one of those commits is on `main`. All 54 relative links resolve |
| PDF (43 pages) | I read pages 1–3 in full. Every decimal in the Markdown report, summary and V0 document appears in the PDF. The only extra numbers in the PDF are axis labels |
| Withdrawn wording | None of these phrases remains, except where the response quotes a concern: "earned inclusion", "All five met that rule", "most directly transferable", "complementary failure modes", "detectable", "Three tests of a knowledge system" |
| Repository access | An HTTPS `git ls-remote` with an empty home directory and no credential helper returned `main` at `75bdcc47` |
| Positions the V0 document attributes to me | They match §6.2 of my first review |

### Consequential figures traced to primary evidence

| Revised figure | Where | Source checked | Agrees |
|---|---|---|---|
| Whole-store rates; H-full minus D-ext, e.g. −0.041 [−0.055, −0.028] in decision accuracy | §10, L364–385 | 007 `runs/heldout/summary.txt` | Yes |
| H-full rule ablations; supersession alone meets the criterion in both conditions | §10.1, L387–401 | Same | Yes |
| First rejection causes for 118 withheld answerable items, 43 from the date rule; 41 of those 43 also cite a visible sentence holding the value | §9.1, L343–362 | `counts.py`; my first-review outputs | Yes |
| Agreement-only replay, 0.888 / 0.017 / 0.228 | L362 | My first-review output, now described correctly (§6) | Yes |
| Errors by question group; 89 of the 96 fewer unsupported answers; true-premise and pair accuracies | L356 | `counts.py`; 007 `RESULTS.md` cell and pair tables | Yes |
| Changed-fact items 36 / 42 / 23 / 24 and Sonnet 40 / 44 / 23 | §5.1, L231–244 | `counts.py` | Yes |
| Aliases 31/50 against 15/50; 15 entities in 6 worlds; strict 0.625 against lenient 0.650 | L248 | 005G.2 `RESULTS-LLM.md` | Yes |
| 24-document t interval [−0.027, +0.002]; 40/69 against 67/69 after exclusions | L304–306 | My first-review output; `counts.py` | Yes |
| 468/480 agreement; batching 118/120 and 114/119 against a 0.98 gate; 3.7× faster; simulator within 13.2% | §8.1, L314–318 | 006.6 `analysis.txt`; 006.7 `DEVLOG.md`, `RESULTS.md` and `realrun.json` (the worst case is radix at 0.868) | Yes |
| Relabelled Alpha counts 95 / 60 / 44; −31.8 [−41.8, −21.8]; worlds ranging from −40.9 to −18.2 | L411 | `RESCORE.md`; per-world differences of −4 to −9 out of 22 items in `counts.py` | Yes |
| 2.52 s text and 0.21 s neural; compiling six misses takes 2.31 s | L417 | Alpha `PERFORMANCE.md` and `perf.json`. The 2.31 s is a preparation time, and L417 presents the sum as arithmetic | Yes |
| Label agreement 421/432; Fisher and McNemar values; verifier 107/123 and 396/474; 78 misses, 71 of them unkeyed | §11.2, L441–458 | Alpha.1 `agreement.json`, `subset.json` and `RESULTS.md`; `counts.py` | Yes |
| 008 table including C4 and published funes; C4 over C1 +0.003; C5 + E over funes +0.042 | L500–517 | `report-test.txt`; my first-review outputs | Yes |
| Results with each corpus removed; the 291 questions without shared sessions | L470, L521–543 | `counts.py`; my `a3_recompute.txt` | Yes |
| H2 by role of the first answer: +0.129, +0.040 and −0.016 | L549–551 | Same | Yes |
| Pi-sessions: 19 and 12 of 24 misses; found@8 from 76 to 90; held-out contrasts | L543 | `report-test.txt` and `report-test.json` | Yes |
| Timings of 53 ms, 80 ms, 11.2 s and 11.9 s; 55.2 and 21.6 GPU-hours | L565–567 | `report-test.txt` (cold column); 008 `RESULTS.md` | Yes |
| ShareGPT lengths 4,924 and 9,631 | L561 | `hits.tar.gz`. These are upper-middle values, as labelled, matching `r8/compare.py`. The run summaries average the two middle values and give 4,782 and 9,558 | Yes |

## 4. Major concerns

**C1. The main retrieval result repeats a published one. Resolved.**
- The abstract calls H2 "a controlled replication of funes" (L15), and the summary agrees (Summary L13).
- Related work credits funes v1.12.0, the announcement and the results card. It says that the 007 lesson "does not establish independent invention of this frame" (L71). The report claims no priority for component methods (L21).
- A prior-exposure paragraph gives the card's 69 → 87 on pi-sessions and 4,812 of 5,408 matching frames (L466).
- The 008 table now includes funes and C4, with a note on how characters are counted, 16,029 published against 27,383 charged (L500–517).

The authors leave my request to say how the frame was chosen marked unresolved (Response L18). I accept that answer. They report what the archive shows and make no claim of origin, which is all the concern required.

**C2. The answering design lacked the comparisons that bear on it. Resolved.**
- The report now states that the procedure "never required H-full to beat D-ext", gives the contrasts and reports the whole-store rates (L364–385).
- The cost of verification is now split by cause in §9.1, the abstract (L13), the summary (Summary L17) and the second page of the PDF.
- The V0 verification row no longer vetoes an answer for citing a later document. It states that the proposed policy "has no measured error rate" (V0 L63).
- The safety of H-full with model-parsed questions is reported as a post hoc approximation (L385).

**C3. The rules did not "earn inclusion by ablation". Resolved.**
- The H-full ablations are tabulated (L387–401).
- "Why the scope is narrow" explains that the test was built from the same contract (L401).
- Errors are counted for each question group (L356).
- Both disputed phrases are gone, and V0 now limits its support to "supersession most consistently" (V0 L36).

**C4. Negative results that bear on V0 were missing. Resolved.**
All four are in the main text:
- (a) changed facts lost in packaging (§5.1);
- (b) the privileged repair in 005D, with BM25's 0.692 restored (L199–201);
- (c) C4 over C1 (L515);
- (d) the A→B→A case, 6/10 → 0/10 (L439).

V0 carries (a) to (c) into its rows (V0 L47, L65, L67). It does not cite (d), but it requires restatements to be tracked (V0 L36). That gap does not block publication.

**C5. The benchmark's answer definition favours the frame. Resolved.**
- L549 states how recall-eval selects answer messages and reports 350 of 388 first answers as user turns or final reports.
- An exploratory analysis gives H2 by role (L551).
- The conclusion is now limited to "context for decisions and final reports in similar conversations" (L596).

**C6. V0's default depended on a component V0 left off. Resolved.**
This is one of the two remedies I proposed:
- By default V0 returns versioned evidence marked unassessed (V0 L9).
- It assesses only structured records the caller supplies, with declared coverage (V0 L30), and needs no automatic extraction (V0 L26).
- Claim indexing and free-text assessment are experimental (V0 L65–66).

**C7. No related work, so the contribution could not be judged. Resolved.** The report adds:
- a contributions statement (L19–21);
- a study guide (L42);
- related-work and comparability sections (L65–97);
- references (L696 onward).

**C8. The baseline reader was not told all the rules. Resolved.**
- The gain is now described as the effect of "the whole prompt and generation allowance" (L341).
- The summary credits "clearer rules and more room to reason" (Summary L17).
- Errors are given for each question group (L356).

**C9. Two of three confirmatory results depend on one or two corpora. Resolved.**
- §13.1 gives every result with each corpus removed (L521–543).
- L541 summarizes those results accurately.
- The abstract and summary call the frame's gain over a window small and dependent on the mix of corpora (L15; Summary L13–15).

**C10. Authorship, labelling and registration. Partially resolved.**

Resolved:
- AI use is disclosed (L674–676).
- The report states plainly that "No result relies on independent human validation" (L674). That was one of my two remedies, although the response lists it as unresolved (Response L57).
- The registration table names all six studies I listed, plus 006.2–006.3 (L661–668).

Open: the report has no personal byline. L674 leaves the owner to "confirm any personal byline and contributions before submission". For an open report this is the owner's decision. For formal review it blocks submission (§8).

## 5. Minor concerns

| Minor concern | Status and location |
|---|---|
| 1. Development and test questions overlap | Resolved. Corrected, with H1–H3 on the 291 questions that remain (L470) |
| 2. Some intervals are too narrow | Resolved. t intervals at L304 and in §9.1. The word "detectable" is withdrawn |
| 3. Evidence classes are barely used | Resolved. Defined at L38–40 and used to label results throughout |
| 4. The 008 table is incomplete | Resolved. C4 and published funes are added (L502–513) |
| 5. Error rates depend on the question mix | Resolved. Errors are given for each group (L356) |
| 6. A benefit of verification is missing | Resolved. Wrong values: 0.093, 0.077 and 0.031 (L385) |
| 7. Iterative search is undersold | Resolved (L166) |
| 8. A working absence signal is missing | Resolved, labelled exploratory and synthetic (L172) |
| 9. "Inexpensive" needs a qualifier | Resolved. The word is gone, lengths are tabulated and the conclusions note longer replies (L596) |
| 10. The PDF's second page | Resolved. Retitled "Three comparisons from separate studies". The verification panel adds the replay and the date-rule note |
| 11. Hard to follow without the repository | Resolved. Study guide (L42) |
| 12. Repository access | Resolved. Publicly readable (§3) |

## 6. Where the response corrects my first review

- **O2c, the verified reader without the date rule.** My replay dropped *every* citation check and required exact name matches. In that condition the date rule was the only citation rule that had rejected an answerable question, so the label was close, but it was imprecise. The revision describes the replay accurately: a sensitivity to the combined changes, recovering "about a third" of the added abstention, with caveats (L362).
- **O4b, "perfect extraction".** I said the 005D repair amounted to perfect extraction. The authors call it a privileged projection (L201). Their term is more exact, because the projection adds structure that no extractor would draw from the narrative. My conclusion still stands: even that repair did not restore path retrieval's lead.
- **O4c, fusion.** I proposed switching fusion off whenever the reranker is on. The authors keep it optional. The test shows neither gain nor harm, +0.003 [−0.016, +0.022], so their choice is defensible.

## 7. New concerns

I found no material scientific error. Two small points were introduced by the revision. Neither blocks publication:
- At L674, the sentence addressed to the project owner reads as an editorial note left in the text.
- At L356, "The last number is a pair measure" suggests that the other two are not. All three are pair measures. V0 L66 cites the 0.28 correctly.

## 8. Remaining blockers

**For an open technical report: none.** The owner has one decision to make before release: add a byline or remove the note at L674.

**For formal academic peer review:**

1. **Authorship and accountability.** A venue would need named human authors, a contribution statement and an AI-use statement in its required form. Appendix C says that OpenAI Codex drafted the synthesis and this revision, and that Claude models labelled the Alpha data. Venues commonly require human authors to take responsibility for all content and to disclose such use.
2. **Form.** A 43-page synthesis of about fifteen studies is a report, not a paper. My earlier suggestion still stands: base a paper on 005D, 007 and 008, whose scores rest on generated gold or the benchmark's own annotations, not on model labels. This concerns format. It is not a defect in the report.
3. **Venue-dependent requirements.** Some venues would also require:
   - independent human labels for any Alpha or Alpha.1 claim the paper keeps (the authors agree; Response L225);
   - an archived snapshot with a DOI;
   - anonymised materials for double-blind review, because every source link names the repository.

## 9. Not checked

- The content of the new external references, beyond those I read for the first review.
- PDF pages after page 3, except through the decimal comparison.
- Anything needing inference, training, hosted models or new timing runs.
- Whether OpenAI Codex prepared the revision. Git cannot show this.
- The other reviewer's concerns, except where they overlap mine. One of the authors' rebuttals to that review I checked in passing, and it holds: the 005E README matches its manifest hash (Response L114).
