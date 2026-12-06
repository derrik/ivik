# Anvil report: IVIK Experiment 005G Comprehension: ingestion-time knowledge acquisition, hedging, Unicode identity and study

**Project:** p9d31901 · **Status:** succeeded · **anvil/p9d31901:** `f4831936dba7`

all tasks verified and final acceptance passed

**Intent:** # IVIK — Experiment 005G: Comprehension

Investigate whether performing intelligent knowledge acquisition at ingestion time improves IVIK's ability to retrieve, compose and maintain knowledge from narrative information.

Review the existing IVIK research, particularly Pathfinder (005E) and Chronicle (005D). Chronicle demonstrated that our connected retrieval architectures fail on narrative documents, primarily because of their entity-discovery assumptions. It also established that evidence completeness strongly predicts answering accuracy, and that identity and alias information are essential to making evidence interpretable.

Our central hypothesis is that spending intelligence once to understand information may be more effective and economical than repeatedly spending intelligence to interpret it at query time.

Explore deterministic extraction, local neural or LLM-assisted extraction, and optionally frontier-assisted extraction. Compare raw retrieval, normalized textual knowledge and connected knowledge representations. Determine how much benefit comes from acquisition, normalization, entity resolution and connected evidence composition independently.

Investigate extraction accuracy, provenance, identity resolution, multi-hop retrieval, mutability, answering accuracy, computational requirements and amortized ingestion-versus-query costs. Include simple baselines and evaluator-only oracles to isolate failure mechanisms. Address Chronicle's finding that complete factual evidence is not necessarily interpretable evidence.

Follow IVIK's established scientific methodology: reproducible experiments, independent validation, isolated candidates, development and held-out evaluation worlds, frozen configurations, matched budgets and transparent reporting of negative results.

Prioritize local execution on Weaver (RTX 4070 Ti SUPER, 16 GB VRAM, 64 GB RAM). Prepare cost estimates for optional paid experiments, targeting a combined $15 research budget, but require separate authorization before spending.

Preserve historical experiments and architectural neutrality. Keep this investigation bounded so we can proceed to Neural Memory afterward.

Design, implement and independently verify the experimental infrastructure. Execute inexpensive experiments where practical, prepare resumable commands for remaining experiments, and document findings, limitations and recommended next steps under `samples/experiment-005/005g/`.

The objective is scientific discovery, not validating a predetermined architecture.

--- Appended update ---

The tests are closer to our intent. Support Unicode entity names, and distinguish hedged claims from asserted facts. Preserve uncertain information where the representation supports it, but do not treat it as established knowledge.

Reconcile the specification and acceptance tests accordingly, preserving the independence of verification. Resume the mission if possible; otherwise resubmit.

Separately, investigate Anvil's failure-recovery mechanism. Repeated identical failures across independent implementers should trigger specification/test consistency adjudication rather than unconditional retries. Preserve hidden-test isolation, version all revisions, and escalate genuine intent ambiguities to the human.

Design the appropriate mechanism rather than hardcoding a solution to these two failures.

