# Experiment 006.2: Beyond Facts — workload baselines and the compiled-neural-interface hypothesis

006.2 asks a narrower question than Experiment 006: on which kinds of
declarative knowledge does conventional text delivery (retrieve-then-read)
leave measurable headroom, so that a neural-interface experiment would be
worth running? It adds a bounded, local, deterministic workload suite
(procedural knowledge, conceptual generalization, implicit associations,
counter-parametric belief revision, contextual disambiguation, reasoning among
many distractors, plus declarative facts as the control), runs six
conventional arms over it, attributes every incorrect answer to exactly one
failure stage, and ranks the workloads where the best conventional arm still
leaves at least 0.100 headroom. Conventional storage stays authoritative; no
neural arm is assumed to win, and this document proposes — it does not run —
the neural experiments it ranks.

## 1. What 006 and earlier IVIK experiments established

- **005G.2** showed that a local LLM plus sparse/connected retrieval over an
  acquired knowledge store answers held-out narrative questions well, and it
  pinned the local serving stack (loopback OpenAI-compatible endpoint, greedy
  decoding, exact reply caches) that 006 reuses.
- **006 (original pilot and [continuation](experiment-006-continuation.md))**
  compared storage architectures over identical archived knowledge with real
  Weaver inference. The verdict, unchanged here: *neither tested mechanism
  (an associative matrix memory, or an inference-integrated logit/edit layer)
  demonstrates an advantage over the strong sparse and connected controls.*
  The matrix lost accuracy, abstention and behavioral forgetting under matched
  acquisition and cost more at the tested Chronicle scale; the edit layer
  worked on a real language model but its hidden-state gate caused substantial
  relation confusion that a sparse trigger reproduced without the misfires.
- **006 (audit)** is the standing lesson for this experiment: infrastructure
  failures must fail closed (a failed reader is a failed run, never an
  abstention), reader parity must be real, cache keys must bind model identity
  and decoding settings, and every claim in a report must be backed by an
  execution trace. 006.2 implements all four: the local reader fails closed
  with `error: local reader unavailable` before any run state exists, all six
  arms share one reader per run, the reply cache is keyed by the full request
  (model name, greedy settings, prompt), and reports carry per-question
  records with world-cluster bootstrap intervals.

The 006 result is evidence about those implementations and workloads, not a
rejection of learned memory. 006.2 is the pre-registered-style step that
decides *where* a learned-memory experiment would even be meaningful.

## 2. Neural mechanisms reviewed

Descriptions are of the published designs; none was re-implemented in this
experiment (006.2 proposes and ranks experiments, it does not run neural arms).

- **KBLaM** (knowledge-base augmented language models): context is decomposed
  into subject–relation–object triples stored in a trainable associative
  memory and read out through a learned gate fused into attention. Facts can
  be added, edited or deleted at inference without retraining. Reported
  gains concentrate on factual recall; reasoning-heavy tasks degrade.
- **TokenMem**: test-time memorization of facts as a small set of learned
  key–value "memtokens" appended to the attention context. Updates cost
  seconds per fact and avoid catastrophic forgetting; retrieval is
  similarity-based over the memtoken addresses.
- **CacheBlend**: serves multi-document RAG by fusing precomputed key–value
  caches of individual chunks at inference, selectively reactivating a small
  set of cross-attention tokens to repair boundary inconsistency. Its claim
  is latency, not accuracy; it is the natural template for *compiling* an
  already-retrieved evidence set into a cheap inference-time form.
- **MoNe** (mixture-of-neuron memory augmentation): routes each fact to a
  dedicated small group of feed-forward neurons selected by a learned router,
  activating them conditionally on the query. The design point relevant here
  is selective activation: capacity is allocated per fact rather than shared.
- **WISE** (weight-space integration of structured evidence): integrates
  retrieved evidence into the model through weight-space edits rather than
  context, targeting the same update-at-inference goal as KBLaM/TokenMem from
  the parameter side.
