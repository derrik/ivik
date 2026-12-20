# Peer review: IVIK research report

**Manuscript:** [REPORT.md](REPORT.md), with [EXECUTIVE-SUMMARY.md](EXECUTIVE-SUMMARY.md), [V0-RECOMMENDATION.md](V0-RECOMMENDATION.md) and [IVIK-Research.pdf](IVIK-Research.pdf), at commit `8f1bd4f6`
**Date:** 20 December 2026
**Verdict:** Major revision

**Reviewer disclosure.** I am Claude Opus 5.5. The commits for Experiments 007, 008 and Alpha name the same model as co-author, and Claude models labelled Alpha's answers. I am not independent of this work in the way a conference requires. A person with no stake in the project should check at least concerns 1 to 4.

**How to read the numbers.** Unmarked figures come from the manuscript or from the archive file cited beside them. Figures marked † are my own calculations from archived per-question outputs. They are post hoc and exploratory, including those that favour the authors. I ran no models and changed no existing file. Appendix A gives the methods and lists what I did not check. "L" numbers are line numbers, in REPORT.md unless another file is named. Bracketed numbers refer to Appendix B.

**Terms.** *Decision accuracy* is the share of all questions handled correctly, by answering or by declining. *Unsupported answers* are answers given when the evidence does not justify one, as a share of the questions that should be declined. *Over-abstention* is the share of answerable questions that were declined. The *budget curve* is the share of questions whose annotated source message was returned, averaged over five reply lengths from 2,000 to 32,000 characters. *found@8*, the benchmark's own measure, counts a question when an annotated message is in the first eight hits.

## 1. Executive assessment

The manuscript's numbers are sound. Its interpretation needs substantial revision.

I recomputed the main results of Experiments 005G.2, 006.7, 007, 008 and Alpha.1 from the archived outputs, and they matched. All 247 source links resolve in the local repository. The authors also report things many papers leave out: an estimate that failed to replicate (L208), a contaminated training header (L194), a withdrawn audit (L267) and several null results.

Several results I tried to break held up:

- Experiment 008's three confirmatory tests were fixed before the test run and corrected for multiple comparisons. They survive regrouping the questions by session†.
- Overlap between development and test questions does not explain them†.
- The main contrasts in 005G.2, 006.7, 007 and Alpha.1 survive small-sample intervals, apart from two borderline statements (Section 4)†.
- The verified reader's low error rate does not depend on a question parser built from the generator's templates. I expected that it would†.

I found no fatal flaw. No experiment has to be discarded or rerun. Four problems prevent publication in the present form:

1. **The main retrieval result was already published, on the same benchmark.** Hugging Face's funes tool shows hits in the same three-part exchange frame, and the benchmark's announcement reports the gain. The authors' design notes record this. The manuscript does not.
2. **The recommended answering design is presented without the comparisons that bear on it.** Apart from a control that used perfect annotations, the best-scoring design in the archive was a rule-based check over the complete claim store. About a third of the extra abstentions blamed on verification come from one overly strict rule.
3. **The five assessment rules did not "earn inclusion by ablation".** The test was built so that removing most of them had to hurt. Ablations of the recommended design were planned, run and archived, and no document reports them. They do not support conflict checking, and they support premise checking only when the evidence is complete.
4. **Negative results that bear on V0 are missing.** The most important is that connected claim stores answered 23 or 24 of 50 questions about changed facts, where plain dense retrieval answered 42. Perfect extraction did not help.

There is also no related-work section, so a reader cannot tell what is new.

All of this can be fixed from the existing archive, without new model runs.

## 2. Independent interpretation of the strongest findings

### 2.1 What the evidence shows

These are in the order of weight I would give them.

**1. Judging a claim takes every relevant statement, not a short list of good ones (007).** Even a perfect rule-follower, given BM25's top five documents, produced unsupported answers at a rate of 0.081 (L257). The other half of this result is missing from the manuscript. A rule-based check over every extracted claim reached 0.921 decision accuracy, 0.031 unsupported answers and 0.132 over-abstention. The same check, limited to claims from the top five documents, managed 0.731, 0.087 and 0.453. The recommended verified reader, given those five documents, managed 0.709, 0.073 and 0.531 ([007 summary][s7] L28–29, L44). On two-hop questions, decision accuracy was 0.93 over the store and at most 0.07 over retrieved documents ([007 results][r7] L123, L134).

The limits are real. The worlds are synthetic, and the question parser was built from the generator's own templates ([mechanisms.py][m7] L46). When a model parses the questions, the store result drops to 0.882, 0.092 and 0.145.

**2. Showing context around a hit helps, and most of the gain does not depend on how the context is chosen (008).** The exchange frame adds 0.055 to the budget curve over bare hits. That holds when any one corpus is removed, when questions are regrouped by session, and when questions sharing a session with development questions are dropped†. A plain neighbour window adds 0.035, nearly two-thirds as much. The authors' development notes say it plainly: "Most of that gain is available without IVIK" ([DEV-FINDINGS][dev8] L121).

**3. Template success did not survive a change of document style (005D).** The same path selector went from 1.000 to 0.000 complete-path recall when documents became narratives with generic titles. The design varies question wording and document form separately, so the cause is clear. This is a valuable negative result, and the design is worth reusing.

**4. Independently encoded documents match text at small scale and fail where documents must be compared (006.7).** At 6 and 24 documents the compiled form stays inside the 0.05 margin, and this survives small-sample intervals†. At 48 documents accuracy falls by 0.075. More than half of that loss is in conflict questions, where it got 41 of 72 right against 70 of 72 for text ([006.7 results][r67] L81).

**5. A reader that has been handed the answer does not test memory (Alpha.1).** Given the assessed values, an untrained memory encoder scored 175 of 190 and the trained one 171. This control deserves wider use.

**6. Connecting extracted claims helps with identity and hurts with currency (005G.2, exploratory).** Claim stores did much better on aliases, pronouns and indirect references, and much worse on facts that later changed (concern 4).

### 2.2 What is new, what confirms earlier work and what is engineering

My literature search was brief. "New" means only that I found no earlier report.

