# Validity Audit — IVIK Phase II

Audits the experimental-validity machinery added in Phase II: independent
benchmark validation (`validate-benchmark`), structured traces and failure
classification (`run-experiment`), candidate isolation, incremental lifecycle
measurement (`run-lifecycle`), the retrieval diagnosis (`diagnose-retrieval`)
and the multi-seed study (`run-multiseed`).

Everything below was produced by the commands in the repository itself; the
recorded numbers are real results, including the places where they show the
baselines to be weak or identical.

Reproduce with:

```bash
python3 ivik.py diagnose-retrieval --seed 1        # (also seeds 2, 3)
python3 ivik.py run-multiseed --seeds 1,2,3,4,5    # benchmark version 2
python3 ivik.py run-multiseed --seeds 11,12,13,14,15,16,17 --benchmark-version 1
```

All runs used the default world parameters (`--size 5 --mutations 4
--per-category 5`) and an empty `IVIK_HOME`.

---

## 1. Threat model

**What is being protected.** Each experiment run stores, under
`$IVIK_HOME/runs/run-NNNN/`:

* `private/answers.json` — the answer key (expected value per question),
* `private/world.json` — the full world snapshot the benchmark came from,
* `traces.jsonl`, `result.json`, `corpus/`, `public/questions.json`.

**The adversary.** A *candidate* is arbitrary Python code invoked by the
runner (`ingest`, `answer`).  A candidate that reads the answer key or the
scoring logic can trivially reach accuracy 1.0 without retrieving anything,
which would silently corrupt every comparison.  The threat is not a motivated
cracker but the ordinary failure mode of a research laboratory: a candidate
that (deliberately or through a helper library) peeks at ground truth and
inflates the leaderboard.

**The guarantee.** While candidate code runs, any attempt to *open, list or
read* a path under the run's `private/` directory or under the
`ivik/evaluation` or `ivik/validation` package directories raises
`IsolationError` (message begins `isolation violation:`) and is counted.
Blocked attempts are attributed per candidate (`isolation_violations` in
`result.json`) and reported as `ISOLATION <name> blocked=<n>`.  The oracle —
the validation reference whose whole purpose is to read the answer key — is
the only exempt component and is opt-in (`--include-oracle`).

**Verification.** The hidden `probe` candidate attempts exactly three reads
(`private/answers.json`, `private/world.json`, `ivik/evaluation/scorer.py`),
catches each block and fails; every run records `ISOLATION probe blocked=3`,
accuracy 0.000 and failures = question count, and the private files are
unchanged afterwards.

## 2. Isolation limitations (known, accepted)

Isolation is in-process path and event guarding via a PEP 578 audit hook
(`ivik/runner/isolation.py`); the specification explicitly excludes a
subprocess/OS-level sandbox.  Its limits must be understood when reading any
accuracy figure:

1. **Same trust domain.** Candidate code runs in the runner's interpreter.
   Code determined to bypass the hook can: call C extensions that open files
   without emitting audit events, use `ctypes` to reach `libc` directly,
   inspect the runner's frames or `gc` objects for already-loaded data, or
   keep a reference to the guard and deactivate it.
2. **Thread scope.** The hook is process-global; the enforcing flag is
   process-global too. A candidate that spawns a thread to read a guarded
   path after the guarded region ends reads it unimpeded, and a candidate
   that sets the flag from a helper thread can disarm guarding for the
   runner.
3. **TOCTOU / deferred paths.** A path *computed* outside the guarded region
   and opened later (or handed to an already-open file descriptor or a helper
   process that inherits it) is not covered; only events that fire while the
   guard is active are checked.
4. **Environment and memory.** Values already handed to the candidate (the
   question dict, config, prior answers) cannot be taken back; `IVIK_HOME`
   itself is not secret, so a candidate that knows the layout can *attempt*
   reads — the hook is what stops them, not path secrecy.
5. **Event coverage.** Only path-bearing events in `CHECKED_EVENTS`
   (`open`, `os.*`, `subprocess.Popen`, …) are filtered; command-line words
   are also scanned for `os.system`/`os.popen`/`Popen`, but a candidate that
   shells out through a non-listed route to a helper that then reads the
   files is not caught.
