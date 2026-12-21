# IVIK research report

**From retrieving a source to justifying an answer**

**By Derrik Sakima**

Experiments 000–008 and IVIK Alpha · Publication edition 1.0 · 21 December 2026

This openly available, AI-assisted technical research report documents the completed initial IVIK program. It has not undergone formal academic peer review. Appendix C describes contributions and the role of AI.

[Executive summary](EXECUTIVE-SUMMARY.md) · [V0 recommendation](IVIK-V0-RECOMMENDATION.md) · [Print edition](IVIK-Research.pdf) · [Response](RESPONSE-TO-REVIEWERS.md) · [Changes](CHANGELOG.md)

### Abstract

A retrieved passage may give the right name for the wrong office. In [Pathfinder][r5e4], evidence connecting a settlement to a faction and then to its leader encouraged a reader to name that person as the settlement’s leader. The sources established only who led the faction. How should a knowledge system decide what to return?

IVIK studied interchangeable methods for maintaining local knowledge through change. Controlled histories exposed a graph retriever’s dependence on titles and a claim store’s loss of corrections. In a synthetic test with complete evidence, providing decision rules and more room to reason reduced unsupported answers. Verification reduced them further but withheld many correct answers. A date filter accounted for 43 first-stage rejections of correct values. In an exploratory replay with agreement alone, over-abstention fell from 30.6% to 22.8%. [007 results][t7] · [Rejection analysis][gate] · [Replay method][gatepy]

A learned document compiler met a bounded reliability target on small synthetic bundles, missed its efficiency criteria and transferred poorly to prose. In recorded conversations, a controlled replication of [funes][intro] improved source retrieval under fixed character budgets. Its small advantage over a neighbour window depended on the corpus mix. [Compiler][q67] · [Alpha][rescoredata] · [008][q8] · [Sensitivity][strat]

**Scope.** Conversation tests measured access to a message. They did not test comprehension, inference, justified answering or the proposed service as a whole. The assessment results concern generated histories with explicit rules.

### What this report contributes

The contributions are comparative evidence and failure analyses. The strongest designs vary document form while preserving facts (§4), vary access to evidence while retaining a common decision contract (§§9–10), and vary conversation context on fixed rankings (§§12–13). The storage and Alpha studies show why success on one task can mislead on another. We claim no priority for the component methods.

## Research question and study design

### Why a laboratory came first

**Independent Versioned Information and Knowledge** began with a [brief][genesis] for a standalone, local-first knowledge system for language models and other clients. People change their minds, sources disagree and an answer can depend on what was knowable at a particular time. The [architecture decision][adr] left the underlying store open. A reproducible laboratory would give competing designs the same evidence and keep the answer key separate.

The project had no single prospective analysis plan. The scoring audit changed the task. Strong synthetic results motivated a change of writing style. A failed grammar redirected attention to acquisition. The neural line separated remembering from delivering information. Later work tested restraint and returned to retrieval on external data. Section numbers follow these dependencies. They do not describe a single progression of comparable scores. [Original report][orig] · [Archive][samples]

### Four links in an answer

- **Retrieval** asks whether a specified span or path reached the client inside its budget. A gold message is one a benchmark annotator marked as a valid source.
- **Comprehension** includes resolving names, pronouns, dates and qualifications. Comparing readers on the same package probes use of evidence. It cannot directly reveal what they understood.
- **Reasoning** includes composing the right relationships or applying rules. Correct output alone cannot distinguish inference from copying, guessing or receiving the conclusion in the prompt.
- **Epistemic justification** asks whether the available evidence warrants that conclusion given its time, scope, alternatives and assumptions. The studies operationalize this through explicit contracts and support checks. These choices can be wrong for another task.

### How results are classified

**Confirmatory** denotes a prespecified test with a prior recorded protocol and held-out evaluation. A test can return an inconclusive result. **Bounded** denotes a descriptive measurement, development-role study, diagnostic or comparison without a separately timestamped plan. **Exploratory** covers post hoc contrasts, sensitivities and subgroup analyses. **Judgment** marks recommendations. Captions identify mixed classifications. An outcome meeting its rule says nothing about untested settings.

## Study guide

**Design summary.** Sample sizes refer to the indicated comparisons. The last column gives an interpretation of that outcome. Study links lead to the underlying reports and records.

| Study and question | Sample | Measure and main observation |
|---|---|---|
| [000][zero] · Repeatable? | Seed 42 repeated | Dataset and responses matched. Passage scoring inflated apparent success. |
| [Phase II.1][st2] · Valid? | 20 worlds | Required atomic answers exposed a retrieval–answer gap. |
| [002][two] · Support? | 48 answerable per retrieval arm | Retrospective association with complete paths. |
| [003][q3] · More searches? | 5 worlds | More complete paths, unresolved factual gain. |
| [004A][q4n] · Rank? | 20 neural evaluation worlds | Best retrieval method varied with depth. |
| [004B][q4b] · Tool use? | 5 worlds | Factual answers improved with accurate instructions. |
| [005A–C][sum5] · Change? | 20, 10, 7 worlds | Unbounded paths, rebuild parity and reader accuracy answered different questions. |
| [005E][r5e] · Packaging? | 20 composition worlds, 7 reader worlds | Strong template coverage coexisted with unsupported answers. |
| [005D][q5d] · Transfer? | 20 worlds, 10 for [reader][q5f] | Generic headings broke path retrieval. |
| [005G][r5g] · Acquisition? | 10 worlds per [main suite][r5l] | Grammar failed. Learned extraction missed corrections in delivery. |
| [006][q6] · Storage? | 10 reused worlds | Interference affected abstention and forgetting. |
| [006.2][q62]–[.5][q65] · Delivery? | Diagnostics then [frozen tests][q64] | Injection lagged text. |
| [006.6][r66]–[.7][r67] · Reuse? | 8 then 12 reliability worlds | Bounded non-inferiority, failed efficiency. |
| [007][q7] · Warranted? | 865 questions | Fewer unsupported answers at a cost in coverage. |
| [Alpha][aq] and [Alpha.1][bq] · Transfer? | 110 then 190 probes | Assistance could supply the answer. |
| [008][q8] · Source recall? | 388 test questions | Context helped in the pooled budget analysis. |

## Related work and attribution

### Finding and presenting sources

BM25 ranks lexical matches. Dense retrieval compares learned vectors. Reciprocal rank fusion combines lists using ranks, and a cross-encoder can then score the query and each candidate together. The [lexical model][bm], [fusion][rrf] and search over [different unit sizes][densex] predate IVIK. A small indexed unit can lead to a larger passage for reading. [Small-to-big retrieval][small] and [segment construction][secom] address related choices.

The closest precedent is [funes v1.12.0][rel]. The [recall-eval announcement][intro] and [results card][card] already showed benefits from adjoining the opening prompt, assistant report and next prompt. IVIK’s [design][design8] acknowledges those results. Its [development notes][dev8] also credit the completeness lesson of 007. That lesson motivates seeking context. It does not establish independent invention of this frame. We treat 008 H2 as a replication of the direction of effect on a different pipeline and metric. H3 adds a window control.

[LongMemEval][longmem] studies updates, abstention and fact-enriched search keys. [Document expansion][docq] and [contextual retrieval][context] also add derived text to improve matching. IVIK tested linked claims in candidate generation and reranking while returning original messages. [LoCoMo][loco] includes downstream conversational tasks that 008 never tested. Graph retrieval has richer alternatives including [HippoRAG 2][hippo]. The title failure in §4 concerns one way of entering a graph, a particularly important restriction given [task-dependent graph performance][graphbench].

### Keeping a history and deciding what follows

[Bitemporal databases][bitemp] separate validity in the world from recording in a database. IVIK’s observation time is an application-level analogue, which can differ from database commit time. [Zep][zep] applies temporal graphs to agent memory. [MemGPT][memgpt] studies management of context across memory tiers. These are precedents for the design space, without a head-to-head evaluation here.

[Sufficient Context][suff] distinguishes missing evidence from generation failure. [ALCE][alce] tests cited answers, [ConflictBank][conflictbank] studies competing knowledge, and [CREPE][crepe] and [false-premise QA][false] test assumptions. IVIK uses a rule-following control to expose how incomplete retrieval can defeat a resolver even under the benchmark’s own rules.

## Related work on delivery and editing

### Reusing context

A transformer normally builds internal key and value vectors for prior tokens. Reusing a common prefix avoids some repeated computation. [PagedAttention][vllm] addresses memory allocation and sharing, while [RadixAttention][sgl] exploits shared prefixes. [Prompt Cache][pc], [Block-Attention][block], [KVLink][kvlink] and [CacheBlend][cb] investigate reuse, independence between blocks or restoring some cross-block interaction. An independently encoded document cannot use the other documents during encoding. A reader may still combine information during decoding.

[KBLaM][kblam] brings external knowledge into attention. [Cartridges][cart] learns reusable context representations. IVIK’s later compiler used [low-rank adaptation][lora] during document encoding. Its specific contribution is a comparison with conventional caches under costed reuse and edits, followed by a change of task. Failure of this implementation leaves other document encoders, selective recomputation and serving systems open.

### Editing and retrieving

[ROME][rome] and [MEMIT][memit] target model weights. [SERAC][serac], [GRACE][grace] and [WISE][wise] explore different ways to store changes and control when they apply. IVIK adapted an external mechanism from [Kim’s preprint][kim] to alter output scores. Its trigger and value remained external. This distinction matters when interpreting restoration after removal. No comparison here ranks those editing methods.

### What can be compared

A rendered source, a normalized statement, an independently encoded fragment and an assessed answer supply different amounts of information. For example, a reader that receives the resolved value can produce a correct sentence without resolving any conflicting sources. Alpha.1 therefore tests how assistance changes the meaning of accuracy. The controls in §§6–11 concern this particular distinction. They cannot measure an internal representation’s semantic content.

References below give the sources for these comparisons. Archive links throughout the report identify data, code, prespecified rules or the original authors’ interpretation. External work provides context and credit. Its scores are not baselines for IVIK.

## Methods and evidentiary standards

### Comparison design

The unit of comparison changed as the question changed. Early experiments kept the world, public evidence and query fixed across candidates. Later work held one stage fixed while varying another. We read each comparison against its own control and preserved its original denominator. We used declared primary outcomes where available, retained negative and inconclusive results, and treated corrections as separate analyses. We did not pool scores across studies. Rates use proportions unless a percentage or point change is stated. Brackets give 95% intervals. Differences use unrounded inputs. For paired synthetic contrasts the usual resampling unit is a generated world. Frontier tests also use question pairs. With few worlds, interval endpoints can be unstable. We show selected post hoc Student t intervals on paired world means beside the frozen analyses. These are sensitivity checks, subject to distributional assumptions. Only 008’s primary family here uses [Holm adjustment][holm].

**Design summary.** Each row concerns a different comparison.

| Question | What stayed fixed | What the contrast can identify |
|---|---|---|
| Can the reader find support? | Public corpus and query across retrieval arms | Ordering and budget effects within the same representation. [004A][r4n] · [005E][p5e] |
| Will the approach transfer? | Underlying facts and publication times across renderings | Sensitivity to document and question language. [005D][p5d] |
| Where does information get lost? | Acquired records across stores, or documents across delivery methods | Interference, edit-following and the cost of reuse. [006][p6] · [006.7][p67] |
| Is an answer warranted? | Evidence packages across readers and rule ablations | Effects of the prompt, decision rules and verification on the specified tasks. [007][p7] · [Alpha.1][bp] |
| Does framing aid recall? | Ranked anchors for framing contrasts and the same character budgets | Access to an annotated source under different presentation rules. [008][p8] |

### Measurement and controls

A **hop** is a required relationship. Hop recall gives partial credit for covering some relationships. Complete-path recall requires evidence for every hop. An answerable item can have several valid citations. Precision counts relevant distinct citations among those returned and is undefined for an empty set. Factual accuracy concerns answerable items, abstention concerns unavailable ones and overall correctness mixes both. The [V3 definitions][valid] keep these denominators separate.

The [frontier harness][front] isolated credentials behind a broker, recorded actual responses and counted malformed outputs and tool-limit failures as incorrect. Replay checks scoring on those responses. It cannot establish that a hosted model would generate the same text again. Frozen synthetic runs, explicit-seed paired pilots and later trusted model harnesses had different isolation and sampling boundaries. We do not count acceptance tests, mocks or oracle inputs as competitive evidence. [Frontier checks][v4b] · [Trusted harness][d6]

## 1. What the first scores measured

### 000 · Genesis

**Bounded observations throughout §1.** The [original design][spec] separates a seeded world of people, places, factions and dated mutations from its rendered public documents. A fact can be true in the world yet unavailable to a reader at the time asked about. Direct recall, paraphrase, reverse lookup, multi-hop relations, correction and unanswerability exercise different parts of that distinction. An [adapter boundary][adr] keeps ingestion and answering separate from evaluation. A no-knowledge control tests the floor. An answer-key oracle checks the laboratory.