| Finding | My classification | Nearest prior work |
|---|---|---|
| Exchange frame beats bare hits (008, H2) | Replication, with better controls than the original | funes and recall-eval [1–3] |
| Exchange frame beats a neighbour window (008, H3) | New comparison, small effect | Storage granularity in LongMemEval [4] and SeCom [5]; small-to-big chunking [6] |
| Claims as an index into messages (008, H1) | Confirms a known method on new data, with useful cost accounting | LongMemEval's fact-augmented keys, reported at +9.4% recall@k and +5.4% answer accuracy [4]; doc2query [7] |
| Ranking claims alone loses evidence (008, S4) | Confirms | LongMemEval: compressing into user facts "harms overall performance due to information loss" [4] |
| Incomplete evidence causes unsupported answers even with perfect reasoning (007, H6) | Partly new. The perfect-reasoner control isolates retrieval's share of the error | Sufficient Context [8] |
| A contract prompt reduces unsupported answers (007, H2) | Confirms, on a new controlled suite | RGB [9], CONFLICTS [10], abstention survey [11] |
| The five assessment rules | Engineering. Each idea is established | Bitemporal databases [12] and Zep [13] for visibility and supersession; FactBank [14] for modality; CONFLICTS [10]; CREPE [15] for premises |
| Checking answers against evidence | Engineering | RARR [16], ALCE [17] |
| Path retrieval collapses on narrative text (005D) | New as a controlled demonstration. The direction fits earlier work | HippoRAG 2 [18], GraphRAG-Bench [19] |
| Independently compiled documents (006.4 to 006.7) | Confirms, with unusually strict tests | Block-Attention [20], KVLink [21], CacheBlend [22], Cartridges [23] |
| Supplied values make the memory irrelevant (Alpha.1) | Useful control, possibly new | None that I verified |
| Scoring audit (000 to Benchmark V3) | Engineering | Not searched |

### 2.3 What Experiment 008 says about agent memory

It shows that an annotated source message is more likely to appear within a fixed amount of output. It does not show that an agent would understand the message, reason from it correctly or be justified in repeating it, because no answers were generated. The manuscript says this clearly (L381, L383). The trouble starts in the V0 document, which joins evidence about retrieval from real conversations to evidence about assessment from synthetic worlds (concern 6).

## 3. Major concerns, ranked by severity

None of these is a fatal methodological flaw. Concerns 1 to 7 and 10 block publication because they change what the manuscript may claim or must disclose. Concerns 8 and 9 are ordinary limitations that need clearer reporting.

### Concern 1. The main retrieval result repeats a published one, and the manuscript does not say so

*Blocks publication. Needs text changes and a re-analysis of archived results.*

**Claim.** The abstract says that "presenting a hit in its exchange improves access to annotated messages" (L15). L371 calls this "the result most directly transferable to conversation retrieval". The V0 document counts it as part of "the strongest evidence" (V0 L73). The manuscript defines the frame, arm E, at L307 and gives no source for it.

**Evidence.**

- **The frame was already public.** It shows a hit with the prompt that opened the exchange, the assistant's last message and the next prompt. This benchmark was written to test funes, which has shown hits this way since v1.12.0 on 10 November 2026 [1]. The benchmark's announcement on 9 December reports the effect: "Attaching the prompt that opened the exchange, the assistant's closing message, and the next prompt raises found@8 sharply on the coding-agent sets (but barely on sharegpt)" [2]. IVIK's design document was first committed a week later.
- **The authors had this information.** Experiment 008 downloaded the funes results card [3], which describes the frame in full. Their design document records that funes' framing "adds 15–30 points on the coding-agent sets" ([DESIGN][d8] L54–55). The same document credits arm E to "IVIK 007's H6 lesson" (L158–159), and the development notes label it "IVIK, from 007's H6" ([DEV-FINDINGS][dev8] L73). H6 concerns incomplete retrieval. It does not suggest this particular frame.
- **The two frames are nearly the same in practice.** I applied IVIK's rule to all 5,408 of funes' published hits. The same messages were shown for 89.0% of hits overall and 99.2% on pi-sessions†.
- **No corpus was blind to this design.** The manuscript treats pi-sessions as its one wholly held-out corpus (L301, L338–340). The funes card had already reported the frame's effect there: 69 of 100 questions found without it and 87 with it [3].
- **The like-for-like comparison is missing.** S11 and S12 compare funes with two other arms. The recommended arm, C5 + E, is never compared with funes, and the table at L325–334 has no funes row. In the archive, C5 + E finds 345 questions in the first eight hits and funes finds 347. C5 + E leads on the budget curve by 0.042 [0.011, 0.074]†, but part of that lead is accounting. Funes prints passages, yet it is charged for whole messages. Its mean reply is 16,029 characters as published and 27,383 as charged†. The only notice of this that I found is a comment in the [scoring code][ext] (L7–8).

**Why it matters.** Readers will take H2 for a discovery. It is a replication, and a useful one: it adds a length-controlled measure, paired tests and a neighbour-window control. But the announcement says that "funes was tuned on this dataset" [2], so "held out" describes IVIK's pipeline and not the frame. I cannot tell whether the authors reached the frame independently, and what is needed is the same either way.

**What would resolve it.** Cite the release, the announcement and the results card. Present H2 as a replication with added controls. Say how the frame was chosen and that its effect on every corpus was public. Add the funes row and the C5 + E contrast, with a note on character accounting.

### Concern 2. The recommended answering design is presented without the comparisons that bear on it

*Blocks publication. Needs archived results reported and wording corrected.*

**Claim.** "The recommendation under the prespecified decision rule for answering was a reader with deterministic verification" (L237). The abstract says strict verification has "an important cost in missed answers" (L15). The executive summary gives that cost as a rise in abstentions from 7.9% to 30.6% (L15 there).

**Evidence.** I use the manuscript's arms: the contract reader (L1), the verified reader (H-full), and the claim ledger (D-ext), which applies the rules to extracted claims without a reader.

| Mechanism | Evidence it sees | Decision accuracy | Unsupported | Over-abstention | In the manuscript? |
|---|---|---:|---:|---:|---|
| Contract reader | Complete package | 0.887 | 0.140 | 0.079 | Yes |
| **Verified reader (recommended)** | Complete package | 0.853 | 0.017 | 0.306 | Yes |
| Verified reader without the date rule† | Complete package | 0.888 | 0.017 | 0.228 | No |
| Claim ledger | Complete package | 0.895 | 0.029 | 0.190 | Yes |
| **Verified reader (recommended)** | BM25 top five | 0.709 | 0.073 | 0.531 | Over-abstention only |
| Claim ledger | BM25 top five | 0.731 | 0.087 | 0.453 | No |
| Claim ledger | Whole store | 0.921 | 0.031 | 0.132 | No |
| Claim ledger, questions parsed by a model | Whole store | 0.882 | 0.092 | 0.145 | No |