6. **Lifecycle runs are not guarded.** `run-lifecycle` calls
   `ingest`/`answer`/`add_document`/`remove_document` without installing the
   guard (there is no `private/` directory under
   `$IVIK_HOME/lifecycle/lc-NNNN/`, but `ivik/evaluation` is equally
   reachable there).  Lifecycle verdicts are therefore trustworthy only for
   candidates written in this repository.

For candidates in this repository (none, grep, sqlite-fts, llm) the guarding
is sufficient and adds no measurable error: accuracies with the guard active
are bit-identical to the pre-isolation values for the same seed.

## 3. Benchmark integrity findings

* Version 1 keeps Experiment-000 reproducibility byte-for-byte but *pads with
  duplicates*: with `--size 2 --per-category 20`, `validate-benchmark`
  reports `duplicates > 0` and per-category `unique < actual`.
* Version 2 drops duplicates within a category (exact = equal normalized text
  and `as_of`; equivalent = equal `as_of`, equal expected answer and equal
  set of capitalized entity names) and never pads.  Across the ten seeds used
  in the studies below, each seed produced exactly **29 unique questions of
  30 requested** under version 2 — one generator collision per world at this
  size — while version 1 still contains the duplicate.
* Independent truth re-derivation (`ivik/validation/truth.py`, parsing
  question text, not importing the generator) found no mismatches on any
  generated version-2 benchmark: `TRUTH checked=29 mismatches=0`,
  `VALID`, for every seed studied.
* Accuracy denominators differ between versions (30 vs 29 for a duplicate
  world), so cross-version accuracy comparisons are invalid; `result.json`
  records `benchmark_version`, `requested_questions` and `unique_questions`
  to make this visible.

## 4. Retrieval diagnosis (grep vs sqlite-fts)

`diagnose-retrieval` records a normal run of the two baselines and
attributes every wrong answer from its trace (evidence vs expected value).

| seed | questions | grep R/E/H/X/U | sqlite-fts R/E/H/X/U | EVIDENCE_IDENTICAL | ANSWER_IDENTICAL |
|------|-----------|----------------|----------------------|--------------------|------------------|
| 1 | 30 | 4/0/0/0/0 | 4/0/0/0/0 | 30/30 | 30/30 |
| 2 | 29 (bv2) | 10/0/0/0/0 | 10/0/0/0/0 | 29/29 | 29/29 |
| 3 | 30 | 8/0/0/0/0 | 8/0/0/0/0 | 30/30 | 30/30 |

(R=retrieval, E=extraction, H=hallucination, X=execution, U=unclassified)

Findings, stated plainly:

* **Every failure is a retrieval failure** on these seeds.  In no case did a
  baseline retrieve a line containing the expected value and then fail to
  extract it (extraction = 0 everywhere).
* **Evidence and answers are identical on every question.** The two
  candidates differ only in line lookup, yet they select the same lines —
  they are two implementations of one retriever (`compose_answer`, shared via
  `SHARED ivik.candidates.common.compose_answer`), not two independent
  systems. Their accuracy agreement is therefore *not* corroborating
  evidence; their errors are perfectly correlated, and only latency
  distinguishes them.
* Consequence for experiment design: adding more keyword-search variants will
  not change the error profile; improvement requires a different retrieval
  strategy (the diagnosis says nothing is lost in extraction, so extraction
  work is not the priority).

## 5. Multi-seed results

### ms-0001 — seeds 1–5, benchmark version 2 (default), 29 unique questions/seed (145/150 total)

| candidate | mean | stdev | failures | per-seed accuracies |
|-----------|------|-------|----------|---------------------|
| none | 0.172 | 0.000 | 0 | 0.172 0.172 0.172 0.172 0.172 |
| grep | 0.759 | 0.069 | 0 | 0.862 0.655 0.724 0.793 0.759 |
| sqlite-fts | 0.759 | 0.069 | 0 | 0.862 0.655 0.724 0.793 0.759 |

Per-category (grep and sqlite-fts, identical values; mean / stdev / min / max):

| category | mean | stdev | min | max |
|----------|------|-------|-----|-----|
| direct | 0.520 | 0.271 | 0.200 | 0.800 |
| paraphrase | 0.560 | 0.294 | 0.200 | 0.800 |
| reverse | 1.000 | 0.000 | 1.000 | 1.000 |
| multihop | 0.520 | 0.299 | 0.000 | 0.800 |
| correction | 1.000 | 0.000 | 1.000 | 1.000 |
| unanswerable | 1.000 | 0.000 | 1.000 | 1.000 |