Two runs with seed 42 reproduced all 108 dataset files and the answers. Grep and SQLite full-text search each scored 91/120, the control 20/120 and the oracle 120/120. Only 10 of the 20 correction questions were unique. Legacy scoring credited a mention of the target inside a passage. The [comparison and hashes][zero] establish repeatability. The [Phase II audit][audit] traced the agreement to shared line selection and answer composition. The backends supplied little independent evidence.

### 001 · Measurement validity

No separately titled Experiment 001 report appears in the [tracked archive][samples]. The evidence for this interval is filed under Phase II and II.1. The study numbers below are local identifiers. A local development run labelled fr-0001 lacks an archived mapping to Experiment 001, so we assign it no result here.

Benchmark V3 required an atomic value or explicit abstention. Independent parsers reconstructed truth at the query year and verified supporting document lines for each relation. Known entities replaced easy vocabulary cues in unanswerable items. Isolated workers separated candidates from private answers. A [review of study 001][review] found an import-time gap. The corrected controller used static metadata discovery and fresh worlds for [study 002][st2].

That evaluation retained 2,200 unique questions of 2,400 requested across 20 worlds. Each lexical baseline recovered **73.81% of required hops** and **64.00% of complete paths**, yet earned **0% factual accuracy** and **0% correct abstention**. Passage-returning candidates failed the new answer contract. Changing the instrument makes a trend from the old score meaningless. [Definitions and world estimates][valid] · [Verification][s2check]

### 002 · An initial reader observation

The [saved investigation of fr-0002][two] records, for both grep and SQLite retrieval separately, 30 correct answers on 30 complete paths and none on 18 incomplete paths. This is retrospective. The [analysis script][twoScript] identifies the original records by digest, and the original Git snapshot lacked the run. The [revision supplement](reproduction/README.md) supplies the matching response file. The [Phase III.1 pilot record][pilot] covers a different, mock-only validation.

## 2. Search behavior depends on the interface

### 003 · Active Recall

On five matched V3 worlds, Claude Sonnet 4.6 received either an automatic SQLite search or up to three self-directed searches. The [plan][p3] alternated arm order and held the questions fixed. Explicit seeds placed the runs in the development role. Offline [replay][rep3] verifies the recorded interactions.

Active search raised complete-path recall from 64.2% to 80.8%. Factual answers rose from 77 to 86 of 120, with 14 gains and 5 losses. The paired exact McNemar test gave *p* = 0.064. Multi-hop accuracy fell from 5/25 to 2/25, and inference calls rose from 1.00 to 2.90 per question. This small pilot left the accuracy advantage unresolved. The model issued keyword strings to an exact-phrase tool. [Paired results][q3] · [Query traces and diagnosis][r3]

### 004A · Retrieving a ranked list

**Bounded comparison.** The [initial frozen tournament][r4] compared lexical search, a non-neural hashed vector and rank fusion. At a budget of 32 whitespace words, hybrid-hash had hop recall 0.837 against dense-hash 0.791. For complete paths at 32 words dense-hash already led, 0.752 to 0.735. At 128 words its hop recall reached 0.944. Exact-phrase matching on whole questions failed outright. Earlier passage composition had transformed the query. [Budget grid][d4] · [Shared composer][audit]

A worker time limit interrupted the first neural attempt. A [new freeze][p4n] preceded the completed extension on 20 fresh worlds. **Bounded estimates** on answerable questions come from the [same comparison][r4n] and [depth grid][d4n].

| Retriever | Hop recall at 1 line | Complete paths at 8 | Complete paths at 16 |
|---|---:|---:|---:|
| SQLite BM25 | 0.666 | 0.746 | 0.800 |
| Dense hash | 0.584 | 0.819 | 0.890 |
| MiniLM | 0.728 | 0.844 | 0.894 |
| BGE-small | 0.612 | 0.854 | 0.906 |
| Qwen3 embedding | 0.801 | 0.825 | 0.892 |
| BM25 + MiniLM | 0.769 | 0.792 | 0.796 |

### 004B · Reading the results

In this development-role comparison on five matched V3 worlds with Sonnet 4.6, describing exact-phrase semantics raised iterative factual accuracy by 15.0 percentage points (*p* = 0.0001). The accurate phrase tool led the ten arms at 93.8% overall, with 24/25 correct abstentions. Its overall score was 0.818 in [005C][q5c] and 0.887 in [005E.4][q5e4] under different conditions. Iterative MiniLM improved multi-hop answers from 8/25 to 24/25 while correct abstentions fell from 25/25 to 6/25. The full-corpus arm produced 45 malformed responses in 145 attempts. Post-hoc parsing changes its apparent rank. The frozen scores stand. The analysis script was developed during execution, with early access to one run. [Planned contrasts][p4b] · [Results and deviations][r4b] · [Pair counts][q4b]

## 3. When useful paths exceed the budget

### 005A–C · Exploration and change

**Bounded comparisons.** A [pre-freeze audit][audit5] repaired reactivation after a value returned, future-dated provenance and alias matching. On 20 fresh template worlds, typed traversal reached every multi-hop path without a line limit. With eight lines it delivered 0.27 against MiniLM’s 0.36. The paired difference was −0.09 [−0.23, +0.04]. Earlier hops consumed the budget. A structural gate identified none of the unanswerable items as absent. In a separate exploratory check a Qwen3 similarity threshold fitted on development reached 0.923 balanced accuracy for answerability. This filter used the synthetic question distribution. [Thresholds][g5a] Larger-world results were descriptive, with [timeout-related exclusions][v5a]. [005A analysis][q5a] · [Diagnostics][r5a]

The lifecycle experiment compared incremental updates to fresh rebuilds. All 27 retrievers matched on 3,746 lists each. None returned deleted or future-dated lines in the script. Yet at depth 16 after a move, typed traversal recovered the changed multi-hop path at 1.00 against at most 0.30 for dense retrieval. Contradictions could surface without being flagged. Rebuild parity checks state maintenance. It cannot certify interpretation. [005B protocol and results][r5b] · [Lifecycle records][q5b]

In 005C, enforcing structured output with Sonnet 4.6 yielded no malformed replies across nine arms on seven worlds. Full context scored 0.951 overall but abstained correctly on only 0.743 of unavailable questions. Typed traversal scored 0.901 overall with perfect abstention in this sample. Its overall lead over MiniLM was unresolved at +0.039 [−0.005, +0.089]. [005C results][r5c] · [Comparisons][q5c]

### 005E.1–3 · Evidence composition

**Confirmatory selection contrasts.** Pathfinder separated candidate generation, ranking and package selection. At eight lines on the same graph pool, ranking individual lines by BM25 reduced multi-hop path recall from 0.27 in hop order to 0.09. Selecting connected paths with lexical coverage raised it to 1.00, a gain of +0.91 [+0.84, +0.97] over individual ranking. Diversity helped less. Adaptive stopping missed later hops. In an [exploratory ablation][cov], disabling lexical coverage reduced the BM25 path variant to 0.15 and the hop-ranked variant to 0.00 at eight lines. Connectivity alone did not explain the result. [005E.1 contrasts][r5e1] · [Analysis][q5e]

At eight lines the hop-ranked path selector’s multi-hop advantage over MiniLM grew by +0.10 [+0.02, +0.18] from 5 to 20 systems. The graph was rebuilt per query. Larger stress runs were descriptive. After deleting a hub document, identity derived from surviving assertions preserved faction paths at depth 16 (1.00 vs 0.41). Both two-hop variants lost system paths requiring a longer route. [Scaling][r5e2] · [Deletion study][r5e3]

## 4. How narrative titles reversed the ranking

### 005E.4 · The apparent solution on templates

**Bounded estimates.** In seven matched worlds, the graph package with hash ranking and path selection and the full corpus each yielded 168/168 correct factual answers from Sonnet 4.6. They used 545 and 4,681 input tokens per question respectively. The package produced only 19/35 correct abstentions, against 32/35 with hop-ordered traversal. The extra failures clustered on the settlement-leader question. Its missing relation differs from a question that explicitly presupposes a false fact. [Reader comparison][q5e4] · [Error analysis][r5e4] · [Template review][review7]

### 005D · The Chronicle stress test

The [paired design][p5d] held the underlying world and publication schedule fixed and changed question wording and document form separately. It used 20 evaluation worlds, held-out document families and a matched budget of 256 serialized Qwen3 tokens. The 005E selectors were frozen before this test. **Confirmatory design, descriptive cells.** The table reports the share of answerable items with evidence for every required relation.

| Complete-path recall | Template control | New questions only | Narrative only | Both |
|---|---:|---:|---:|---:|
| Graph + hash + path | 1.000 | 0.944 | 0.000 | 0.000 |
| Graph + BM25 + path | 1.000 | 0.992 | 0.000 | 0.000 |

Generic titles removed entity names used to start traversal. With both changes BM25 reached 0.692, MiniLM 0.702 and BGE-small 0.748. The primary comparison established a reversal relative to Pathfinder. It did not establish general dense superiority over lexical search. [Factorial tables][t5d] · [Larger worlds][s5d]

**Exploratory repair.** Restoring entity headings raised the hash path selector from zero to 0.694. Adding canonical relation sentences as well gave 0.735, versus BM25 0.758 and BGE 0.798 on the same projection. The best path variant reached 0.796. For multi-hop questions one path variant reached 0.29 against BM25’s 0.19. This privileged projection changes wording and token costs as well as entity access. It weakens the case for a general path advantage, even with reliable identity. These narratives still came from a grammar. [Diagnostic projection][t5d] · [Interpretation][r5d]

### 005D.F · What a reader could recover

**Prespecified contrast.** On ten of those worlds, increasing BGE’s evidence budget from 256 to 1,024 tokens raised strict factual accuracy by +0.117 [+0.079, +0.154]. Correct abstention fell from 0.70 to 0.52. A minimal oracle package scored 0.821 factual. It could omit the alias and pronoun links the reader needed. The full-corpus arm covered only two worlds. An exploratory BGE–BM25 factual contrast of +0.029 [−0.017, +0.071] left the answering advantage unresolved. [Reader results][r5f] · [Independent rescore][q5f]

## 5. Acquiring claims helped some readers

### 005G.1 · An empty store

**Bounded.** The first acquisition study extracted statements from prose, normalized identities and connected related statements. A grammar built on development wording extracted **no claims** on ten fresh worlds. Raw BM25 delivered complete evidence at 0.693. A connected store built from annotations reached 0.857 in a descriptive comparison. The gap shows what gold extraction permits. With empty stores, downstream identity and connection contrasts tell us little. The interpretability measure also coincided with completeness by construction. An unarchived machinery pilot had already revealed the wording failure. [Disclosure][p5g] · [Results][r5g] · [Frozen run][q5g]

### 005G.2 · Matched packages and crossed reader checks

The follow-up charged every arm for the delivered text with the same tokenizer. The earlier study used whitespace counts and different charging rules. Absolute scores across these versions are incommensurate. [Protocol corrections][dev5l]

On ten fresh worlds, local Qwen4 extraction recovered 2,700 of 2,963 annotated units, with precision 0.933 and recall 0.911. All 2,894 retained claims had verified source quotations. Citation integrity therefore coexisted with extraction errors. **Bounded arm estimates.** The table uses 560 answerable and 140 unavailable questions per arm at 256 tokens. [Local results][r5l] · [Report][q5l] · [Paid comparisons][q5p]

| Source | Local accuracy | Local abstention | Sonnet accuracy | Sonnet abstention |
|---|---:|---:|---:|---:|
| Raw BM25 | 0.511 | 0.750 | 0.602 | 0.743 |
| Raw BGE-small | 0.555 | 0.657 | 0.634 | 0.629 |
| Connected local claims | 0.625 | 0.900 | 0.675 | 0.814 |

Accuracy requires the canonical value. Abstention is scored on unavailable questions. Both readers saw the same delivered packages in the reader comparison. Sonnet abstained 8.6 percentage points less often on unavailable items with connected claims. The local extractor and local reader shared a checkpoint. Shared conventions or errors can matter. [Run design][p5p] · [Crossed results][r5l]

**Confirmatory local contrasts.** The local connected store gained +0.114 [+0.061, +0.170] in accuracy over BM25 and +0.079 [+0.050, +0.105] over unconnected normalized claims. The evidence coverage difference against BM25 was inconclusive at +0.032 [−0.004, +0.068]. Explicit names, dates and relations may have made the packages easier to read. The conditional analysis compares different subsets and cannot isolate that mechanism. [Prespecified and exploratory contrasts][r5l]

On the same worlds, switching to frontier extraction improved local-reader accuracy by +0.054 [+0.020, +0.096]. Switching readers instead left the local store’s advantage over BM25 unresolved at +0.073 [−0.005, +0.152]. Against BGE it was +0.041 [−0.021, +0.105]. These are paired checks on reused worlds. A difference in significance alone cannot establish an interaction. [Paid design][p5p] · [Paired estimates][q5p]

