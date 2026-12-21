# Anvil report: IVIK V0: versioned evidence store with scoped assessment

**Project:** p49ec5da · **Status:** succeeded · **anvil/p49ec5da:** `99746c765319`

all tasks verified and final acceptance passed

**Intent:** # IVIK V0 — Independent Versioned Information and Knowledge

## Intent

Build a standalone, local-first knowledge engine based on the completed IVIK research program.

IVIK provides persistent, mutable, provenance-preserving knowledge to intelligent consumers without requiring a particular language model, knowledge representation or storage architecture.

The canonical architectural guidance is:

https://github.com/derrik/ivik/blob/9b4bb76dbd6e09f077fb82b933a8b1a42bbe3572/docs/research/revised/IVIK-V0-RECOMMENDATION.md

## Desired capabilities

- Durable ingestion and preservation of authoritative source knowledge.
- Versioning, temporal visibility, revision, deletion and provenance.
- Language-aware evidence retrieval with bounded context and replaceable retrieval mechanisms.
- Contextual evidence delivery appropriate to the source material, including conversational exchange framing.
- Separate, explicitly scoped assessment of structured knowledge.
- Clear distinctions between retrieved evidence, assessed knowledge and generated answers.
- Observable, reliable operation suitable for long-running agent integrations.

## Constraints

- Preserve IVIK's independence from Workbench, Anvil and individual LLM providers.
- Evidence retrieval is the default. Free-text retrieval must not imply epistemic certainty.
- Assessment requires explicit structured inputs and declared evidence coverage.
- Original sources remain authoritative. Derived representations must be replaceable and rebuildable.
- No mandatory LLM inference for foundational functionality.
- Follow the final research recommendation regarding optional, experimental and excluded mechanisms.
- Preserve the completed research archive.
- Leave the running IVIK Alpha service and its personal knowledge store untouched.
- Do not reopen the experimental research program as part of implementation.

## Initial assignment

Review the completed research and propose the IVIK V0 architecture, public contracts, implementation milestones and measurable acceptance criteria.

Evaluate which existing IVIK and Alpha components can be reused safely without inheriting research-specific complexity or unsupported architectural assumptions.

Identify consequential design decisions requiring owner input before implementation begins.

## Success

A coherent, independently deployable knowledge engine that faithfully implements the evidence-backed architectural recommendation, with explicit correctness guarantees, reproducible tests, measured operational performance and a clean integration boundary for future consumers such as Lisa.

