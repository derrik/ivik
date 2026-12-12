# Experiment 006.4: Neural knowledge compilation on a frozen model

006.3 named induction as the only consumption-limited workload, but its
suite used invariant rules, repeated identical questions and one pack per
question, and no neural interface actually ran. 006.4 keeps 006 through
006.3 unchanged and adds `--compiled`: a six-workload suite that tests
whether knowledge **compiled into reusable neural representations that take
part directly in a frozen model's intermediate-layer attention** beats text
delivery of the same knowledge. Conventional storage stays authoritative;
compiled artifacts are disposable, keyed by the source hash, reused,
invalidated and released on revision.

This document records the review that motivated 006.4, the design, the
integrity measures, the offline results actually obtained, the finding
categories the protocol is built to produce, and the status of the Weaver
run. **Weaver was not available on the machine where this work was done**;
§8 states that plainly, labels the mock run infrastructure-only and gives
the exact reproduction commands.

## 1. Review of 006 through 006.3

- **006 (neural memory comparison).** Isolated memory arms on a frozen
  Qwen2.5-0.5B showed that delivery-side mechanisms can be measured at
  all, but the comparison pooled retrieval-shaped questions with
  application-shaped ones, so a "win" could not be attributed to the
  mechanism rather than to the workload.
- **006 continuation.** A bounded proof of concept on the same pinned
  checkpoint (revision `060db6499f32faf8b98477b0a26969ef7d8b9987`) showed
  logit-level interventions answering held-out probes while composition
  still failed through erroneous records — evidence that *representation*
  and *composition* are different problems, and that query-time code must
  never see expected answers.
- **006.2 (beyond-facts workloads).** Located 006.2's failures as retrieval
  failures over explicitly structured relations read by a deterministic
  pattern reader; the taxonomy had no application-only workload.
- **006.3 (application suite).** Fixed that, but its suite still used
  invariant per-world rules, repeated the same question three times per
  gold line, delivered one pack per question, and never ran a neural
  interface (Weaver was unavailable). Its KBLaM-style comparison remained
  a protocol on paper.

006.4 fixes the three remaining gaps: rules and parameters now vary per
world *and* per pack, every question is distinct and delivered several
independent packs including confusable distractors, composition spans two
packs, knowledge is revised and contradicted mid-run, and the neural
interface runs for real behind a verified loopback worker.

## 2. KBLaM and KV-reuse research background

Two families of "knowledge in the weights at inference time" motivate the
two compiled arms:

- **KBLaM-style associative memory.** A document is encoded once into
  knowledge key/value states; at inference the query attends to those
  states through a rectangular (fully visible, non-causal) attention block
  appended at selected — here intermediate only — layers. No prompt text
  carries the knowledge, and no gradient step ever touches the backbone.
  The `neural` arm implements exactly this, training-free, on the pinned
  frozen checkpoint.
- **Exact prefix/KV caching.** The cheaper conventional alternative: the
  document's exact KV cache is computed once and reused across questions,
  so repeated delivery costs no re-processing but still conditions the
  model on the literal text. The `prefix-cache` arm implements this and is
  the fair "conventional caching" baseline for the neural arm.

Both arms are compared against `text` (the same documents as prompt
context), `none` (no knowledge) and a `symbolic` control that executes
stated rules and induces from examples over the store.

## 3. Design

`run-retrieval --compiled` generates seeded worlds; each world has 15
packs (documents), one revision, and 36 questions — 6 per workload in this
order: rule-application, procedural-execution, composition, revision,
conflict, induction. Per world:

- **Generalization.** Rule families and parameters derive from the seed, so
  they vary per world and per pack; question inputs are unseen in the
  packs; question texts never repeat within a world; each question is
  delivered several independent packs including confusable distractors
  (twin rules with shifted constants); composition needs two packs;
  revision and conflict questions carry the superseded value as
  `stale_answer` and distractor questions a `sibling_answer`.
- **Authoritative storage.** Before any arm runs, each world's documents
  are written to `$IVIK_HOME/compiled/<run>/store/<seed>/<document>`; all
  arms (symbolic included) read knowledge only from that store.
  Mid-run, revised documents are rewritten in the store; then the revised
  questions run; then the world's artifacts are released.
- **Arms.** `none` gets nothing; `text` gets the delivered documents'
  current store texts as prompt context; `prefix-cache` and `neural` get
  one compiled artifact per delivery document (compiled on first use, key
  = method + document + SHA-256 of the current store bytes, reused across
  questions); `symbolic` executes stated rules and fits induction from
  examples.
- **Backend.** `offline` runs none+symbolic with no model. `weaver` runs
  all five arms on one frozen model behind the verified loopback neural
  worker (`IVIK_NEURAL_URL`, optionally pinned with `IVIK_NEURAL_SHA256`).

## 4. Integrity measures