## 5.1 A correction can disappear in packaging

**Exploratory subgroup.** A correction requires finding the statement that updates an earlier value. Each column counts successes on the same 50 correction items at 256 tokens. Coverage requires the annotated support in the package. The final column uses Sonnet as reader. The dash denotes an untested pairing. [Source records][d5p] · [Category analysis][r5l] · [Review computation][corr5]

| Evidence delivered | Covered | Local correct | Sonnet correct |
|---|---:|---:|---:|
| BM25 sentences | 42 | 36 | 40 |
| BGE sentences | 50 | 42 | 44 |
| Connected local claims | 25 | 23 | 23 |
| Connected annotated claims | 26 | 24 | — |

The annotated store bypassed extraction error and still omitted required support on nearly half the corrections. This locates a failure in selecting and packaging evidence. The counts alone do not identify which required span was lost in every case. A system that ranks individual claims can lose the statement that changes the answer.

Averages conceal the effect. With Sonnet, connected local claims beat BM25 by +0.114 [+0.029, +0.186] on the remaining 510 answerable questions and trailed by 0.340 on corrections. These are retrospective world-bootstrap estimates. The split was selected after inspection. [Inputs and computation][corr5py] · [Estimates][corr5]

### Naming a fact can change its score

On alias questions, the local reader answered 31/50 correctly with connected claims against 15/50 with BGE. Yet in six of ten worlds the extractor stored a total of 15 entities under aliases. Accepting aliases raised the connected store’s local accuracy from 0.625 to 0.650. The strict result stands. Normalizing a name may help a reader connect evidence and may also give it the wrong name to return. [Acquisition errors and diagnostics][r5l] · [Measurements][q5l]

The local reader’s average gain is compatible with easier reading of normalized facts, different coverage of particular questions, or both. Neither the coverage interval nor the reader change distinguishes these mechanisms. This study tested packages of claims. Experiment 008 instead used claims to find messages.

## 6. Separating storage from delivery

### 006 · What the pilot could establish

The neural studies asked distinct questions. Can an associative store replace a conventional index? Can an edit change generation? Can a frozen reader consume a reusable encoding more efficiently than text? A positive answer to any one leaves the others open.

**Bounded.** The [initial pilot][r6old] used a failed grammar on held-out wording. The Weaver rehearsal used hash projections and mocked abstentions. An [implementation audit][a6] also found unequal readers, incomplete query text, inconsistent budgets and a replacement bug. The rehearsal demonstrates wiring and replay only. The continuation separated storage, natural-language reading and an edit-layer proof of concept.

### Continuation · Retrospective, matched acquisition

The [continuation][r6] reused ten 005G.2 worlds, matching acquired assertions, aliases, chronology, structured queries and a deterministic reader across storage arms. This comparison is exploratory. Its separate oracle-input condition controls for extraction error. On local acquisitions the [mechanism records][q6] show the following.

| Store | Direct recall | Two-hop recall | Abstention on unavailable | Forget targets passed |
|---|---:|---:|---:|---:|
| Sparse or connected | 86.2% | 79.5% | 92.9% | 10/10 |
| Associative matrix | 83.6% | 75.6% | 70.6% | 8/10 |
| Hybrid fallback | 86.0% | 79.5% | 70.0% | 8/10 |

Subtracting an association exactly can still leave another value above the response threshold. The forgetting contrast was imprecise at −20 points [−50, 0]. Increasing same-bucket load exposed interference. Vocabulary and rollback metadata also grew. The [real BGE and Qwen reader check][q6w] on two reused worlds tested execution parity separately. [Capacity and accounting][agg6] · [Study limits][r6]

A separate adaptation of [Youngseong Kim’s preprint][kim] raised answer-token logits during frozen-model inference. The trigger selected a stored value and changed the output scores externally. This did not test learning a new fact in model weights. Sparse and hidden-state triggers each recovered 16/16 exact and 32/32 paraphrased answers. The hidden gate also fired on 15/16 wrong-relation probes against 0/16 for a bounded sparse grammar. Removing the edit restored base outputs on 6/6 targets, with explicit abstention on 0/6. These pooled development and evaluation probes show limited control of generation. They establish neither reliable relation selection nor general model erasure. [Edit records][q6p] · [Interpretation][r6]

## 7. Reading independently encoded documents

### 006.2–006.3 · Finding a test that separates mechanisms

In [Beyond Facts][r62], a deterministic reader solved the gold-evidence condition. The harness attributed deficits on implicit links, procedures and disambiguation to missing evidence. In [Applying Knowledge][r63], the gold reader executed stated rules but scored zero on induction because it lacked an executor for unstated rules. Both frozen runs are workload diagnostics. No neural comparison ran in either. The local-reader mock exercised the interface only. [006.2 records][q62] · [006.3 records][q63]

### 006.4–006.5 · Intermediate-layer injection

A transformer’s key and value states (KV) let the reader attend to earlier material. An exact prefix cache retains the joint encoding of the ordered bundle. Encoding each document separately permits reuse in new combinations but omits interactions during encoding. The [worker audit][a64] corrected attention, positions, cache construction and model checks before measurement.

**Confirmatory comparisons.** On frozen Qwen2.5-0.5B, with confusable distractors, training-free injection at layers 8–15 scored 0.006 against text’s 0.342. Exact caching reproduced all 360 text answers. All-layer modular encoding scored 0.172 with distractors. A gold-only gain concentrated in conflict items. [006.4 contrasts][q64] · [Decomposition][r64]

On fresh worlds a learned adapter raised intermediate-layer accuracy from 0.014 untrained to 0.289. Relative to text, accuracy was −0.053 [−0.083, −0.025], inconclusive against a −0.05 non-inferiority margin. Following edited documents failed that margin at −0.121 [−0.158, −0.087]. The all-layer variant’s small observed gap established no equivalence. [006.5 criteria][p65] · [Estimates][q65]

### 006.6 · A learned per-document compiler

The next suite changed both tasks and reader. The [protocol][p66] required an integer as output. A low-rank adapter operated only while encoding each document for frozen Qwen3-4B. At six documents the compiler beat untrained assembly by +0.698 and passed the margin for accuracy and edit-following. At 24 documents both were inconclusive. A replay exposed contamination of the shared header by the adapter. The [declared correction][fix66] preserved the original and repeated the affected work. The wide accuracy gap changed from −0.069 [−0.110, −0.027] to −0.035 [−0.081, +0.002]. Neither passed the margin. This was an unblinded correction. Eight-slot compression failed. At six documents the compiler used 0.074 times the stored bytes of exact bundle caching at similar median time to first token. The joint criterion also required success at 24 documents. [As run][data66] · [Corrected tests][q66] · [Results][r66]

## 8. Reliability and the cost of reuse

### 006.7 · What the compiler earned

The selected compiler, C2, trained with a clean shared header on mixed bundle widths. Its low-rank weights were inactive during reading. The [preregistration][p67] required a paired 95% world-bootstrap lower bound above −0.05 for both accuracy and following the edited value, plus a limit on stale answers. **Confirmatory.** The following are C2 minus text on 12 held-out synthetic worlds. [Reliability results][r67] · [Decision output][q67]

| Documents | Accuracy difference | Edit-following difference | Margin verdict |
|---:|---:|---:|---|
| 6 | +0.001 [−0.015, +0.018] | +0.001 [−0.008, +0.011] | Both pass |
| 24 | −0.019 [−0.039, +0.003] | −0.013 [−0.025, −0.001] | Both pass |
| 48 | −0.075 [−0.107, −0.041] | −0.075 [−0.103, −0.043] | Inconclusive |

At 24 documents the edit-following interval excludes zero and remains inside the tolerance. A post hoc paired world t interval [−0.027, +0.002] includes zero. Both analyses clear the loss margin. That establishes non-inferiority under this criterion, with no claim of equivalence. At 48 both frozen intervals exclude zero but straddle the margin. No arm returned the unedited value in these counterfactuals. The earlier compiler’s 24-document accuracy gap was −0.103 here. [Frozen results][q67] · [Sensitivity][sens67]

**Bounded failure analysis.** The widest condition used donor worlds. Identifier exclusions removed 23/720 items. The published conflict table uses all items, with 41/72 correct for the compiler and 70/72 for text. Applying the exclusions leaves 40/69 and 67/69. This accounts for 27 of the net 52 fewer correct answers (607 against 659) in the retained sample. Counts and world-weighted effects have different denominators. The concentration suggests difficulty comparing sources. It cannot isolate the cause. [Raw responses][wide67] · [Exclusions][ex67] · [Analysis][r67]

## 8.1 What the reuse simulation charged

### The cost of reuse

A separate simulation estimated cumulative time to first token on synthetic retrieval streams, including compilation, transfers, revisions and eviction. The 12 scenarios crossed BM25 and hybrid-hash with the three widths and single-world or interleaved sessions. Controls included uncached text, whole bundles and radix caches that reuse partial prefixes, including an oracle ordering by popularity. Modular delivery sometimes won when sessions reused a document library. Interleaving worlds caused expensive misses. The simulation charged sequential compilation on misses. [Design][p67] · [Cost model][cost67]

**Confirmatory within the simulator.** Each criterion required 9/12 scenarios. Total time at most 0.8 times the fastest control passed in 4/12 with 4 GB GPU cache and 8/12 with optional 32 GB host memory. Tail latency parity or better passed in 1/12. No width met the efficiency rule. Validation against a real GPU trace was within 13.2% in the HF implementation. The reported paged simulation lacked separate validation and excluded decoding. [Decision][q67] · [Validation][v67] · [Close-out][close]

**Agreement gates.** CPU prefix caching in 006.4 matched every text answer. In 006.6 the reduced-precision GPU implementation agreed on 468/480 (0.975), passing V4’s 0.95 threshold. Its accuracy was 0.979 versus 0.969 for text. “Exact” refers to what is cached. Different computation shapes can change floating-point results. [006.6 V4][p66] · [Analysis][report66]

In 006.7 batched compilation was 3.7 times faster but agreed with sequential compilation on only 118/120 standard and 114/119 edited development answers at width 24. The combined 0.971 missed the planned 0.98 gate. Different tolerances and comparators limited what could enter the simulation. Numerical order is a plausible explanation. The archive cannot tell us whether allowing batching would reverse the result. Removing the oracle ordering alone still leaves all efficiency criteria unmet in a post hoc check. [Plan][plan67] · [Development log][dev67] · [Freeze][p67] · [Sensitivity][sens67]

## 9. When should a reader answer?

### 007 · Epistemics

The [design][plan7] varied a document’s wording, presence, rival statements and availability date. Other questions tested corrections, multiple relations and true or false premises. A validator checked the annotations. Ten generated worlds contributed 865 questions. The complete package delivered required documents plus distractors. The other conditions used the top five BM25 documents or, for resolvers, the whole store. [Freeze][f7] · [Items and responses][data7]

A **correct decision** means an accepted answer on one of 385 answerable questions or withholding a value on one of 480 others. **Unsupported** is the fraction answered among those 480. **Over-abstention** and **justified** are fractions of the 385. Justification requires a correct answer and visible citations covering all hops. Means weight worlds equally, so rounded rates need not equal pooled counts. [Scoring][a7]

The baseline (L0) already had an as-of date and an instruction to abstain. L1 supplied explicit rules for hedges, quotations, visibility and conflict, a reasoning field, and a token limit of 600 in place of 96. It distinguished known, inferred, uncertain, unknown and false-premise cases. H-light checked citations. H-full also required agreement with a deterministic resolver over extracted statements (D-ext). D-ext used template-based question parsing. D-ext-qp substituted model parsing. One Qwen4 model handled reading, extraction and model parsing. Its errors could be correlated. [L0][prompt7] · [Implementation][mech7] · [Model][f7]

**Bounded rates, complete packages.** The baseline lacked the required citation measure. [Primary tables][t7] · [Machine-readable results][q7]

| Reader or resolver | Decision | Unsupported | Over-abstention | Justified |
|---|---:|---:|---:|---:|
| Baseline (L0) | 0.747 | 0.340 | 0.133 | — |
| Contract (L1) | 0.887 | 0.140 | 0.079 | 0.742 |
| Citation checks (H-light) | 0.855 | 0.106 | 0.191 | 0.742 |
| Verified (H-full) | 0.853 | 0.017 | 0.306 | 0.653 |
| Extracted ledger (D-ext) | 0.895 | 0.029 | 0.190 | 0.800 |
| Model parser (D-ext-qp) | 0.867 | 0.073 | 0.198 | 0.792 |

**Confirmatory under the study rules.** H1 found unsupported answers with complete evidence. For H2, L1 improved decisions by +0.139 [+0.116, +0.161] and reduced unsupported answers by −0.200 [−0.246, −0.154]. This estimates the effect of the whole prompt and generation allowance. [Hypotheses][p7] · [Contrasts][t7]

