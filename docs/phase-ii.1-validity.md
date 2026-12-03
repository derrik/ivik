# IVIK Phase II.1: measurement validity

This phase separates retrieval evidence from factual answers, strengthens
availability proofs, and executes candidates outside the evaluator process.
It changes measurement, not the baseline retrieval or answer-selection logic.
All historical artifacts and the earlier Phase II audit remain intact.

## Versions and answer contract

Benchmark versions 1 and 2 retain their exact generated question/answer bytes
and measurement version 1 (legacy substring scoring). Default experiments
still select benchmark 1. Benchmark 3 selects measurement version 2 and the
`atomic-v1` answer contract. Lifecycle defaults to measurement 2; explicit
`--measurement-version 1` retains its old scoring/phase semantics. New runs of
both historical and current versions execute ordinary candidates in the OS
worker. The oracle remains an explicit, noncompetitive controller reference.

An answer is exactly one of:

```json
{"status": "answer", "value": "one factual value"}
{"status": "abstain", "value": null}
```

No extra keys are accepted. Factual values must equal the expected value after
Unicode NFC normalization, case folding and whitespace normalization. The
scorer does not delete punctuation, parse prose, accept alternatives, or award
credit for mentions in evidence. Negations, contradictions, incidental
mentions, multiple alternatives and mixed abstention/answer objects fail.

The legacy transport adapter converts the exact response `unknown` into an
abstention, and wraps any other string as the entire answer value. It performs
no answer extraction. Baseline passages therefore fail atomic answer scoring
even when their retrieved evidence is useful. Candidate changes in this phase
only record the original selected document/line coordinates; scoring, search,
ranking and passage composition were not optimized.

## Separate metrics and denominators

| Metric | Per-question definition | Eligible questions |
|---|---|---|
| Evidence recall | Fraction of required relationship hops covered by retrieved, valid citations | Answerable questions with instrumented retrieval |
| Complete-path recall | 1 only when every required hop is covered | Same as evidence recall |
| Evidence precision | Relevant distinct citations divided by all distinct returned citations | Answerable questions with nonempty, instrumented retrieval |
| Factual answer accuracy | Strict correct atomic answer | Answerable questions, including errors and abstentions as incorrect |
| Abstention accuracy | Valid abstention on an unsupported question | Unanswerable questions, including errors as incorrect |
| Answerability accuracy | Answer vs abstain decision agrees with availability | All questions; invalid contracts and errors are incorrect |

Results include eligible counts for every metric and per-category aggregates.
Metrics are question-macro averages within each world. Empty retrieval has
recall zero and undefined precision. No instrumentation has undefined retrieval
metrics. Unanswerables have no positive gold evidence set, so evidence recall
and precision are undefined for them; abstention is measured separately.
An instrumented execution failure has recall zero, not a dropped observation.
The `none` control consequently has no precision estimate. The oracle has no
retrieval estimate. JSON nulls remain missing in statistical comparisons.

Structured evidence citations identify a corpus filename and 1-based line.
The evaluator checks those coordinates against its own corpus. Repeating a
citation cannot inflate precision. Fabricated citations count as irrelevant;
uncited prose and merely mentioning the expected entity earn no evidence
credit. A line supporting any required hop is relevant. This line-level
precision does not penalize additional irrelevant clauses within that line.

The compatibility `accuracy` field is the combined strict correct fraction in
measurement 2; it is not the primary factual metric. Rankings use factual
answer accuracy. Reports and CSV exports carry version labels to distinguish
this field from historical substring accuracy.

## Independent supporting facts and paths

The validator parses question text independently of answer generation and
reconstructs canonical state at `as_of`. It derives explicit ordered edges,
such as person → residence → planet → system or person → residence → controlling
faction. Each edge records subject, predicate, object and effective year.

A separate corpus parser recognizes complete positive assertions and the
renderer’s redundant relationship forms. Headers, incidental entity mentions,
negated assertions and wrong relationships are not proofs. Every hop must
have evidence at or before the query year. Mutable facts must match the
canonical transition year and the latest corpus assertion; conflicting
simultaneous values or inconsistent inline/document dates do not support a
fact. `private/supporting-facts.json` records all required edges and the
supporting document/line/text alternatives for inspection.

Version 3 validation runs before candidate execution and rejects incorrect
keys, mismatched availability, duplicate questions and missing hops. The
existing validator for versions 1/2 also uses explicit paths for answerable
availability; their generation and historical scoring are unchanged.
Negative tests remove each compositional hop while leaving the expected entity
elsewhere in the corpus. These fail validation. Further tests cover incorrect
keys, stale evidence, unsupported relationship substitutions, conflicting
facts, negation, fabricated citations and newly disclosed unknown relations.

## Harder unanswerables

