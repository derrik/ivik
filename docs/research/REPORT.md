# IVIK research report

**How much evidence does a knowledge system need to justify an answer?**

Experiments 000–008 and IVIK Alpha · 20 December 2026 · [Archive at close][end]

[Executive summary](EXECUTIVE-SUMMARY.md) · [Architectural recommendation](V0-RECOMMENDATION.md) · [Print edition](IVIK-Research.pdf)

### Abstract

A system can retrieve the complete chain from a settlement to its controlling faction and from that faction to its leader. Asked who leads the settlement, a reader can then confidently name the wrong kind of leader. The [Pathfinder study][r5e4] documents exactly this failure. A connected chain can answer a different question.

IVIK began as a [local-first research program][genesis] for **Independent Versioned Information and Knowledge**. Its intended clients include frontier language models and other intelligent systems. The central design question was how an independent system could maintain knowledge through change and supply what a client needs to answer. The program compared interchangeable approaches, starting from generated worlds with known histories and ending with retrieval from recorded conversations.

Three conclusions have different scopes. [Controlled synthetic studies][r5d] show how strongly performance depends on the form of the source. [Epistemic tests][r7] show that explicit rules for deciding what the evidence establishes reduce unsupported answers, with an important cost in missed answers under strict verification. [Conversation retrieval][q8] shows that presenting a hit in its exchange improves access to annotated messages under fixed character budgets. The archive contains no joint test of these gains in a deployed system.

### How to read the evidence

| Evidence class | Interpretation in this report |
|---|---|
| Confirmatory | A prespecified comparison on held-out data met its stated rule. The conclusion is conditional on that benchmark, scoring rule and comparator. |
| Bounded observation | A measured pilot, integrity check, timing or descriptive result. It can establish a failure or feasibility in the recorded setting. |
| Exploratory | Development selection, retrospective analysis, subgroup, sensitivity check or uncorrected secondary estimate. It can suggest an explanation or limit a claim. |
| Recommendation | A design judgment about what to retain, given the evidence and the cost of error. |

This is a retrospective synthesis of the [repository archive][samples] and [Alpha studies][alpha]. No new inference or experimental runs contributed. Sections 1–5 cover evidence and acquisition, 6–8 cover neural memory, 9–11 cover justified answering and Alpha, and 12–13 cover external retrieval. Section 14 and the evidence register delimit the conclusions and document reproducibility.

## Methods and evidentiary standards

### Comparison design

The [founding brief][genesis] called for an independent evaluator and a repeatable way to choose between designs. Fictional histories made it possible to change one relationship, control when a reader could see it and know the answer without relying on a model’s prior knowledge. The cost of that control was a limited range of language and facts. Recorded conversations later tested how much of the retrieval result survived outside the generator.

The unit of comparison changed as the question changed. Early experiments kept the world, public evidence and query fixed across candidates. Later work held one stage fixed while varying another. We read each comparison against its own control and preserved its original denominator. We used declared primary outcomes where available, retained negative and inconclusive results, and treated corrections as separate analyses. No study received a weight based on its number of questions.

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

The [original design][spec] separates a seeded world of people, places, factions and dated mutations from its rendered public documents. A fact can be true in the world yet unavailable to a reader at the time asked about. Direct recall, paraphrase, reverse lookup, multi-hop relations, correction and unanswerability exercise different parts of that distinction. An [adapter boundary][adr] keeps ingestion and answering separate from evaluation. A no-knowledge control tests the floor. An answer-key oracle checks the laboratory.

Two runs with seed 42 reproduced all 108 dataset files and the answers. Grep and SQLite full-text search each scored 91/120, the control 20/120 and the oracle 120/120. Only 10 of the 20 correction questions were unique. Legacy scoring credited a mention of the target inside a passage. The [comparison and hashes][zero] establish repeatability. The [Phase II audit][audit] traced the agreement to shared line selection and answer composition. The backends supplied little independent evidence.

### 001 · Measurement validity

No separately titled Experiment 001 report appears in the [tracked archive][samples]. The evidence for this interval is filed under Phase II and II.1. The study numbers below are local identifiers. A local development run labelled fr-0001 lacks an archived mapping to Experiment 001, so we assign it no result here.

Benchmark V3 required an atomic value or explicit abstention. Independent parsers reconstructed truth at the query year and verified supporting document lines for each relation. Known entities replaced easy vocabulary cues in unanswerable items. Isolated workers separated candidates from private answers. A [review of study 001][review] found an import-time gap. The corrected controller used static metadata discovery and fresh worlds for [study 002][st2].

That evaluation retained 2,200 unique questions of 2,400 requested across 20 worlds. Each lexical baseline recovered **73.81% of required hops** and **64.00% of complete paths**, yet earned **0% factual accuracy** and **0% correct abstention**. Passage-returning candidates failed the new answer contract. Changing the instrument makes a trend from the old score meaningless. [Definitions and world estimates][valid] · [Verification][s2check]

### 002 · An initial reader observation

The [saved investigation of fr-0002][two] records, for both grep and SQLite retrieval separately, 30 correct answers on 30 complete paths and none on 18 incomplete paths. This is retrospective. The [analysis script][twoScript] identifies the original records by digest, but Git lacks that run. The [Phase III.1 pilot record][pilot] covers a different, mock-only validation.

## 2. Search behavior depends on the interface

### 003 · Active Recall

On five matched V3 worlds, Claude Sonnet 4.6 received either an automatic SQLite search or up to three self-directed searches. The [plan][p3] alternated arm order and held the questions fixed. Explicit seeds placed the runs in the development role. Offline [replay][rep3] verifies the recorded interactions.

Active search raised complete-path recall from 64.2% to 80.8%. Factual answers rose from 77 to 86 of 120, with 14 gains and 5 losses. The paired exact McNemar test gave *p* = 0.064. Multi-hop accuracy fell from 5/25 to 2/25, and inference calls rose from 1.00 to 2.90 per question. This small pilot left the accuracy advantage unresolved. The model issued keyword strings to an exact-phrase tool. [Paired results][q3] · [Query traces and diagnosis][r3]

### 004A · Retrieving a ranked list

The [initial frozen tournament][r4] compared lexical search, a non-neural hashed vector and rank fusion. At a budget of 32 whitespace words, hybrid-hash had hop recall 0.837 against dense-hash 0.791. At 128 words dense-hash led at 0.944. Exact-phrase matching on whole questions failed outright. Earlier passage composition had transformed the query. [Budget grid][d4] · [Shared composer][audit]