## 9.1 What verification removed

**Bounded error counts.** Each row counts unsupported answers in 80 complete-package questions. The six equally represented groups determine the aggregate. [Archived replies][data7] · [Review counts][group7] · [Scorer][a7]

| Reason to withhold | Baseline | Contract | Verified | Ledger | Model parser |
|---|---:|---:|---:|---:|---:|
| Hedged | 58 | 14 | 0 | 0 | 0 |
| Competing values | 43 | 22 | 8 | 14 | 12 |
| Absent | 5 | 6 | 0 | 0 | 0 |
| Not yet visible | 30 | 6 | 0 | 0 | 0 |
| Missing link | 12 | 5 | 0 | 0 | 0 |
| False premise | 15 | 14 | 0 | 0 | 23 |

Hedges, conflicts and time account for 89 of the 96 fewer unsupported answers between L0 and L1. All eight remaining H-full errors here were conflicts. On answerable true-premise questions, decision accuracy was 0.85 for L1, 0.57 for D-ext and 0.47 for H-full. For false-premise pairs, the fraction of pairs with both questions decided correctly was 0.57 for L0, 0.71 for L1 and 0.28 for D-ext-qp. [Cell and pair tables][r7]

**Confirmatory H4.** Relative to L1, H-full changed unsupported answers by −0.123 [−0.158, −0.085]. The decision change was −0.033 [−0.068, −0.001]. An exploratory paired world t interval [−0.074, +0.008] includes zero. The coverage cost is clearer than the net decision change. [Frozen estimates][t7] · [Sensitivity][sens7]

**Exploratory explanation.** Among 118 answerable items withheld by H-full, 30 were already withheld by L1, 43 first failed because a citation was later than the query year and 45 failed agreement. All 43 had correct values. In 41 a visible cited sentence also contained the value. A mention alone need not justify it. Eight other date rejections were on non-answerable items. [Gate logic][mech7] · [Rejections][gate] · [Citation audit][gateDetails]

Requiring only strict name agreement with an answering ledger in a replay of L1 produced 0.888 decision accuracy, 0.017 unsupported and 0.228 over-abstention. This recovers about a third of the added abstention. It drops citation checks and approximates alias handling. It does not recover every date rejection or validate a revised verifier. [Replay code][gatepy] · [Results][gate]

## 10. What a short list leaves out

**Bounded comparison of access conditions.** The whole-store resolver can inspect all available extracted claims. It may still miss a fact the extractor lost. Generative readers never received the whole store here. [All conditions][t7] · [Records][q7]

| Mechanism and input | Decision | Unsupported | Over-abstention |
|---|---:|---:|---:|
| Contract reader, top five | 0.723 | 0.194 | 0.304 |
| Verified reader, top five | 0.709 | 0.073 | 0.531 |
| Extracted ledger, top five | 0.731 | 0.087 | 0.453 |
| Model parser, top five | 0.716 | 0.108 | 0.461 |
| Extracted ledger, whole store | 0.921 | 0.031 | 0.132 |
| Model parser, whole store | 0.882 | 0.092 | 0.145 |

Two-hop decision accuracy was 0.93 for the whole extracted ledger and at most 0.07 with retrieved evidence. BM25 delivered every key document at a world-mean rate of 0.592. Even a resolver operating on perfect annotations of only those documents gave unsupported answers at 0.081 [0.065, 0.094], meeting H6. Yet L0’s complete-minus-retrieved unsupported change was +0.006 [−0.023, +0.040]. The earlier failure on a missing relationship does not imply that more context generally hurts. [H6 and breakdown][r7] · [Earlier template][review7]

### Which design did the rule select?

The [registered procedure][p7] recommended verification because H4 passed while H3 left D-ext versus L1 unresolved on decision accuracy, +0.008 [−0.022, +0.035]. The secondary model-parser result H3b was also inconclusive on decisions, −0.020 [−0.054, +0.013]. D-ext over-abstention rose from 0.050 in development to 0.190 on held-out phrasing. [Study results][r7]

The procedure never required H-full to beat D-ext. On complete evidence H-full minus D-ext was −0.041 [−0.055, −0.028] on decisions, −0.147 [−0.176, −0.115] on justified answers and −0.012 [−0.019, −0.006] on unsupported answers. On top-five evidence the corresponding estimates were −0.022, −0.092 and −0.015. [Direct comparisons][t7]

The restraint benefit extended to wrong values on answerable retrieved items, 0.093 for L0, 0.077 for L1 and 0.031 for H-full. A post hoc approximation using model-parsed questions and H-light yielded 0.015 unsupported with complete packages versus 0.073 for the model-parsed ledger. It used accepted gold aliases as a proxy for unavailable canonicalization. It is a sensitivity check with privileged information. [Calculation][group7py] · [Results][group7]

## 10.1 What the rule ablations can show

**Confirmatory H7 for the ledger, exploratory comparison for H-full.** Removing a rule counted as evidence under H7 if the pointwise interval showed lower decision accuracy or higher unsupported answers. The V0 rule used D-ext in the package or store condition. All five passed in both. The [plan][plan7] also studied H-full. Applying the same threshold to those outputs here is descriptive. Each cell gives change in decision accuracy / change in unsupported rate. [Registered scope][p7] · [Changes and intervals][t7]

| Rule removed | Ledger, complete | Verified, complete | Verified, top five |
|---|---:|---:|---:|
| Visibility | −0.013 / +0.017 | −0.004 / 0.000 | −0.001 / −0.002 |
| Modality | −0.088 / +0.158 | −0.008 / +0.017 | −0.006 / +0.010 |
| Supersession | −0.104 / 0.000 | −0.088 / 0.000 | −0.031 / 0.000 |
| Conflict | −0.057 / +0.133 | +0.009 / +0.006 | +0.013 / +0.002 |
| Premise | −0.058 / +0.160 | +0.002 / +0.023 | +0.009 / +0.004 |

Supersession alone met the criterion inside H-full in both conditions. Conflict met it in neither. Premise, visibility and modality met it only with complete evidence. Removing the premise check on retrieved items improved decisions by +0.009 [+0.004, +0.015]. The corresponding conflict gain was +0.013 [+0.001, +0.026] and crossed zero in a paired world t sensitivity. The reader already received the rules, so these ablations measure the added check. [Sensitivity][abl7]

**Why the scope is narrow.** The same contract generated the gold decisions. With annotations, separately removing modality, conflict or premise checks added exactly one sixth to the unsupported rate in complete packages. The visibility decision effect shrank from −0.102 with annotations to −0.013 [−0.023, −0.004] with extraction. Assigning publication time to undated claims let effective-time logic do some of the filtering. H1–H7 had no familywise adjustment. The contract tests are useful diagnostics, with no estimate of real-world necessity. [Construction and limits][r7] · [Ablations][t7]

H5 passed its discrimination rule. Mean within-world AUROC, the chance of ranking a correct response above an incorrect one with ties split, was 0.591 [0.536, 0.643]. Pooled mean confidence was 0.927 against 0.798 joint status-and-decision accuracy. Relying on confidence alone has little support here. [Definition][a7] · [Calibration][q7]

## 11. What changed in a working service

### Alpha · Bounded evidence of transfer

[Alpha][alpha] persisted caller-supplied memories, versions and provenance in SQLite. Lexical and linked retrieval fed a deterministic assessment. A shared selection could also go to a text reader, the 006.7 compiler or untrained modular KV. The prompt now asked for memory answers in prose. The same frozen Qwen3-4B read at most six selected memories on CPU. The [CPU spike][spike] and [restart check][smoke] tested feasibility. The compiler had been trained for synthetic integer answers. Prose, prompts, content and environment changed together. The gap is compatible with task specialization. Its cause is unidentified. [Compiler task][p66]

On 110 fictional items in five worlds, the [frozen scorer][aq] credited text, C2 and untrained with 94, 59 and 41 correct. It credited incidental mentions and misread some abstentions. A one-sided audit’s 102/110 for text was withdrawn. Claude relabelled all 330 replies with backend hidden, subject to prior exposure. Correct counts became **95, 60 and 44**. C2 minus text was −31.8 points [−41.8, −21.8] by both methods. The interval resamples items. Within-world dependence can affect coverage in either direction. Across five worlds the relabelled differences ranged from −40.9 to −18.2 points. [Claude labels][pname] [Erratum][err] · [Relabelling][rescore] · [Paired results][rescoredata]

Evidence mode matched all 100 applicable structured statuses. The caller supplied the keys. No deleted memory was delivered in these probes, yet a reader could substitute a distractor’s value. On replay, 20 of 60 correct C2 answers cited the wrong delivered memory. Scorer and verifier revisions fitted to these answers are development results. [Contract checks][err] · [Verification replay][replay]

### Latency depends on what is already cached

For six medium memories on four CPU threads, median time to first token was 2.52 seconds for text and 0.21 seconds for resident neural states. Adding the measured 2.31 seconds to compile six misses to 0.21 seconds gives about 2.52 seconds before decoding. This is arithmetic on component timings. The measured medium artifact was 11.3 MiB per memory. Decode speed was about six tokens per second with the other service idle. Output lengths differed. These are local microbenchmarks with an uncached text comparator, separate from the reuse simulation and from end-to-end service latency under load. [Performance conditions][perf] · [Raw timings][perfdata]

[Alpha.1’s API][api] distinguishes knowledge time from world time, counts restatements in A→B→A and withholds a response invalidated by in-flight deletion. A final-send race and unsanitized freed disk blocks remain [documented limits][limits]. Behavioral checks do not establish physical erasure.

## 11.1 Alpha.1 and the assistance control

In development, a text reader given the assessed values **without the memories** scored 104/110. This control changed what a high score could mean. A reader can restate an answer already supplied to it. [Development ablations][ablate] · [Recorded conditions][abdata]

The [fresh plan][bp] fixed the suite and code by digest. It crossed three backends with three conditions on 190 items across five new worlds. Every condition received the same selection per item. Harder cases included namesakes, repeated statements, paraphrases and questions lacking structured keys. **Bounded full-grid counts.** The frozen scorer failed validation for two cells. Comparisons involving them are descriptive. [Rows][brows] · [Report][bq]

| Correct out of 190 | Text | C2 | Untrained |
|---|---:|---:|---:|
| Base reader | 155 | 108 | 67 |
| Roles without values | 166 | 125 | 81 |
| Values plus rules | 188 | 171 | 175 |

C2 gained +33.2 points [+25.3, +41.1] with values and rules and +8.9 [+1.6, +16.3] with roles alone. With values supplied, C2 versus untrained was unresolved at −2.1 [−5.8, +1.6] points. This supports labelled assistance. It gives no clear reason to pay for compilation in that mode. [Paired comparisons][br]

**Exploratory sensitivity.** Resampling individual items may give misleading intervals for new worlds. Paired t intervals over five worlds gave −24.7 [−34.1, −15.3] points for base C2 minus text and −2.1 [−7.5, +3.3] for assisted C2 minus assisted untrained. These use scorer labels and cannot repair failed validation. [Computation][sensAlphapy] · [Output][sensAlpha]

The [decision rule][bp] required a qualifying improvement for text or C2 and no significant deterioration in either. The study [reported][br] both assistance conditions as clearing that bar, then qualified its product advice. This was a subsequent construct-validity judgment. Supplied answers obscure memory use and labels alone broke an important case. We preserve the reported verdict and make no default recommendation from that test.

**Exploratory reversals.** When a statement reverted from A to B and back to A, role labels reduced text accuracy from 6/10 to 0/10. They may have encouraged reliance on first recording dates. For keyed conflicts the same labels improved text from 4/10 to 10/10. Across keyed and unkeyed conflicts base C2 scored 0/20 against text’s 9/20. Tracking restatements in storage cannot ensure that a reader uses them correctly. [Cells][br] · [Responses][brows]

## 11.2 What the Alpha labels can establish

### Validation and dependence

Backend-blind Claude labellers agreed with scorer v2.2 on 421/432 sampled replies. Base text and roles-only untrained each reached 45/48, below the 95% threshold. The [plan][bp] gives precedence to the labelled subset for affected comparisons. Text scored 48/48 with values, 39/48 at baseline and 43/48 with roles. Here and in the Alpha rescore, “hand” fields refer to language-model judgments against a rubric. Prior exposure and shared model families limit independence. [Sample][sample1] · [Agreement][agree1] · [Rubric][labels]

**Bounded counts, exploratory tests.** Each condition and backend had a separate sample of 48 from the same 190 items. These samples share worlds and some items. The resulting comparisons lack the intended full pairing. The historical two-sample Fisher results are shown for audit only. [Subset calculation][subcode] · [Output][bsub]

| Text comparison or baseline | Shared items | Fisher p | Discordant pairs | Paired p |
|---|---:|---:|---:|---:|
| Assisted vs base text | 11 | 0.0026 | 1 / 0 | 1.000 |
| Base text vs base C2 | 13 | 0.0253 | 4 / 0 | 0.125 |

