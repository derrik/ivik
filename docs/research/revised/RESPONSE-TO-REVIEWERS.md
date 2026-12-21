# Response to the reviewers

**IVIK · Revised technical report · 20 December 2026**

[Original manuscript][orig] · [Opus review][opus] · [Carbon review][carbon] · [Revision](REPORT.md) · [Recommendation](IVIK-V0-RECOMMENDATION.md) · [Change log](CHANGELOG.md)

We accept the need for major revision. The most important changes concern attribution, the controls behind the proposed answer policy, the composition of the external benchmark and the distinction between structured and free-text evidence. The revised report makes no discovery claim for exchange framing or model-independent claim about neural memory.

**Method.** We checked the original text against historical protocols, code and data. We reran the [review’s quantitative scripts][scripts] against archived outputs and local data, reproduced the 002 investigation, checked the 005E manifest, and replayed all primary and secondary 008 statistics with frozen functions and reconstructed outcomes. No new retrieval, model generation, timing or training was performed. The [supplement](reproduction/README.md) separates these checks from regeneration. Recalculation from the same data is not an independent replication.

**Reading the decisions.** O and OM identify the numbered major and minor Opus concerns. C uses Carbon’s original severity identifiers and section numbers, with letters or row numbers for distinct subclaims. Each row paraphrases the criticism, gives a disposition and basis, and locates the change. Section numbers refer to the revised report, A–E to the V0 document. “Unresolved” means insufficient evidence. The final section lists consequences for publication. Suggestions for new studies are recorded separately.

## Claude Opus · Major concerns

### O1 · Prior art and the missing comparator

- **O1a · Accepted.** The exchange frame and its effect had already been reported. The [release][rel], [announcement][intro] and [results card][card] precede IVIK’s [design][design8], which discusses the gain. [Development notes][dev8] also credit 007. The completeness result does not identify that frame. The abstract, related work, §§12–12.1 and summary credit funes. H2 is a directional replication with a different ranking pipeline and length measure.
- **O1b · Unresolved due to insufficient evidence.** Neither development records nor 4,812 matching frames among 5,408 deduplicated published hits establish independent invention or copying. We make no origin claim. The comparison in §12 covers all published questions. The 69 to 87 pi-sessions result was public, so the holdout concerns IVIK’s development split. [Code][framepy] · [Counts][frame] · [Card][card]
- **O1c · Accepted.** We omitted the most relevant funes comparison. §13 adds the arm and reports 345 versus 347 found at eight hits and an exploratory curve difference of +0.042 [+0.011, +0.074]. Charging full messages changes the reported mean from 16,029 to 27,383 characters. The comparison cannot identify how much of the difference comes from this convention. [External adapter][ext8] · [Review calculation][strat] · [Length check][charge]

### O2 · Answering controls and verifier cost

- **O2a · Accepted.** The historical rule chose H-full when H4 passed and H3 did not establish ledger superiority over L1. It never required a head-to-head win over D-ext. §10 restores their direct contrasts for complete and top-five evidence, including the loss in justified answers. [Protocol §§4–5][p7] · [Paired output][t7]
- **O2b · Accepted.** The original omitted whole-store performance and most top-five controls. On decisions D-ext reached 0.921 over the store, 0.731 over top five and 0.882 over the store with model parsing. §10 reports decision accuracy, unsupported answers and over-abstention for each. Different evidence access and template parsing preclude declaring a universal winner. [Store analysis][store7] · [Primary rows][data7]
- **O2c · Partially accepted.** A blanket veto on future citations cost correct answers. Among 118 answerable abstentions, 30 started at L1, 43 first failed dates and 45 failed agreement. In 41 of the 43 a visible citation contained the right value. That alone cannot prove adequate support. The reviewer’s strict replay bypasses the whole citation check and compares normalized names. The frozen resolver also canonicalizes aliases. Thus 0.228 versus 0.306 is a sensitivity to the combined changes. It cannot isolate one rule. We explain this in the abstract, §9.1, summary, figure and V0 D. [Verifier][mech7] · [Review code][gatepy] · [Counts][gate] · [Source audit][gateDetails]
- **O2d · Partially accepted.** The low unsupported rate was robust in a model-parser sensitivity. The 0.015 version approximated alias agreement using gold acceptability. A strict agreement-only version also gave 0.015. Neither is a prospectively validated model-parser H-full arm. §10 and V0 D retain the favorable finding and caveat. [Reconstruction][group7py] · [Output][group7] · [Strict comparison][gate]

### O3 · What ablation earns

- **O3a · Accepted.** H7 worked as written. Its interpretation as proof of V0 necessity was too strong. Removing modality, conflict or premise from the annotation resolver added one sixth to unsupported answers by construction. §§9.1 and 10.1 show the case mix and retain the registered verdict. V0 B treats policy as a design choice. [Gold control][t7] · [Rule][p7]
- **O3b · Accepted.** H-full ablations in the [plan][plan7] and [results archive][t7] were material even though H7’s decision rule excluded them. §10.1 shows both evidence conditions. Only supersession met the analogous criterion in both. Conflict met neither. With retrieved documents, removing premise checking raised decisions by 0.009. The conflict gain is sensitive to interval choice. The prompt may duplicate these checks. No evidence justifies removing conflict handling universally. [Sensitivity][abl7]
- **O3c · Accepted.** The aggregate obscured 8/80 H-full and 14/80 D-ext unsupported answers in the conflict group. §9.1 gives counts for all six non-answerable groups and parser variants. [Outputs][data7] · [Counts][group7]

### O4 · Missing contrary evidence