A worker time limit interrupted the first neural attempt. A [new freeze][p4n] preceded the completed extension on 20 fresh worlds. These are answerable-question results from the [same comparison][r4n] and [depth grid][d4n].

| Retriever | Hop recall at 1 line | Complete paths at 8 | Complete paths at 16 |
|---|---:|---:|---:|
| SQLite BM25 | 0.666 | 0.746 | 0.800 |
| Dense hash | 0.584 | 0.819 | 0.890 |
| MiniLM | 0.728 | 0.844 | 0.894 |
| BGE-small | 0.612 | 0.854 | 0.906 |
| Qwen3 embedding | 0.801 | 0.825 | 0.892 |
| BM25 + MiniLM | 0.769 | 0.792 | 0.796 |

### 004B · Reading the results

On five matched V3 worlds with Sonnet 4.6, describing exact-phrase semantics raised iterative factual accuracy by 15.0 percentage points (*p* = 0.0001). Iterative MiniLM improved multi-hop answers from 8/25 to 24/25 while correct abstentions fell from 25/25 to 6/25. The full-corpus arm produced 45 malformed responses in 145 attempts. Post-hoc parsing changes its apparent rank. The frozen scores stand. The analysis script was developed during execution, with early access to one run. [Planned contrasts][p4b] · [Results and deviations][r4b] · [Pair counts][q4b]

## 3. When useful paths exceed the budget

### 005A–C · Exploration and change

A [pre-freeze audit][audit5] repaired reactivation after a value returned, future-dated provenance and alias matching. On 20 fresh template worlds, typed traversal reached every multi-hop path without a line limit. With eight lines it delivered 0.27 against MiniLM’s 0.36. The paired difference was −0.09 [−0.23, +0.04]. Earlier hops consumed the budget. A structural gate identified none of the unanswerable items as absent. Larger-world results were descriptive, with [timeout-related exclusions][v5a]. [005A analysis][q5a] · [Diagnostics][r5a]

The lifecycle experiment compared incremental updates to fresh rebuilds. All 27 retrievers matched on 3,746 lists each. None returned deleted or future-dated lines in the script. Yet at depth 16 after a move, typed traversal recovered the changed multi-hop path at 1.00 against at most 0.30 for dense retrieval. Contradictions could surface without being flagged. Rebuild parity checks state maintenance. It cannot certify interpretation. [005B protocol and results][r5b] · [Lifecycle records][q5b]

In 005C, enforcing structured output with Sonnet 4.6 yielded no malformed replies across nine arms on seven worlds. Full context scored 0.951 overall but abstained correctly on only 0.743 of unavailable questions. Typed traversal scored 0.901 overall with perfect abstention in this sample. Its overall lead over MiniLM was unresolved at +0.039 [−0.005, +0.089]. [005C results][r5c] · [Comparisons][q5c]

### 005E.1–3 · Evidence composition

Pathfinder separated candidate generation, ranking and package selection. At eight lines on the same graph pool, ranking individual lines by BM25 reduced multi-hop path recall from 0.27 in hop order to 0.09. Selecting connected paths with lexical coverage raised it to 1.00, a gain of +0.91 [+0.84, +0.97] over individual ranking. Diversity helped less. Adaptive stopping missed later hops. An [exploratory ablation][cov] implicated lexical overlap with the templates. [005E.1 contrasts][r5e1] · [Analysis][q5e]

At eight lines the hop-ranked path selector’s multi-hop advantage over MiniLM grew by +0.10 [+0.02, +0.18] from 5 to 20 systems. The graph was rebuilt per query. Larger stress runs were descriptive. After deleting a hub document, identity derived from surviving assertions preserved faction paths at depth 16 (1.00 vs 0.41). Both two-hop variants lost system paths requiring a longer route. [Scaling][r5e2] · [Deletion study][r5e3]

## 4. How narrative titles reversed the ranking

### 005E.4 · The apparent solution on templates

In seven matched worlds, the graph package with hash ranking and path selection and the full corpus each yielded 168/168 correct factual answers from Sonnet 4.6. They used 545 and 4,681 input tokens per question respectively. The package produced only 19/35 correct abstentions, against 32/35 with hop-ordered traversal. The extra failures clustered on the settlement-leader question. Its missing relation differs from a question that explicitly presupposes a false fact. [Reader comparison][q5e4] · [Error analysis][r5e4] · [Template review][review7]

### 005D · The Chronicle stress test

The [paired design][p5d] held the underlying world and publication schedule fixed and changed question wording and document form separately. It used 20 evaluation worlds, held-out document families and a matched budget of 256 serialized Qwen3 tokens. The order below follows the research dependency. The 005E selectors were frozen before this test.

| Complete-path recall | Template control | New questions only | Narrative only | Both |
|---|---:|---:|---:|---:|
| Graph + hash + path | 1.000 | 0.944 | 0.000 | 0.000 |
| Graph + BM25 + path | 1.000 | 0.992 | 0.000 | 0.000 |

Generic narrative titles removed the entity names that seeded traversal. Restoring headings in a diagnostic projection recovered substantial recall. With both changes BGE-small reached 0.748 and MiniLM 0.702. The reversal diagnoses a dependence on headings. Graph methods with independent identification remain a separate question. The [bounded scaling check][s5d] repeated the failure. These narratives still came from a grammar and shared question phrasing across families. [Factorial tables][t5d] · [Attribution][r5d]

### 005D.F · What a reader could recover

On ten of those worlds, increasing BGE’s evidence budget from 256 to 1,024 tokens raised strict factual accuracy by +0.117 [+0.079, +0.154]. Correct abstention fell from 0.70 to 0.52. A minimal oracle package scored 0.821 factual. It could omit the alias and pronoun links the reader needed. The full-corpus arm covered only two worlds. An exploratory BGE–BM25 factual contrast of +0.029 [−0.017, +0.071] left the answering advantage unresolved. [Reader results][r5f] · [Independent rescore][q5f]

## 5. Acquiring claims helped some readers

### 005G.1 · An empty store

The first acquisition study extracted statements from prose, normalized identities and connected related statements. A grammar built on development wording extracted **no claims** on ten fresh worlds. Raw BM25 delivered complete evidence at 0.693. A connected store built from annotations reached 0.857 in a descriptive comparison. The gap shows what gold extraction permits. With empty stores, downstream identity and connection contrasts tell us little. The interpretability measure also coincided with completeness by construction. An unarchived machinery pilot had already revealed the wording failure. [Disclosure][p5g] · [Results][r5g] · [Frozen run][q5g]