Independently drawing subsets can produce independent sample means conditional on a fixed set of responses even when some items coincide. Overlap alone does not prove dependence under that model. However, finite sampling without replacement and shared items and worlds do not justify a standard independent-binomial Fisher analysis for inference to new cases. Exact McNemar tests on the tiny intersections discard most labels. Neither method recovers the planned comparison. A paired audit would sample the same items across arms.

### What the verifier missed

Verification flagged 107/123 non-correct and 3/309 correct answers in the rubric sample. In the full scorer grid it flagged 396/474 non-correct replies. Of the 78 missed, 71 were in the unkeyed direct, correction, deletion and composition groups. We count pass and not_applicable as unflagged. [Raw grid][brows] No deleted memory was delivered. Three forbidden-value mentions were judged coincidental. Requiring explicit conflict recognition in a secondary rescore reduced base text from 155 to 150 correct, with only 4/20 conflicts recognized. [Verification][br] · [Strict rescore][strict] · [Strict subset][strictsub]

## 12. Retrieval from recorded conversations

### 008 · What was held out?

Hugging Face’s [recall-eval][benchmark] asks whether a search reply contains a message annotated as answering a question. The [split][split] held out 388 questions in 338 clusters. It comprised funes-memory (120), ShareGPT English and translated Chinese (50 each), SWE-chat Chinese (50) and Portuguese (18), and thomasmustier-pi-sessions (100). Only the last corpus and author were entirely reserved from IVIK’s development comparisons. Its conversations were indexed before the test. [Source revisions][sources] · [Protocol][p8]

**Prior exposure.** The [funes results card][card] reported 69 of 100 pi-sessions questions found without framing and 87 with it. The frame and its effects across sets were public before the IVIK freeze. The [design][design8] cites the gain. No set was blind to this prior knowledge. Applying IVIK’s framing rule to published funes anchors in a post hoc comparison yielded identical message sets after deduplication for 4,812/5,408 hits across the full benchmark, including 794/800 on pi-sessions. [Comparison][framepy] · [Counts][frame]

**Development.** The [official baseline reproduction][official] processed the full benchmark. The investigators report inspecting only aggregates at that stage. Approximately 40 variants were screened on 288 development questions. Both the primary metric and the selected arms followed development. A [code and data check][freeze] preceded the recorded single test pass, with no reported exclusions or changes. These records cannot establish what anyone saw. [Development notes][dev8] · [Run log][log8]

**Question separation is imperfect source separation.** No test question identifier appears in the corresponding development split. In a retrospective comparison, 34 test questions shared an annotated answer message with development and 97 shared an answer session. Omitting the latter left 291 questions. H1, H2 and H3 below then gave +0.035 [+0.003, +0.069], +0.055 [+0.031, +0.082] and +0.027 [+0.007, +0.048]. These unadjusted sensitivities argue against overlap alone explaining the results. They cannot remove prior knowledge of the benchmark or establish transfer. [Overlap method][nooverpy] · [Results][noover]

The benchmark has annotated targets. It supplies no scored test here of answering, resolving contradictions, declining a false premise, detecting lack of evidence or forgetting a deleted record. An annotated message can record a mistaken belief.

## 12.1 Comparing replies at a fixed budget

### Ranking and presentation

The lexical baseline (C0) uses BM25. C1 adds a BGE cross-encoder to rerank the top 30. C4 uses that reranker on 30 candidates from the fused ranks of 100 lexical and 100 multilingual E5 results. C5 draws 200 per method and filters for prose with an exception for user answers returned by a tool. Each returns up to eight hits. [Arm definitions][arm8]

A hit starts with its anchor message. The neighbour window (Wp) adds the preceding and two following prose messages where available. The [funes-style exchange frame][rel] (E) adds the user request, last prose assistant report and next user turn. K2 adds candidates through source-linked claims and prefixes message text with claims for reranking. It still returns the source messages. [Acquisition][prompt8] · [Scoring][eval8]

### Outcomes and inference

Official **found@8** credits a gold message in the first eight hits regardless of length. For each budget, read distinct messages in reply order, charging each in full. Score one if the running character count at the first gold message is within the budget, otherwise zero. Average the indicators at 2k, 4k, 8k, 16k and 32k characters, then average equally over questions. This **budget curve** rewards finding the message early. It treats the five chosen budgets equally. [Implementation][cmp8]

**Confirmatory pooled results.** The frozen procedure summed paired differences within translated question clusters, then used two-sided cluster sign flips (100,000 draws) and cluster bootstrap intervals (10,000 draws, dividing by resampled question count). All three passed Holm adjustment at familywise 0.05. Intervals are pointwise. [Plan][p8] · [Code][a8] · [Output][q8]

| Contrast on C5 | Curve gain | 95% interval | Holm p |
|---|---:|---:|---:|
| H1 · K2 + Wp vs Wp | +0.042 | [+0.012, +0.072] | 0.0136 |
| H2 · E vs bare hits | +0.055 | [+0.034, +0.078] | <0.0001 |
| H3 · E vs Wp | +0.020 | [+0.003, +0.037] | 0.0218 |

H1 changes both candidate selection and reranking. H2 replicates a known contextual benefit using fixed character budgets. A standard window alone gained 0.035 over bare hits in secondary analysis. H3 estimates the smaller incremental difference between frames on the same ranking. [Secondaries][q8]

## 13. What the pooled gains conceal

### The budget changes the ordering

**Bounded arm summaries.** Counts are out of 388. Length is the upper middle reply in characters. Time is the median of six set medians on 12 CPU threads. No comparable time is available for published funes. [Counts][q8] · [Lengths and estimates][t8] · [Aggregation][report8]

| Retrieval | Curve | At 8k chars | Found@8 | Characters | Cold estimate |
|---|---:|---:|---:|---:|---:|
| Alpha lexical (A0) | 0.456 | 192 | 230 | 10,977 | 6 ms |
| BM25 (C0) | 0.514 | 217 | 258 | 11,923 | 9 ms |
| Reranked BM25 (C1) | 0.623 | 261 | 294 | 13,508 | 10.4 s |
| Reranked fusion (C4) | 0.626 | 258 | 294 | 12,110 | 9.9 s |
| Filtered, deeper (C5) | 0.682 | 290 | 316 | 11,064 | 9.8 s |
| C5 + Wp | 0.718 | 303 | 343 | 19,672 | 9.8 s |
| C5 + E | 0.738 | 313 | 345 | 15,702 | 9.8 s |
| C5 + K2Wp | 0.760 | 316 | 362 | 18,851 | 11.4 s |
| C5 + K2E | 0.773 | 325 | 361 | 16,045 | 11.4 s |
| Published funes 1.14.0 | 0.695 | 295 | 347 | 16,501 | — |

**Exploratory contrasts.** C1 over C0 gained +0.109 [+0.076, +0.142]. C4 over C1 gained +0.003 [−0.016, +0.022], trading 13 gains for 13 losses at found@8. The reranker comparison is stronger evidence than the case for mandatory fusion. The earlier unreranked hybrid sometimes lost deep recall (§2). The larger C5 gain bundles depth and filtering. [Review comparison][rerank] · [Implementation][arm8]

C5 + E found two fewer questions than funes at eight hits, yet gained +0.042 [+0.011, +0.074] on the pooled curve. IVIK charged full messages for the published hits. Mean reply length rose from 16,029 as published to 27,383 as charged. The discrepancy varies by set and can reverse. Together with prior tuning of funes, this precludes a clean comparison of product efficiency or superiority. [Rescoring][ext8] · [Lengths][charge] · [Contrast][strat] · [Prior tuning][intro]

K2E led the observed curve. K2Wp led found@8. Their ordering was outside the primary tests. In H1 at 8k characters, claims gained 41 questions and lost 28 (unadjusted exact McNemar p = 0.148). Clearer gains at 16k and 32k are exploratory budget-specific observations. [By budget][charge] · [Frozen counts][q8]

## 13.1 How dependent are the gains on the sample?

**Exploratory.** The first table shows changes within each group on the primary curve. The second drops each group and reports question-weighted differences and pointwise 95% cluster-bootstrap intervals. English and translated ShareGPT items stay together. These reviewer analyses used 20,000 draws. No additional contrast is confirmatory. [Archived counts][q8] · [Computation][stratpy] · [Estimates][strat]

| Group | Questions | H1 claims | H2 context | H3 frame |
|---|---:|---:|---:|---:|
| funes-memory | 120 | +0.097 | +0.062 | +0.005 |
| ShareGPT together | 100 | +0.032 | 0.000 | −0.002 |
| SWE-chat Chinese | 50 | −0.004 | +0.092 | +0.048 |
| SWE-chat Portuguese | 18 | −0.067 | +0.033 | +0.011 |
| pi-sessions | 100 | +0.030 | +0.088 | +0.048 |

| Group omitted | H1 claims | H2 context | H3 frame |
|---|---:|---:|---:|
| funes-memory | +.018 [−.014, +.050] | +.052 [+.028, +.080] | +.027 [+.006, +.049] |
| ShareGPT together | +.046 [+.008, +.084] | +.074 [+.047, +.104] | +.028 [+.008, +.048] |
| SWE-chat Chinese | +.049 [+.015, +.083] | +.050 [+.028, +.073] | +.016 [−.002, +.033] |
| SWE-chat Portuguese | +.048 [+.017, +.078] | +.056 [+.034, +.080] | +.021 [+.003, +.038] |
| pi-sessions | +.047 [+.012, +.081] | +.044 [+.022, +.068] | +.010 [−.009, +.029] |

H2 remained positive in every omission analysis. H1 weakened without funes-memory. H3 was small and unresolved without either pi-sessions or Chinese SWE-chat. ShareGPT alone showed small reversals for H2 in English and H3 in Chinese. [Individual sets][q8] Omitting a group reduces information and changes the target mix. A zero-crossing interval cannot establish absence. Clustering by first annotated session also retained positive pointwise intervals for the three pooled effects. None of these resamplings measures variation over a population of new users. [Sensitivity results][strat]

On pi-sessions, 19 of 24 C5 misses reached the correct session and 12 the right exchange. E increased found@8 from 76 to 90 of 100. H2 was +0.088 [+0.038, +0.142], H3 +0.048 [+0.012, +0.088] and H1 +0.030 [−0.030, +0.094]. These results concern an author and corpus held out within IVIK, with prior benchmark exposure as described in §12. [Diagnostics][desc8] · [Subgroups][t8]

## 13.2 Whose answer fits?

### Annotation and length

The [benchmark][benchmark] often selects the user turn expressing a decision or the assistant report closing an investigation. E preferentially adds those roles. Among first listed gold messages, 350/388 were a user turn or final report and only two were tool outputs. Another listed message could have a different role. [Role counts][roles] · [Method][rolespy]

**Exploratory H2 by first annotated role.** The role is defined before evaluating a ranking. Effects compare E with bare C5. These groups differ in content as well as role. [Question-level analysis][strat] · [Procedure][stratpy]

| First source | Questions | Curve difference | 95% interval |
|---|---:|---:|---:|
| User turn | 90 | +0.129 | [+0.073, +0.191] |
| Final assistant report | 260 | +0.040 | [+0.017, +0.065] |
| Other | 38 | −0.016 | [−0.053, +0.026] |

The gain supports retrieval of decisions and reported outcomes on this mix. Questions about commands or intermediate reasoning remain poorly represented. Unlisted valid restatements can score as misses. The draft-replacement result below measures recovery of annotated messages, a different objective from resolving an updated fact.

On pi-sessions the length diagnostic flagged 29/100 questions whose first annotated answer exceeded 2,000 characters. The **shortest** annotated answer exceeded 2,000 characters on 23/100. Those 23 could never score at 2k even at rank one. On translated ShareGPT the C5 upper middle length was 4,924 characters in Chinese and 9,631 in English. Code points buy different amounts of content. Length ratios do not measure token or semantic equivalence. [Failure analysis][desc8] · [Shortest gold][charge] · [Set summaries][hits8]

### Operating costs

At pi-sessions scale, A0 and C0 took about 53 and 80 ms, C5 + E 11.2 s and C5 + K2E 11.9 s by the study estimator. The pooled timing gives small and large sets equal weight. Each first-seen reranker pair inherits its batch’s average time. Reuse across arms mixes order, batch size and text length. Cold values are reconstructed estimates. Framing needs no new scoring model but lengthens replies relative to bare hits. Neither BM25 + E nor a fast unreranked hybrid + E was tested here. [Timing][time8] · [Pair accounting][cost8] · [Results][t8]

Claim extraction with one Qwen4-35B-A3B Q4 model and the r8-acquire-v1 prompt took 55.2 GPU-hours, including 21.6 for pi-sessions. Transfer to other extractors and the cost of maintaining updated claims remain open. [Model and cache][freeze] · [Costs][r8]

## 13.3 Negative results and controls