- **The decision rule never compares the two candidates, and the manuscript does not say so.** The rule selects the verified reader when verification helps and the ledger fails to beat the plain contract reader ([preregistration][p7] L87–91). The preregistration also promised to report "H-full against L1 and D-ext" with every hypothesis (L78–80). That comparison is archived ([007 summary][s7] L78–83). The manuscript tabulates both arms for complete packages but never compares them. With complete documents, the verified reader is worse on decision accuracy by 0.041 [0.028, 0.055] and on justified answers by 0.147 [0.115, 0.176]. It is better on unsupported answers by 0.012 [0.006, 0.019]. The study's own report says the ledger alone "has nearly the same safety" ([007 results][r7] L196). The manuscript drops that remark.
- **The best-scoring realistic arm is not reported.** The manuscript says the whole-store condition was run (L220) and uses it for ablations (L243). It never gives its rates.
- **Part of the cost comes from an overly strict rule.** The verifier rejects an answer if any cited sentence is dated after the question's year ([mechanisms.py][m7] L466), even when another cited sentence supports it. In one case the reader was asked who led a group as of year 4. It gave the right name and cited a year-0 sentence, but was rejected for also citing two year-6 sentences about the handover†. The rule rejected 43 answers to answerable questions. All 43 were correct, and 41 also cited a sentence that was visible at the time and contained the answer†. It rejected 8 answers to non-answerable questions, and the ledger check would have caught all 8†. Dropping the rule removes about a third of the added abstentions and all of the lost decision accuracy†.
- **The best argument for the authors' choice is also missing.** The verified reader stays safe without the template question parser. With a model parsing the questions and complete packages, its unsupported rate is 0.015†, against 0.073 for the ledger alone. It also had the lowest unsupported rate of any realistic mechanism in both conditions where it was tested. The manuscript shows this only for complete packages.

**Why it matters.** The abstract presents as a cost of verification what is partly a cost of this implementation. V0 L50 keeps "time" and "cited support" among the checks, with no warning. Readers also never see the best evidence for V0's own rule that a short ranked list cannot establish a value (V0 L28).

**What would resolve it.** Report the verified-reader and ledger contrasts and the whole-store rates. Say that the decision rule did not compare them. Split the abstention cost by cause in the abstract, the executive summary and the PDF's second panel. Revise V0 L50. A corrected verifier would need a fresh test before anyone claims its performance. For publication, an accurate account of the existing result is enough.

### Concern 3. The five rules did not "earn inclusion by ablation"

*Blocks publication. Needs archived results reported and wording corrected.*

**Claim.** "All five met that rule" (L243). "The following rules each earned inclusion by ablation on the tested contract" (V0 L32). Both statements follow the preregistered rule ([preregistration][p7] L71, L84–85). The problem is what that rule can show.

**Evidence.**

- **Much of the outcome was built in.** The answer key comes from the same contract, and modality, conflict and premise each have their own group of questions. Removing one of those rules has to break its own group. With perfect annotations, removing any of the three raises unsupported answers by exactly 0.167, with an interval of [0.167, 0.167] ([007 summary][s7] L131, L133, L134). That is one group in six. The preregistration itself calls this result a "construct check" (L75–76). With extracted claims the changes are 0.158, 0.133 and 0.160. These figures describe the mix of questions. They do not show how much each rule would matter in use.
- **The ablations of the recommended design disagree, and no document reports them.** The [plan][pl7] promised them "inside H-full" (L84–90). They were run and archived ([007 summary][s7] L135–139, L150–154). The preregistration applied its rule only to the ledger, so leaving them out broke no commitment. But they are the evidence about the design that was recommended.

| Rule removed | Claim ledger, complete package (reported) | Verified reader, complete package (not reported) | Verified reader, BM25 top five (not reported) |
|---|---|---|---|
| Visibility | −0.013 / +0.017 ✓ | −0.004 / 0.000 ✓ | −0.001 / −0.002 |
| Modality | −0.088 / +0.158 ✓ | −0.008 / +0.017 ✓ | −0.006 / +0.010 |
| Supersession | −0.104 / 0.000 ✓ | −0.088 / 0.000 ✓ | −0.031 / 0.000 ✓ |
| Conflict | −0.057 / +0.133 ✓ | **+0.009 / +0.006** | **+0.013 / +0.002** |
| Premise | −0.058 / +0.160 ✓ | +0.002 / +0.023 ✓ | **+0.009 / +0.004** |

Each cell gives the change in decision accuracy, then in unsupported answers. A tick means the change meets the authors' own necessity rule. In the recommended design, conflict checking does not meet it in either condition, and only supersession meets it in both. With retrieved documents, removing the premise check *improves* decision accuracy by 0.009 [0.004, 0.015], and removing the conflict check improves it by 0.013 [0.001, 0.026]. The conflict gain does not survive a small-sample interval. The premise gain does†.

A likely reason is that the reader's prompt already contains these rules, so the check repeats them. That would make them partly redundant in this design and not useless in general.

- **Conflict is where errors remain.** The verified reader's 1.7% is eight errors, all on conflict questions: 8 of 80, or 10%†. The ledger's 14 errors are also all on conflict questions, or 17.5%†. The average hides this.

**Why it matters.** Section B of the V0 document rests on this claim. The evidence supports something weaker: the implementation follows its own contract. Whether the rules help on real text is untested. The manuscript half-concedes this, noting that the perfect resolver "cannot independently establish that these rules suit every domain" (L253). The V0 document limits its claim to "the tested contract" (V0 L32) but never says that the test was built around the same rules.

**What would resolve it.** Report the verified-reader ablations. Replace "earned inclusion by ablation" with wording such as "required by the chosen contract, and shown to work on a synthetic test". Add error counts for each group of questions.

### Concern 4. Negative results that bear on V0 are missing

*Blocks publication. Needs archived results reported.*

**Claim.** The authors "retained negative and inconclusive results" (L34). They retained many. Four that affect V0 are absent.

**Evidence.**

**(a) Connected claim stores fail on facts that changed (005G.2).** These are correct answers on the 50 questions about a relation that a later document had changed, with a 256-token package.

| Evidence given to the reader | Local reader | Sonnet reader | Package contained the needed facts |
|---|---:|---:|---:|
| BM25 sentences | 36 | 40 | 42 |
| BGE sentences | 42 | 44 | 50 |
| Connected store, extracted claims | 23 | 23 | 25 |
| Connected store, perfect claims | 24 | not run | 26 |

The study's report says in bold, "Stores lose on corrections, even the gold store", and calls it "a packaging or selection weakness, not an extraction one" ([005G.2 results][r5l] L199–203). The manuscript reports only the average gain (L152). It also calls the Sonnet contrast "unresolved" at +0.073 (L154). That average hides a gain of 0.114 [0.029, 0.186] on all other questions and a loss of 0.340 on these†.