**Extends existing code** from `9b4bb76dbd6e`: its tests that passed then (in ivik_alpha/tests, samples/experiment-007, samples/experiment-008/report, samples/experiment-008/tests, tests/anvil/p191463e, tests/anvil/p191c582, tests/anvil/p47bbd65, tests/anvil/p4d372f0, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p87540e9, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Review it on GitHub: Anvil opens a pull request for this branch.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Versioned source store and source command | verified | 1 |
| T2 | Language-aware evidence retrieval command | verified | 1 |
| T3 | Scoped structured assessment command | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 1 | 0 | Given an empty IVIK_V0_STORE and a file containing 'Alpha launch is proposed.\n', when 'source put plan --file F --author dana --observed 2026-01-01T00:00:00Z' runs, then it exits 0, stderr is empty and stdout is exactly 'STORED plan revision=1 sha256=<SHA-256 hex of the file bytes> bytes=<file size>'; and $IVIK_V0_STORE/sources/plan/1.txt has the same bytes. |
| AC2 | satisfied | 1 | 0 | Given plan at revision 1, when put again with different text and --observed 2026-02-01T00:00:00Z it prints 'STORED plan revision=2 ...'; a further put of identical text prints exactly 'UNCHANGED plan revision=2'; then 'source show plan --revision 1' prints first line 'SOURCE plan kind=document revision=1 of=2 observed=2026-01-01T00:00:00Z effective=- author=dana sha256=<hex> bytes=<n>' followed by the revision-1 text, and 'source show plan' shows revision=2 of=2 with the new text. |
| AC3 | satisfied | 3 | 0 | 'source put Bad_ID --file F' exits 2 with stderr 'error: invalid source id: Bad_ID' and empty stdout; 'source show nosuch' exits 2 with 'error: source not found: nosuch'; 'source put c --file F --kind conversation' where line 2 is 'no separator here' exits 2 with 'error: invalid conversation line 2' and stores nothing (source list then prints only 'SOURCES active=0 deleted=0'). |
| AC4 | satisfied | 1 | 0 | Given plan revisions observed 2026-01-01T00:00:00Z and 2026-02-01T00:00:00Z, 'source show plan --as-of 2026-01-15T00:00:00Z' shows revision=1; '--as-of 2025-12-31T00:00:00Z' exits 2 with 'error: source not visible at 2025-12-31T00:00:00Z: plan'; a put of new text with --observed 2026-01-10T00:00:00Z exits 2 with 'error: observed time precedes revision 2 of plan' and 'source show plan' still shows of=2. |
| AC5 | satisfied | 1 | 0 | Given plan with 2 revisions whose text contains the token zqxwunique, 'source delete plan' prints exactly 'DELETED plan revisions=2'; afterwards no file under $IVIK_V0_STORE contains zqxwunique, 'source show plan' and 'source put plan --file F' each exit 2 with 'error: source deleted: plan', and 'source list' prints 'plan kind=document revisions=2 status=deleted' and 'SOURCES active=0 deleted=1'. |
| AC6 | satisfied | 1 | 0 | Given two active sources with 1 revision each, 'source check' exits 0 printing exactly 'CHECK sources=2 revisions=2 deleted=0 status=ok'; after appending a byte to $IVIK_V0_STORE/sources/plan/1.txt it exits 1 with stdout 'CORRUPT plan revision=1' then 'CHECK sources=2 revisions=2 deleted=0 status=corrupt', and 'source show plan' exits 2 with 'error: source corrupted: plan revision 1'. |
| AC7 | satisfied | 2 | 0 | Given document sources a ('The launch was approved.') and b ('Weather report.'), 'evidence launch' exits 0, its first line is 'EVIDENCE status=unassessed as_of=latest sources=2 segments=2 matched=1 hits=1 chars=24 budget=2000 truncated=no', followed by 'HIT 1 source=a revision=1 observed=<TS> hit=1-1 context=1-1 score=<positive, 4 decimals>' and '  1| The launch was approved.'. |
| AC8 | satisfied | 1 | 0 | Language-aware matching: with sources x ('CAFÉ opening'), y ('東京都庁の会議') and z ('unrelated'), 'evidence café' returns exactly one HIT, with source=x, and 'evidence 東京' returns exactly one HIT, with source=y; 'evidence "?!"' exits 2 with 'error: query has no searchable terms'. |
| AC9 | satisfied | 1 | 0 | Given plan revision 1 'launch proposed' (observed 2026-01-01T00:00:00Z) and revision 2 'launch approved' (observed 2026-02-01T00:00:00Z), 'evidence launch' prints one HIT with revision=2 and text 'launch approved' only, while 'evidence launch --as-of 2026-01-15T00:00:00Z' prints as_of=2026-01-15T00:00:00Z and one HIT with revision=1 and text 'launch proposed'. |
| AC10 | satisfied | 2 | 0 | Given conversation source chat with lines 'alice: when do we ship', 'bob: the launch is friday', 'alice: great thanks', 'bob: bye', 'evidence launch' prints 'HIT 1 source=chat revision=1 ... hit=2-2 context=1-3 ...' followed by exactly the context lines '  1| alice: when do we ship', '  2| bob: the launch is friday', '  3| alice: great thanks'. |
| AC11 | satisfied | 1 | 0 | Given conversation chat with lines 'alice: launch plan?', 'bob: launch friday', when 'evidence launch' runs, then matched=2 but hits=1 (the second-ranked turn lies inside the first hit's printed context and is skipped), and truncated=no. |
| AC12 | satisfied | 1 | 0 | Given three document sources each containing 'launch' once, 'evidence launch --limit 1' prints hits=1 matched=3 truncated=limit and exactly one HIT line; 'evidence launch --limit 0' exits 2 with 'error: --limit must be between 1 and 50' and '--budget 99' exits 2 with 'error: --budget must be between 100 and 100000'. |
| AC13 | satisfied | 2 | 0 | Given source a with one 60-character paragraph containing 'launch' twice and source b with one 80-character paragraph containing 'launch' once (a ranks first), 'evidence launch --budget 100' prints hits=1 chars=60 budget=100 truncated=budget and only source a's HIT. |
| AC14 | satisfied | 1 | 0 | Given one active source without the word, 'evidence zebra' exits 0 with stdout exactly 'EVIDENCE status=unassessed as_of=latest sources=1 segments=<g> matched=0 hits=0 chars=0 budget=2000 truncated=no' and 'NOMATCH sources=1 segments=<g> absence not established'. |
| AC15 | satisfied | 2 | 0 | Given sources indexed by a prior 'evidence' call, removing the directory $IVIK_V0_STORE/index and repeating the same evidence query gives byte-identical stdout and exit 0; after 'source delete' of a source containing zqxwunique (previously returned by evidence), 'evidence zqxwunique' reports matched=0 and no file under $IVIK_V0_STORE contains zqxwunique. |
| AC16 | satisfied | 1 | 0 | Given source rel stored and a records file with scope subjects ['launch'], relations ['date'], coverage complete true, missing [], and one assertion record r1 (value '2026-03-01', source rel, revision 1), 'assess --records F --subject launch --relation date' exits 0 with stdout exactly 'ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-01' and 'SUPPORT r1 modality=assertion source=rel revision=1 value=2026-03-01'. |
| AC17 | satisfied | 1 | 0 | With the AC16 file, '--subject launch --relation owner' prints 'ASSESSMENT status=unassessed subject=launch relation=owner as_of=latest value=-' then 'REASON outside-scope'; with coverage complete false and missing ['q4-notes'] the AC16 query prints status=unassessed and 'REASON coverage-incomplete missing=q4-notes'; both exit 0. |
| AC18 | satisfied | 2 | 0 | With complete coverage: two current assertion records with values '2026-03-01' and '2026-04-01' give status=conflict value=- and two SUPPORT lines; one proposal record only gives status=unconfirmed value=-; no relevant record gives status=unknown value=- with no further lines. A records file that is not JSON exits 2 with stderr starting 'error: invalid records: ' and a missing file exits 2 with 'error: cannot read file: <path>'. |
| AC19 | satisfied | 1 | 0 | Given proposal record p1 on source prop and assertion record a1 on source appr, assess prints status=supported; after 'source delete appr' the same assess prints exactly three lines in this order: 'ASSESSMENT status=unconfirmed subject=launch relation=date as_of=latest value=-', 'EXCLUDED a1 reason=deleted-source source=appr revision=1', 'SUPPORT p1 modality=proposal source=prop revision=1 value=<p1 value>'. A record on a never-stored source is 'EXCLUDED <id> reason=missing-source ...'. |
| AC20 | satisfied | 1 | 0 | Given source s with revision 1 (observed 2026-01-01T00:00:00Z) and revision 2 (observed 2026-02-01T00:00:00Z) and only assertion record r1 citing s revision 1, assess prints status=unknown and 'EXCLUDED r1 reason=stale-revision source=s revision=1'; with --as-of 2026-01-15T00:00:00Z it prints status=supported and 'SUPPORT r1 ...'. A record r2 citing revision 2 with --as-of 2026-01-15T00:00:00Z is 'EXCLUDED r2 reason=not-visible ...'. |
| AC21 | satisfied | 2 | 0 | Given current assertion records r1 (value 'A') and r2 (value 'B', supersedes ['r1']), assess prints status=supported value=B, then 'EXCLUDED r1 reason=superseded source=...' and then 'SUPPORT r2 ...'; given instead assertion r1 'A' and denial d1 'A', it prints status=conflict. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | claude |  | 2 | 2 | 988738 | 36060 | $1.59 | 351s |
| implementer | agy | gemini-4-neon-medium | 3 | 3 | 3195659 | 83432 | $0.00 | 1141s |
| test_author | codex |  | 1 | 1 | 201819 | 8789 | $0.00 | 219s |
| verifier | verifier |  | 5 | 5 | 0 | 0 | $0.00 | 1244s |

## Issues

- **invalid_output**  architect output rejected
- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_v0_source.py
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_v0_evidence.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_v0_assess.py