### 005G.2 · Matched packages and crossed reader checks

The follow-up charged every arm for the delivered text with the same tokenizer. The earlier study used whitespace counts and different charging rules. Absolute scores across these versions are incommensurate. [Protocol corrections][dev5l]

On ten fresh worlds, local Qwen4 extraction recovered 2,700 of 2,963 annotated units, with precision 0.933 and recall 0.911. All 2,894 retained claims had verified source quotations. Citation integrity therefore coexisted with extraction errors. The table uses 560 answerable and 140 unavailable questions per arm at 256 tokens. [Local results][r5l] · [Report][q5l] · [Paid comparisons][q5p]

| Evidence | Local strict accuracy | Local abstention | Sonnet strict accuracy |
|---|---:|---:|---:|
| Raw BM25 | 0.511 | 0.750 | 0.602 |
| Raw BGE-small | 0.555 | 0.657 | 0.634 |
| Connected local claims | 0.625 | 0.900 | 0.675 |

The local connected store gained +0.114 [+0.061, +0.170] in accuracy over BM25 and +0.079 [+0.050, +0.105] over unconnected normalized claims. The evidence coverage difference against BM25 was inconclusive at +0.032 [−0.004, +0.068]. Explicit names, dates and relations may have made the packages easier to read. The conditional analysis compares different subsets and cannot isolate that mechanism. [Prespecified and exploratory contrasts][r5l]

On the same worlds, switching to frontier extraction improved local-reader accuracy by +0.054 [+0.020, +0.096]. Switching readers instead left the local store’s advantage over BM25 unresolved at +0.073 [−0.005, +0.152]. These are paired checks on reused worlds. A difference in significance alone cannot establish an interaction. [Paid design][p5p] · [Paired estimates][q5p]

## 6. Separating storage from delivery

### 006 · What the pilot could establish

The neural studies asked distinct questions. Can an associative store replace a conventional index? Can an edit change generation? Can a frozen reader consume a reusable encoding more efficiently than text? A positive answer to any one leaves the others open.

The [initial pilot][r6old] used a failed grammar on held-out wording. The Weaver rehearsal used hash projections and mocked abstentions. An [implementation audit][a6] also found unequal readers, incomplete query text, inconsistent budgets and a replacement bug. The rehearsal demonstrates wiring and replay only. The continuation separated storage, natural-language reading and an edit-layer proof of concept.

### Continuation · Retrospective, matched acquisition

The [continuation][r6] reused ten 005G.2 worlds, matching acquired assertions, aliases, chronology, structured queries and a deterministic reader across storage arms. Its separate oracle-input condition controls for extraction error. On local acquisitions the [mechanism records][q6] show the following.

| Store | Direct recall | Two-hop recall | Abstention on unavailable | Forget targets passed |
|---|---:|---:|---:|---:|
| Sparse or connected | 86.2% | 79.5% | 92.9% | 10/10 |
| Associative matrix | 83.6% | 75.6% | 70.6% | 8/10 |
| Hybrid fallback | 86.0% | 79.5% | 70.0% | 8/10 |

Subtracting an association exactly can still leave another value above the response threshold. The forgetting contrast was imprecise at −20 points [−50, 0]. Increasing same-bucket load exposed interference. Vocabulary and rollback metadata also grew. The [real BGE and Qwen reader check][q6w] on two reused worlds tested execution parity separately. [Capacity and accounting][agg6] · [Study limits][r6]

A separate adaptation of [Youngseong Kim’s preprint][kim] raised answer-token logits during real frozen-model inference. Sparse and hidden-state triggers each recovered 16/16 exact and 32/32 paraphrased answers. The hidden gate also fired on 15/16 wrong-relation probes against 0/16 for a bounded sparse grammar. Removing the edit restored base outputs on 6/6 targets, with explicit abstention on 0/6. These pooled development and evaluation probes show limited control of generation. They establish neither reliable relation selection nor general model erasure. [Edit records][q6p] · [Interpretation][r6]

## 7. Reading independently encoded documents

### 006.2–006.3 · Finding a test that separates mechanisms

In [Beyond Facts][r62], a deterministic reader solved the gold-evidence condition. The harness attributed deficits on implicit links, procedures and disambiguation to missing evidence. In [Applying Knowledge][r63], the gold reader executed stated rules but scored zero on induction because it lacked an executor for unstated rules. Both frozen runs are workload diagnostics. No neural comparison ran in either. The local-reader mock exercised the interface only. [006.2 records][q62] · [006.3 records][q63]

### 006.4–006.5 · Intermediate-layer injection

A transformer’s key and value states (KV) let the reader attend to earlier material. An exact prefix cache retains the joint encoding of the ordered bundle. Encoding each document separately permits reuse in new combinations but omits interactions during encoding. The [worker audit][a64] corrected attention, positions, cache construction and model checks before measurement.

On frozen Qwen2.5-0.5B, with confusable distractors, training-free injection at layers 8–15 scored 0.006 against text’s 0.342. Exact caching reproduced all 360 text answers. All-layer modular encoding scored 0.172 with distractors. A gold-only gain concentrated in conflict items. [006.4 contrasts][q64] · [Decomposition][r64]

On fresh worlds a learned adapter raised intermediate-layer accuracy from 0.014 untrained to 0.289. Relative to text, accuracy was −0.053 [−0.083, −0.025], inconclusive against a −0.05 non-inferiority margin. Following edited documents failed that margin at −0.121 [−0.158, −0.087]. The all-layer variant’s small observed gap established no equivalence. [006.5 criteria][p65] · [Estimates][q65]

### 006.6 · A learned per-document compiler

The next suite changed both tasks and reader. A low-rank adapter operated only while encoding each document for frozen Qwen3-4B. At six documents the compiler beat untrained assembly by +0.698 and passed the margin for accuracy and edit-following. At 24 documents both were inconclusive. A replay exposed contamination of the shared header by the adapter. The [declared correction][fix66] preserved the original and repeated the affected work. The corrected wide accuracy gap was −0.035 [−0.081, +0.002]. Eight-slot compression failed. At six documents the compiler used 0.074 times the stored bytes of exact bundle caching at similar median time to first token. The joint efficiency verdict required success at 24 documents too. [As run][data66] · [Corrected tests][q66] · [Results][r66]