- **Pre-registration.** `questions.json` and `answer-key.json` are written
  before any arm runs; `report.json` binds both by SHA-256 and carries
  per-question records, failure stages and world-cluster bootstrap
  intervals (2000 replicates, seed 20261208).
- **Fail-closed worker.** Unset, non-loopback or unreachable
  `IVIK_NEURAL_URL` → `error: neural worker unavailable`; an identity that
  is not the pinned interface/methods or mismatches `IVIK_NEURAL_SHA256` →
  `error: neural worker identity unverified`; a reply naming another model
  → `error: neural worker identity changed`; HTTP error, timeout or a
  missing/mistyped field → `error: neural worker call failed`. Every
  failure exits 2 with empty stdout and **no `report.json`**.
- **Disposable artifacts.** Compiled artifacts are keyed by the source
  hash: compiled once per document version, reused, invalidated and
  released on revision, released at world end. The store — never an
  artifact — is authoritative, so a stale artifact cannot answer a revised
  question.
- **Reproducibility.** Runs are reproducible from their seeds and never
  overwrite earlier runs; `freeze-retrieval --compiled` freezes a
  digest-addressed config (with a code fingerprint) and frozen runs draw
  fresh worlds from system entropy with held-out question templates.
- **Paired comparison.** `COMPARE` reports the paired world-cluster
  bootstrap of the neural-minus-base delta plus prompt-token and
  (latency+compile) ratios; `VERDICT` answers capability (low > 0 on both
  lines) and efficiency (low > −0.050 and latency ratio < 1.000 on both
  lines).

## 5. Offline results (actually executed)

Development run, `run-retrieval --compiled --seeds 3,7,11` (3 worlds, 108
questions, no model):

```
ARM none      ... overall=0.000   FAILURES none correct=0 abstained=108 ...
ARM symbolic  ... overall=1.000   FAILURES symbolic correct=108 abstained=0 ...
```

The offline backend therefore establishes the floor (`none` abstains
everywhere) and the ceiling (the symbolic executor of stated rules and
example-induced hidden rules answers every question, including the
revised and conflicting ones, from the current store). It also exercises
the full reporting pipeline — records, failure stages, intervals,
hashes — without a model. The neural-versus-text comparison is only
meaningful on the weaver backend, which requires the worker.

## 6. Finding categories the protocol produces

The report separates, per arm:

- **Accuracy** — per-workload rates and overall, with 95% world-cluster
  bootstrap intervals.
- **Composition** — the composition workload needs two packs per question;
  a mechanism that handles single-pack recall but not two-pack chains shows
  up here first.
- **Generalization** — unseen inputs, per-world/per-pack parameters and
  distinct question texts prevent memorized-form answers.
- **Cost** — `COST` lines: compiles, invalidations, compile milliseconds,
  prompt/completion tokens and latency per arm.
- **Memory** — `peak_artifact_bytes`: the maximum summed size of an arm's
  live artifacts during the run.
- **Interference** — confusable twin packs deliver a distractor value;
  wrong answers equal to a sibling's value are attributed `interference`.
- **Invalidation** — the revision workload rewrites one document
  mid-run; stale answers are attributed `stale`, and the artifact lifecycle
  (invalidate on revision, release at world end, source-hash keying) is
  checked by the report's artifact entries.

## 7. Weaver status

> **Update 2026-12-09: executed.** The text below is the original status
> and is kept unchanged. The worker it describes (protocol v1) had never
> run against the model. On audit, it could not have produced a valid
> result. It was replaced by protocol v2, which ran on Weaver: see §9.


Weaver was **not available** on the executing machine, so no real-model
run is recorded. The protocol implementation was verified end to end
against a loopback mock worker (see §8): identity verification and
pinning, request bodies (greedy, per-arm method, context only for `text`,
artifacts only for the compiled arms), the artifact lifecycle (exactly one
compile per document version, one release per artifact, no use before
compile or after release), token/latency accounting, the COMPARE/VERDICT
lines and every fail-closed message. Those mock numbers are
**infrastructure-only** and are not model results.

## 8. Reproduction

```bash
# Offline development run (no worker, no model):
IVIK_HOME=./.ivik_home python3 ivik.py run-retrieval --compiled --seeds 3,7,11

# Freeze / evaluate the frozen protocol:
IVIK_HOME=./.ivik_home python3 ivik.py freeze-retrieval --compiled --backend weaver
IVIK_HOME=./.ivik_home python3 ivik.py run-retrieval --compiled --config DIGEST --fresh-worlds 5

# Weaver run (on the machine with the pinned frozen checkpoint):
python3 samples/experiment-006.4/weaver_worker.py --port 8090 \
    --model-dir "$IVIK_MODEL_DIR/weaver" &
IVIK_NEURAL_URL=http://127.0.0.1:8090 \
IVIK_NEURAL_SHA256=<checkpoint SHA-256> \
IVIK_HOME=./.ivik_home python3 ivik.py run-retrieval --compiled --seeds 3,7,11 --backend weaver

# Mechanism check without any model (infrastructure-only):
python3 samples/experiment-006.4/mock_worker.py --port 8090 &
IVIK_NEURAL_URL=http://127.0.0.1:8090 \
IVIK_HOME=./.ivik_home python3 ivik.py run-retrieval --compiled --seeds 3 --backend weaver
```