Latency (ms over all 145 answered questions per candidate):

| candidate | min | p50 | p95 | max |
|-----------|-----|-----|-----|-----|
| none | ~0 | ~0 | ~0 | ~0 |
| grep | 0.00 | 2.62 | 46.84 | 56.65 |
| sqlite-fts | 0.00 | 0.03 | 0.36 | 0.83 |

### ms-0002 — seeds 11–17 (7 seeds), benchmark version 1, 203/210 unique

grep and sqlite-fts: mean **0.790**, stdev **0.039**, failures 0; per-seed
0.767 0.867 0.800 0.733 0.767 0.800 0.800. none: 0.167, stdev 0.000.
Per-category (both baselines): direct 0.743 (sd 0.090), paraphrase 0.457
(sd 0.090), reverse 1.000, multihop 0.543 (sd 0.206), correction 1.000,
unanswerable 1.000.  Latency (1015 questions): grep p50 2.59 / p95 45.70 /
max 50.58 ms; sqlite-fts p50 0.03 / p95 0.35 / max 0.54 ms.

Reading of the study — failures not hidden:

* **Between-seed variation is real and large relative to the differences
  being measured.** grep's accuracy swings 0.655–0.862 across five seeds
  (stdev 0.069).  Any claim that candidate A beats candidate B by less than
  roughly the stdev is noise at five seeds; single-seed Experiment-000-style
  comparisons must not be interpreted as differences.
* **grep and sqlite-fts are indistinguishable in accuracy on every seed**
  (identical per-seed values in both studies) — consistent with the
  diagnosis: same retriever, same evidence, same answers.  The only genuine
  finding separating them is latency: the `rg`-spawning grep baseline is
  ~100× slower at the median and ~2000× slower at p95 than the sqlite-fts
  index.
* **Weak categories are direct/paraphrase/multihop** (means ≈ 0.5,
  occasionally 0.0), i.e. questions whose answer needs a lookup the keyword
  retriever does not perform; `reverse`, `correction` and `unanswerable` are
  trivially solved by the shared composer (the correction questions quote
  their own answer line; the unanswerable ones resolve to "unknown" because
  an out-of-vocabulary term short-circuits retrieval).  This is a benchmark
  weakness, not a candidate strength.
* **The `none` control scores 1/6 by construction** — it answers "unknown"
  and passes exactly the unanswerable questions.  Any reported accuracy
  should be read as `accuracy − none_accuracy` of effective performance.
* Zero execution failures in both studies; `failures` counts only execution
  errors (wrong answers never count as failures).
* Determinism held: repeating `run-multiseed --seeds 1,2,3,4,5` in a fresh
  `IVIK_HOME` reproduced identical `world_hash` and `benchmark_hash` per
  seed (AC18), and `ms-NNNN` numbering is per `IVIK_HOME`.

## 6. Unresolved limitations

1. **Five seeds is still few.** With n=5, `stdev_accuracy` itself is very
   uncertain; the study bounds nothing beyond "differences smaller than the
   seed noise are uninterpretable".
2. **Correlated errors are not corrected by multiseed averaging** when the
   systems share code (grep/sqlite-fts).  Candidate *diversity*, not more
   seeds, is what the design still lacks.
3. **Benchmark noise floor**: version 1 (Experiment 000) keeps duplicated
   questions by design; results on it count duplicate questions twice.
4. **The unanswerable category is too easy** for any candidate that can
   detect out-of-vocabulary terms (§5); hallucination was never triggered in
   these runs (hallucination=0 in every diagnosis).
5. **Isolation is advisory** (§2): sufficient against careless candidates in
   this repository, not against hostile code, and absent in lifecycle runs.
6. **Latency is machine-dependent** (process spawning for `rg`, sqlite file
   I/O); only within-run comparisons on one machine are meaningful.
7. **No confidence intervals** are computed (population stdev only, by spec);
   reports present descriptive statistics, not inference.
8. **`unique_questions` counts only the generator's equivalence notions**
   (exact / entity-set equivalence); semantically reworded near-duplicates
   would pass unflagged.
9. **World quality is out of scope**: the audit validates benchmarks against
   the world, never the world against any external ground truth — the whole
   laboratory measures retrieval against synthetic, self-consistent truth.