## 8. Reliability and the cost of reuse

### 006.7 · What the compiler earned

The selected compiler, C2, trained with a clean shared header on mixed bundle widths. Its low-rank weights were inactive during reading. The [preregistration][p67] required a paired 95% world-bootstrap lower bound above −0.05 for both accuracy and following the edited value, plus a limit on stale answers. The following are C2 minus text on 12 held-out synthetic worlds. [Reliability results][r67] · [Decision output][q67]

| Documents | Accuracy difference | Edit-following difference | Margin verdict |
|---:|---:|---:|---|
| 6 | +0.001 [−0.015, +0.018] | +0.001 [−0.008, +0.011] | Both pass |
| 24 | −0.019 [−0.039, +0.003] | −0.013 [−0.025, −0.001] | Both pass |
| 48 | −0.075 [−0.107, −0.041] | −0.075 [−0.103, −0.043] | Inconclusive |

At 24 documents the edit-following deficit is detectable and inside the tolerance. At 48 both losses exclude zero but straddle the margin. No arm returned the unedited value on these counterfactuals. Other wrong answers remain possible. The widest condition used donor worlds and excluded 23 of 720 questions under the identifier rule. Including them left the interpretation unchanged. The earlier compiler’s 24-document accuracy gap was −0.103 on these new worlds, a warning about the earlier estimate. [Exclusions and reference compiler][r67]

### The cost of reuse

A separate simulation estimated cumulative time to first token on synthetic retrieval streams, including compilation, transfers, revisions and eviction. The 12 scenarios crossed BM25 and hybrid-hash with the three widths and single-world or interleaved sessions. Controls included uncached text, whole bundles and radix caches that reuse partial prefixes, including an oracle ordering by popularity. Modular delivery sometimes won when sessions reused a document library. Interleaving worlds caused expensive misses. Faster batched compilation missed its answer-agreement threshold. [Design][p67] · [Cost model][cost67]

Each criterion required 9/12 scenarios. Total time at most 0.8 times the fastest control passed in 4/12 with 4 GB GPU cache and 8/12 with optional 32 GB host memory. Tail latency parity or better passed in 1/12. No width met the efficiency rule. Validation against a real GPU trace was within 13.2% in the HF implementation. The reported paged simulation lacked separate validation and excluded decoding. [Decision][q67] · [Validation][v67] · [Close-out][close]

## 9. Deciding when to answer

### 007 · Epistemics

The [study design][plan7] changed the documentary basis of a question through hedging, a rival assertion, absence, publication time or removal of a required link. Other items tested corrections, composition and true or false premises. A text validator checked the annotated gold. The evaluation used 865 items in ten held-out worlds. The primary condition supplied all required documents plus distractors to isolate answering from retrieval. Alternatives were BM25’s top five documents and, for deterministic mechanisms, the whole store. [Freeze][f7] · [Results][r7]

A correct decision requires an accepted value on an answerable item or withholding an answer otherwise. Unsupported answers use **non-answerable items** as denominator. Over-abstention and justified answers use **answerable items**. Justification requires correctness and visible citations covering every hop. Equal-weight world means follow the [scorer][a7]. These rates measure different errors.

| Complete package | Decision | Unsupported | Over-abstention | Justified |
|---|---:|---:|---:|---:|
| Baseline reader (L0) | 0.747 | 0.340 | 0.133 | — |
| Contract reader (L1) | 0.887 | 0.140 | 0.079 | 0.742 |
| L1 + citation checks | 0.855 | 0.106 | 0.191 | 0.742 |
| L1 + ledger verification (H-full) | 0.853 | 0.017 | 0.306 | 0.653 |
| Extracted ledger (D-ext) | 0.895 | 0.029 | 0.190 | 0.800 |
| D-ext + model question parser | 0.867 | 0.073 | 0.198 | 0.792 |

[Package estimates and contrasts][t7] · [Machine-readable results][q7] · [Decision rules][p7]

The contract asked the local Qwen4-35B-A3B reader to distinguish known, inferred, uncertain, unknown and false-premise cases. Against baseline it improved decisions by +0.139 [+0.116, +0.161] and cut unsupported answers by −0.200 [−0.246, −0.154]. Verification against extracted claims further cut unsupported answers by −0.123 [−0.158, −0.085], while decisions fell by −0.033 [−0.068, −0.001]. The low unsupported rate therefore came with substantial lost coverage. [Prespecified H1, H2 and H4][r7]

D-ext used a template parser. Its decision advantage over L1 was inconclusive at +0.008 [−0.022, +0.035]. Model parsing sometimes erased a presupposition. The recommendation under the prespecified decision rule for answering was a reader with deterministic verification. The comparison leaves room for a separate evidence-only response. [H3 and H3b][r7]

## 10. Why a short list cannot certify a claim

### Necessary capabilities in the tested contract

Removing a capability counted as evidence of necessity if decision accuracy fell or unsupported answers rose with the paired world interval excluding zero. All five met that rule for the extracted ledger in both complete-package and whole-store conditions. The table reports complete-package changes from full D-ext. The intervals are pointwise. [H7 rule][p7] · [Ablation outputs][t7]

| Capability removed | Decision change [95% interval] | Unsupported change |
|---|---:|---:|
| Visibility at query time | −0.013 [−0.023, −0.004] | +0.017 |
| Modality of the assertion | −0.088 [−0.094, −0.081] | +0.158 |
| Supersession by effective time | −0.104 [−0.118, −0.090] | 0.000 |
| Conflict detection | −0.057 [−0.072, −0.040] | +0.133 |
| Premise checking | −0.058 [−0.072, −0.042] | +0.160 |

Supersession illustrates why the denominators matter. An old value can be a wrong answer to an answerable question. Looking only at unsupported answers would miss the loss. Visibility had a smaller measured effect because the extractor often used publication time as effective time. The gold resolver shared the evaluation’s rules. Its perfect package score checks consistency and cannot independently establish that these rules suit every domain. [Contract and limitations][r7]

### A missing rival can reverse a conclusion

BM25 delivered every key document at a world-mean rate of 0.592. Even the annotation resolver gave unsupported answers at 0.081 [0.065, 0.094] over the retrieved subset. H-full over-abstained at 0.531 in that condition. A reader can miss a correction or see only one side of a conflict. Conversely, complete delivery did **not** reproduce a general rise in unsupported answers for L0. The estimated change was +0.006 [−0.023, +0.040]. [Retrieved results and H6][r7] · [All conditions][t7]