**(b) Perfect extraction does not restore path retrieval's lead (005D).** The manuscript says the narrative failure "diagnoses a dependence on headings", and that graph methods with independent identification "remain a separate question" (L128). The authors answered much of that question. They added a heading for every entity and a canonical sentence for every relation, which amounts to perfect extraction. The primary path selector then reached 0.735 recall, below BM25's 0.758 and BGE's 0.798. The best path variant drew level, at 0.796. Path variants did find more multi-hop evidence than plain search, at best 0.29 against BM25's 0.19, but far less than the 1.00 they reached on templates ([005D tables][t5d]). Their report concludes that "Repairing extraction would not restore the Pathfinder's lead at T256" ([005D results][r5d] L258–259). The manuscript also gives BGE's 0.748 and MiniLM's 0.702 on narratives without BM25's 0.692. The report warns that the neural advantage is over Pathfinder, "not over lexical retrieval" ([005D results][r5d] L324).

**(c) Dense retrieval and fusion added nothing under the reranker (008).** Adding dense candidates and rank fusion to BM25 plus the reranker (C4 against C1) changed the test curve by +0.003 [−0.016, +0.022]. Both arms found 294 questions, with 13 gained and 13 lost†. The development gain had been 0.022 ([DEV-FINDINGS][dev8] L67–68). The study's own table lists both arms, but no document states the contrast, and the manuscript's table omits C4. Even so, L371 cites "complementary failure modes", and V0 L17 lists both retrievers and fusion, with only the general caution that "Individual ingredients have unequal evidence". Fusion was mixed in 004A as well. Adding BM25 to MiniLM improved the first line returned but found fewer complete paths at 8 and 16 lines (L88–91).

**(d) Labels without values broke the restatement case (Alpha.1).** When a fact goes from A to B and back to A, the text reader answered 6 of 10 correctly from memories alone. It answered 0 of 10 when it also saw role labels ([Alpha.1 results][ra1] L120). The sample is tiny, but it is the only direct test of showing labels without values to a reader on this case. The manuscript cites restatement handling as a feature (L275). The same labels helped elsewhere, for example raising conflicts from 4 to 10 of 10, so the problem is how a restatement is worded and not labels in general.

**Why it matters.** Each result changes a V0 decision. Result (a) argues against using a claim store to find a current value unless it returns every claim for that subject and relation. Result (b) undercuts V0's condition for allowing connected paths, "when relations and identities are dependable" (V0 L56). Result (c) means the test on real conversations gives no support for two listed ingredients. Result (d) is a warning about how assessments are worded.

**What would resolve it.** Put (a) and (b) in the main text, (c) among Experiment 008's controls as a post hoc result, and (d) in Section 11. Carry each one into V0's "Basis and limits" column.

### Concern 5. The benchmark defines answers in a way that favours the frame

*Blocks the transfer claim. Needs text changes and a re-analysis.*

**Claim.** The exchange frame is "the result most directly transferable to conversation retrieval" (L371).

**Evidence.** recall-eval chooses its answer messages partly by role. For a decision it is "the user's message stating it". For an investigation it is "the agent's message reporting the result" [24]. The frame adds exactly those roles. In 350 of 388 test questions (90%), the first answer message is a user turn or the exchange's final report†. Those two roles make up only 28% to 55% of the prose messages in the coding corpora†. On the other 38 questions the frame did not help: −0.016 [−0.053, +0.026] against bare hits†. That group is too small to show harm or benefit. The prose filter is favoured in the same way, since only 2 of the 388 first answer messages are tool outputs†.

**Why it matters.** People do ask about decisions and reported outcomes, so the gain is not an artefact, and the benchmark documents its rule openly. But the size of the gain depends on the mix of questions. Questions about a command's output or an intermediate step could behave differently. The manuscript does not mention the rule.

**What would resolve it.** State how the benchmark defines an answer, and report the gain by the role of the answer message. Limit the claim to questions about user decisions and agent-reported outcomes.

### Concern 6. V0's default response depends on a component V0 leaves off

*Blocks the architecture section. Needs text changes.*

**Claim.** The default response is "source evidence plus a bounded assessment" (V0 L9). Claim extraction is "opt-in" (V0 L52).

**Evidence.** Apart from the annotation-based control, every rule-based result in 007 relied on claims extracted beforehand. Without claims there is nothing to check, and V0 agrees: with no reliable key, "mark the assessment as unavailable" (V0 L28). So under V0's own defaults, the assessment of an ordinary conversation would be unavailable unless the caller supplied structured facts, as in Alpha (L269).

The accuracy of extraction has not been measured on real conversations (L381). The synthetic signs are mixed. Extraction did well in 005G.2, with precision 0.933 and recall 0.911 (L144). But the ledger's over-abstention rose from 0.050 on development wording to 0.190 on held-out wording ([007 results][r7] L154–156).

**Why it matters.** The manuscript says openly that the combination is untested (L15; V0 L73). It does not say that, as specified, the assessment would be unavailable for most ordinary conversation.

**What would resolve it.** Say which inputs V0 can assess on its first day. Either limit assessment to structured facts supplied by the caller, or make extraction part of the default and list its accuracy on real text as an open requirement.

### Concern 7. There is no related work, so the contribution cannot be judged

*Blocks publication. Needs text.*

**Claim.** The manuscript does not say which of its findings are new. It cites one external paper, for a side experiment (L176).

**Evidence.** Section 2.2 lists close prior work for most findings. Three omissions matter most. The first is the funes frame [1–3]. The second is LongMemEval [4], which tested storage granularity, fact-based keys, knowledge updates and abstention. The third is the work on independently encoded documents [20–23], which covers the same idea as Experiments 006.4 to 006.7. A search of the repository's Markdown finds no mention of LongMemEval, LoCoMo, KVLink, Block-Attention or GraphRAG. CacheBlend appears in one planning note.

**Why it matters.** A conference reader cannot separate discovery from confirmation. The omission also undersells the work, because agreement with independent results would make several findings more credible.

**What would resolve it.** Add a related-work section and an explicit list of contributions. For a conference paper I would build on three results:

- the length-controlled replication with a window control (008)
- the complete-evidence result with its perfect-reasoner bound (007)
- the paired template-to-narrative design (005D)

The other studies fit better in a technical report.

### Concern 8. The contract prompt was compared with a reader that was not told all the rules

*Significant. Needs text changes and counts per question group.*

**Claim.** "Against baseline it improved decisions by +0.139 [+0.116, +0.161] and cut unsupported answers by −0.200" (L235).

**Evidence.** The [baseline prompt][prompt] asks for an answer "as of the stated year" and says to abstain if it cannot be established (L7–18). It never says that hedged or quoted statements do not count, that equally current conflicts call for withholding an answer, or that documents dated later must be ignored. The contract prompt says all three ([mechanisms.py][m7] L350–383). The contract reader also gets a reasoning field and a limit of 600 tokens, against 96 (L57–58).

On the three question groups covered by those extra rules, unsupported answers fell from 131 to 42 of 240†. On the other three they went from 32 to 25 of 240†. Within those, false premises went from 15 to 14 of 80 and absent evidence from 5 to 6, although the contract covers both.