**Extends existing code** from `7cd0015aefa1`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p9d31901`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Knowledge store, deterministic Unicode/hedging extractor, render-corpus --acquire and search-corpus --knowledge | verified | 3 |
| T2 | Incremental store maintenance (mutability) | verified | 1 |
| T3 | LLM-assisted extractors: mock, local, guarded frontier with offline estimate | verified | 1 |
| T4 | Evaluator-only oracle extractor and validate-benchmark --knowledge scoring | verified | 1 |
| T5 | run-retrieval --comprehension study, 005G documentation and Anvil recovery design | verified | 3 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 3 | 0 | Given a corpus with doc a.md ('# A' / 'Year: 0' / 'Mira Holt lives in Port Avel. Mira Holt works as a weaver.'), render-corpus --acquire --corpus C --out K exits 0 and prints 'ACQUIRE extractor=deterministic documents=1 claims=2 entities=2', 'MODALITY asserted=2 hedged=0 disputed=0 denied=0 quoted=0' and 'STORE K/knowledge.json'; search-corpus --knowledge K --entity 'Mira Holt' prints 'ENTITY Mira Holt aliases=- as_of=latest', 'FACT lives_in Port Avel from=0 sources=a.md:3' and 'FACT occupation weaver from=0 sources=a.md:3'. |
| AC2 | satisfied | 2 | 0 | Given a corpus line 'The Grey Concord controls Vell. Authority over Ostra rests with the Grey Concord.', the store yields 'FACT controlled_by Grey Concord ...' for both Vell and Ostra, and a document lacking a 'Year:' second line makes render-corpus --acquire exit 2 with stderr 'error: document has no Year line: <name>' and no knowledge.json written. |
| AC3 | satisfied | 1 | 0 | Given 'Zoë Ångström lives in Kraków.' and in another document (NFD-encoded) 'Zoë Ångström was born in Łódź.', the store has one entity for Zoë Ångström; search-corpus --knowledge K --entity 'ZOË ÅNGSTRÖM' prints 'ENTITY Zoë Ångström aliases=- as_of=latest' (NFC), 'FACT born_in Łódź ...' and 'FACT lives_in Kraków ...'. |
| AC4 | satisfied | 1 | 0 | Names in non-Latin scripts are extracted: given 'Дмитрий Орлов lives in 東京.', search-corpus --knowledge K --entity 'дмитрий орлов' prints 'ENTITY Дмитрий Орлов aliases=- as_of=latest' and 'FACT lives_in 東京 from=0 sources=<doc>:3'. |
| AC5 | satisfied | 1 | 0 | Given 'Rumour had it that Ivo Penn lives in Darrow, though nobody could be sure.' and 'Reportedly, Ivo Penn was born in Selk.', acquisition prints 'MODALITY asserted=0 hedged=2 disputed=0 denied=0 quoted=0'; search-corpus --knowledge K --entity 'Ivo Penn' prints no FACT line and prints 'NOTE hedged born_in Selk source=<doc>:<line>' and 'NOTE hedged lives_in Darrow source=<doc>:<line>'; with --established-only it prints only the ENTITY line. |
| AC6 | satisfied | 1 | 0 | Given asserted 'Ivo Penn lives in Darrow.' in a Year 0 document and hedged 'It is possible that Ivo Penn lives in Marsh.' in a Year 5 document, search-corpus --knowledge K --entity 'Ivo Penn' prints 'FACT lives_in Darrow from=0 ...' (the hedged later claim does not supersede it) and 'NOTE hedged lives_in Marsh ...'; 'It is not true that Ivo Penn is a member of the Red Hand.' yields 'NOTE denied member_of Red Hand ...' and counts in MODALITY denied=1. |
| AC7 | satisfied | 1 | 0 | Given 'Sela Moor is also known as the Grey Wren. The Grey Wren lives in Tarn.', search-corpus --knowledge K --entity 'Grey Wren' prints 'ENTITY Sela Moor aliases=Grey Wren as_of=latest' and 'FACT lives_in Tarn ...'; acquisition prints 'IDENTITY merged_aliases=1 ambiguous=0 unresolved_pronouns=0'. With --extractor deterministic-noid the same query prints 'ENTITY Grey Wren aliases=- as_of=latest'. |
| AC8 | satisfied | 1 | 0 | Given 'Ada Rook is also known as Kestrel.' and 'Bram Holt is also known as Kestrel.', acquisition prints 'IDENTITY merged_aliases=0 ambiguous=1 unresolved_pronouns=0' and search-corpus --knowledge K --entity Kestrel prints exactly 'AMBIGUOUS Kestrel candidates=Ada Rook; Bram Holt' with exit 0. A hedged alias ('Perhaps Ada Rook is also known as Finch.') merges nothing. |
| AC9 | satisfied | 2 | 0 | Given one body line 'Tova Lind has a settled home. She lives in Brask.', search-corpus --knowledge K --entity 'Tova Lind' prints 'FACT lives_in Brask from=0 sources=<doc>:3' and acquisition prints 'IDENTITY merged_aliases=0 ambiguous=0 unresolved_pronouns=0'; with --extractor deterministic-noid acquisition prints 'unresolved_pronouns=1' and the same query exits 2 with 'error: unknown entity: Tova Lind'; a line starting 'She lives in Brask.' gives unresolved_pronouns=1 with the deterministic extractor. |
| AC10 | satisfied | 1 | 0 | Given Year 0 'Ren Vale lives in Osk.' and Year 4 'In year 6, Ren Vale moved from Osk to Pell.', search-corpus --entity 'Ren Vale' --as-of 5 prints 'ENTITY Ren Vale aliases=- as_of=5' and 'FACT lives_in Osk from=0 sources=<doc0>:3'; --as-of 6 prints 'FACT lives_in Pell from=6 sources=<doc4>:3'; --as-of 3 prints 'FACT lives_in Osk from=0 ...' and no line mentions Pell. |
| AC11 | satisfied | 3 | 0 | Given two Year 2 documents stating 'Ren Vale lives in Osk.' and 'Ren Vale lives in Pell.', search-corpus --entity 'Ren Vale' prints 'CONFLICT lives_in Osk; Pell from=2' and no FACT lives_in line; an unknown name exits 2 with stderr 'error: unknown entity: <NAME>'; a missing store exits 2 with 'error: knowledge store not found: <DIR>'. |
| AC12 | satisfied | 2 | 0 | Given 'Ren Vale lives in Osk.' (a.md line 3) and 'Osk is controlled by the Tide Court.' (b.md line 3), search-corpus --knowledge K --entity 'Ren Vale' --via lives_in,controlled_by prints 'ENTITY Ren Vale aliases=- as_of=latest' and 'PATH Ren Vale -lives_in-> Osk -controlled_by-> Tide Court sources=a.md:3,b.md:3'; a hedged second hop gives 'PATH none'; --via lives_in,bogus exits 2 with 'error: unknown predicate: bogus'. |
| AC13 | satisfied | 1 | 0 | Acquire a two-document corpus into K; edit one document, add a third and delete the other original, then acquire again into K: it prints 'UPDATE added=1 changed=1 removed=1 unchanged=0', queries no longer show facts from the deleted document, and K/knowledge.json is byte-identical to a fresh acquisition of the edited corpus into an empty directory. A second unchanged run prints 'UPDATE added=0 changed=0 removed=0 unchanged=2'. |
| AC14 | satisfied | 2 | 0 | Re-acquiring into a store built with a different extractor exits 2 with 'error: store was built by extractor deterministic'; acquiring into a non-empty directory without knowledge.json exits 2 with 'error: output directory is not a knowledge store: <DIR>'. |
| AC15 | satisfied | 3 | 0 | With --extractor mock-llm and a script whose reply cites 'Mira Holt lives in Port Avel.' (present) and 'Mira Holt is a queen.' (absent) as sentences, acquisition prints 'REJECTED malformed=0 unprovenanced=1' and the store has the lives_in fact with source a.md:3; a non-JSON reply prints 'REJECTED malformed=1 unprovenanced=0'; without --mock-script it exits 2 with 'error: mock-llm extractor requires --mock-script'. |
| AC16 | satisfied | 3 | 0 | render-corpus --acquire --corpus C --extractor frontier --estimate prints one line matching 'ESTIMATE extractor=frontier documents=<n> input_tokens=<n> estimated_usd=<x.xxxx> worst_case_usd=<x.xxxx> budget_usd=15.00 fits=yes|no', exit 0, writes nothing; without --estimate and --live it exits 2 with 'error: frontier extraction requires --live'; with --live and no IVIK_LLM_API_KEY: 'error: IVIK_LLM_API_KEY is not set'; --extractor local-llm without IVIK_LOCAL_LLM_URL: 'error: IVIK_LOCAL_LLM_URL is not set'. |
| AC17 | satisfied | 2 | 0 | For a paired study directory P (generate-benchmark --paired --publication matched --seed 1), acquiring P/public/v4/corpus with --extractor oracle --annotations P/private/annotations-delayed and then validate-benchmark --knowledge K --annotations P/private/annotations-delayed --corpus P/public/v4/corpus prints 'EXTRACTION gold=<n> extracted=<n> matched=<n> precision=1.000 recall=1.000' with equal n, 'UNCERTAIN_AS_FACT 0', an IDENTITY line with accuracy=1.000 (or n/a when pairs=0) and false_merges=0 and PROVENANCE claims=<n> verified=<n> equal. |
| AC18 | satisfied | 2 | 0 | For the same study, the deterministic store validated against the same annotations prints five MODALITY lines in order asserted, hedged, disputed, denied, quoted; 'MODALITY quoted gold=<n> extracted=0 matched=0'; EXTRACTION precision > 0 and recall > 0; PROVENANCE verified equals claims; validate-benchmark with --corpus of another seed's study exits 2 with 'error: corpus does not match the store'. |
| AC19 | satisfied | 1 | 0 | run-retrieval --comprehension --seeds 1 --bootstrap-replicates 200 exits 0 and prints 'COMPREHENSION cg-0001 families=dev worlds=1 budget=256 protocol=development', one WORLD line, EXTRACT lines for deterministic, deterministic-noid and oracle (oracle precision=1.000 recall=1.000), eight ARM lines in arm order with 'ARM oracle-evidence questions=<n> complete=1.000', five CONTRAST lines (acquisition, extraction_gap, resolution, connection, interpretability), eight COST lines, 'STATUS complete' and 'REPORT <path>' to an existing file under $IVIK_HOME/comprehension/cg-0001/. |
| AC20 | satisfied | 2 | 0 | --arms raw-bm25,connected-deterministic --token-budget 64 prints exactly two ARM lines, only the EXTRACT deterministic line, no CONTRAST line, and every ARM mean_tokens <= 64.0; '--arms raw-bm25,bogus' exits 2 with 'error: unknown arm: bogus'; '--token-budget 8' exits 2 with 'error: --token-budget must be between 16 and 4096'. |
| AC21 | satisfied | 2 | 0 | run-retrieval --comprehension --seeds 1 --families heldout exits 2 with 'error: held-out worlds require --config and --fresh-worlds'; --freeze F --families heldout --arms raw-bm25,oracle-evidence prints 'FROZEN F sha256=<64 hex>' matching F's bytes; then --config F --fresh-worlds 2 --stop-after 1 prints a COMPREHENSION line with 'families=heldout worlds=2' and 'protocol=frozen', one WORLD line and 'STATUS partial'; --resume cg-0001 prints one WORLD line and 'STATUS complete'; --resume cg-0099 exits 2 with 'error: run not found: cg-0099'. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 1 | 1 | 3001316 | 61377 | $2.84 | 578s |
| implementer | pi | qwen4-35b-a3b | 7 | 5 | 16763911 | 254601 | $0.00 | 5545s |
| implementer | claude |  | 2 | 2 | 5157471 | 84385 | $3.64 | 1321s |
| test_author | codex |  | 1 | 1 | 671553 | 13437 | $0.00 | 314s |
| verifier | verifier |  | 9 | 9 | 0 | 0 | $0.00 | 1441s |

## Issues

- **worker_failed** T1 attempt 1 failed: implement task produced no commit
- **worker_failed** T1 attempt 2 failed: implement task produced no commit
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_knowledge_store.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_llm_extract.py
- **existing_tests_changed** T4 T4 changed existing tests: tests/unit/test_t4_evaluate.py
- **verification_failed** T5 attempt 1 failed verification: 1 acceptance criteria not satisfied
- **verification_failed** T5 attempt 2 failed verification: 1 acceptance criteria not satisfied
- **existing_tests_changed** T5 T5 changed existing tests: tests/unit/test_comprehension.py