**Exploratory estimates.** The remaining preregistered contrasts have **no multiplicity adjustment**. All entries are changes in the pooled budget curve, rounded from the [frozen secondary output][q8]. The [code][arm8] defines what each contrast actually changes.

| Secondary comparison | Difference [95% interval] |
|---|---:|
| S1 · Prose filter + depth 200 vs all messages at 100 | +0.0567 [+0.0302, +0.0835] |
| S2 · Wp vs bare C5 | +0.0351 [+0.0137, +0.0580] |
| S3 · K2 without a frame vs C5 | +0.0325 [−0.0021, +0.0665] |
| S4 · Claim-only ranking (K3) vs C5 | −0.1041 [−0.1489, −0.0587] |
| S5 · K2 with E vs E alone | +0.0356 [+0.0052, +0.0668] |
| S6 · Add exchange links to C5’s candidate pool | +0.0041 [−0.0166, +0.0249] |
| S7 · Add those links with E present | −0.0072 [−0.0240, +0.0091] |
| S8 · Replace drafts with later near-duplicates | −0.0278 [−0.0558, −0.0021] |
| S9 · Fusion, depth, filter and window vs C1 | +0.0948 [+0.0640, +0.1266] |
| S10 · A0 vs C0 | −0.0577 [−0.0928, −0.0218] |
| S11 · C5 + Wp vs published funes | +0.0222 [−0.0126, +0.0568] |
| S12 · C5 + K2Wp vs published funes | +0.0644 [+0.0274, +0.1026] |

**Selection and presentation behave differently.** Adding exchange links before reranking can displace useful candidates. Showing the exchange after ranking preserves the chosen hits. Near-duplicate replacement can hide the very draft the user asked about. Resolving competing factual claims at a given time is a different operation. K3 ranked claims and returned their first source messages. It lost access to evidence that message search could still find. [Failure analysis][r8]

**The controls limit attribution.** C5 also deepened the pool relative to C4. S9 changed several components together. A0 reproduced Alpha’s lexical scoring in a separate index and was especially weak on Chinese SWE-chat. These comparisons neither isolate a required model nor evaluate the entire Alpha service. Published funes 1.14.0 had been tuned on these questions. S11 and S12 provide context only. [Harness checks][dev8] · [Protocol limits][p8]

## 14. Conclusions and limits of inference

### Practical implications · Engineering judgments

**Locate the source.** The controlled replication supports showing context for decisions and final reports in similar conversations. The extra gain over a simple window is modest and depends on corpus mix. Replies were longer than bare hits. The value of framing on cheaper pipelines remains unknown. [008 framing tests][q8] · [Cost estimates][t8]

**Make the source usable.** A person’s alias, a pronoun antecedent or the other end of a relation can be essential even when the annotated proof fits the budget. The structured Pathfinder and the claim-assisted reader show different benefits from organizing evidence. The narrative reversal and the reader change limit both conclusions. Preserve the original text and make every normalization traceable. [Chronicle][r5d] · [Acquisition][r5l]

**Determine what follows.** A relevant source might be a proposal, a rejected draft or one of two incompatible reports. A second message can change the answer without changing the relevance of the first. Show what was checked and what is missing. State conflict or uncertainty explicitly. Verification should remain visible even when the model supplies fluent prose. [Epistemics][r7] · [Alpha.1][br]

### Boundaries of the evidence

- **Sampling.** Fresh synthetic worlds vary names and events within a generator. Even a held-out document family shares its ontology. Repeated readers, shared worlds and reused suites preclude treating each row as an independent replication. Item-level tests can understate dependence within worlds. [Design][p5d] · [Alpha plan][bp]
- **Scoring.** Substring matches, exact atomic answers, status decisions, proof coverage and finding an annotated message have different denominators. The program supplies no defensible pooled accuracy or cross-study leaderboard. Incomplete gold lists can penalize valid restatements. Character budgets also differ from model token costs across languages. [Scoring changes][valid] · [External metric][eval8]
- **Deployment.** The conversation test did not exercise extraction truth, conflict resolution, deletion or generated answers. The synthetic epistemic test assumed a contract and structured relations. Neither study establishes the reliability, latency, privacy or user value of a combined service. [008 limits][r8] · [007 limits][r7] · [Operational limits][limits]

**Conclusion.** Our engineering judgment favours versioned evidence and replaceable retrieval. Reserve assessment for structured, scoped inputs. Leave inferred claims experimental. It does not establish a universal ranking algorithm, a general-purpose truth resolver or a case for integrating the tested neural compilers. The [V0 recommendation](IVIK-V0-RECOMMENDATION.md) translates these findings into choices.

## Appendix A. Evidence register · 000–005

Each source link resolves to a file or directory at a full Git commit in **derrik/ivik**. The [closing snapshot][end] is 24d09630a35170ed768e640757476516cb0f8472. An archive commit records the result. A linked plan or freeze identifies the protocol, which can predate that commit. With a local clone, use `git show <commit>:<path>` for text and `git ls-tree -r <commit> <directory>` to locate run members.

| Study | Protocol or control | Results and reproducibility artifacts |
|---|---|---|
| 000 | [Genesis implementation][oldcode] | [Run pair][zr] · [Command, checks and hashes][zero] |
| Phase II and II.1 | [Audit][audit] · [Earlier study][st1] · [Review][review] | [Final plan][s2plan] · [Source][s2code] · [Raw data][s2data] · [Manifest][s2manifest] · [Report][st2] |
| 002 | [Frontier contract][front] · [Pilot status][pilot] | [Investigation script][twoScript] · [Counts and digest][two] |
| 003 | [Preregistration][p3] | [Run records][data3] · [Paired analysis][q3] · [Verification][v3] |
| 004A | [First freeze][p4] · [Neural refreeze][p4n] | [Initial results][q4] · [Extension][q4n] · [Environment][env4] |
| 004B | [Plan][p4b] · [Disclosures][r4b] | [Responses][records4] · [Contrasts][q4b] · [Replay checks][v4b] |
| 005A–C | [A plan][p5a] · [B plan][p5b] · [C plan][p5c] | [Exploration][q5a] · [Gate diagnostics][g5a] · [Update scripts and results][v5b] · [Reader checks][v5c] |
| 005E.1–4 | [Selection][sel5e] · [Preregistration][p5e] | [Composition][q5e] · [Scaling][q5e2] · [Lifecycle][q5e3] · [Reader][q5e4] · [Verification][v5e4] |
| 005D and scaling | [Design][p5d] · [Driver correction][dev5d] | [Evaluation][q5d] · [Larger worlds][sq5d] |
| 005D.F | [Plan][p5f] · [Deviations][dev5f] | [Calls][data5f] · [Independent verification][v5f] |
| 005G.1–2 | [Grammar][p5g] · [Local][p5l] · [Paid][p5p] | [Grammar run][q5g] · [Local replies][data5l] · [Checks][v5l] · [Paid runs][d5p] |

**Source precedence.** Later [004A][r4n], [004B][r4b], [005D][r5d] and [005E.4][r5e4] records supersede interim availability notes. In 002 the [003 narrative][r3] reports 23 malformed responses but lists 6, 15, 2 and 2. The [individual arm records][two] sum to 25. The original local record digest matches that file. The discrepancy concerns the narrative total.

**Statistical conventions.** In the paired synthetic studies, differences use the archived order of subtraction and generally resample worlds, preserving questions within each. Frontier comparisons also use paired question-level tests. Scaling sizes can be independent. Intervals in this report are 95% unless labelled otherwise. A zero-crossing interval leaves a direction unresolved. Non-inferiority uses its declared loss margin. [003 methods][r3] · [005E methods][r5e] · [006.7 criteria][p67]

## Appendix B. Sources for 006–008 and Alpha

| Study | Protocol or control | Results and reproducibility artifacts |
|---|---|---|
| 006 pilot | [Rehearsal scope][r6old] · [Audit][a6] | [Mock run][q6old] |
| 006 continuation | [Protocol][p6] · [Executed source guide][d6] | [Manifest][m6] · [Verification][v6] · [Capacity][q6c] · [Reader][q6w] · [Edit layer][q6p] |
| 006.2–3 | [Workload configuration][d62] · [Application configuration][d63] | [Beyond Facts][q62] · [Applying Knowledge][q63] |
| 006.4–5 | [Injection plan][p64] · [Adapter plan][p65] | [Worker][d64] · [Injection records][data64] · [Adapter records][data65] · [Interpretation][r65] |
| 006.6 | [Plan][p66] · [Original digests][h66] · [Correction][fix66] | [Original][data66] · [Corrected][correct66] · [New digests][hash66] · [Cost benchmark][cost66] |
| 006.7 | [Selection][sel67] · [Plan][p67] · [Digests][hash67] | [Runs][data67] · [Trace hashes][t67] · [Reuse][sim67] · [GPU validation][v67] |
| 007 | [Preregistration][p7] · [Mechanisms][mech7] | [Items and outputs by world][data7] · [Summary][q7] · [Scoring][a7] |
| Alpha | [Plan][ap] · [Scoring correction][rescore] | [Replies][arows] · [Labels][rescoredata] · [Verifier replay][replaydata] · [Timings][perfdata] |
| Alpha.1 | [Plan][bp] · [Rubric][labels] | [Rows][brows] · [Subset][bsub] · [Frozen][bq] · [Strict][strict] |
| 008 | [Sources][shas] · [Split][split] · [Freeze][freeze] · [Run procedure][run8] | [Log][log8] · [Hits and scores][hits8] · [Confirmatory][q8] · [Descriptive][desc8] |

### Checking the subsequent analyses

The review calculations re-use the same observations. We reran the [archived analyses][scripts] of study outputs and compared their text with the saved results. Agreement checks the calculation given those inputs. It adds no independent subjects. Our [offline checks](reproduction/README.md) also start from individual records for selected claims.

- [Corrections][corr5py] split strict and factual credit. [Reliability][sens67py] compares item and world uncertainty. For the underlying environments see [006.5][d65], [006.6][d66] and [006.7][d67].
- [007 sensitivity][sens7py], [rejections][gateDetailspy] and [paired rule changes][abl7py] address different questions. The first varies the unit of inference, the second traces decisions and the third counts changes on the same cases. The [whole-store analysis][store7py] changes the evidence available to the resolver. [Alpha.1][sensAlphapy] compares assistance conditions.
- [Reranking][rerankpy] holds the reranker fixed. [Omission and clustering][stratpy] and [overlap][nooverpy] change the sample or the unit of resampling. The [length audit][chargepy] traces full-message charging. These are exploratory checks on the pooled results.

## Appendix C. What can be reproduced?

### Timing and independence of the record

The repository stores these protocols. We found no independent registration record. A prior Git commit supports ordering within the archive. It cannot prove adherence, lack of prior exposure, or calendar time. We use bounded status where the first tracked plan or configuration and results appeared together. The following are registration disclosures, including diagnostic runs.

| Stage | Joint appearance | Interpretation |
|---|---|---|
| Phase II.1, study 002 | [59694283][git0] | Corrected instrument check |
| First 004A | [7eff8fd9][git1] | Initial configuration and report. Neural refreeze was separate. |
| 005G.1 | [f4831936][git2] | Held-out wording failure |
| 006 continuation | [a1bdeca0][git3] | Retrospective, reused worlds |
| 006.2 and 006.3 | [3a2f25fc][git4] · [82219ad9][git5] | Deterministic diagnostic configurations and results |
| Alpha and Alpha.1 | [084b5af9][git6] · [764aaca4][git7] | Separate suites, each plan archived with its results |

The [008 protocol][p8] and [freeze][freeze] precede [test results][git8]. The [007 protocol][p7] and [code hashes][f7] precede its [results][q7]. Inspect file introductions with `git log --diff-filter=A -- <path>`. Some early “frozen” references describe the authors’ procedure, without independent assurance of a pre-results timestamp.

### Authorship, model use and review

**Human contribution.** Derrik Sakima conceived and directed the IVIK research program, set its goals and scope, supervised the AI-assisted work, and approved this report for open publication. He takes responsibility for the published report.

**Research and implementation.** The [Anvil development record][anvilroles] credits Claude with software design, Claude and Qwen with implementation, and Codex with writing tests. Claude Opus 5.5 assisted with study design, experiment code and analysis, as recorded in the commits for [008 development][devcredit] and [results][git8].

**Evaluation.** Sonnet and local models served as experimental components. Claude-family models supplied [Alpha labels][pname] and [Alpha.1 judgments][sample1]. The [rubric][labels] mentions a human check. We found no archived record confirming one. No result relies on independent human validation.

**Analysis, writing and review.** OpenAI Codex checked the archive, replayed statistics, drafted the [original synthesis][orig], prepared the revision and response, and produced the print edition. [Claude Opus][opus] and [Gemini Carbon][carbon] reviewed both editions. Opus disclosed shared model lineage with study development and labelling. AI review supplies neither independent replication nor formal academic peer review.

## Appendix D. Reproduction guide