**Why it matters.** The result shows that a reader follows rules better when it is given them and has room to reason. It cannot say which of the two mattered, and the gain is not general across kinds of question.

**What would resolve it.** Say this in Section 9 and the executive summary, and add the counts for each group.

### Concern 9. Two of the three confirmatory retrieval results depend on one or two corpora

*Significant. Needs a re-analysis of archived results.*

**Claim.** Of H1 to H3, "All passed" (L311).

**Evidence.** H1 tests claims as an extra index, with a neighbour window around each hit. H2 tests the exchange frame against bare hits, and H3 tests it against the window. All entries are gains on the budget curve†.

| Corpus (questions) | H1: claims, with window | H2: exchange over bare hits | H3: exchange over window |
|---|---:|---:|---:|
| funes-memory (120) | +0.097 | +0.062 | +0.005 |
| ShareGPT, both languages (100) | +0.032 | 0.000 | −0.002 |
| SWE-chat Chinese (50) | −0.004 | +0.092 | +0.048 |
| SWE-chat Portuguese (18) | −0.067 | +0.033 | +0.011 |
| pi-sessions (100) | +0.030 | +0.088 | +0.048 |
| **Pooled (388)** | **+0.042** | **+0.055** | **+0.020** |
| Without funes-memory | +0.018 [−0.014, +0.050] | +0.052 [+0.028, +0.080] | +0.027 [+0.006, +0.049] |
| Without pi-sessions | +0.047 [+0.012, +0.081] | +0.044 [+0.022, +0.068] | +0.010 [−0.009, +0.029] |

H2 is solid. Without funes-memory, H1 falls by more than half and its interval includes zero. Without pi-sessions, H3 falls by about half and its interval also includes zero. H3 is also unresolved without the Chinese SWE-chat set, at +0.016 [−0.002, +0.033]. Removing a corpus also removes data, so this shows dependence and not the absence of an effect.

Some practical gains are small. Counting only the first eight hits, the exchange frame and the window are level, at 345 and 343 questions. With the exchange frame already in place, claims add 0.018 [−0.015, +0.052] once funes-memory is removed†. Claims also help mainly when output is generous: exact tests give p = 0.001 at 16k and 32k characters, and nothing below 0.05 at 2k, 4k or 8k†.

**Why it matters.** The test resamples questions, so it speaks to more questions from these corpora. It does not speak to new users or tools. The manuscript notes some reversals (L342) but not that two of its three confirmatory results lean on particular corpora.

**What would resolve it.** Report results with each corpus removed beside the pooled ones. Describe H3 as small and corpus-dependent.

### Concern 10. Authorship, labelling and registration need disclosure

*Blocks publication wherever AI use must be disclosed. Needs text, and ideally a small human check.*

**Claim.** The manuscript has no author list and no statement on AI use. It says that Alpha's labels have "no independent human reference" (L293).

**Evidence.**

- Seventy-eight of 177 commits name Claude Opus 5.5 as co-author. That includes 16 of the 17 commits that touch Experiments 007 and 008, Alpha and this folder. The exception is the commit that added the manuscript. ICLR 2026, for example, required authors to disclose any use of a language model [25].
- The labelling protocol says "The user spot-checks a random sample" ([LABELS][lab] L19). I found no record of whether this happened.
- The preregistrations are commits in the authors' own repository. For six studies, the plan and the results first appear in the same commit, so Git cannot show which came first. The manuscript says so for Alpha and Alpha.1 (L424). It does not for Phase II.1, the first 004A tournament, 005G.1 or the 006 continuation. For the other studies I checked, the plan was committed first.

**Why it matters.** One model family helped to build, label and now review this work. Its blind spots may be shared, and I would not see them either.

**What would resolve it.** Add an authorship and AI-use statement. Name all six studies. Have a person label a blind sample of Alpha answers, or state that no human check exists.

## 4. Minor concerns and presentation

1. **Development and test questions overlap.** L303 reports that no test questions or gold messages informed development. In fact 34 of the 388 test questions share an answer message with a development question, and 97 share a session†. This does not explain the results. Without those 97 questions, H1 is +0.035, H2 +0.055 and H3 +0.027, and all three intervals still exclude zero†. The sentence should be corrected.
2. **Some intervals are too narrow.** Several studies resample 5 to 12 worlds, and standard methods over-reject with so few clusters [26]. I recomputed the main contrasts with t intervals, and the main conclusions hold. Two borderline statements do not. The 24-document edit-following deficit that L208 calls "detectable" becomes −0.013 [−0.027, +0.002]†. The verified reader's loss of decision accuracy (L235) becomes −0.033 [−0.074, +0.008]†.
3. **The evidence classes are defined and then barely used.** L19–24 defines four. "Confirmatory" and "bounded observation" never label a result. Tag each table with its class.
4. **The Experiment 008 table is incomplete.** It omits C4 and funes, although S1, S11 and S12 depend on them.
5. **Error rates depend on the mix of questions.** The unsupported-answer rate averages six equal groups. Real traffic will have a different mix, so the rates need a breakdown by group.
6. **A benefit of verification is missing.** With BM25's top five documents, the baseline reader gave a wrong value on 9.3% of answerable questions, the contract reader on 7.7% and the verified reader on 3.1%†.
7. **Iterative search is undersold.** In 004B, iterative exact-phrase search with an accurate tool description had the best overall score of ten arms (93.8%) and abstained correctly on 24 of 25 questions ([004B report][r4b] L58, L73). L95 reports the gain but illustrates abstention only with iterative MiniLM's collapse. The lead did not last in later studies (0.818 in 005C and 0.887 in 005E.4).
8. **A working absence signal is missing.** L101 says a structural gate caught no unanswerable questions. The same study found that a similarity threshold fitted on development data reached 0.923 balanced accuracy, in a post hoc check ([005A report][r5a] L140–146).
9. **"Inexpensive" needs a qualifier (L371).** The frame adds almost no compute, but it lengthens the median reply from 11,064 to 15,702 characters.
10. **The PDF's second page is titled "Three tests of a knowledge system".** No system was tested as a whole (L15). Its panel on the cost of verification needs the correction in concern 2.
11. **The text is hard to follow without the repository.** Project names and arm codes carry much of the argument. A table listing each study's question, sample, primary outcome and result would help more than further prose.
12. **Repository access.** Every source link points to one GitHub repository. Confirm that reviewers can open it, or archive a snapshot with a DOI.

## 5. Claim-by-claim audit