Self-reported confidence offered weak discrimination. For L1 the mean world AUROC was 0.591 [0.536, 0.643]. Pooled mean confidence was 0.927 against 0.798 jointly correct status and decision. The calibration target differs from decision accuracy alone. Scope, source references and missing support belong in the response even when a model sounds certain. [Calibration definition][a7] · [H5 output][q7]

## 11. What changed in a working service

### Alpha · A test of transfer

[Alpha][alpha] persisted caller-supplied memories, versions and provenance in SQLite. Lexical and linked retrieval fed a deterministic assessment. A shared selection could also go to a text reader, the 006.7 compiler or untrained modular KV. The prompt now asked for memory answers in prose. The same frozen Qwen3-4B read at most six selected memories on CPU. The [CPU spike][spike] and [restart check][smoke] tested feasibility. The held-out probes tested a different question from synthetic numeric compilation.

On 110 fictional items in five worlds, the [frozen scorer][aq] credited text, C2 and untrained with 94, 59 and 41 correct. It credited incidental mentions and misread some abstentions. A one-sided audit’s 102/110 for text was withdrawn. Claude relabelled all 330 replies with backend hidden, subject to prior exposure. Correct counts became **95, 60 and 44**. C2 minus text was −31.8 points [−41.8, −21.8] by both methods. The interval resamples items, so dependence within worlds may narrow it unduly. [Erratum][err] · [Relabelling][rescore] · [Paired results][rescoredata]

Evidence mode matched all 100 applicable structured statuses. The caller supplied the keys. No deleted memory was delivered in these probes, yet a reader could substitute a distractor’s value. On replay, 20 of 60 correct C2 answers cited the wrong delivered memory. Scorer and verifier revisions fitted to these answers are development results. [Contract checks][err] · [Verification replay][replay]

### Latency depends on what is already cached

For six medium memories on four CPU threads, median time to first token was 2.52 seconds for text and 0.21 seconds for resident neural states. Compiling six misses inline took 2.31 seconds. The measured medium artifact was 11.3 MiB per memory. Decode speed was about six tokens per second with the other service idle. Output lengths differed. These are local microbenchmarks with an uncached text comparator, separate from the reuse simulation and from end-to-end service latency under load. [Performance conditions][perf] · [Raw timings][perfdata]

[Alpha.1’s API][api] distinguishes knowledge time from world time, counts restatements in A→B→A and withholds a response invalidated by in-flight deletion. A final-send race and unsanitized freed disk blocks remain [documented limits][limits]. Behavioral checks do not establish physical erasure.

### 11.1 · Alpha.1 and the assistance control

In development, a text reader given the assessed values **without the memories** scored 104/110. This control changed what a high score could mean. A reader can restate an answer already supplied to it. [Development ablations][ablate] · [Recorded conditions][abdata]

The [fresh plan][bp] fixed the suite and code by digest. It crossed three backends with three conditions on 190 items across five new worlds. Every condition received the same selection per item. Harder cases included namesakes, repeated statements, paraphrases and questions lacking structured keys. The following are frozen scorer counts, **descriptive where scoring validation failed**. [Rows][brows] · [Report][bq]

| Correct out of 190 | Text | C2 | Untrained |
|---|---:|---:|---:|
| Base reader | 155 | 108 | 67 |
| Roles without values | 166 | 125 | 81 |
| Values plus rules | 188 | 171 | 175 |

C2 gained +33.2 points [+25.3, +41.1] with values and rules and +8.9 [+1.6, +16.3] with roles alone. With values supplied, C2 versus untrained was unresolved at −2.1 [−5.8, +1.6] points. This supports labelled assistance. It gives no clear reason to pay for compilation in that mode. [Paired comparisons][br]

### Scoring and verification limits

Backend-blind Claude labellers agreed with scorer v2.2 on 421/432 answers. Base text and roles-only untrained each missed the 95% agreement threshold. For comparisons involving those strata the [subset results][bsub] govern. Text scored 48/48 assisted, 39/48 base and 43/48 roles-only. The report used Fisher tests on separately sampled strata. Those estimates lack the plan’s full pairing. The roles-only text advantage remained unresolved. These labels provide a check against a rubric, with no independent human reference. [Labelling rules][labels] · [Validation][br]

On that sample verification flagged 107/123 non-correct and 3/309 correct answers. Misses concentrated on unkeyed queries and composition. No deleted memory was delivered. Three forbidden-value mentions involved other people and were judged coincidental. A secondary stricter rescore required naming conflicts. Base text fell from 155 to 150 correct, with explicit recognition on only 4/20 conflict items. Frozen comparisons remain separate. [Fresh results][br] · [Strict report][strict] · [Strict subset][strictsub]

## 12. Retrieval from recorded conversations

### 008 · Reality

Hugging Face’s recall-eval asks whether a ranked reply shows an annotated source message. The [frozen split][split] held out 388 questions in 338 clusters. The test comprised funes-memory (120), ShareGPT English and translated Chinese (50 each), SWE-chat Chinese (50) and Portuguese (18), and the entire thomasmustier-pi-sessions corpus (100). Only the last set held out a whole corpus and author. It was ingested without questions before the freeze. [Source revisions][sources] · [Protocol][p8]

The [official baseline reproduction][official] processed the full benchmark. The investigators report inspecting only aggregate tables for that step. They report that no test questions, gold messages or per-question results informed development. About 40 variants were explored on 288 development questions. Arm selection and the primary measure followed development. The [freeze check][log8] preceded a single test pass with no reported exclusions or deviations. [Development disclosures][dev8] · [Manifest][freeze]

### What was compared

**C5** fuses 200 BM25 and 200 multilingual E5 candidates by reciprocal rank, filters for prose with a user-answer exception, reranks 30 with a BGE cross-encoder and returns up to eight message hits. **Wp** adds the nearest preceding and two following prose messages. **E** adds the exchange’s user request, last prose assistant report and next user turn where available. **K2** adds candidates via source-linked claims and prefixes messages with those claims for reranking. The reply still shows source messages. [Frozen arms][arm8] · [Extraction][prompt8]

Official **found@8** credits a gold message anywhere in the first eight hits regardless of length. The primary **budget curve** averages, per question, the indicators for reaching a gold message within 2k, 4k, 8k, 16k and 32k characters. Each distinct message counts in full, in reply order. Questions then receive equal weight. Frames can contain different message counts. [Metric implementation][eval8]