### From a clone

The [repository][end] was public at review. Check out the revision containing this report and its supplement at docs/research/revised/reproduction/README.md. Each historical link pins an earlier source. Keep the revised files available when inspecting old objects. Python’s standard library suffices for the bundled offline replay. Run from the project root.

- `python3 docs/research/revised/reproduction/replay.py` checks the recovered 002 and 006.7 digests, the 008 frozen code and split, all arm counts, paired gains and losses, and curve differences.
- Add `--full` for the original sign flips, bootstrap intervals and Holm decisions. The adapter supplies saved offsets to the unchanged statistical functions. The [supplement](reproduction/README.md) documents the format and optional regeneration. The original [hits][hits8] alone lack per-question offsets. The unmodified command-line pipeline still needs the external sources.
- For a hand check, sum E’s budget counts (173, 272, 313, 331, 342) and subtract the corresponding C5 sum (154, 259, 290, 306, 315). Divide by five times 388 to obtain 107/1,940, or +0.0552. [Frozen counts][q8]

The revision reconciled file manifests for Phase II.1 study 002, 003, 004B, 005C, 005E.4 and the 006 continuation, tracked 007 and 008 freezes, and the [005E manifest][mani5]. The [checker][verify5] uses a trailing exclamation mark for a decompressed digest. The [README][read5] matches. For 006.6 distinguish the original interface from the subsequent correction. The [review scripts][scripts] document extra requirements for post hoc analyses.

### With external assets

The local Qwen4-35B-A3B Q4_K_M GGUF matches the [preserved public file][q4model] byte digest in the [008 freeze][freeze] and [007 record][f7]. This identifies a downloadable artifact. Its original conversion recipe, exact source-weight ancestry and download route remain unverified. The three local Qwen3-4B-Instruct-2507 weight shards match the [public revision][q3model] identified in the [006.6 protocol][p66]. This backbone used bf16. See the accompanying [reproduction guide](reproduction/README.md) for file digests and local dependencies.

Hosted replies can be rescored. Identical future generations and throughput are not assured. Original training pools, trained compilers, server environments, some generated worlds and index caches remain outside Git. Rebuilding the 008 offsets from raw sources needs the pinned [datasets][sources] and [source hashes][shas]. This revision reused saved outputs. No new model, benchmark or serving experiment was run.

## References · Retrieval and assessment

Bibliographic entries link to the publisher, release, archived manuscript or versioned preprint. The year for an arXiv manuscript refers to initial posting. The evidence registers identify IVIK’s internal sources.

- Corvoysier, D. (2026). [Introducing recall-eval][intro]. Hugging Face. [Dataset and annotation guide][benchmark] and [funes results card][card]. Benchmark materials.
- Hugging Face (2026). [funes v1.12.0, improve recall reply][rel]. Software release.
- Robertson, S. and Zaragoza, H. (2009). [The Probabilistic Relevance Framework. BM25 and Beyond][bm]. Foundations and Trends in Information Retrieval.
- Cormack, G., Clarke, C. and Buettcher, S. (2009). [Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods][rrf]. SIGIR.
- Chen, T. et al. (2023). [Dense X Retrieval][densex]. arXiv 2312.06648.
- Wang, X. et al. (2024). [Searching for Best Practices in Retrieval-Augmented Generation][small]. arXiv 2407.01219.
- Pan, Z. et al. (2025). [On Memory Construction and Retrieval for Personalized Conversational Agents][secom]. arXiv 2502.05589.
- Nogueira, R. et al. (2019). [Document Expansion by Query Prediction][docq]. arXiv 1904.08375. Anthropic (2024). [Contextual Retrieval][context]. Technical article.
- Wu, D. et al. (2024). [LongMemEval][longmem]. arXiv 2410.10813. Maharana, A. et al. (2024). [Evaluating Very Long-Term Conversational Memory of LLM Agents][loco]. ACL.
- Jiménez Gutiérrez, B. et al. (2025). [From RAG to Memory][hippo]. arXiv 2502.14802. Xiang, Z. et al. (2025). [When to use Graphs in RAG][graphbench]. arXiv 2506.05690.
- Joren, H. et al. (2024). [Sufficient Context][suff]. arXiv 2411.06037. Gao, T. et al. (2023). [Enabling Large Language Models to Generate Text with Citations][alce]. EMNLP.
- Su, Z. et al. (2024). [ConflictBank][conflictbank]. arXiv 2408.12076.
- Yu, X. et al. (2023). [CREPE][crepe]. ACL. Hu, S. et al. (2023). [Won’t Get Fooled Again][false]. ACL.
- Holm, S. (1979). [A Simple Sequentially Rejective Multiple Test Procedure][holm]. Scandinavian Journal of Statistics.

## References · Memory, editing and serving

### History and model editing

- Jensen, C. S., Snodgrass, R. T. and Soo, M. D. (1994). [The TSQL2 Data Model][bitemp]. Technical report.
- Rasmussen, P. et al. (2025). [Zep][zep]. arXiv 2501.13956. Packer, C. et al. (2023). [MemGPT][memgpt]. arXiv 2310.08560.
- Meng, K. et al. (2022). [Locating and Editing Factual Knowledge in GPT][rome]. arXiv 2202.05262. Meng, K. et al. (2022). [Mass-Editing Memory in a Transformer][memit]. arXiv 2210.07229.
- Mitchell, E. et al. (2022). [Memory-Based Model Editing at Scale][serac]. arXiv 2206.06520. Hartvigsen, T. et al. (2022). [Aging with GRACE][grace]. arXiv 2211.11031.
- Wang, P. et al. (2024). [WISE][wise]. arXiv 2405.14768.
- Kim, Y. (2026). [A Language Model Architecture Whose Initial Weights an LLM Can Write as Code][kim]. Preprints.org, doi 10.20944/preprints202611.3172.v1. Unreviewed preprint.

### Document encoding and cache reuse

- Hu, E. J. et al. (2021). [LoRA][lora]. arXiv 2106.09685. Wang, X. et al. (2024). [KBLaM][kblam]. arXiv 2410.10450.
- Kwon, W. et al. (2023). [Efficient Memory Management for Large Language Model Serving with PagedAttention][vllm]. arXiv 2309.06180. Zheng, L. et al. (2023). [Efficiently Programming Large Language Models using SGLang][sgl]. arXiv 2312.07104.
- Gim, I. et al. (2023). [Prompt Cache][pc]. arXiv 2311.04934. Sun, E., Wang, Y. and Tian, L. (2024). [Block-Attention for Low-Latency RAG][block]. arXiv 2409.15355.
- Yang, J. et al. (2025). [KVLink][kvlink]. arXiv 2502.16002. Yao, J. et al. (2024). [CacheBlend][cb]. arXiv 2405.16444.
- Eyuboglu, S. et al. (2025). [Cartridges][cart]. arXiv 2506.06266.

### Editorial record

[Original manuscript][orig] · [Opus review][opus] · [Carbon review][carbon] · [Review calculations][scripts]

[Reviewed revision][reviewed] · [Response to reviewers][response] · [Final Opus review][finalopus] · [Final Carbon review][finalcarbon]