| # | Claim and location | Finding | Basis |
|---:|---|---|---|
| 1 | Performance depends strongly on the form of the source (L15) | **Supported**, mainly for heading-seeded graphs | The path selector fell from 1.000 to 0.000. BM25 lost 0.048 ([005D results][r5d] L139–141) |
| 2 | A connected chain can answer a different question (L11) | **Supported** as an observed failure | 005E.4 error analysis. The failures cluster on one question type |
| 3 | Explicit rules reduce unsupported answers (L15, L235) | **Supported, narrower than stated** | One reader, and a comparator that was not told all the rules. No gain on false premises or absent evidence (concern 8) |
| 4 | Strict verification has an important cost in missed answers (L15) | **Partly supported** | About a third of the added cost comes from one overly strict rule (concern 2) |
| 5 | The preregistered rule recommends a verified reader (L237) | **Accurate but incomplete** | The rule never compared it with the claim ledger (concern 2) |
| 6 | All five capabilities are necessary (L243); each "earned inclusion" (V0 L32) | **Not supported** as a reason for inclusion | Largely true by construction, with contrary ablations unreported (concern 3) |
| 7 | A short list cannot certify a claim (L255–257) | **Supported and understated** | The whole-store result is missing (Section 2.1) |
| 8 | Self-reported confidence discriminates weakly (L259) | **Supported** for one reader | AUROC 0.591 [0.536, 0.643] |
| 9 | Exchange framing beats bare hits (H2) | **Supported**, as a replication | Robust to every check I ran (concerns 1 and 5) |
| 10 | Exchange framing beats a neighbour window (H3) | **Supported when pooled**, small | Leans on pi-sessions and Chinese SWE-chat (concern 9) |
| 11 | Claim-assisted ranking gains 4.2 points (H1) | **Supported when pooled** | Leans on funes-memory (concern 9) |
| 12 | Framing is the result most transferable to conversation retrieval (L371) | **Not shown** | Answer roles match the frame in 90% of questions (concern 5) |
| 13 | Lexical and dense retrieval have complementary failure modes (L371) | **Not supported** as a reason to combine them | No net gain from fusion under the reranker (concern 4c) |
| 14 | Connected claims improved accuracy (L152) | **Supported on average, incomplete** | Reverses on changed facts (concern 4a) |
| 15 | The narrative failure diagnoses a dependence on headings (L128) | **Mostly supported, incomplete** | Headings explain 0.694 of a 0.944 loss. Perfect extraction still leaves 0.208 ([005D results][r5d] L119–121) |
| 16 | The compiler met its reliability margin at 6 and 24 documents (L204–208) | **Supported** | Holds with t intervals† |
| 17 | The compiler missed its efficiency criteria (L214) | **Supported for this implementation** | 4 of 12, 8 of 12 and 1 of 12 reproduce. It still fails without the popularity-oracle control† |
| 18 | The compiler did not carry over to Alpha's memory answers (L267, L285) | **Supported** | −31.8 points in Alpha. In Alpha.1, −24.7 [−34.1, −15.3] when resampling whole worlds† |
| 19 | With values supplied, training makes no resolved difference (L289) | **Supported** | −2.1 points [−7.5, +3.3] at the level of worlds† |
| 20 | No test gold messages informed development (L303) | **Inaccurate as worded, harmless** | Minor concern 1 |
| 21 | The proposed combination is untested (V0 L73) | **Accurate** | The authors deserve credit for saying so plainly |

## 6. Independent recommendation for IVIK V0

### 6.1 In brief

Build V0 as an evidence service first:

1. Keep every source message with its versions, origin and observation time.
2. Search with BM25, and rerank where latency allows. Return each hit with its surrounding turns and a link to the source.
3. For facts supplied as structured claims, look up *every* claim for that subject and relation. Return the current value, its sources and any rival values, as of the requested time.
4. Mark everything else "not assessed", and return an explicit "no match" when nothing fits.

Leave claim extraction, graph paths, generated answers and neural memory out of the default.

This is close to the manuscript's proposal. We agree on the source record, context around hits, complete lookup for identified keys, evidence before answers, and excluding neural memory and confidence-based answers. The differences are in the table.

### 6.2 Component by component

| Component | Manuscript's V0 | My V0 | Reason |
|---|---|---|---|
| Versioned source record | Include | Include | Agree. It is engineering judgment, as the manuscript says |
| Cross-encoder reranking | Include | Include, switchable | The largest isolated gain: +0.109 [+0.076, +0.142] over BM25†. It costs about 10 seconds per cold query on CPU |
| Prose filter | Include | Include for ranking. Keep tool output searchable on request | +0.057 together with a deeper pool (S1). The benchmark rarely asks about tool output |
| Dense candidates and fusion | Include | Optional. Off when the reranker is on | +0.003 under the reranker on test†. Both can help without a reranker. Fusion found 203 development questions against 186 for BM25 ([DEV-FINDINGS][dev8] L64–66), and BGE beat BM25 by 0.056 on synthetic narratives ([005D results][r5d] L143) |
| Context around a hit | Exchange frame | Exchange frame where turns are reliable, otherwise a neighbour window | Having context matters more than which kind |
| Visibility and supersession | Rules that decide the answer | Same, for structured claims only | Supersession is the one rule that mattered in every ablation I could check |
| Conflict | Show rivals and withhold a single value | Same: return every equally current value with its source | It follows from returning evidence, although the ablation support is weak (concern 3) |
| Modality and premise | Rules that decide the answer | Show as labels. Do not withhold on them by default yet | No test on real text. With a model parsing the question, the ledger declined only 61% of false-premise questions over the whole store ([007 summary][s7] L50) |
| Claim extraction | Opt-in index | Experimental, off by default | See 6.3 |
| Connected paths over text | Allowed when relations are dependable | Leave out | See 6.3 |
| Lookup across linked claims | Implied | Include, inside the claim store | Two-hop decision accuracy was 0.93 over the store and at most 0.07 over retrieved documents (007) |
| Iterative search | Optional, bounded | Leave it to the client. Describe the tool accurately and support "no match" | In 004B, exact-phrase search abstained correctly on 24 of 25 questions. Iterative ranked search managed 9 and 6 |
| Generated answers | Optional, with five checks | Optional, with one check: agreement with the claim store | The date check rejected 43 correct answers (concern 2) |
| Neural memory | Exclude | Exclude | Agree. I would lead with a different reason (6.3) |
| Answers from rank or confidence alone | Exclude | Exclude | Agree |

### 6.3 The four contested components

**Epistemic assessment: include it, but narrower, and only over complete claim sets.** This is the most distinctive part of the design. Its best evidence is the whole-store result, where completeness did the work. V0 already asks for every relevant version and rival (V0 L19, L28), but it does not cite that result. I would let visibility and supersession decide what counts as current. Visibility is a plain filter on dates, and supersession had a clear effect wherever it was tested. When claims conflict, return them all. Show hedging and premise problems as labels for now. Premise checks depend on how well the question was parsed, and neither rule has been tried on real text. Error rates on real hedged and false-premise questions would settle whether they should block an answer.