Translated pairs stayed together for two-sided cluster sign flips (100,000 draws) and cluster bootstrap intervals (10,000 draws, dividing by resampled question count). Holm adjustment covered H1–H3 at familywise 0.05. All passed. Intervals are pointwise. [Frozen analysis][a8] · [Confirmatory output][q8]

| Prespecified pooled contrast | Curve gain | 95% interval | Holm *p* |
|---|---:|---:|---:|
| H1 · K2 + Wp vs Wp on C5 | +0.042 | [+0.012, +0.072] | 0.0136 |
| H2 · C5 + E vs C5 | +0.055 | [+0.034, +0.078] | <0.0001 |
| H3 · C5 + E vs C5 + Wp | +0.020 | [+0.003, +0.037] | 0.0218 |

## 13. What the pooled gains conceal

### The budget changes the ordering

All counts below are questions found out of 388. Characters are median reply lengths. CPU time estimates are medians of set medians on 12 threads, with uncached rerank costs reconstructed from stored pair timings. Warm runs shared scores. [Counts][q8] · [Descriptive table][t8] · [Timing method][time8] · [Aggregation][report8]

| Retrieval | Curve | At 8k chars | Found@8 | Characters | Cold estimate |
|---|---:|---:|---:|---:|---:|
| Alpha lexical scoring (A0) | 0.456 | 192 | 230 | 10,977 | 6 ms |
| Official BM25 (C0) | 0.514 | 217 | 258 | 11,923 | 9 ms |
| BM25 + reranker (C1) | 0.623 | 261 | 294 | 13,508 | 10.4 s |
| C5 | 0.682 | 290 | 316 | 11,064 | 9.8 s |
| C5 + Wp | 0.718 | 303 | 343 | 19,672 | 9.8 s |
| C5 + E | 0.738 | 313 | 345 | 15,702 | 9.8 s |
| C5 + K2Wp | 0.760 | 316 | 362 | 18,851 | 11.4 s |
| C5 + K2E | 0.773 | 325 | 361 | 16,045 | 11.4 s |

K2E led the observed curve and K2Wp led found@8. Their ranking was outside the primary tests. H1 bundled candidate expansion and reranking under **Wp**. At 8k characters it gained 41 questions and lost 28 against Wp. A pooled mean conceals those substitutions. H3 isolated the choice of frame on an unchanged ranking. [Contrasts][q8] · [Arm definitions][arm8]

### Out-of-corpus check · Exploratory

In pi-sessions, 19 of 24 C5 misses reached the right session and 12 reached the right exchange. E increased found@8 from 76 to 90 of 100. Its curve gains were +0.088 [+0.038, +0.142] over bare hits and +0.048 [+0.012, +0.088] over Wp. For K2Wp versus Wp the estimate was +0.030 [−0.030, +0.094]. The interval for the claim-assisted comparison includes both gains and losses. These are unadjusted estimates from a single corpus. [Diagnostics][desc8] · [Contrasts][t8]

H1 was strongest on funes-memory (+0.097), reversing on SWE-chat Portuguese (−0.067) and slightly on Chinese (−0.004). H2 reversed slightly on ShareGPT English and H3 on its translation. Extraction used 55.2 GPU-hours overall, including 21.6 on pi-sessions, for one extractor (Qwen4-35B-A3B Q4) with the r8-acquire-v1 prompt. [Per-set results and costs][r8]

### 13.1 · Negative results and controls

The remaining preregistered contrasts have **no multiplicity adjustment**. All entries are changes in the pooled budget curve, rounded from the [frozen secondary output][q8]. The [code][arm8] defines what each contrast actually changes.

| Secondary comparison | Difference [95% interval] |
|---|---:|
| S1 · C5 vs all-message hybrid (C4) | +0.0567 [+0.0302, +0.0835] |
| S2 · Wp vs bare C5 | +0.0351 [+0.0137, +0.0580] |
| S3 · K2 without a frame vs C5 | +0.0325 [−0.0021, +0.0665] |
| S4 · Claim-only ranking (K3) vs C5 | −0.1041 [−0.1489, −0.0587] |
| S5 · K2 with E vs E alone | +0.0356 [+0.0052, +0.0668] |
| S6 · Add exchange links to C5’s candidate pool | +0.0041 [−0.0166, +0.0249] |
| S7 · Add those links with E present | −0.0072 [−0.0240, +0.0091] |
| S8 · Replace drafts with later near-duplicates | −0.0278 [−0.0558, −0.0021] |
| S9 · C5 + Wp vs C1 | +0.0948 [+0.0640, +0.1266] |
| S10 · A0 vs C0 | −0.0577 [−0.0928, −0.0218] |
| S11 · C5 + Wp vs published funes | +0.0222 [−0.0126, +0.0568] |
| S12 · C5 + K2Wp vs published funes | +0.0644 [+0.0274, +0.1026] |

**Selection and presentation behave differently.** Adding exchange links before reranking can displace useful candidates. Showing the exchange after ranking preserves the chosen hits. Near-duplicate replacement can hide the very draft the user asked about. Resolving competing factual claims at a given time is a different operation. K3 ranked claims and returned their first source messages. It lost access to evidence that message search could still find. [Failure analysis][r8]

**The controls limit attribution.** C5 also deepened the pool relative to C4. S9 changed several components together. A0 reproduced Alpha’s lexical scoring in a separate index and was especially weak on Chinese SWE-chat. These comparisons neither isolate a required model nor evaluate the entire Alpha service. Published funes 1.14.0 had been tuned on these questions. S11 and S12 provide context only. [Harness checks][dev8] · [Protocol limits][p8]

## 14. Conclusions and limits of inference

### Evidence has three distinct jobs

**Locate the source.** Lexical and dense retrieval have complementary failure modes. The result most directly transferable to conversation retrieval is narrow and inexpensive to add to an existing ranked search. Where a session has reliable turn boundaries, present the original hit with the request, report and following user turn. That helps a caller see a terse ruling in its context. The underlying reranker can still be expensive. [008 framing tests][q8] · [Cost estimates][t8]

**Make the source usable.** A person’s alias, a pronoun antecedent or the other end of a relation can be essential even when the annotated proof fits the budget. The structured Pathfinder and the claim-assisted reader show different benefits from organizing evidence. The narrative reversal and the reader change limit both conclusions. Preserve the original text and make every normalization traceable. [Chronicle][r5d] · [Acquisition][r5l]