- **Parametric RAG**: converts each document into a low-rank adapter
  ("doc-as-LoRA") and composes adapters at inference, so retrieval happens
  through parameter composition instead of a context window.

The common thread: all six move *delivery* of knowledge into the model's
computation (memories, tokens, caches, weights). None of them replaces the
question of what is stored authoritatively, and all of them were evaluated
against retrieval baselines that 006.2 now measures on a wider workload
taxonomy.

## 3. Hypothesis: authoritative storage plus a compiled neural interface

006.2 proceeds from one hypothesis: **keep conventional, digest-frozen,
auditable symbolic storage authoritative, and treat neural mechanisms as
compiled interfaces over it** — learned addresses (TokenMem/MoNe-style),
fused inference-time caches (CacheBlend-style), or parameter-side readouts
(KBLaM/WISE/Parametric-RAG-style) — that can only be as correct as the
authoritative store and must never become a second source of truth. Under
this hypothesis a neural arm is justified exactly where conventional delivery
demonstrably fails, and §7 ranks those cases from the measured baselines.
The 006 continuation is consistent with the hypothesis: mechanisms that
duplicated storage without improving delivery lost to sparse/connected
controls.

## 4. The workload protocol

`run-retrieval --workloads` executes seven workloads of six questions each
(42 per world), in the fixed order declarative, procedural, conceptual,
implicit, counter-parametric, disambiguation, distractor, over six arms in
the fixed order none, bm25, dense-hash, connected, full-context,
gold-evidence.

- **Worlds** derive from the seed's V3 world (size 5, mutations 4) plus
  seeded workload documents; identical seeds and code give byte-identical
  corpora, questions and records.
- **Evidence budgets**: none delivers nothing; bm25, dense-hash and connected
  deliver at most 256 whitespace words; full-context delivers all permitted
  lines in document order truncated at 4096 words; gold-evidence delivers
  exactly the gold supporting lines (delivery ceiling). none is the floor.
- **Readers**: `deterministic` (in-process pattern reader) or `local`
  (Weaver: the loopback OpenAI-compatible endpoint at `IVIK_LOCAL_LLM_URL`,
  greedy decoding, exact request/reply cache under the run directory, fails
  closed with `error: local reader unavailable` when the endpoint is unset,
  not loopback, or not answering — before any report exists). All arms share
  one reader per run.
- **Attribution**: every incorrect answer gets exactly one stage — the first
  that applies among acquisition (gold absent from what the arm ingested),
  storage (acquired but not queryable), retrieval (gold not in the delivered
  evidence), consumption (gold delivered but the reader abstained), reasoning
  (gold delivered and a wrong answer given).
- **Ranking**: for each non-declarative workload, the best of bm25,
  dense-hash, connected, full-context is compared with gold-evidence;
  workloads with gap ≥ 0.100 are printed as OPPORTUNITY lines, gap
  descending.
- **Freezing**: `freeze-retrieval --workloads [--reader deterministic|local]`
  writes a canonical digest-addressed config (schema
  `ivik.beyond-facts-config/v1`, sorted keys, trailing LF, no timestamps or
  host paths) under `$IVIK_HOME/beyond-facts/configs/`; frozen runs draw
  entropy seeds in 6..2147483647, use held-out question templates and verify
  the recorded code fingerprint. The local and deterministic freezes differ
  only in `reader`, hence in digest.
- **Reports**: `report.json` carries one record per arm per question plus
  per-arm, per-workload 95 % world-cluster percentile bootstrap intervals
  (2000 replicates, seed 20261208). Runs are `bf-NNNN`, never reused or
  overwritten; `config.json` is written before any world is built and
  `report.json` last, so an incomplete run never has a report.

## 5. Baseline results

Both runs below were executed locally on the machine recorded in
[`environment.json`](../samples/experiment-006.2/environment.json):
AMD EPYC, 4 vCPU, 3.9 GiB RAM, Linux 7.0.14, Python 3.14.4. **Weaver was not
available in this environment** (`IVIK_LOCAL_LLM_URL` unset), so both runs
used the deterministic reader; the local-reader path was verified against a
loopback mock OpenAI-compatible server
(`tests/unit/test_workloads_local_reader.py`). Paid inference cost: $0.