**Intelligent acquisition: keep claim extraction experimental and off by default.** The manuscript treats it as an optional search index. I would be stricter, for three reasons. Its retrieval gain rests largely on one corpus. It cost 55.2 GPU-hours. And claim stores lost badly on changed facts, even with perfect extraction. It also has a second role the manuscript does not separate: assessment needs claims. Extraction should earn that role through a hand-checked accuracy test on real conversations. Until then, never use extracted claims to decide the current value of a fact without showing the source messages.

**Connected retrieval: leave graph paths out, and keep links in the claim store.** The manuscript would allow path selection when relations and identities are dependable. The authors tested close to that condition in 005D. Overall, the best path variant only drew level with plain dense retrieval. Some variants found more multi-hop evidence, which keeps the question open but is too little to build on. In 008, adding exchange links gave no clear gain overall (S6, S7). On pi-sessions, with the exchange frame in place, links lowered the curve by 0.046 [0.010, 0.088]†. Following links between structured claims is a different operation, and it worked well in 007. I would reconsider graph paths if they clearly beat plain retrieval on multi-hop questions over real documents.

**Neural memory: leave it out, mainly because it fails at comparing documents.** The manuscript gives three reasons: an inconclusive result at 48 documents, failed efficiency and a transfer gap in Alpha (V0 L63). The efficiency verdict is fair but tied to this implementation. Documents were compiled one at a time, because faster batching missed an answer-agreement threshold (L212), and the main test allowed a 4 GB cache. I would lead with something the manuscript leaves out: more than half of the 48-document loss was on conflict questions, which are what IVIK exists to handle. Alpha.1 points the same way. The compiled memory got none of 20 conflict questions right on its own, against 9 for text ([Alpha.1 results][ra1] L104–105). A better cache would not fix this.

## 7. Required revisions before publication

"Report" means the result is already in an archived analysis file. "Re-analyse" means it can be computed from archived outputs. None needs a new model run.

| # | Revision | Concern | Kind of work |
|---:|---|---:|---|
| R1 | Credit the exchange frame to funes and recall-eval. Present H2 as a replication with added controls, and say how the frame was chosen | 1 | Text |
| R2 | Add funes and C4 to the 008 table. Add the C5 + E contrast with funes and a note on character accounting | 1, 4 | Re-analyse |
| R3 | Report the verified-reader and ledger contrasts and the whole-store rates. Say the decision rule did not compare them | 2 | Report |
| R4 | Split the cost of verification by cause. Correct the abstract, executive summary, PDF and V0 L50 | 2 | Re-analyse |
| R5 | Report the ablations inside the verified reader. Replace "necessary" and "earned inclusion". Add errors per question group | 3, 8 | Report |
| R6 | Add the four missing negative results | 4 | Report; (c) re-analyse |
| R7 | State how recall-eval defines an answer. Give the gain by answer role, and narrow the transfer claim | 5 | Re-analyse |
| R8 | Revise V0 L17, L32, L50 and L56. Say what V0 can assess by default | 2, 3, 4, 6 | Text |
| R9 | Add related work and a list of contributions | 7 | Text |
| R10 | Say that the baseline reader was not given all the rules | 8 | Text |
| R11 | Report results with each corpus removed. Soften the two borderline statements | 9, minor 2 | Re-analyse |
| R12 | Add authorship, AI-use, human-check and registration statements | 10 | Text |
| R13 | Correct L303 on the overlap between development and test questions | Minor 1 | Text |

## 8. Optional future experiments

These are not conditions for publication. I have put the most useful first.

1. **Assessment on real conversations.** Label a few hundred real questions as established, uncertain, conflicting, unknown or false-premise. Measure extraction and assessment on them.
2. **Complete evidence with a reader.** Give the reader every claim for the key plus the source messages, and check only agreement with the claim store. No study tested this combination.
3. **The frame on cheaper pipelines.** V0 L54 says this is unmeasured. The archived BM25 rankings could be framed and scored without any model calls. Add whole-exchange indexing as a baseline.
4. **Fix the changed-fact failure.** Package every claim for a subject and relation, then repeat the 50 questions on fresh worlds.
5. **Isolate the retrieval ingredients.** Run the prose filter with BM25 and the reranker, without dense candidates.
6. **Questions about other roles.** Add questions answered by tool output and intermediate steps.
7. **Separate rules from reasoning space.** Cross the contract's rules with the reasoning field.
8. **More corpora.** About ten independent corpora would support claims about new users. Register the plan with an outside service.
9. **Neural memory, only with a new mechanism.** Reopen it if a design lets documents interact on conflict questions.

## 9. Final verdict

**Major revision.**

**Why not reject.** The archive is unusually complete, the headline numbers reproduce, and the main contrasts survive stricter statistics. The negative results on path retrieval and compiled documents are real contributions. Every blocking concern can be resolved without a new experiment.

**Why not minor revision.** The changes alter what the paper claims. Its main retrieval finding becomes a replication. Its argument for the five rules has to be withdrawn or rebuilt. Its cost of verification is partly misattributed. And some of its architectural choices conflict with unreported results in the same archive.

**What would make me accept it.** Revisions R1 to R13. I would also welcome a shorter paper built on the three results named in concern 7.

**My confidence.** High on concerns 1 to 4, which rest on archived files and public pages. Moderate on concerns 5, 6 and 9, which involve judgment about transfer. Lower on novelty, because my literature search was brief.

## Appendix A. How I checked

### Recomputed from archived outputs

The scripts and their outputs are in [peer-review-opus](peer-review-opus/README.md).

| Check | Input | Method | Outcome |
|---|---|---|---|
| 008 arms and contrasts | `samples/experiment-008/runs/test/hits.tar.gz` | Rebuilt the budget curve and found@8 for 15 arms. Cluster bootstrap and sign-flip tests with 20,000 draws, question clusters as frozen, then grouped by answer session | All arms match. H1 to H3 match within resampling error |
| Corpus, overlap and role breakdowns | Same, with the frozen split | Dropped one corpus at a time, dropped questions sharing a session or message with development questions, and grouped by the role of the first answer message | Post hoc |
| Frame overlap with funes | funes' published hits | Applied IVIK's frame rule to each hit and removed messages already shown, as both systems do. Compared the sets of messages | 4,812 of 5,408 identical |
| 007 rates, ablations and rejections | `samples/experiment-007/runs/heldout/` | Used the study's own scorer. Re-applied the ledger check to the contract reader's archived answers without the citation rules, requiring names to match exactly. With complete packages, the date rule was the only citation rule that had rejected an answerable question | Published rates match |
| 006.7 reliability and efficiency | `samples/experiment-006.7/runs/heldout/` | Recomputed the contrasts with t intervals over 12 worlds, then the efficiency counts with and without the popularity oracle | Match |
| 005G.2 by category | `samples/experiment-005/005g/llm/runs/` | Strict accuracy per category, bootstrap and t intervals over 10 worlds | Match |
| Alpha.1 | `ivik_alpha/research/probes-alpha1/rows.jsonl.gz` | Scorer counts, with t intervals over 5 worlds | Match |
| Links, PDF and commit order | `docs/research/`, Git history | Resolved every link with `git cat-file`. Compared decimals in the PDF and Markdown. Compared first-commit times of plans and results | 247 of 247 links resolve. The numbers agree. Commit order is as stated in concern 10 |