Version 3 replaces registration-code questions with missing local leadership,
missing system control and compositional questions whose system-leadership hop
is absent. Every named entity exists; their ordinary question vocabulary
already occurs in the corpus. No undisclosed answer is invented for these
unknown relations. Adding a positive assertion of the missing relation makes
the benchmark invalid. Requested and actual unique sample sizes remain
explicit, and small worlds are never padded with duplicate questions.

## Candidate boundary, including lifecycle

Each candidate gets a new `python -I -S` process with a disposable copy of only
the candidate package, a corpus, and scratch space. The evaluator sends only
question text and `as_of`: no seed, question ID, category, expected answer,
world state or evaluation path. Environment variables and inherited file
descriptors are removed, and automatic site-package initialization is disabled.
The controller uses a trusted metadata-only registry; candidate implementation
modules are loaded lazily only after the worker establishes its restrictions.
Candidate imports, construction, ingestion, answering,
instrumentation and storage queries occur inside the worker.

Before importing candidate code, Linux Landlock restricts reads to the copied
code, corpus/scratch and trusted Python/system runtime; writes are confined to
corpus/scratch. Current private state, other runs, registry files, traces,
published sample answer keys, tests and evaluator/generator source are outside
the allowlist. seccomp denies sockets, process-memory access and alternate
filesystem access interfaces, including io_uring. Landlock restrictions are
inherited by helpers. Setup requires Linux x86_64 and Landlock ABI 6 or newer,
and fails closed. This uses standard-library `ctypes`; no container service or
new Python dependency is required. The kernel ABI is documented in the
[Linux Landlock documentation](https://docs.kernel.org/userspace-api/landlock.html).

Lifecycle keeps the same isolated process and index through one ingest, one
incremental addition and one deletion. Strict lifecycle starts with only
documents before the event year, so future events cannot disclose the update.
Historical truth remains answerable; before the update and after its deletion,
the unsupported current fact requires abstention. Canonical truth and phase
availability are stored separately. Returning an outdated value is not
successful deletion under the revised definition.

Boundary tests exercise Python reads, native libc reads, symlink escapes,
exec’d helpers, `/proc`, inherited environment, sockets and parent-memory
access, before and after incremental updates/deletions. Worker timeout cleanup
and unavailable-sandbox failure paths are tested. The hidden legacy probe now
uses the real kernel boundary. Network-backed LLM execution is unavailable in
this offline boundary.

This is not a general hostile-code hosting service. The kernel and allowed
system runtime remain trusted. Landlock does not hide all filesystem metadata;
timing and other side channels are outside the threat model. CPU, address-space,
file-size, descriptor and response-size limits plus a per-request timeout
bound normal failures, but there is no cgroup-wide accounting or complete
fork/denial-of-service containment. Deliberately detached descendants may
outlive process-group cleanup while retaining their kernel restrictions.
Kernel vulnerabilities, runtime-library tampering, or secrets intentionally
embedded in allowed candidate source/corpus are not addressed. Evidence
citations are authenticated against the corpus, but remain a candidate’s report
of what it retrieved, not a proof of its internal computation.

## Development, fresh evaluation and uncertainty

Explicit seeds designate development data. Evaluation requires
`--dataset-role evaluation --fresh-worlds N`, with 5–100 worlds and no explicit
seed list. Source hashes and settings are frozen before fresh 63-bit seeds are
drawn from system entropy. A saved plan precedes world generation. Each seed
is used once under that plan, every candidate sees the same world/questions,
and source changes stop the study. The plan, runs and report retain source
hashes, seeds and dataset labels. These controls govern the CLI experiment
protocol; they are not an access-control mechanism against an evaluator owner
who deliberately edits plans or results.

Evaluation data are unpublished at execution. Publishing this audit archive
retires these worlds as fresh evaluation data: subsequent replay or tuning
must label them development. A public deterministic generator and synthetic
worlds do not establish independence from all conceivable prior training.

The statistical unit is the world. Per-candidate intervals resample complete
world-level metric values with replacement; paired comparisons resample the
same per-world differences. Questions sharing a world, entities, paraphrases
or temporal history are never treated as independent trials. The estimand is
the equal-weight mean across worlds, not a pooled question-weighted score.
Reports include per-world values, missing-world counts, paired differences and
95% percentile intervals from 5,000 deterministic bootstrap replicates.
Fewer than two usable worlds yields no interval.

Twenty worlds still give limited coverage of generator variability. Intervals
are descriptive, conditional on this generator, frozen candidates and metric
definitions; they have no simultaneous/multiple-comparison correction.
Degenerate intervals for identical or all-zero outcomes do not prove zero
uncertainty for arbitrary future worlds or modified systems. Grep and SQLite
share the same selection/composition logic, so their identical scores are
correlated behavior, not independent corroboration.

## Archived evaluation studies

Command, using a new `IVIK_HOME`:

```bash
python3 ivik.py run-multiseed --fresh-worlds 20 --dataset-role evaluation \
  --benchmark-version 3 --size 10 --mutations 10 --per-category 20
```

The final [study-002 report](../samples/phase-ii.1/study-002/report.json) and
[archive](../samples/phase-ii.1/study-002/) contain the frozen plan,
machine-readable report, all raw runs, provenance, validation checks and the
exact implementation snapshot. It contains **2,200 unique questions of 2,400
requested**, across 20 worlds: each has 20 direct, paraphrase, reverse,
multi-hop and unanswerable questions, and 10 unique correction questions.
All 60 candidate workers established OS isolation. All **6,600 responses**
completed with **zero execution failures**. No evaluation seeds were selected
for favorable scores, dropped, or retried, and candidate code stayed frozen.

An earlier 20-world [study-001](../samples/phase-ii.1/study-001/report.json) is
also preserved byte-for-byte. Archive review found that controller metadata
discovery still imported trusted baseline modules before starting workers.
The [review record](../samples/phase-ii.1/study-001-review.json) documents the
gap and its correction. Static metadata discovery, lazy adapter loading and
disabled worker site initialization now close that import-time boundary.
Study 002 used 20 fresh seeds and world hashes disjoint from study 001; no
retrieval or answer-selection logic changed. Both source snapshots, plans,
raw outcomes and checks remain available. The table below reports study 002.

| Metric | grep | sqlite-fts | none |
|---|---:|---:|---:|
| Evidence recall | 73.81% [73.05%, 74.58%] | 73.81% [73.05%, 74.58%] | 0% |
| Complete-path recall | 64.00% [63.06%, 64.94%] | 64.00% [63.06%, 64.94%] | 0% |
| Evidence precision | 33.24% [32.83%, 33.65%] | 33.24% [32.83%, 33.65%] | Undefined |
| Factual answer accuracy | 0% | 0% | 0% |
| Abstention accuracy | 0% | 0% | 100% |
| Answerability accuracy | 66.86% [66.32%, 67.41%] | 66.86% [66.32%, 67.41%] | 18.18% |

Bracketed values are world-bootstrap 95% intervals. All reported paired
grep-minus-SQLite differences are 0 with intervals [0, 0]. Comparisons with
`none` are also archived; its undefined precision is not replaced with zero.

Each archive includes `manifest.json` with SHA-256 hashes for every raw and
source member, `verification.json`, the command output, `plan.json` and
`report.json`. `raw-runs.tar.gz` contains full datasets, supporting facts,
per-answer results and traces; `source.tar.gz` contains the exact runnable
implementation. Study 002 also retains the evaluator registry with study 001
records, demonstrating the prior-artifact context present during execution.
To replay, unpack into new directories and use the archived seeds and settings
with `--seeds` and `--dataset-role development`. Runtime measurements can vary.

The old 75.83% Experiment 000 figure credited expected-value mentions in
retrieved passages. The new zero factual score means that the frozen baselines
do not produce atomic answers; it does not mean their retrieval found nothing.
Their zero abstention accuracy demonstrates that the new known-entity unknowns
defeat the old out-of-vocabulary shortcut. These findings were retained without
changing candidate behavior to raise scores.

## Other limits and verification

- Gold proofs cover this renderer’s explicit template language. Arbitrary
  paraphrased corpora, implicit discourse, ambiguous relations and unrestricted
  natural-language inference are outside the parser. It fails conservatively
  on unsupported forms; the canonical world itself is not externally validated.
- Unknown relations come from three fixed schema gaps. Their templates and
  category ordering remain predictable, so this is not a general adversarial
  abstention benchmark. Future held-out studies need further independent
  question designs, not tuning on this released archive.
- Exact atomic scoring deliberately rejects explanatory sentences and aliases
  outside the canonical normalization. It measures contract-compliant answers,
  not unrestricted semantic equivalence. The baselines retain a weak answer
  interface; their zero result should not be generalized to other answerers.
- Per-line evidence precision is coarse, and empty/unknown evidence denominators
  differ. Read eligible counts alongside estimates. Shared cross-category facts
  remain dependent even after within-category de-duplication; world clustering
  addresses their contribution to these intervals.
- Query latency now includes worker IPC. Historical and revised latency are
  not directly comparable; machine-dependent timing is not a validity finding.

Verification: **95 public/unit tests and six historical acceptance smoke tests
passed**. New tests cover strict scoring adversaries, each missing relationship
hop, temporal provenance, hard unknowns, kernel-boundary bypass attempts,
lifecycle abstention semantics, world-paired uncertainty, fresh-plan enforcement,
freeze changes, evaluation replay rejection, metadata-only discovery and
import-time attempts to read private files. Existing version-rejection
tests now use unsupported version 4; legacy lifecycle assertions explicitly
select measurement 1. Scratch-index assertions reflect disposable isolation.

Experiment 000 was reproduced in a temporary development home: all original
dataset hashes, 480 raw answers and correctness flags matched its archive after
the isolation/instrumentation changes. Version-2 question, answer and manifest
hashes are pinned against pre-Phase-II.1 revision `e2f8bf4`. No historical
artifact or earlier audit was rewritten.