[r5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/REPORT.md
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[gate]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b2_007_gate.txt
[gatepy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/b2_007_gate.py
[intro]: https://huggingface.co/blog/recall-eval
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[rescoredata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/rescore.json
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[strat]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a3_recompute.txt
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[adr]: https://github.com/derrik/ivik/blob/40529185c12ab292aacd0cefb232930a1bbb70cf/docs/decisions/003-interchangeable-candidates.md
[orig]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/REPORT.md
[samples]: https://github.com/derrik/ivik/tree/24d09630a35170ed768e640757476516cb0f8472/samples
[zero]: https://github.com/derrik/ivik/blob/e2f8bf45c870240b772f712b0143d3613ce5599f/samples/experiment-000/comparison.json
[st2]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/report.json
[two]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/exp002-investigation.json
[q3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/paired-comparison.json
[q4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/report.json
[q4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/comparison.json
[sum5]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/README.md
[r5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/README.md
[q5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/evaluation.json
[q5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/results/independent/analysis-independent.json
[r5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/RESULTS.md
[r5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/RESULTS-LLM.md
[q6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/mechanism/report.json
[q62]: https://github.com/derrik/ivik/blob/56798daaf7f1143bcc77e6d8110a997e795be559/samples/experiment-006.2/report-frozen-run.json
[q65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/runs/heldout/analysis.txt
[q64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/runs/heldout/analysis-primary.txt
[r66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/RESULTS.md
[r67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/RESULTS.md
[q7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.json
[aq]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/summary.json
[bq]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/report.json
[bm]: https://doi.org/10.1561/1500000019
[rrf]: https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf
[densex]: https://arxiv.org/abs/2312.06648v1
[small]: https://arxiv.org/abs/2407.01219v1
[secom]: https://arxiv.org/abs/2502.05589v1
[rel]: https://github.com/huggingface/funes/releases/tag/v1.12.0
[card]: https://huggingface.co/datasets/dacorvo/funes-recall-eval/blob/e0750c5650cb09e09314188a6a5e273eaf34e667/README.md
[design8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/DESIGN.md
[dev8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/DEV-FINDINGS.md
[longmem]: https://arxiv.org/abs/2410.10813v1
[docq]: https://arxiv.org/abs/1904.08375v1
[context]: https://www.anthropic.com/news/contextual-retrieval
[loco]: https://aclanthology.org/2024.acl-long.747/
[hippo]: https://arxiv.org/abs/2502.14802v1
[graphbench]: https://arxiv.org/abs/2506.05690v1
[bitemp]: https://homes.cs.aau.dk/~csj/Papers/Files/1994_jensenTR2051.pdf
[zep]: https://arxiv.org/abs/2501.13956v1
[memgpt]: https://arxiv.org/abs/2310.08560v1
[suff]: https://arxiv.org/abs/2411.06037v1
[alce]: https://aclanthology.org/2023.emnlp-main.398/
[conflictbank]: https://arxiv.org/abs/2408.12076v1
[crepe]: https://aclanthology.org/2023.acl-long.583/
[false]: https://aclanthology.org/2023.acl-long.309/
[vllm]: https://arxiv.org/abs/2309.06180v1
[sgl]: https://arxiv.org/abs/2312.07104v1
[pc]: https://arxiv.org/abs/2311.04934v1
[block]: https://arxiv.org/abs/2409.15355v1
[kvlink]: https://arxiv.org/abs/2502.16002v1
[cb]: https://arxiv.org/abs/2405.16444v1
[kblam]: https://arxiv.org/abs/2410.10450v1
[cart]: https://arxiv.org/abs/2506.06266v1
[lora]: https://arxiv.org/abs/2106.09685v1
[rome]: https://arxiv.org/abs/2202.05262v1
[memit]: https://arxiv.org/abs/2210.07229v1
[serac]: https://arxiv.org/abs/2206.06520v1
[grace]: https://arxiv.org/abs/2211.11031v1
[wise]: https://arxiv.org/abs/2405.14768v1
[kim]: https://github.com/derrik/ivik/blob/d3b0c8a198bda47814de5346013893bf6b4fad80/docs/preprints202611.3172.v1.pdf
[holm]: https://www.jstor.org/stable/4615733
[r4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/REPORT.md
[p5e]: https://github.com/derrik/ivik/blob/62948c1a6f0ab28cb24e237c75e237dbecbbc4ad/samples/experiment-005/005e/PREREGISTRATION.md
[p5d]: https://github.com/derrik/ivik/blob/a5790c8c3563bddc8d10314bf52daf906612c760/samples/experiment-005/005d/PREREGISTRATION.md
[p6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-continuation-protocol.md
[p67]: https://github.com/derrik/ivik/blob/314e09ee18937104101fef8770faa5c02d24153b/samples/experiment-006.7/PREREGISTRATION.md
[p7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PREREGISTRATION.md
[bp]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/PLAN.md
[p8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/PREREGISTRATION.md
[valid]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/docs/phase-ii.1-validity.md
[front]: https://github.com/derrik/ivik/blob/2b2dee1ff340cc45748e2a442d5aa81946c7d293/docs/phase-iii.1.md
[v4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/verification.json
[d6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/README.md
[spec]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/docs/anvil/spec.md
[audit]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/docs/validity-audit.md
[review]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-001-review.json
[s2check]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/verification.json
[twoScript]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/scripts/investigate_exp002.py
[pilot]: https://github.com/derrik/ivik/blob/2b2dee1ff340cc45748e2a442d5aa81946c7d293/samples/phase-iii.1/README.md
[p3]: https://github.com/derrik/ivik/blob/333bbd34d7f1f1fd9a393ed90e158087f79bd45e/samples/experiment-003/PREREGISTRATION.md
[rep3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/replay-archived.txt
[r3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/REPORT.md
[r4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/REPORT.md
[d4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/evaluation/analysis.budgets.csv
[p4n]: https://github.com/derrik/ivik/blob/70fcd23d8bb6530b91089c3faf16acb12952e27d/samples/experiment-004/neural/config-004a-neural.json
[d4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/analysis.depths.csv
[q5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/comparison.json
[q5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/comparison.json
[p4b]: https://github.com/derrik/ivik/blob/4307192fe60738c7cfde3f79cda83169b154622e/samples/experiment-004/004b/PREREGISTRATION.md
[r4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/REPORT.md
[audit5]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/audit/AUDIT.md
[g5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/evaluation/diagnostics.json
[v5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/deviations/worker-timeout.md
[q5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/evaluation/analysis.json
[r5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/REPORT.md
[r5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/REPORT.md
[q5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation/summary.json
[r5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/REPORT.md
[cov]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/ablation-coverage.json
[r5e1]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/REPORT.md
[q5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/analysis.json
[r5e2]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e2/REPORT.md
[r5e3]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e3/REPORT.md
[review7]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/experiment-007-review.md
[t5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[s5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/scaling/RESULTS-SCALING.md
[r5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/RESULTS.md
[r5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/RESULTS-FRONTIER.md
[p5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/PREREGISTRATION.md
[q5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/runs/heldout-256/report.json
[dev5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/DEVIATIONS-LLM.md
[q5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/report.json
[q5p]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/paid-analysis/paired-preregistered.json
[p5p]: https://github.com/derrik/ivik/blob/7c7018b7071f0f1670ff699f4527f71de7923a8c/samples/experiment-005/005g/llm/PREREGISTRATION-PAID.md
[d5p]: https://github.com/derrik/ivik/tree/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs
[corr5]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/d1_005g2.txt
[corr5py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/d1_005g2.py
[r6old]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/README.md
[a6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-audit.md
[r6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-continuation.md
[q6w]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/weaver/report.json
[agg6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/analysis.json
[q6p]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/lm-poc/report.json
[r62]: https://github.com/derrik/ivik/blob/56798daaf7f1143bcc77e6d8110a997e795be559/docs/experiment-006.2.md
[r63]: https://github.com/derrik/ivik/blob/8bf67eb835aef8fc2cdfd10cc853ac8159be3504/docs/experiment-006.3.md
[q63]: https://github.com/derrik/ivik/blob/8bf67eb835aef8fc2cdfd10cc853ac8159be3504/samples/experiment-006.3/report-frozen-run.json
[a64]: https://github.com/derrik/ivik/blob/5015020125a539624db347b07613a98fba3b0c47/samples/experiment-006.4/AUDIT.md
[r64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/RESULTS.md
[p65]: https://github.com/derrik/ivik/blob/bdf0066bfad4ac7d1880f34ddd702fca447b2ccf/samples/experiment-006.5/PREREGISTRATION.md
[p66]: https://github.com/derrik/ivik/blob/58e520e6d964572e14cbe9278a8c8e8c9b7b0a12/samples/experiment-006.6/PREREGISTRATION.md
[fix66]: https://github.com/derrik/ivik/blob/3a040da1e7179896edacef2b7cdd3fd15c257cbb/samples/experiment-006.6/PREREGISTRATION.md
[data66]: https://github.com/derrik/ivik/tree/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout
[q66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected/analysis.txt
[sens67]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/c1_0067.txt
[wide67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/runs/heldout/w48/evaluate.json
[ex67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/runs/heldout/exclusions.json
[cost67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/costmodel.json
[v67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/realrun.json
[close]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/neural-memory-closeout.md
[report66]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.6/runs/heldout/analysis.txt
[plan67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/PLAN.md
[dev67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/DEVLOG.md
[plan7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PLAN.md
[f7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/frozen.json
[data7]: https://github.com/derrik/ivik/tree/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout
[a7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/analyze.py
[prompt7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/ivik/llm/prompt.py
[mech7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/mechanisms.py
[group7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b1_007.txt
[r7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md
[sens7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g2_007.txt
[gateDetails]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g4_gate_detail.txt
[group7py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/b1_007.py
[abl7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g6_abl_exact.txt
[alpha]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/README.md
[spike]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/docs/STEP0-SPIKE.md
[smoke]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/step2/NOTES.md
[pname]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-heldout/hand_labels.json
[err]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/RESEARCH.md
[rescore]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/RESCORE.md
[replay]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/VERIFY-REPLAY.md
[perf]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/docs/PERFORMANCE.md
[perfdata]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/perf/perf.json
[api]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/API.md
[limits]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/NEXT.md
[ablate]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/ABLATE.md
[abdata]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/ablate.json
[brows]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/rows.jsonl.gz
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
[sensAlphapy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/f1_alpha1.py
[sensAlpha]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/f1_alpha1.txt
[sample1]: https://github.com/derrik/ivik/tree/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-alpha1/sample
[agree1]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-alpha1/sample/agreement.json
[labels]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/LABELS.md
[subcode]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/alpha1_subset.py
[bsub]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/subset.json
[strict]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/report-strict.json
[strictsub]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/subset-strict.json
[benchmark]: https://huggingface.co/datasets/huggingface/recall-eval/blob/1ac8e08bb2515f97b31a0163272f0747df7a0781/README.md
[split]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/split/split.json
[sources]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/provenance/src-revisions.txt
[framepy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a2_frames_dedupe.py
[frame]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a2_frames_dedupe.txt
[official]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/runs/official-baseline/tables.md
[freeze]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/freeze.json
[log8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/test-run.log
[nooverpy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a5_overlap_excl.py
[noover]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a5_overlap_excl.txt
[arm8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/arms.py
[prompt8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/acquire.py
[eval8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/evaluate.py
[cmp8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/r8/compare.py
[a8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/confirm.py
[t8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.txt
[report8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/report/test_report.py
[rerank]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/e1_c4c1.txt
[ext8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/r8/external.py
[charge]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a4_chars_overlap.txt
[stratpy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a3_recompute.py
[desc8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.json
[roles]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a1_frames_gold.txt
[rolespy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a1_frames_gold.py
[hits8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/hits.tar.gz
[time8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/run.py
[cost8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/neural.py
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[end]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[oldcode]: https://github.com/derrik/ivik/tree/40529185c12ab292aacd0cefb232930a1bbb70cf/ivik
[zr]: https://github.com/derrik/ivik/tree/e2f8bf45c870240b772f712b0143d3613ce5599f/samples/experiment-000/runs
[st1]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-001/report.json
[s2plan]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/plan.json
[s2code]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/source.tar.gz
[s2data]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/raw-runs.tar.gz
[s2manifest]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/manifest.json
[data3]: https://github.com/derrik/ivik/tree/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/runs
[v3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/verification.json
[p4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/config-004a.json
[q4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/evaluation/report.json
[env4]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/environment.json
[records4]: https://github.com/derrik/ivik/tree/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/runs
[p5a]: https://github.com/derrik/ivik/blob/123e3d3fb8e75e078cd43c177d79c64225f11ab7/samples/experiment-005/005a/PLAN.md
[p5b]: https://github.com/derrik/ivik/blob/1b20e3ffd85baed7a01f2da0accb28bfac4861b1/samples/experiment-005/005b/PREREGISTRATION.md
[p5c]: https://github.com/derrik/ivik/blob/1b20e3ffd85baed7a01f2da0accb28bfac4861b1/samples/experiment-005/005c/PREREGISTRATION.md
[v5b]: https://github.com/derrik/ivik/tree/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation
[v5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/verification.json
[sel5e]: https://github.com/derrik/ivik/blob/62948c1a6f0ab28cb24e237c75e237dbecbbc4ad/samples/experiment-005/005e/005e1/selection.md
[q5e2]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e2/contrasts.json
[q5e3]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e3/evaluation/summary.json
[v5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/verification.json
[dev5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/DEVIATIONS.md
[sq5d]: https://github.com/derrik/ivik/tree/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/scaling/analysis
[p5f]: https://github.com/derrik/ivik/blob/857cd7cd6f2c5a22cf89f76c653caa825fe2f656/samples/experiment-005/005d/frontier/PREREGISTRATION-FRONTIER.md
[dev5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/DEVIATIONS-FRONTIER.md
[data5f]: https://github.com/derrik/ivik/tree/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/runs
[v5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/results/independent/verification-independent.json
[p5l]: https://github.com/derrik/ivik/blob/9fb091f3db919ada3698122dcbca04dedd6d36bc/samples/experiment-005/005g/llm/PREREGISTRATION-LLM.md
[data5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/replies.jsonl.gz
[v5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/verification/verification-ga-0003.json
[q6old]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/report-frozen-weaver.json
[m6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/manifest.json
[v6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/verification.json
[q6c]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/capacity/report.json
[d62]: https://github.com/derrik/ivik/blob/56798daaf7f1143bcc77e6d8110a997e795be559/samples/experiment-006.2/README.md
[d63]: https://github.com/derrik/ivik/blob/8bf67eb835aef8fc2cdfd10cc853ac8159be3504/samples/experiment-006.3/README.md
[p64]: https://github.com/derrik/ivik/blob/5015020125a539624db347b07613a98fba3b0c47/samples/experiment-006.4/PREREGISTRATION.md
[d64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/README.md
[data64]: https://github.com/derrik/ivik/tree/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/runs/heldout
[data65]: https://github.com/derrik/ivik/tree/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/runs/heldout
[r65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/RESULTS.md
[h66]: https://github.com/derrik/ivik/blob/58e520e6d964572e14cbe9278a8c8e8c9b7b0a12/samples/experiment-006.6/scripts/heldout.sha256
[correct66]: https://github.com/derrik/ivik/tree/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected
[hash66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/scripts/heldout-corrected.sha256
[cost66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected/costbench.json
[sel67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/dev/selection.json
[hash67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/scripts/heldout.sha256
[data67]: https://github.com/derrik/ivik/tree/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout
[t67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/traces.sha256
[sim67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/reuse.json
[ap]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/PLAN.md
[arows]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/results.jsonl.gz
[replaydata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/replay_verify.json
[shas]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/provenance/src-sha256.txt
[run8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/run-test.sh
[scripts]: https://github.com/derrik/ivik/tree/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus
[sens67py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/c1_0067.py
[d65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/README.md
[d66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/README.md
[d67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/README.md
[sens7py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/g2_007.py
[gateDetailspy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/g4_gate_detail.py
[abl7py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/g6_abl_exact.py
[store7py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/g5_store.py
[rerankpy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/e1_c4c1.py
[chargepy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a4_chars_overlap.py
[git0]: https://github.com/derrik/ivik/commit/59694283fbb0faf444bd3df7cce3693ab2b39591
[git1]: https://github.com/derrik/ivik/commit/7eff8fd9cc06e698e261446cffc6d62bf4a3d069
[git2]: https://github.com/derrik/ivik/commit/f4831936dba7ceb2a3500bad7955f9b0d6d80200
[git3]: https://github.com/derrik/ivik/commit/a1bdeca0522863c547ebff40beeed0613af719bc
[git4]: https://github.com/derrik/ivik/commit/3a2f25fcc206cd8c11961ef8027f4635fbf95ce0
[git5]: https://github.com/derrik/ivik/commit/82219ad9ca62218f5adae5be543574ad4562b3f5
[git6]: https://github.com/derrik/ivik/commit/084b5af9bb70d79cd7adb7de48e3e465cfc60182
[git7]: https://github.com/derrik/ivik/commit/764aaca415daab8b143cdf188188b63bd3301886
[git8]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[opus]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/PEER-REVIEW-OPUS.md
[carbon]: https://github.com/derrik/ivik/blob/26a647055e5d1a6bb7d101ef5f233fcb958d0f87/docs/research/PEER-REVIEW-CARBON.md
[mani5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/MANIFEST.sha256
[verify5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/scripts/manifest.py
[read5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/README.md
[q4model]: https://huggingface.co/loom-fun/Qwen4-35B-A3B-GGUF/blob/900d704785a9c33062361bf7d773655f99d30fe6/Qwen4-35B-A3B-Q4_K_M.gguf
[q3model]: https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554
[anvilroles]: https://github.com/derrik/ivik/blob/40529185c12ab292aacd0cefb232930a1bbb70cf/docs/anvil/report.md
[devcredit]: https://github.com/derrik/ivik/commit/6e761eb1a21cab466228dcf31dd8ea9848ef36e2
[reviewed]: https://github.com/derrik/ivik/tree/75bdcc473d63f5604834ed8535bf6a9ec816f869/docs/research/revised
[response]: https://github.com/derrik/ivik/blob/75bdcc473d63f5604834ed8535bf6a9ec816f869/docs/research/revised/RESPONSE-TO-REVIEWERS.md
[finalopus]: https://github.com/derrik/ivik/blob/47591952e519be53a5c872702dedd40e4adc4b7e/docs/research/FINAL-REVIEW-OPUS.md
[finalcarbon]: https://github.com/derrik/ivik/blob/3ae69882a004cead281554dc08efe41b0a1c6ee4/docs/research/FINAL-REVIEW-CARBON.md