For every other study, I traced the manuscript's figures to the authors' reports and did not recompute them.

### Not checked

- Whether the GitHub repository is publicly readable.
- Whether the promised human spot check took place.
- Anything that needs inference, training, hosted models or timing runs.
- The literature beyond a brief, targeted search. I read parts of references 1 to 4, 24 and LoCoMo, and only abstracts or search summaries of the others.

## Appendix B. External references

1. Hugging Face. funes v1.12.0 release notes, 10 November 2026. <https://github.com/huggingface/funes/releases/tag/v1.12.0>
2. Hugging Face. Can Your Agent's Memory Find the Answer? Introducing recall-eval. 9 December 2026. <https://huggingface.co/blog/recall-eval>
3. funes-recall-eval results card, measured 4 and 10 December 2026. <https://huggingface.co/datasets/dacorvo/funes-recall-eval>
4. Wu et al. LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory. ICLR 2025. <https://arxiv.org/abs/2410.10813>
5. Pan et al. On Memory Construction and Retrieval for Personalized Conversational Agents (the SeCom method). ICLR 2025. <https://arxiv.org/abs/2502.05589>
6. Wang et al. Searching for Best Practices in Retrieval-Augmented Generation. EMNLP 2024. <https://arxiv.org/abs/2407.01219>
7. Nogueira et al. Document Expansion by Query Prediction. 2019. <https://arxiv.org/abs/1904.08375>
8. Joren et al. Sufficient Context: A New Lens on Retrieval Augmented Generation Systems. ICLR 2025. <https://arxiv.org/abs/2411.06037>
9. Chen et al. Benchmarking Large Language Models in Retrieval-Augmented Generation. AAAI 2024. <https://arxiv.org/abs/2309.01431>
10. Cattan et al. DRAGged into Conflicts: Detecting and Addressing Conflicting Sources in Search-Augmented LLMs. 2025. <https://arxiv.org/abs/2506.08500>
11. Wen et al. Know Your Limits: A Survey of Abstention in Large Language Models. TACL 2025. <https://arxiv.org/abs/2407.18418>
12. Jensen, Snodgrass and Soo. The TSQL2 Data Model. 1994. <https://homes.cs.aau.dk/~csj/Papers/Files/1994_jensenTR2051.pdf>
13. Rasmussen et al. Zep: A Temporal Knowledge Graph Architecture for Agent Memory. 2025. <https://arxiv.org/abs/2501.13956>
14. Saurí and Pustejovsky. FactBank: a corpus annotated with event factuality. Language Resources and Evaluation 43(3), 2009. <https://doi.org/10.1007/s10579-009-9089-9>
15. Yu et al. CREPE: Open-Domain Question Answering with False Presuppositions. ACL 2023. <https://aclanthology.org/2023.acl-long.583>
16. Gao et al. RARR: Researching and Revising What Language Models Say, Using Language Models. ACL 2023. <https://aclanthology.org/2023.acl-long.910>
17. Gao et al. Enabling Large Language Models to Generate Text with Citations. EMNLP 2023. <https://aclanthology.org/2023.emnlp-main.398>
18. Gutiérrez et al. From RAG to Memory: Non-Parametric Continual Learning for Large Language Models. ICML 2025. <https://arxiv.org/abs/2502.14802>
19. Xiang et al. When to use Graphs in RAG: A Comprehensive Analysis for Graph Retrieval-Augmented Generation. ICLR 2026. <https://arxiv.org/abs/2506.05690>
20. Ma et al. Block-Attention for Efficient Prefilling. ICLR 2025. <https://arxiv.org/abs/2409.15355>
21. Yang et al. KVLink: Accelerating Large Language Models via Efficient KV Cache Reuse. NeurIPS 2025. <https://arxiv.org/abs/2502.16002>
22. Yao et al. CacheBlend: Fast Large Language Model Serving for RAG with Cached Knowledge Fusion. EuroSys 2025. <https://arxiv.org/abs/2405.16444>
23. Eyuboglu et al. Cartridges: Lightweight and general-purpose long context representations via self-study. ICLR 2026. <https://arxiv.org/abs/2506.06266>
24. recall-eval dataset card, table of question kinds, revision `1ac8e08b`. <https://huggingface.co/datasets/huggingface/recall-eval>
25. ICLR. Policies on Large Language Model Usage at ICLR 2026. <https://blog.iclr.cc/?p=1046>
26. Cameron, Gelbach and Miller. Bootstrap-Based Improvements for Inference with Clustered Errors. Review of Economics and Statistics 90(3), 2008. <https://doi.org/10.1162/rest.90.3.414>

LoCoMo, mentioned in concern 7, is Maharana et al., Evaluating Very Long-Term Conversational Memory of LLM Agents, ACL 2024. <https://arxiv.org/abs/2402.17753>

[s7]: ../../samples/experiment-007/runs/heldout/summary.txt
[r7]: ../../samples/experiment-007/RESULTS.md
[p7]: ../../samples/experiment-007/PREREGISTRATION.md
[pl7]: ../../samples/experiment-007/PLAN.md
[m7]: ../../samples/experiment-007/mechanisms.py
[prompt]: ../../ivik/llm/prompt.py
[d8]: ../../samples/experiment-008/DESIGN.md
[dev8]: ../../samples/experiment-008/DEV-FINDINGS.md
[ext]: ../../samples/experiment-008/r8/external.py
[r67]: ../../samples/experiment-006.7/RESULTS.md
[r5l]: ../../samples/experiment-005/005g/llm/RESULTS-LLM.md
[r5d]: ../../samples/experiment-005/005d/RESULTS.md
[t5d]: ../../samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[r5a]: ../../samples/experiment-005/005a/REPORT.md
[r4b]: ../../samples/experiment-004/004b/REPORT.md
[ra1]: ../../ivik_alpha/research/probes-alpha1/RESULTS.md
[lab]: ../../ivik_alpha/research/probes-heldout/LABELS.md