### 5.1 Development pilot (bf-0001, seeds 3 and 7, 2 worlds, 84 questions)

| Arm | declarative | procedural | conceptual | implicit | counter-parametric | disambiguation | distractor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| bm25 | 1.000 | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 0.667 |
| dense-hash | 1.000 | 0.083 | 0.000 | 0.667 | 1.000 | 0.000 | 0.500 |
| connected | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0.750 |
| full-context | 0.500 | 0.083 | 0.083 | 0.083 | 0.250 | 0.333 | 0.167 |
| gold-evidence | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

OPPORTUNITY: procedural (best dense-hash 0.083, gap 0.917), conceptual
(full-context 0.083, gap 0.917), disambiguation (full-context 0.333, gap
0.667), distractor (connected 0.750, gap 0.250) — all dominant stage
retrieval. Full stdout:
[`stdout-dev-pilot.txt`](../samples/experiment-006.2/stdout-dev-pilot.txt);
records: [`report-dev-pilot.json`](../samples/experiment-006.2/report-dev-pilot.json).

### 5.2 Frozen run (bf-0003, digest `8290652e…`, 5 entropy-seeded held-out worlds, 210 questions)

| Arm | declarative | procedural | conceptual | implicit | counter-parametric | disambiguation | distractor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| bm25 | 0.967 | 0.000 | 0.333 | 0.000 | 1.000 | 0.000 | 0.667 |
| dense-hash | 0.733 | 0.000 | 0.300 | 0.000 | 0.800 | 0.000 | 0.367 |
| connected | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0.667 |
| full-context | 0.567 | 0.133 | 0.200 | 0.033 | 0.500 | 0.167 | 0.200 |
| gold-evidence | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

OPPORTUNITY: implicit (full-context 0.033, gap 0.967), procedural
(full-context 0.133, gap 0.867), disambiguation (full-context 0.167, gap
0.833), conceptual (bm25 0.333, gap 0.667), distractor (bm25 0.667, gap
0.333) — all dominant stage retrieval. Full stdout:
[`stdout-frozen-run.txt`](../samples/experiment-006.2/stdout-frozen-run.txt);
records: [`report-frozen-run.json`](../samples/experiment-006.2/report-frozen-run.json);
frozen configs (deterministic and local):
[`config-frozen-deterministic.json`](../samples/experiment-006.2/config-frozen-deterministic.json),
[`config-frozen-local.json`](../samples/experiment-006.2/config-frozen-local.json).

Held-out wording is harder, as intended: declarative control degrades
(bm25 0.967, connected 1.000), and the implicit workload — solved perfectly
by bm25 on development wording — collapses to 0.000–0.033 everywhere on
held-out wording.

## 6. Failure-stage analysis

In both runs, **every** incorrect answer of every non-none arm was attributed
to `retrieval`: the gold supporting lines existed in the corpus, the arm
ingested and indexed them, but they were not inside the delivered evidence
budget (256 words for the budgeted arms; full-context's 4096 words still miss
them on held-out wording). Acquisition, storage, consumption and reasoning
counts are 0 for every arm except none (whose 42/210 failures are all
retrieval by construction — it delivers nothing) and gold-evidence (all
correct). Two consequences:

1. **The binding limitation of these baselines is delivery, not reading.**
   The deterministic reader never abstained when the gold lines were
   delivered (consumption = 0) and never erred on delivered gold (reasoning
   = 0). Substituting Weaver for the reader would therefore change nothing
   measurable on these workloads — a reader-swap experiment is *not*
   justified by these baselines (see §7).