| ID and criticism | Assessment, evidence and resolution | Revision |
|---|---|---|
| O4a · Claim stores lose on changed facts | **Accepted.** The local connected package scored 23/50, annotated claims 24/50 and BGE 42/50. The Sonnet contrast reverses outside corrections. Coverage implicates selection even with annotations. [Records][d5p] · [Stratification][corr5] | §5.1, V0 D |
| O4b · Excellent identification still leaves paths behind | **Partially accepted.** The privileged projection yielded 0.735 for the primary path method versus 0.758 BM25 and 0.798 BGE. It changes wording and costs too. It is not equivalent to a general perfect extractor. We add BM25, the best variant and the multi-hop exception. [Projection][t5d] | §4, V0 D |
| O4c · Dense fusion contributes nothing under reranking | **Partially accepted.** The matched comparison gives +0.003 [−0.016, +0.022]. This leaves both gains and losses plausible. Equal counts conceal 13 changes each way. C5 also changes depth and filtering. [Pools][arm8] · [Review contrast][rerank] | §§2, 13, V0 C |
| O4d · Roles broke restatement recency | **Accepted.** Text fell from 6/10 to 0/10 on A→B→A, while keyed conflicts improved. We distinguish storage from rendering and avoid a causal claim about wording. [Full grid][brows] · [Cells][br] | §11.1, V0 D |

### O5–O9 · Transfer, controls and scholarship

| ID and criticism | Assessment, evidence and resolution | Revision |
|---|---|---|
| O5 · Gold roles align with E | **Accepted.** First gold is user or report on 350/388 items. On 38 others the interval crosses zero. Other listed answers can differ. We report all three groups and restrict transfer. [Annotation guide][benchmark] · [Roles][roles] · [Sensitivity][strat] | §§12–13.2, V0 C |
| O6 · Assessment needs claims despite opt-in extraction | **Accepted.** A key alone also cannot ensure coverage. Return unassessed evidence by default. Only explicit keys, scoped records and a declared policy authorize assessment. [007][t7] · [Alpha][api] | §14, summary, V0 A–B |
| O7 · No scholarship or contribution boundary | **Accepted.** We add primary literature, a bibliography and explicit comparative contributions. We retain the full research-program format to explain failed hypotheses. No claim that a comparison is first. [LongMemEval][longmem] · [KVLink][kvlink] · [funes][card] | Abstract, related work and references |
| O8 · Baseline lacks rules and reasoning allowance | **Accepted.** L0 did ask for restraint. The conditions changed rules, output structure and limits (96 vs 600). Hedges, time and conflict account for 89 of 96 fewer unsupported answers. We attribute the result to the bundle. [Prompts][prompt7] · [Mechanisms][mech7] · [Counts][group7] | §§9–9.1, summary |
| O9a · H1 and H3 rely on particular corpora | **Accepted.** Omitting funes-memory weakens H1. Omitting pi-sessions or Chinese SWE-chat leaves H3 unresolved. We report every omission and the session-cluster check without altering the pooled rule. [Code][stratpy] · [Sensitivity][strat] | §§12.1–13.1 |
| O9b · Practical gains depend on budget and context | **Accepted.** Found@8 was 345 versus 343 for E and Wp. H1 at 8k gained 41 and lost 28. Larger-budget gains and adding claims to E are separate exploratory observations. [Frozen tests][q8] · [By budget][charge] | §§13–13.3, V0 C–D |

### O10 · Disclosure and independence

- **O10a · Accepted.** The Git record includes Claude Opus 5.5 co-authorship, including the [closing study][git8]. The [reviewer][opus] discloses shared lineage with the research and labelling. Appendix C records project credits, Codex assistance and the evidentiary boundary. A Git identity cannot establish a final human author list.
- **O10b · Unresolved due to insufficient evidence.** The [labelling procedure][labels] mentions a user check. We found Claude [labels][pname] and [validation materials][sample1], with no record of a completed independent human check. §§11–11.2 and Appendix C say so. No additional labels were collected.
- **O10c · Accepted.** Appendix C includes every simultaneous appearance raised by Opus plus the diagnostic configurations identified by Carbon. Git establishes order within the available history, with no independent time guarantee. [Phase II.1][git0] · [004A][git1] · [005G.1][git2] · [006 continuation][git3] · [Alpha][git6] · [Alpha.1][git7]

## Claude Opus · Minor concerns