The mock run's stdout (fixed reply `42`, usage 100/2/10 ms, artifacts of
1000 bytes at 5 ms) is reproduced by
[tests/unit/test_compiled_worker.py](../tests/unit/test_compiled_worker.py)
and reads, for one world (packs=15, revisions=1):

```
COST prefix-cache compiles=16 invalidated=1 compile_ms=80.000 peak_artifact_bytes=15000 prompt_tokens=3600 completion_tokens=72 latency_ms=360.000
COST neural      compiles=16 invalidated=1 compile_ms=80.000 peak_artifact_bytes=15000 prompt_tokens=3600 completion_tokens=72 latency_ms=360.000
COMPARE neural text delta=0.000 low=0.000 high=0.000 prompt_tokens_ratio=1.000 latency_ratio=1.222
COMPARE neural prefix-cache delta=0.000 low=0.000 high=0.000 prompt_tokens_ratio=1.000 latency_ratio=1.000
VERDICT capability=no efficiency=no
```

With the mock answering the neural arm from the run's own answer key
(`--oracle`, latency 1 ms) the verdict flips to
`VERDICT capability=yes efficiency=yes`, confirming the verdict logic.
Both are mechanism checks, not model results.

## 9. Real-model execution on Weaver (2026-12-09)

The full record is in
[samples/experiment-006.4/](../samples/experiment-006.4/):
- the audit and corrections: [AUDIT.md](../samples/experiment-006.4/AUDIT.md);
- the plan, committed before the held-out run:
  [PREREGISTRATION.md](../samples/experiment-006.4/PREREGISTRATION.md);
- the results, limitations and a proposed follow-up:
  [RESULTS.md](../samples/experiment-006.4/RESULTS.md);
- the archived runs: `runs/`.

**Audit.** The accepted worker had ten defects:
- crashes in generation and in the injection einsum;
- a separate softmax blended by a constant;
- documents injected one per layer;
- overlapping RoPE positions;
- a "prefix cache" that captured 8 layers, and with current transformers
  none at all;
- no parameter audit.

The suite also scored whole replies, and had every model arm at floor.

Protocol v2 corrects all of these. Its correctness was verified against
exact controls:
- the prefix cache is bit-identical to text;
- single-document all-layer injection is bit-identical to the prefix
  cache;
- re-rotated keys match jointly encoded keys to 1.5e-5.

**Held-out result** (frozen config `e99718b8…`, 10 fresh worlds, 360
questions, pinned Qwen2.5-0.5B, CPU):

| Arm | none | text | prefix-cache | neural (8-15) | symbolic |
|---|---|---|---|---|---|
| overall | 0.000 | 0.342 | 0.342 | **0.006** | 1.000 |

- Neural − text is −0.336 [−0.367, −0.308]; `VERDICT capability=no
  efficiency=no`.
- The prefix cache agreed with text 360/360.
- The backbone parameter digest was unchanged.

**Diagnosis.**
- The same knowledge states that match text at all 24 layers (gold-only
  0.461 vs 0.400) do nothing at layers 8-15 (0.006; cloze recall 1/70).
- This is an architectural failure of *training-free* intermediate-layer
  injection, not an implementation failure.
- Modular per-document encoding adds a separate cost under confusable
  distractors (−0.169).
- The exact prefix cache is the efficient conventional baseline: same
  answers, and a first token up to 41× faster than text at 4096 knowledge
  tokens.

RESULTS.md proposes one bounded learned-adapter follow-up, about 66k
parameters on a frozen backbone. It is not run and requires approval.


## 10. Follow-up 006.5: a learned interface (2026-12-09)

The bounded follow-up proposed in §9 was run with the user's approval.
See `samples/experiment-006.5/`, in particular `PREREGISTRATION.md`
(committed before any held-out world was drawn) and `RESULTS.md`.

**What was trained.** A 65,544-parameter adapter at layers 8-15, with
the backbone frozen and digest-audited. At each layer it has:
- rank-16 key and value maps;
- a knowledge logit bias.

It was trained by distilling text delivery on training seeds with
development templates.

**How it was evaluated.**
- On the unchanged frozen protocol `e99718b8…`, with 10 fresh held-out
  worlds.
- With a counterfactual-edit control: every gold rule's constants are
  changed, and the arm must follow the edited documents.