**Determine what follows.** A relevant source might be a proposal, a rejected draft or one of two incompatible reports. A second message can change the answer without changing the relevance of the first. Show what was checked and what is missing. State conflict or uncertainty explicitly. Verification should remain visible even when the model supplies fluent prose. [Epistemics][r7] · [Alpha.1][br]

### Boundaries of the evidence

- **Sampling.** Fresh synthetic worlds vary names and events within a generator. Even a held-out document family shares its ontology. Repeated readers, shared worlds and reused suites preclude treating each row as an independent replication. Item-level tests can understate dependence within worlds. [Design][p5d] · [Alpha plan][bp]
- **Scoring.** Substring matches, exact atomic answers, status decisions, proof coverage and finding an annotated message have different denominators. The program supplies no defensible pooled accuracy or cross-study leaderboard. Incomplete gold lists can penalize valid restatements. Character budgets also differ from model token costs across languages. [Scoring changes][valid] · [External metric][eval8]
- **Deployment.** The conversation test did not exercise extraction truth, conflict resolution, deletion or generated answers. The synthetic epistemic test assumed a contract and structured relations. Neither study establishes the reliability, latency, privacy or user value of a combined service. [008 limits][r8] · [007 limits][r7] · [Operational limits][limits]

**Conclusion.** The evidence warrants a versioned source record, replaceable retrieval and explicit rules for warranted answers. It supports conditional use of derived claims. It does not establish a universal ranking algorithm, a general-purpose truth resolver or a case for integrating the tested neural compilers. The [V0 recommendation](V0-RECOMMENDATION.md) translates these findings into choices.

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

### Reproducibility boundary

The review checked Git targets, archived file hashes for the final Phase II.1 package, 003, 004B, 005C, 005E.4 and the 006 continuation, plus tracked 007 and 008 freeze entries. For 006.6 use the original interface at the first freeze and the fixed interface for the correction. Alpha plans and results entered Git together for each suite. The recorded digests identify versions but do not independently timestamp the freeze.

For an offline arithmetic check, sum the five budget counts per arm in the [008 archive][hits8] across sets. Divide by five times 388. For E the counts are 173, 272, 313, 331 and 342. For bare C5 they are 154, 259, 290, 306 and 315. Subtracting before rounding gives 107/1,940, or +0.0552. The review reconciled these totals across all arms with [confirm-test.json][q8]. Aggregate counts cannot reconstruct paired uncertainty. The [analysis][a8] needs question-level outcomes and cluster identities.

Offline verification cannot reproduce a provider’s future answers or host timings. The [adapter training pool][d65], [later compilers and pools][d66], [reuse traces][d67], and 008’s external sources, checkpoints and local caches are not all in Git. [008 source IDs][sources] and [hashes][freeze] identify dependencies. The synthesis did not repeat inference, training, or the external benchmark.