| ID and criticism | Assessment, basis and action | Revision |
|---|---|---|
| OM1 · Source overlap | **Accepted.** Separate question IDs can share targets. We report 34 shared answers and 97 shared sessions, clarify the aggregate-only attestation and retain the omission analysis. [Split][split] · [Recalculation][noover] | §12 |
| OM2 · Fragile small-sample intervals | **Accepted.** The paired world t intervals include zero for the 24-document edit deficit and H-full decision loss. This neither changes the loss margin nor proves the alternative interval exact. [Compiler][sens67] · [Decisions][sens7] | Methods, §§8, 9.1 |
| OM3 · Classification labels unused | **Accepted.** Outcome tables now have evidence qualifiers. Design, bibliographic and artifact tables are identified by purpose. [Original definitions][orig] | Study design, table introductions |
| OM4 · Missing C4 and funes | **Accepted.** Restored with full-message accounting and no invented timing for funes. [Table][t8] | §13 |
| OM5 · Mix-sensitive rates | **Accepted.** Six equal groups explain the aggregate denominator. [Counts][group7] | §9.1 |
| OM6 · Wrong answers on answerable items | **Accepted.** Retrieved wrong-value rates were 0.093, 0.077 and 0.031 for baseline, contract and verified. [Calculation][group7py] · [Results][group7] | §10 |
| OM7 · Search benefit understated | **Accepted.** Accurate phrase iteration led 004B overall at 93.8%, with 24/25 abstentions. Later results differ in setup. [004B][q4b] · [005C][q5c] · [005E.4][q5e4] | §2, V0 C |
| OM8 · Successful absence diagnostic omitted | **Accepted.** A development-fitted threshold reached 0.923 balanced accuracy in a post hoc check. This does not validate production gating. [Diagnostics][g5a] | §3, V0 E |
| OM9 · Frame called inexpensive | **Accepted.** Median characters increased from 11,064 to 15,702 over bare hits. Extra serving cost depends on consumption. [Lengths][t8] | §§13–14 |
| OM10 · Figure suggests one system | **Accepted.** Retitled the results page and separated the frozen and post hoc gates, with the rejection count. [Gate audit][gate] | PDF p. 2, §9.1 |
| OM11 · Inaccessible codes | **Accepted.** A study guide maps questions, samples and outcomes to sources. Terms and arm names are defined before results. | Opening sections, §§9, 12.1 |
| OM12 · Reviewer access | **Accepted.** [Repository](https://github.com/derrik/ivik) metadata was public at review. We checked immutable Git objects locally. Public status provides no long-term preservation guarantee. No DOI deposit was attempted. | Appendices A–D |

**Cross-reference to Opus’s claim audit.** Rows 1–2 are retained with scope in §§3–4. Rows 3–8 correspond to O8, O2, O3 and §§9–10.1. Rows 9–13 are addressed under O1, O4c, O5 and O9. Rows 14–15 are O4a–b. Rows 16–19 retain the bounded compiler, efficiency and Alpha contrasts with OM2 and §§8–11.2. Row 20 is OM1. Row 21 is explicit in the abstract and V0 decision.

**Required revisions.** R1 maps to O1a–b, R2 to O1c and OM4, R3 to O2a–b, R4 to O2c and OM10, R5 to O3 and O8, R6 to O4a–d, R7 to O5, R8 to O6 and V0 A–E, R9 to O7, R10 to O8, R11 to O9 and OM2, R12 to O10, and R13 to OM1.

## Gemini Carbon · Ranked concerns

### CRITICAL-1 · Attribution and novelty

**Accepted.** A list of internal commits did not explain the relation to established work. The two related-work sections and bibliography now cover the following comparisons.

- **C1a · Accepted.** **Delivery.** [KBLaM][kblam], [Block-Attention][block], [KVLink][kvlink], [Prompt Cache][pc], [CacheBlend][cb], [SGLang][sgl] and [PagedAttention][vllm] motivate different choices of encoding, interaction or reuse. We do not claim to have benchmarked their production implementations.
- **C1b · Accepted.** **Time.** [TSQL2][bitemp] and [Zep][zep] precede the distinction between recorded and effective time. A source observation need not equal a database transaction. V0 B identifies this assumption.
- **C1c · Accepted.** **Retrieval.** We credit [funes][rel], [windowing][small], [context enrichment][context], [query expansion][docq], [proposition indexing][densex], [BM25][bm] and [fusion][rrf]. H2 replicates a direction. K2 is a tested variant of an established idea. No cost-free or priority claim is warranted.
- **C1d · Accepted.** **Editing and evaluation.** We contrast [weight edits][rome] with [external editing][serac] and the archived [Kim preprint][kim]. We add [LongMemEval][longmem], [LoCoMo][loco], [ALCE][alce], [ConflictBank][conflictbank] and [premise evaluation][crepe]. We used a focused bibliography for methods material to the comparisons. We cannot infer novelty from a selective review.

### CRITICAL-2 · External reproducibility

| ID and criticism | Assessment, evidence and action | Revision |
|---|---|---|
| C2a · No public Qwen4 pin | **Accepted.** The local file and [frozen digest][freeze] match a [preserved GGUF][q4model] at a fixed revision. We verified local SHA-256 against public file metadata. This recovers exact bytes without establishing the original download route. | Appendix D, [model record](reproduction/README.md) |
| C2b · Exact original conversion and parent checkpoint | **Unresolved due to insufficient evidence.** A matching redistributed file does not document all prior transformations. No conversion recipe or parent revision is attributed to the investigators. This limits independent rebuilding from base weights. | Appendix D |
| C2c · Qwen3 identity | **Partially accepted.** The [006.6 protocol][p66] already supplies the repository, abbreviated revision and parameter digest. Local download metadata and the [public revision][q3model] agree on all three shards. No GGUF recipe applies to the bf16 backbone. | Appendix D, supplement |
| C2d · 008 paired statistics impossible from the closing Git snapshot | **Accepted.** The [hits][hits8] lack first-gold offsets. The reviewer calculations also needed external data. We recovered offsets and validated every arm and contrast using the original [statistical code][a8]. The [offline adapter](reproduction/replay.py) runs with the new table. No run-time promise or alteration of the original command. | §12.1, Appendix D, supplement |
| C2e · Missing 002 source | **Accepted.** Added original records and synthetic worlds plus the result descriptor. The digest matches [the investigation][two]. Rerunning its [script][twoScript] produced byte-identical JSON. The pilot remains retrospective. | §1, Appendix A, supplement |
| C2f · Missing 006.7 stream and training dependencies | **Partially accepted.** The recovered stream matches [the archived hash][t67]. The original pools, compiler checkpoints and serving state are separate dependencies. A stream alone cannot reconstruct training. | Appendix D, supplement |

### HIGH-1 and HIGH-2 · Scope and inference

- **HIGH-1a · Accepted.** The template resolver, true-premise failures and 0.28 model-parser pair score constrain inference from [007][r7]. [Alpha.1][br] records 71 misses across the four cited unkeyed categories, among 78 full-grid misses. Those 71 do not describe the smaller labelled sample. [008][p8] tests retrieval only. §§9–11.2 and 14 and V0 A–B separate provenance from structured assessment.
- **HIGH-1b · Partially accepted.** The original [scope clause][origv] already allowed an unavailable assessment. Its default still implied a resolver could work before claims existed. We now require explicit structured inputs and coverage. The evidence supports concern about transfer. It cannot establish that every free-text approach fails.
- **HIGH-2a · Accepted.** Separate samples of 48 per stratum left 11 paired items for assisted versus base text and 13 for base text versus C2. The [plan][bp] targeted paired inference. The [fallback][subcode] did not preserve it. §11.2 reports the [historical counts, Fisher values and paired intersections][bsub] as audit evidence only. Future labels intended for paired contrasts should use the same items across arms.
- **HIGH-2b · Partially accepted.** The standard unpaired exact analysis is unjustified for the claimed paired, cross-world inference. But independent sampling of two fixed lists can give independent draws of subsets even if some indices coincide. Overlap by itself is not a proof of invalidity. The finite design, target population, clustered content and unplanned change of test matter. No replacement significance claim is made. See §11.2.
- **HIGH-2c · Accepted.** Two cells missed the scorer agreement threshold. Full-grid contrasts involving them are descriptive. The other paired contrasts retain their historical evidence status, bounded by the suite and its simultaneous archival date. [Agreement][agree1] · [Plan][bp] · [Rows][brows] · §§11.1–11.2.

### MEDIUM-1 · Record chronology and integrity

- **M1a · Accepted.** We combined the two audits, checked introductions for both protocol and result, and included the simultaneous [006.2][git4] and [006.3][git5] deterministic configuration and result commits alongside all O10c cases. These are workload diagnostics. We do not equate the number of prior commits with independently registered studies. Appendix C.
- **M1b · Rejected with justification.** The claim of a changed 005E README and chunk syntax does not reproduce. The [manifest][mani5] and [README][read5] agree on SHA-256 `a15eea7730acc360cb1e7924deb75d660673a241982e4a9917dbedead190cc40`. We checked both review revisions and the current file. The [original checker][verify5] passed all 1,498 entries. Seven exclamation-mark entries hash decompressed gzip content. A different working copy is possible but unsubstantiated. Appendix D and the supplement give the check.

### MEDIUM-2 · Dependence and labelling

| ID and criticism | Assessment and action | Revision |
|---|---|---|
| M2a · Unadjusted 007 family | **Accepted.** The [plan][p7] evaluated multiple hypotheses and five rules over two ledgers and two evidence conditions. Pointwise intervals remain pointwise. We reject any guarantee that specific findings survive arbitrary corrections. | §§9–10.1 |
| M2b · Visibility overlaps supersession | **Accepted.** Date defaults can absorb visibility’s effect. The complete-condition decision changes were −0.102 with annotations and −0.013 with extraction. The former is a construct check. [Ablations][t7] · [Interpretation][r7] | §10.1, V0 B |
| M2c · Alpha item bootstrap | **Partially accepted.** Item resampling need not capture dependence across questions in a world. The [Phase II.1 plan][s2plan] does not govern every later suite. We retain historical intervals and add the five-world range and Alpha.1 world t sensitivities. A smaller interval in one reanalysis cannot validate an estimator. [Labels][pname] · [Sensitivity][sensAlpha] | §§11–11.1 |
| M2d · Extractor and reader coupling | **Accepted.** Shared model use can align conventions and errors. The [reader crossover][q5p] does not establish an interaction. [007 freeze][f7] | §§5, 9 |
| M2e · “Hand” suggests human labels | **Accepted.** We document the field semantics, exposure and lack of a documented human reference. Original [labels][pname] and [sample files][sample1] remain unchanged for historical reproducibility. | §§11–11.2, Appendix C, supplement |

### MEDIUM-3 and LOW-1 · Measurement and presentation

| ID and criticism | Assessment and action | Revision |
|---|---|---|
| M3a · Median across sets hides scale | **Accepted.** The set-median summary is a different estimand from a pooled request median. We include pi-sessions times of 53 ms A0, 80 ms C0, 11.2 s C5 + E and 11.9 s with K2E. [Set table][t8] | §§13, 13.2, V0 C |
| M3b · Cold timing depends on arm order | **Accepted.** First-batch times divided over new pairs mix batch size and length. The data cannot apportion the bias. [Pair cache][cost8] · [Timing][time8] | §13.2 |
| M3c · S1 confounded | **Accepted.** C5 both filters and doubles depth. S9 bundles still more. Both table labels now state the changes. [Arm code][arm8] | §13.3 |
| M3d · Median conventions | **Partially accepted.** The [report][report8] takes the upper middle while the [scorer][eval8] floors the central-pair mean for even sizes. Its integer operation cannot return a half character. We retain and name the published convention. | §§13–13.2 |
| M3e · Fast framing comparison missing | **Accepted.** Neither proposed cheap framed pipeline has a held-out result. No extrapolated GPU or CPU target is reported as measured. [Arms tested][q8] | §13.2, V0 C |
| M3f · Language and character distortion | **Partially accepted.** Reply lengths differ, but halving characters does not prove twice the semantic capacity or a fixed token conversion. The 29/100 long first targets on pi-sessions become 23/100 when using the shortest valid target. Even at rank one those 23 are unreachable at 2k. [Length audit][charge] · [Recorded diagnostic][desc8] | §13.2 |
| L1a · Current Anvil brief misleading | **Accepted.** We link the [founding brief][genesis] separately from the [006.4 task][history]. | Repository README, study design |
| L1b · Denominators absent | **Accepted.** We report 385 answerable and 480 non-answerable, equal world weighting and raw error groups. [World data][data7] | §§9–9.1 |
| L1c · Cold latency unclear | **Accepted.** 2.31 seconds compilation plus 0.21 seconds is approximately 2.52 seconds. We identify the arithmetic as a component estimate. [Timings][perfdata] | §11 |

## Carbon · Additional findings and cross-study claims

### Section 4.1 · Missing or underplayed findings

| ID and criticism | Adjudication and primary basis | Revision |
|---|---|---|
| C4.1.1 · Correction loss and name drift | **Accepted.** Connected gold covered only 26/50 corrections. We avoid assigning a specific omitted statement to every miss. Fifteen identities drifted in six worlds. [Acquisition][r5l] · [Records][d5p] | §§5–5.1, O4a |
| C4.1.2 · Missing Sonnet abstention column | **Accepted.** Restored 0.743, 0.629 and 0.814. The connected store dropped 8.6 points across readers. This is descriptive. [Paid results][q5p] · [Report][r5l] | §5 |
| C4.1.3 · Recency failure and rule override | **Partially accepted.** The [study][br] explicitly records both candidates as passing its [rule][bp]. Subsequent product advice qualified that verdict. We report both and the 6/10 to 0/10 regression. The historical pass was never erased. | §11.1 |
| C4.1.4 · Different numerical tolerances | **Partially accepted.** V4 in [006.6][p66] required 0.95. The 0.90 threshold was the V3 replay gate. Prefix agreement was 0.975. [006.7][plan67] required 0.98 for a different comparison. [C2 batching][dev67] reached 232/239 = 0.971 and the [freeze][p67] records a 3.7-fold speed advantage. The asymmetry matters, but a common numerical cause or a reversed efficiency verdict is unproven. | §8.1 |
| C4.1.5 · True and false premises | **Accepted.** We separate true-premise accuracy from deciding both members of a pair. [Cell and pair results][r7] · [Metric][a7] | §9.1, V0 B and D |

### Section 4.2 · Apparent contradictions

| ID and issue | Decision and evidence | Revision |
|---|---|---|
| C4.2.1 · Early lexical reversal | **Accepted.** An instrument change breaks the trend. [000][zero] · [V3][valid] | §1 |
| C4.2.2 · Active phrase-search reversal | **Partially accepted.** Tool wording matters in the paired [004B comparison][q4b]. Cross-study changes cannot be attributed to it alone. [003][q3] | §2 |
| C4.2.3 · Fusion hurt in 004A but strongly helped in 008 | **Rejected with justification.** C4 and C1 each found 294/388 at eight, with little curve separation. C5 adds depth and filtering. [Ranked lists][d4n] · [Counts][q8] · [Matched contrast][rerank] | §§2, 13, V0 C |
| C4.2.4 · Richer evidence and restraint | **Partially accepted.** A missing relation explains an important failure cluster. [007][t7] does not show a general rise for L0, and the [template review][review7] distinguishes a schema gap from a false premise. | §§4, 10 |
| C4.2.5 · Unequal G-series budgets | **Accepted.** Whitespace words and rendered token charges are incomparable. [Changes][dev5l] | §5 |
| C4.2.6 · Compiler learned only integer extraction | **Partially accepted.** [Training target][p66] and [Alpha transfer][rescoredata] support specialization as a hypothesis. Multiple things changed. Neither study identifies the internal computation. | §§8, 11 |
| C4.2.7 · CPU resident speed versus GPU reuse | **Accepted.** The comparator, cache residency, device and workload differ. The numbers answer different questions. [Alpha timing][perfdata] · [Reuse model][sim67] | §§8.1, 11 |

### Section 5.1 · Construct validity

- **C5.1.1 · Partially accepted.** Source coverage does not establish comprehension or justified reasoning. [005D.F][q5f] and [wrong citations][replay] show failures of sufficiency. A correct string alone cannot show that supporting evidence was unnecessary for understanding. Opening definitions, §§4 and 14 and summary.
- **C5.1.2 · Partially accepted.** Normalization may help the local reader. Inconclusive coverage and [crossed reader contrasts][q5p] cannot identify formatting as the cause or prove a reader interaction. §§5–5.1.
- **C5.1.3 · Accepted.** The [edit trigger][q6p] is external, and supplied [assessment values][abdata] permit answer restatement. Those controls prevent attributing gains to learned memory. They do not prove the reader ignored all memories. §§6 and 11.1.
- **C5.1.4a · Partially accepted.** H1 has measurable acquisition and latency costs. Framing requires no new extraction pass. Rounded timing estimates cannot prove zero added latency. [Timings][t8] · [Tests][q8] · §§13–13.2.
- **C5.1.4b · Partially accepted.** H5 met the discrimination criterion. [Calibration][q7] supports avoiding confidence-only gates. It cannot rule out every threshold at every loss function. §10.1.
- **C5.1.5 · Accepted.** The reliability criterion is non-inferiority at the tested widths. The [24-document edit interval][q67] is sensitive to inference method. See OM2. §8.
- **C5.1.6a · Accepted.** Synthetic transfer and retrieval-only limits are explicit. The transcripts may contain failures that the benchmark never scored. §§12, 14.
- **C5.1.6b · Accepted.** Arm and measure selection followed development. The [split][split] concerns questions, with a single corpus reserved within IVIK and previous [public results][card]. §§12–13.1.
- **C5.1.6c · Partially accepted.** See M3f for the distinction between a first target and any valid target. We do not claim a token conversion. §13.2.
- **C5.1.6d · Accepted.** An unlisted restatement may be penalized. S8 does not test semantic supersession. S1 and S9 bundle changes. [Design][design8] · [Secondary contrasts][q8] · §§13.2–13.3.

### Numerical audit, architectural differences and requested changes

Carbon’s §3 rows 1–7 correspond to §§1–2, 8–17 to §§3–5.1, 18–21 to §§6–8.1, 22–23 to §§9–10.1, 24–25 to §§11–11.2 and 26–29 to §§12–13.3. The review reports agreement on the published numbers. That finding does not validate every inference. Three further qualifications affect Carbon’s §2 summary.

- **C§2.1 · Partially accepted.** H2 was slightly larger in Chinese SWE-chat than pi-sessions. The 29 gains and zero losses at found@8 were pooled. The separate pi-sessions count was 76 to 90. [Primary output][q8] · §13.1.
- **C§2.5 · Partially accepted.** Removing lexical coverage reduced hop-ranked multi-hop recall to zero at eight lines. The BM25 path version retained 0.15 and the hash path version 0.42. A universal zero overstates [the ablation][cov]. §3.
- **C§2.6 · Partially accepted.** The reported 41/72 versus 70/72 covers all conflict questions. Filtering the [individual rows][wide67] by [the exclusion list][ex67] gives 40/69 versus 67/69. Both tell the same substantive story. §8 and [count check](reproduction/README.md).

**Carbon §7.** Required change 1 maps to CRITICAL-1, 2 to CRITICAL-2, 3 to HIGH-1 and V0, 4 to C4.1.1–5, HIGH-2 and M2, and 5 to M1 and M3. We retain the original reviews and conclusions verbatim in the archive.

## Architectural requests and disagreements

Carbon identifiers below refer to §6.1 and the corresponding profiles in §6.2. Opus identifiers use the component names in §§6.1–6.3. Each disposition applies to the design request. None upgrades the status of a scientific result. The [consolidated recommendation](IVIK-V0-RECOMMENDATION.md) compares these requests with the [original proposal][origv] and lists costs.

| Review and proposal | Assessment and basis | Revision |
|---|---|---|
| Carbon 1 and Opus source record | **Accepted.** Preserve spans and rebuildable history. [005B][q5b] supports rebuild parity. A database or filesystem choice remains open. | V0 A |
| Carbon 2 and Opus visibility and supersession | **Accepted.** Distinguish observation, effect, restatement and deletion. [007][t7] supports the time distinction with overlapping rules. [Alpha.1][limits] limits deletion guarantees. Tombstone format is an implementation choice. | §§10.1–11, V0 A–B |
| Carbon 3 and Opus dense fusion | **Partially accepted.** Require language-aware search. Reject mandatory fusion and a categorical rule to disable it whenever reranking is used. [C4 versus C1][rerank] shows little pooled difference and considerable turnover. | §13, V0 A and C |
| Carbon 3 and Opus prose filter | **Partially accepted.** Keep tool output available. [S1][q8] changes depth and filtering together and few [targets][roles] measure the risk to tool search. | §§13.2–13.3, V0 C |
| Carbon 4 and Opus separation and no match | **Accepted.** Report the evidence scope, expose unsuccessful retrieval and keep prose and assistance distinct. The [untrained control][bq] and [calibration][q7] make a combined score misleading. | §§10.1–11.2, V0 A |
| Carbon 5 and Opus framing | **Accepted.** Favor exchange context on suitable conversations and allow windows. [H2 and H3][q8] and [sensitivities][strat] bound the recommendation. | §§12–13.2, V0 C |
| Carbon 6 and Opus switchable reranking | **Accepted.** The [post hoc reranker comparison][rerank] and [cost estimates][t8] support a selective option. | §§13–13.2, V0 C |
| Carbon §6.2 performance targets | **Rejected with justification.** Neither the proposed fast hybrid with framing nor the GPU service profile has a corresponding held-out latency measurement. No service target follows from [the measured arms][t8]. | §13.2, V0 C |
| Carbon 7 and Opus complete lookup, conflict and linked claims | **Accepted.** Show rivals and require support at every key. [Whole-store results][store7] motivate completeness. The conflict policy follows from how the system should handle rival claims, with weak incremental support from the [verified arm][abl7]. | §§9.1–10.1, V0 B |
| Carbon 7 and Opus labels for modality and premise | **Partially accepted.** With reliable explicit fields, use them to constrain the conclusion. Display inferred labels without granting them that authority. [Pair failures][r7] limit the case for automation. | §§9–10.1, V0 B |
| Carbon 8 and Opus optional generation | **Accepted.** Make prose optional, declare the decision contract and disclose supplied answers. [007][p7] changed several instructions at once. [Alpha.1][bq] demonstrates dependence on assistance. | §§9, 11.1, V0 D |
| Carbon 8 and Opus agreement as the sole check | **Partially accepted.** Retain scoped agreement. Also require visible support for the actual assertion. Neither simple span presence nor agreement proves justification. The [replay][gate] and [citation audit][gateDetails] argue against a blanket date veto. | §§9.1–10, V0 D |
| Carbon 9 and Opus client iteration | **Accepted.** Leave the search budget to the client with precise tool semantics. [004B][q4b] supplies no universal optimum for the call limit. | §2, V0 C |
| Carbon 9 prefix reuse | **Accepted.** Permit revision-aware caching. The [reuse traces and simulations][sim67] make a savings guarantee inappropriate. | §8.1, V0 C |
| Carbon 10 and Opus connected paths | **Partially accepted.** Accept exact joins for explicit keys. Withhold path ranking even as a standard keyed profile. [Title changes and privileged controls][t5d] weaken the case for adding a separate ranking mechanism. | §§3–4, V0 B and D |
| Carbon 11 and Opus claim acquisition | **Accepted.** Leave extraction and parsing experimental. [Correction errors][corr5], [query parsing][r7], [H1 sensitivity][strat] and [cost][r8] qualify the pooled retrieval gain. | §§5.1, 9, 13, V0 D |
| Carbon 12 and Opus neural delivery | **Accepted.** Exclude the compiler. [Wide conflicts][wide67], [reuse][q67] and [prose transfer][rescoredata] provide distinct reasons. The conflict breakdown does not identify the underlying mechanism. | §§8–8.1, 11, V0 E |
| Carbon 13 storage and routing | **Accepted.** Exclude associative storage as authority, untrained injection and eight-slot compression. [Interference][q6], [injection][q64] and [compression][report66] limit their use. | §§6–7, V0 E |
| Carbon 13 expansion and stopping | **Partially accepted.** Exclude pre-ranking exchange links and lexical gates. [S6 and S7][q8] are inconclusive, so “directly falsified” is too strong. [Adaptive stopping][r5e1] and [absence diagnostics][g5a] are task-specific. | §§3, 13.3, V0 E |
| Carbon 13 and Opus unsupported shortcuts | **Accepted.** Exclude the tested edits, claim-only retrieval, automatic draft substitution and answers justified by confidence or rank. [Edit failures][q6p], [secondary contrasts][q8] and [confidence][q7] delimit these decisions. | §§6, 10.1, 13.3, V0 E |

## Unresolved questions and publication status

| Issue | Status and consequence |
|---|---|
| Human contributions, checks and shared model lineage (O10) | **Unresolved due to insufficient evidence.** No claim of human validation. Confirm the byline, responsibility and required AI disclosures before a formal submission. This is an authorship requirement, independent of rerunning experiments. |
| Historical origin of the frame, private inspection and freeze times (O1, O10, M1) | **Unresolved due to insufficient evidence.** Acknowledged limits. Attribution and bounded evidence classes avoid claims that would require proving private conduct. |
| Conversion history and unavailable training state (C2) | **Unresolved due to insufficient evidence.** An acknowledged reproducibility limit. Exact weight-file matching and statistical replay are possible. A claim of full independent reconstruction from base weights would be blocked. |
| End-to-end behavior on real histories | **Unresolved due to insufficient evidence.** Blocks claims of product readiness, generalization and validated real-world assessment. The narrower report can stand without such claims. |

**Future opportunities only.** Opus §8 items 1–2 and Carbon §8 items 2 and 4 concern real-world assessment, complete keyed evidence, human labels and parsing. Opus 3 and 5 and Carbon 1 concern cheaper frames and isolated retrieval ingredients. Opus 4 concerns correction-aware packaging. Opus 6 and Carbon 3 concern other roles, excerpts and token budgets. Opus 7 separates rule content from reasoning allowance. Opus 8 concerns independent corpora and external registration. Opus 9 and Carbon 5 concern alternative cross-document interactions or cheaper incremental indexing. No particular sample size, latency or technique is endorsed without a design and evidence. None was initiated.

**Publication judgment.** No new experimental result is required to publish this bounded retrospective account. A venue requiring independent human labels or complete training reproduction would require further work. We do not claim such validation, acceptance by the reviewers or a tested V0.

[orig]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/REPORT.md
[opus]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/PEER-REVIEW-OPUS.md
[carbon]: https://github.com/derrik/ivik/blob/26a647055e5d1a6bb7d101ef5f233fcb958d0f87/docs/research/PEER-REVIEW-CARBON.md
[scripts]: https://github.com/derrik/ivik/tree/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus
[rel]: https://github.com/huggingface/funes/releases/tag/v1.12.0
[intro]: https://huggingface.co/blog/recall-eval
[card]: https://huggingface.co/datasets/dacorvo/funes-recall-eval/blob/e0750c5650cb09e09314188a6a5e273eaf34e667/README.md
[design8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/DESIGN.md
[dev8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/DEV-FINDINGS.md
[framepy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a2_frames_dedupe.py
[frame]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a2_frames_dedupe.txt
[ext8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/r8/external.py
[strat]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a3_recompute.txt
[charge]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a4_chars_overlap.txt
[p7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PREREGISTRATION.md
[t7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.txt
[store7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g5_store.txt
[data7]: https://github.com/derrik/ivik/tree/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout
[mech7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/mechanisms.py
[gatepy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/b2_007_gate.py
[gate]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b2_007_gate.txt
[gateDetails]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g4_gate_detail.txt
[group7py]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/b1_007.py
[group7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/b1_007.txt
[plan7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/PLAN.md
[abl7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g6_abl_exact.txt
[d5p]: https://github.com/derrik/ivik/tree/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs
[corr5]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/d1_005g2.txt
[t5d]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/evaluation/analysis/tables-T256.md
[arm8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/arms.py
[rerank]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/e1_c4c1.txt
[brows]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/rows.jsonl.gz
[br]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/research/probes-alpha1/RESULTS.md
[benchmark]: https://huggingface.co/datasets/huggingface/recall-eval/blob/1ac8e08bb2515f97b31a0163272f0747df7a0781/README.md
[roles]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a1_frames_gold.txt
[api]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/API.md
[longmem]: https://arxiv.org/abs/2410.10813v1
[kvlink]: https://arxiv.org/abs/2502.16002v1
[prompt7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/ivik/llm/prompt.py
[stratpy]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/a3_recompute.py
[q8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/confirm-test.json
[git8]: https://github.com/derrik/ivik/commit/24d09630a35170ed768e640757476516cb0f8472
[labels]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/LABELS.md
[pname]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-heldout/hand_labels.json
[sample1]: https://github.com/derrik/ivik/tree/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-alpha1/sample
[git0]: https://github.com/derrik/ivik/commit/59694283fbb0faf444bd3df7cce3693ab2b39591
[git1]: https://github.com/derrik/ivik/commit/7eff8fd9cc06e698e261446cffc6d62bf4a3d069
[git2]: https://github.com/derrik/ivik/commit/f4831936dba7ceb2a3500bad7955f9b0d6d80200
[git3]: https://github.com/derrik/ivik/commit/a1bdeca0522863c547ebff40beeed0613af719bc
[git6]: https://github.com/derrik/ivik/commit/084b5af9bb70d79cd7adb7de48e3e465cfc60182
[git7]: https://github.com/derrik/ivik/commit/764aaca415daab8b143cdf188188b63bd3301886
[split]: https://github.com/derrik/ivik/blob/4f1077e63dd7731527131cb5689b01ee091ac164/samples/experiment-008/split/split.json
[noover]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/a5_overlap_excl.txt
[sens67]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/c1_0067.txt
[sens7]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/g2_007.txt
[t8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.txt
[q4b]: https://github.com/derrik/ivik/blob/60a1a7b8c255b6400b6dad1556fe4799967e4962/samples/experiment-004/004b/comparison.json
[q5c]: https://github.com/derrik/ivik/blob/a8d5ad5da5ca088c36b7d90dff54ed4f6e162b96/samples/experiment-005/005c/comparison.json
[q5e4]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e4/comparison.json
[g5a]: https://github.com/derrik/ivik/blob/d0f4397adb0a981987ab277aec09eee91e2308ca/samples/experiment-005/005a/evaluation/diagnostics.json
[kblam]: https://arxiv.org/abs/2410.10450v1
[block]: https://arxiv.org/abs/2409.15355v1
[pc]: https://arxiv.org/abs/2311.04934v1
[cb]: https://arxiv.org/abs/2405.16444v1
[sgl]: https://arxiv.org/abs/2312.07104v1
[vllm]: https://arxiv.org/abs/2309.06180v1
[bitemp]: https://homes.cs.aau.dk/~csj/Papers/Files/1994_jensenTR2051.pdf
[zep]: https://arxiv.org/abs/2501.13956v1
[small]: https://arxiv.org/abs/2407.01219v1
[context]: https://www.anthropic.com/news/contextual-retrieval
[docq]: https://arxiv.org/abs/1904.08375v1
[densex]: https://arxiv.org/abs/2312.06648v1
[bm]: https://doi.org/10.1561/1500000019
[rrf]: https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf
[rome]: https://arxiv.org/abs/2202.05262v1
[serac]: https://arxiv.org/abs/2206.06520v1
[kim]: https://github.com/derrik/ivik/blob/d3b0c8a198bda47814de5346013893bf6b4fad80/docs/preprints202611.3172.v1.pdf
[loco]: https://aclanthology.org/2024.acl-long.747/
[alce]: https://aclanthology.org/2023.emnlp-main.398/
[conflictbank]: https://arxiv.org/abs/2408.12076v1
[crepe]: https://aclanthology.org/2023.acl-long.583/
[freeze]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/freeze.json
[q4model]: https://huggingface.co/loom-fun/Qwen4-35B-A3B-GGUF/blob/900d704785a9c33062361bf7d773655f99d30fe6/Qwen4-35B-A3B-Q4_K_M.gguf
[p66]: https://github.com/derrik/ivik/blob/58e520e6d964572e14cbe9278a8c8e8c9b7b0a12/samples/experiment-006.6/PREREGISTRATION.md
[q3model]: https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554
[hits8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/hits.tar.gz
[a8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/confirm.py
[two]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/exp002-investigation.json
[twoScript]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/scripts/investigate_exp002.py
[t67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/traces.sha256
[r7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/RESULTS.md
[p8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/PREREGISTRATION.md
[origv]: https://github.com/derrik/ivik/blob/8f1bd4f66058fab95500ce6059829197c722a6a0/docs/research/V0-RECOMMENDATION.md
[bp]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/PLAN.md
[subcode]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/alpha1_subset.py
[bsub]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/subset.json
[agree1]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/ivik_alpha/research/probes-alpha1/sample/agreement.json
[git4]: https://github.com/derrik/ivik/commit/3a2f25fcc206cd8c11961ef8027f4635fbf95ce0
[git5]: https://github.com/derrik/ivik/commit/82219ad9ca62218f5adae5be543574ad4562b3f5
[mani5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/MANIFEST.sha256
[read5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/README.md
[verify5]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-005/005e/scripts/manifest.py
[s2plan]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/samples/phase-ii.1/study-002/plan.json
[sensAlpha]: https://github.com/derrik/ivik/blob/b78f5f5efb83a782da44cb5588c4f857a8b52459/docs/research/peer-review-opus/out/f1_alpha1.txt
[q5p]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/runs/paid-analysis/paired-preregistered.json
[f7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/frozen.json
[cost8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/neural.py
[time8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/run.py
[report8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/report/test_report.py
[eval8]: https://github.com/derrik/ivik/blob/d4dce465d1a7be1ba1266b0ae80fd36852e403b0/samples/experiment-008/r8/evaluate.py
[desc8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/runs/test/report-test.json
[genesis]: https://github.com/derrik/ivik/blob/65491db042ade2b61a8598644e561455b304f00b/.anvil/intent.md
[history]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/.anvil/intent.md
[perfdata]: https://github.com/derrik/ivik/blob/084b5af9bb70d79cd7adb7de48e3e465cfc60182/ivik_alpha/research/perf/perf.json
[r5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/RESULTS-LLM.md
[plan67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/PLAN.md
[dev67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/DEVLOG.md
[p67]: https://github.com/derrik/ivik/blob/314e09ee18937104101fef8770faa5c02d24153b/samples/experiment-006.7/PREREGISTRATION.md
[a7]: https://github.com/derrik/ivik/blob/4fe75dda813e325fbc61e8b7a56b689304cfbb55/samples/experiment-007/analyze.py
[zero]: https://github.com/derrik/ivik/blob/e2f8bf45c870240b772f712b0143d3613ce5599f/samples/experiment-000/comparison.json
[valid]: https://github.com/derrik/ivik/blob/59694283fbb0faf444bd3df7cce3693ab2b39591/docs/phase-ii.1-validity.md
[q3]: https://github.com/derrik/ivik/blob/48c3d823f3861a4e5160b3cd3c2a52d3f2441c48/samples/experiment-003/paired-comparison.json
[d4n]: https://github.com/derrik/ivik/blob/6a81c910d3f68a8e938d7601e57658214012c901/samples/experiment-004/neural/evaluation/analysis.depths.csv
[review7]: https://github.com/derrik/ivik/blob/a35634d0a57fa2a9d75fd4a6bb74a6a37dea7ea9/docs/experiment-007-review.md
[dev5l]: https://github.com/derrik/ivik/blob/fd481b0a7e9cbd1c26e5b8e6c17a52b3589061ca/samples/experiment-005/005g/llm/DEVIATIONS-LLM.md
[rescoredata]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/rescore.json
[sim67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/reuse.json
[q5f]: https://github.com/derrik/ivik/blob/7cd0015aefa1b96fd8ac48322232ebbc414eb394/samples/experiment-005/005d/frontier/results/independent/analysis-independent.json
[replay]: https://github.com/derrik/ivik/blob/509310907e3d5e6a54bf3b80ba246fd36a8ede1d/ivik_alpha/research/probes-heldout/VERIFY-REPLAY.md
[q6p]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/lm-poc/report.json
[abdata]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-heldout/ablate.json
[q7]: https://github.com/derrik/ivik/blob/1fdb83b07f5f6d9ff84d27685807305e08e1821e/samples/experiment-007/runs/heldout/summary.json
[q67]: https://github.com/derrik/ivik/blob/ce3935e4de1c53c97afa50a68347c37d1c94fb54/samples/experiment-006.7/runs/heldout/analysis.txt
[cov]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/evaluation/ablation-coverage.json
[wide67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/runs/heldout/w48/evaluate.json
[ex67]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.7/runs/heldout/exclusions.json
[q5b]: https://github.com/derrik/ivik/blob/2b9f8e5472cb9db15970810707f97cd11e919434/samples/experiment-005/005b/evaluation/summary.json
[limits]: https://github.com/derrik/ivik/blob/f9723999afeaf1b8678b7077cc4edab40dbe4249/ivik_alpha/docs/NEXT.md
[bq]: https://github.com/derrik/ivik/blob/764aaca415daab8b143cdf188188b63bd3301886/ivik_alpha/research/probes-alpha1/report.json
[r8]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-008/RESULTS.md
[q6]: https://github.com/derrik/ivik/blob/a1bdeca0522863c547ebff40beeed0613af719bc/samples/experiment-006/continuation/mechanism/report.json
[q64]: https://github.com/derrik/ivik/blob/e189d525daf7ede0ffb98c1af91115fc1e6bcbf8/samples/experiment-006.4/runs/heldout/analysis-primary.txt
[report66]: https://github.com/derrik/ivik/blob/24d09630a35170ed768e640757476516cb0f8472/samples/experiment-006.6/runs/heldout/analysis.txt
[r5e1]: https://github.com/derrik/ivik/blob/0e9ff7a4511ff84511af3eed6837102898f09624/samples/experiment-005/005e/005e1/REPORT.md