| Arm | Accuracy | Counterfactual follow |
|---|---|---|
| text | 0.342 | 0.558 |
| untrained adapter (= 006.4 neural) | 0.014 | 0.000 |
| **adapted 8-15** | **0.289** | **0.438** |
| adapted, all 24 layers | 0.339 | 0.542 |

- **Non-inferiority to text is inconclusive.** The difference is −0.053
  [−0.083, −0.025] against a −0.05 margin.
- **Edit-following fails.** The difference is −0.121 [−0.158, −0.087].
- **The adapter adds +0.275 [+0.244, +0.311] over the untrained
  adapter.** It never answers the unedited value.
- **Validity checks hold.** The two independent execution paths agree on
  360/360 answers, and the backbone is unchanged.

**What this establishes.**
- 006.4's training-free failure at layers 8-15 is not fundamental.
- A measurable cost of layer restriction remains at this scale,
  concentrated in single-rule application.
- Most of that cost is arithmetic procedure errors with correctly read
  constants.


## 11. Follow-up 006.6: learned modular delivery at 4B (2026-12-10/11)

See `samples/experiment-006.6/`, in particular:
- `SELECTION.md`, the backbone screen;
- `PREREGISTRATION.md`, committed before the held-out evaluation ran,
  with deviation 1 appended;
- `RESULTS.md`.

**Backbone.** Qwen3-4B-Instruct-2507 (bf16, GPU), selected by an
empirical text-delivery screen. Text delivery scores 0.969 held-out.

**What was tested.** Each document is compiled on its own by a learned
compiler: rank-16 LoRA active only during encoding, 11.8M parameters.
The compiled documents are re-rotated and concatenated at query time,
and read by the unmodified backbone. The comparison arms were text,
exact prefix caching, untrained modular assembly and a symbolic answer
key. The test used 8 held-out worlds with unseen names and templates.

| Criterion (vs text) | 6 docs (training width) | 24 docs (corrected run) |
|---|---|---|
| accuracy | +0.008 [−0.015, +0.029], non-inferior | −0.035 [−0.081, +0.002], inconclusive |
| edit-following | −0.013 [−0.035, +0.008], non-inferior | −0.056 [−0.094, −0.023], inconclusive |

**Other results.**
- **Training effect:** +0.698 over untrained modular assembly.
- **Efficiency against prefix caching, each criterion passing:**
  - 0.074× stored bytes;
  - 0.357× compile time;
  - equal TTFT.
- **On a no-repeat stream:** 63× less storage and 3.4× less total time
  to first tokens. The preregistered efficiency verdict is not claimed,
  because composition at 24 documents is not established.
- **Eight-slot compression** failed: 0.396 at 6 documents.

**Deviation.** A cached shared header carried LoRA deltas in some
processes. It was found by the independent replay, fixed, and the
affected 24-document condition was rerun. That rerun is disclosed and
not blind.

## 12. Follow-up 006.7: composable knowledge compilation (2026-12-11/12)

See `samples/experiment-006.7/`, in particular:
- `PREREGISTRATION.md`, committed before any held-out world, trace or
  cost model was evaluated;
- `RESULTS.md`;
- `DEVLOG.md`, which records the failed dev validation of the
  simulator and its revision.

**Reliability.** Held-out worlds 1009-1020. The compiler is C2, trained
with a clean header on 120 train worlds at widths 6/12/24.

| Criterion (C2 vs text) | 6 docs | 24 docs | 48 docs |
|---|---|---|---|
| accuracy | +0.001 [−0.015, +0.018], non-inferior | −0.019 [−0.039, +0.003], non-inferior | −0.075 [−0.107, −0.041], inconclusive |
| edit-following | +0.001 [−0.008, +0.011], non-inferior | −0.013 [−0.025, −0.001], non-inferior | −0.075 [−0.103, −0.043], inconclusive |

Clean-header wide training explains the width gain over the 006.6
compiler: +0.083 at 24 documents and +0.172 at 48. No stale answers
occurred at any width.

**Efficiency.**
- **Setup.** Fresh IVIK traces (10 worlds, two retrievers) and a cost
  model measured on Weaver, validated against real GPU runs within
  13.2%. Bounded GPU and host caches.
- **Controls:** text, exact prefix caching, radix partial-prefix
  reuse, sorted radix, and a popularity oracle.
- **Result.** Modular ≤ 0.8× the best control in 4/12 primary
  scenarios at 4 GB, and 8/12 with a 32 GB host tier. p95 latency was
  better in 1/12. All fail.
- **Where it wins and loses.** It wins in single-world sessions at
  24 and 48 documents, and on shared-library (Zipf) streams. It loses
  at 6 documents, and in interleaved multi-world streams, where
  per-document KV (147 KB/token) thrashes bounded caches and each miss
  costs one compile per document.

**Decision** by the preregistered rule: **integration not justified.**