[end]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[r5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/REPORT.md
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[r5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/RESULTS.md
[r7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[samples]: https://github.com/derrik/ivik/tree/24d09630a35170ed768e640757476516cb0f8472/samples
[alpha]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/README.md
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
[adr]: https://github.com/derrik/ivik/blob/40529185c12ab292aacd0cefb232930a1bbb70cf/docs/decisions/003-interchangeable-candidates.md
[zero]: https://github.com/derrik/ivik/blob/e2f8bf45c870240b772f712b0143d3613ce5599f/samples/experiment-000/comparison.json
[audit]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/docs/validity-audit.md
[review]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-001-review.json
[st2]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/report.json
[s2check]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/verification.json
[two]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/exp002-investigation.json
[twoScript]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/scripts/investigate_exp002.py
[pilot]: https://github.com/derrik/ivik/blob/2b2dee1ff340cc45748e2a442d5aa81946c7d293/samples/phase-iii.1/README.md
[p3]: https://github.com/derrik/ivik/blob/333bbd34d7f1f1fd9a393ed90e158087f79bd45e/samples/experiment-003/PREREGISTRATION.md
[rep3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/replay-archived.txt
[q3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/paired-comparison.json
[r3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/REPORT.md
[r4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/REPORT.md
[d4]: https://github.com/derrik/ivik/blob/c2e8c2761d5a74c8b69a4f48fdd3d8e3d14ee286/samples/experiment-004/evaluation/analysis.budgets.csv
[p4n]: https://github.com/derrik/ivik/blob/70fcd23d8bb6530b91089c3faf16acb12952e27d/samples/experiment-004/neural/config-004a-neural.json
[d4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/analysis.depths.csv
[p4b]: https://github.com/derrik/ivik/blob/4307192fe60738c7cfde3f79cda83169b154622e/samples/experiment-004/004b/PREREGISTRATION.md
[r4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/REPORT.md
[q4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/comparison.json
[audit5]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/audit/AUDIT.md
[v5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/deviations/worker-timeout.md
[q5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/evaluation/analysis.json
[r5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/REPORT.md
[r5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/REPORT.md
[q5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation/summary.json
[r5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/REPORT.md
[q5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/comparison.json
[cov]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/ablation-coverage.json
[r5e1]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/REPORT.md
[q5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/analysis.json
[r5e2]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e2/REPORT.md
[r5e3]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e3/REPORT.md
[q5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/comparison.json
[review7]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/experiment-007-review.md
[s5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/scaling/RESULTS-SCALING.md
[t5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[r5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/RESULTS-FRONTIER.md
[q5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/results/independent/analysis-independent.json
[p5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/PREREGISTRATION.md
[r5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/RESULTS.md
[q5g]: https://github.com/derrik/ivik/blob/f4831936dba7ceb2a3500bad7955f9b0d6d80200/samples/experiment-005/005g/runs/heldout-256/report.json
[dev5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/DEVIATIONS-LLM.md
[r5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/RESULTS-LLM.md
[q5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/report.json
[q5p]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/paid-analysis/paired-preregistered.json
[p5p]: https://github.com/derrik/ivik/blob/7c7018b7071f0f1670ff699f4527f71de7923a8c/samples/experiment-005/005g/llm/PREREGISTRATION-PAID.md
[r6old]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/README.md
[a6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-audit.md
[r6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/docs/experiment-006-continuation.md
[q6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/mechanism/report.json
[q6w]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/weaver/report.json
[agg6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/analysis.json
[kim]: https://github.com/derrik/ivik/blob/d3b0c8a198bda47814de5346013893bf6b4fad80/docs/preprints202611.3172.v1.pdf
[q6p]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/lm-poc/report.json
[r62]: https://github.com/derrik/ivik/blob/56798daaf7f1143bcc77e6d8110a997e795be559/docs/experiment-006.2.md
[r63]: https://github.com/derrik/ivik/blob/8bf67eb835aef8fc2cdfd10cc853ac8159be3504/docs/experiment-006.3.md
[q62]: https://github.com/derrik/ivik/blob/56798daaf7f1143bcc77e6d8110a997e795be559/samples/experiment-006.2/report-frozen-run.json
[q63]: https://github.com/derrik/ivik/blob/8bf67eb835aef8fc2cdfd10cc853ac8159be3504/samples/experiment-006.3/report-frozen-run.json
[a64]: https://github.com/derrik/ivik/blob/5015020125a539624db347b07613a98fba3b0c47/samples/experiment-006.4/AUDIT.md
[q64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/runs/heldout/analysis-primary.txt
[r64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/RESULTS.md
[p65]: https://github.com/derrik/ivik/blob/bdf0066bfad4ac7d1880f34ddd702fca447b2ccf/samples/experiment-006.5/PREREGISTRATION.md
[q65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/runs/heldout/analysis.txt
[fix66]: https://github.com/derrik/ivik/blob/3a040da1e7179896edacef2b7cdd3fd15c257cbb/samples/experiment-006.6/PREREGISTRATION.md
[data66]: https://github.com/derrik/ivik/tree/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout
[q66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected/analysis.txt
[r66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/RESULTS.md
[r67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/RESULTS.md
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[cost67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/costmodel.json
[v67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/realrun.json
[close]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/neural-memory-closeout.md
[plan7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PLAN.md
[f7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/frozen.json
[a7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/analyze.py
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[q7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.json
[spike]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/docs/STEP0-SPIKE.md
[smoke]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/step2/NOTES.md
[aq]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/summary.json
[err]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/RESEARCH.md
[rescore]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/RESCORE.md
[rescoredata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/rescore.json
[replay]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/VERIFY-REPLAY.md
[perf]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/docs/PERFORMANCE.md
[perfdata]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/perf/perf.json
[api]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/API.md
[limits]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/NEXT.md
[ablate]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/ABLATE.md
[abdata]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/ablate.json
[brows]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/rows.jsonl.gz
[bq]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/report.json
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
[bsub]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/subset.json
[labels]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/LABELS.md
[strict]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/report-strict.json
[strictsub]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/subset-strict.json
[split]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/split/split.json
[sources]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/provenance/src-revisions.txt
[official]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/runs/official-baseline/tables.md
[log8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/test-run.log
[dev8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/DEV-FINDINGS.md
[freeze]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/freeze.json
[arm8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/arms.py
[prompt8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/acquire.py
[eval8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/evaluate.py
[a8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/confirm.py
[t8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.txt
[time8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/run.py
[report8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/report/test_report.py
[desc8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.json
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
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
[q4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/report.json
[env4]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/environment.json
[records4]: https://github.com/derrik/ivik/tree/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/runs
[p5a]: https://github.com/derrik/ivik/blob/123e3d3fb8e75e078cd43c177d79c64225f11ab7/samples/experiment-005/005a/PLAN.md
[p5b]: https://github.com/derrik/ivik/blob/1b20e3ffd85baed7a01f2da0accb28bfac4861b1/samples/experiment-005/005b/PREREGISTRATION.md
[p5c]: https://github.com/derrik/ivik/blob/1b20e3ffd85baed7a01f2da0accb28bfac4861b1/samples/experiment-005/005c/PREREGISTRATION.md
[g5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/evaluation/diagnostics.json
[v5b]: https://github.com/derrik/ivik/tree/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation
[v5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/verification.json
[sel5e]: https://github.com/derrik/ivik/blob/62948c1a6f0ab28cb24e237c75e237dbecbbc4ad/samples/experiment-005/005e/005e1/selection.md
[q5e2]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e2/contrasts.json
[q5e3]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e3/evaluation/summary.json
[v5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/verification.json
[dev5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/DEVIATIONS.md
[q5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/evaluation.json
[sq5d]: https://github.com/derrik/ivik/tree/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/scaling/analysis
[p5f]: https://github.com/derrik/ivik/blob/857cd7cd6f2c5a22cf89f76c653caa825fe2f656/samples/experiment-005/005d/frontier/PREREGISTRATION-FRONTIER.md
[dev5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/DEVIATIONS-FRONTIER.md
[data5f]: https://github.com/derrik/ivik/tree/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/runs
[v5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/results/independent/verification-independent.json
[p5l]: https://github.com/derrik/ivik/blob/9fb091f3db919ada3698122dcbca04dedd6d36bc/samples/experiment-005/005g/llm/PREREGISTRATION-LLM.md
[data5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/replies.jsonl.gz
[v5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/heldout/verification/verification-ga-0003.json
[d5p]: https://github.com/derrik/ivik/tree/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs
[r5e]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/README.md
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
[p66]: https://github.com/derrik/ivik/blob/58e520e6d964572e14cbe9278a8c8e8c9b7b0a12/samples/experiment-006.6/PREREGISTRATION.md
[h66]: https://github.com/derrik/ivik/blob/58e520e6d964572e14cbe9278a8c8e8c9b7b0a12/samples/experiment-006.6/scripts/heldout.sha256
[correct66]: https://github.com/derrik/ivik/tree/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected
[hash66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/scripts/heldout-corrected.sha256
[cost66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/runs/heldout-corrected/costbench.json
[sel67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/dev/selection.json
[hash67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/scripts/heldout.sha256
[data67]: https://github.com/derrik/ivik/tree/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout
[t67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/traces.sha256
[sim67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/reuse.json
[mech7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/mechanisms.py
[data7]: https://github.com/derrik/ivik/tree/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout
[ap]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/PLAN.md
[arows]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/probes-heldout/results.jsonl.gz
[replaydata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/replay_verify.json
[shas]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/provenance/src-sha256.txt
[run8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/run-test.sh
[hits8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/hits.tar.gz
[d65]: https://github.com/derrik/ivik/blob/ca3ac8b84a3d2282bc4b8949115e2c5f7b2d1438/samples/experiment-006.5/README.md
[d66]: https://github.com/derrik/ivik/blob/2065309a66a1f437afa4024954bee805202f4dc4/samples/experiment-006.6/README.md
[d67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/README.md