2. **Headroom is concentrated in evidence selection.** The workloads that
   qualify as OPPORTUNITY are exactly those where the answer requires
   evidence that lexical/structural ranking does not surface within budget:
   implicit associations (the linking line never ranks), procedural chains
   (each hop's value must be fetched in sequence and only the first hop's
   line is lexical), disambiguation (the wrong sense line crowds out the
   right one), conceptual inheritance (the superclass line is absent from the
   instance's neighbourhood) and distractor robustness (near-duplicate and
   superseded lines consume the budget).

Caveat: these are template worlds with a deterministic reader on one CPU
machine; the ranking is about *where* to spend a neural-interface experiment,
not a claim about open-domain systems.

## 7. Ranked falsifiable neural-interface experiments

Justification comes from the frozen run's measured limitations (§5.2, §6).
Each experiment names the baseline rate it must beat; an experiment is
falsified when a compiled neural interface fails to beat the best conventional
arm by ≥ 0.100 on ≥ 5 held-out entropy-seeded worlds under the identical
256-word budget, the identical authoritative store and the identical reader.

1. **Implicit associations — compiled associative addresses (gap 0.967).**
   Baseline: full-context 0.033, bm25/dense-hash/connected 0.000. Build
   TokenMem/MoNe-style learned key–value addresses for association lines
   (lantern→guild, vault→cipher) over the authoritative store and query them
   directly. Falsified if held-out implicit accuracy stays ≤ 0.133.
2. **Procedural chains — composed retrieval (gap 0.867).** Baseline: best
   conventional arm 0.133. Compile a chain's hops into a single compiled
   lookup or fuse per-hop caches CacheBlend-style so all hop lines survive
   the budget. Falsified if held-out procedural accuracy stays ≤ 0.233.
3. **Contextual disambiguation — sense-conditioned cache fusion (gap 0.833).**
   Baseline: full-context 0.167. Use the question's sense marker to fuse only
   the matching sense's KV/lines, excluding superseded and wrong-sense lines.
   Falsified if held-out disambiguation accuracy stays ≤ 0.267.
4. **Distractor robustness — associative overwrite gating (gap 0.333).**
   Baseline: bm25 0.667, connected 0.667 (0.750 in the pilot). KBLaM-style
   latest-statement-wins gating inside the compiled interface, so superseded
   near-duplicates cannot consume the budget. Falsified if it does not beat
   0.767 on held-out distractor accuracy *without* dropping declarative
   below the connected arm's rate.
5. **Conceptual generalization — hierarchical memory compilation (gap 0.667).**
   Baseline: bm25 0.333. Compile superclass→instance inheritance links into
   the retrieval keys so an instance question surfaces its class's coolant
   line. Falsified if held-out conceptual accuracy stays ≤ 0.433.

**Not justified:** a Weaver reader-swap arm (consumption = 0 and reasoning = 0
on both runs — delivery, not reading, is the limitation), and any storage
replacement for declarative/counter-parametric facts (gap < 0.100; symbolic
storage already attains the gold ceiling, consistent with the 006 verdict).
If future runs with a real language model show consumption or reasoning
failures, that judgment must be revisited from the new attribution counts.

## 8. Reproduction

```bash
python3 ivik.py freeze-retrieval --workloads                # digest 8290652e… (deterministic)
python3 ivik.py freeze-retrieval --workloads --reader local # digest 115c7310… (Weaver)
IVIK_HOME=$HOME python3 ivik.py run-retrieval --workloads --seeds 3,7            # development pilot
IVIK_HOME=$HOME python3 ivik.py run-retrieval --workloads --config 8290652e0a3c275dc44e236a47b3859f74aa5304ba1738bcc9dc3d4510b2bff7 --fresh-worlds 5
IVIK_HOME=$HOME IVIK_LOCAL_LLM_URL=http://127.0.0.1:PORT/v1/chat/completions \
  python3 ivik.py run-retrieval --workloads --seeds 3 --reader local             # Weaver, when available
```

Artifacts: [`samples/experiment-006.2/`](../samples/experiment-006.2/).
Earlier experiment artifacts under `samples/` and `docs/` are unchanged.