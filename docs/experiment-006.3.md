# Experiment 006.3: Applying acquired knowledge beyond retrieval

006.2 asked where conventional text delivery leaves measurable headroom on
*declarative* knowledge. Its answer was narrower than hoped: on the 006.2
workloads the failures it measured were **retrieval failures over explicitly
structured relationships read by a deterministic pattern reader**, and the
workload taxonomy left no place where a delivery-side neural mechanism could
be compared on equal terms. 006.3 keeps 006.2 and its results unchanged and
adds an `--application` suite in which the knowledge must be **applied**,
not just retrieved: unfamiliar rules, procedural execution, a synthetic
language, a simulated grid environment, counter-parametric constants and
induction from examples only. Every answer is computed by an independent
generator-side simulator and pre-registered before any arm runs.

This document records the design, the integrity measures, the deterministic
development and frozen results, the failure diagnosis, the cost of repeated
delivery, and the selected KBLaM-style comparison workload with a
falsifiable protocol. Weaver was **not available** on the machine where this
work was done; §8 states that plainly and gives the exact reproduction
commands.

## 1. Why 006.2 measured retrieval over structured relations

Three properties of the 006.2 design explain what it measured:

- **The knowledge was explicitly structured.** Each 006.2 workload pack
  stated its facts as single self-contained lines (a claim, a procedure
  step, an association, a revised constant). The deterministic reader only
  had to *find* the line that stated the relation and copy its value. The
  interesting computation happened in the generator, not in the reader.
- **The reader was a symbolic executor of stated forms.** Given the right
  evidence line, the 006.2 readers answered by pattern matching. The arms
  therefore differed almost entirely in *which lines they delivered*, and
  the failure attribution (acquisition, storage, retrieval, consumption,
  reasoning) concentrated on retrieval exactly because consumption was, by
  construction, a lookup.
- **The taxonomy had no application-only workload.** A question whose answer
  requires executing an unseen procedure, executing a synthetic-language
  rule, simulating turns, or inducing a rule from examples has no stated
  form to copy. 006.2 contained no such workload, so its baseline could not
  say whether *application* — as opposed to retrieval — is where text
  delivery breaks, and so could not name a workload where a delivery-side
  neural interface (KBLaM-style) would even be meaningful.

006.3 fixes all three: the same eight conventional arms run, but the
questions demand application, and the readers are either a deterministic
symbolic executor of the *stated rules* (which still cannot induce) or
Weaver through a verified loopback endpoint.

## 2. Workload design and independent evaluation

Each world (generated from its seed alone) has six workloads, six questions
each (36 per world), in this order:

| Workload | What the question demands | What a pack states |
| --- | --- | --- |
| rule-application | apply an unfamiliar arithmetic rule | one rule line (`maps an input to N times the input plus M`) |
| procedural-execution | follow a goto-style procedure to its end | start label, edge labels, gain values |
| synthetic-language | inflect a word in an invented language | one plural-suffix rule |
| simulation | compute a grid position after k turns | start position and per-turn move |
| counter-parametric | report a revised constant against a real-world prior | one almanac line with the revised value |
| induction | state the rule behind input/output examples | **only examples, never the rule** |

Each workload has two knowledge packs per world (separate documents with
mutually confusable names and vocabulary), each queried by three questions —
so every gold line is asked three times (the repeated-delivery factor of
§6). The counter-parametric pack's value contradicts a recorded real-world
prior (the gravity constant), and its records carry the `prior_answer`.

**Independent evaluation.** Expected answers are computed by the
generator-side simulator when the world is built — never by either reader —
and are pre-registered: `questions.json` (without answers) and
`answer-key.json` are both written to the run directory *before any arm
runs*, and `report.json` binds both by SHA-256. Readers receive only the
question text and the delivered evidence lines; they never see expected
answers, gold labels or workload names. The deterministic reader reproduces
every independently computed answer of the rule-stated workloads and, by
design, cannot answer induction (it has no executor for a rule that is
never stated); a local-LLM reader is held to the same information diet.

## 3. Integrity measures

- **Verified model identity** (`--reader local`): before any run state is
  written, `IVIK_LOCAL_LLM_URL` must be set to a loopback endpoint
  (`http://127.0.0.1`, `localhost` or `[::1]`, reusing
  `ivik.llm.http_provider.loopback`) that answers, else the run fails with
  `error: local reader unavailable`. `GET <origin>/v1/models` must name the
  served model: `IVIK_LOCAL_LLM_MODEL` if set and listed, else the single
  listed id; anything else fails with `error: local model identity
  unverified`. If `IVIK_LOCAL_LLM_SHA256` is set, `GET <origin>/props` must
  name a `model_path` whose file's SHA-256 equals it, else the same
  refusal. Mid-run, a reply whose `model` differs from the served model
  fails with `error: local model identity changed`, a reply without integer
  `usage.prompt_tokens`/`usage.completion_tokens` with `error: local reader
  token usage missing`, and any HTTP error, timeout or malformed reply with
  `error: local reader call failed`. No failure ever leaves a
  `report.json`.
- **Matched evidence budgets**: none 0 words; bm25, dense-hash, hybrid,
  iterative and pack ≤ 256; full-context ≤ 4096; gold-evidence exactly the
  gold lines, uncapped (−1). The budgets are frozen into the digest-addressed
  config, and every record carries its `evidence_words` so the budget can be
  audited after the fact.
- **Token accounting**: with `--reader local` every question of every arm —
  the none arm included, with empty evidence — is exactly one greedy POST
  (temperature 0, seed 0, max_tokens 256) whose server-reported usage is
  recorded per record (`prompt_tokens`, `completion_tokens`) and summed in
  the COST line. Identical requests within a run are answered from an exact
  request/reply cache under the run directory, keyed by the full request
  (served model, model-file digest and decoding settings included); cached
  replies keep their usage. With the deterministic reader the COST line
  reads `prompt_tokens=- completion_tokens=-`.
- **Pre-registered answer keys and append-only runs**: run ids `ap-NNNN`
  are never reused or overwritten; `config.json` is written first (mode,
  seeds, reader, input digest, code fingerprint, model identity),
  `questions.json` and `answer-key.json` before any arm runs, `report.json`
  last. Frozen runs are digest-addressed: `freeze-retrieval --application`
  writes `applied/configs/<sha256>.json` whose name is its own hash, and a
  run refuses a config whose `code_fingerprint` differs from the current
  code (`error: frozen application inputs changed`).
- **World-cluster bootstrap**: `report.json` carries 95% percentile
  bootstrap intervals (2000 replicates, seed 20261208) per arm per workload,
  bracketing the exact rate.

## 4. Deterministic development and frozen results

Weaver was unavailable on the executing machine (see
`samples/experiment-006.3/environment.json`), so the recorded result runs
used the deterministic reader. Two runs are archived:

**Development pilot** (seeds 3 and 7, 2 worlds, 72 questions;
`report-dev-pilot.json`, `stdout-dev-pilot.txt`):

- none: correct 0, all 72 failures retrieval, `evidence_words=0`.
- bm25, dense-hash, hybrid, iterative, full-context, gold-evidence:
  **1.000 on all five rule-stated workloads** (rule-application,
  procedural-execution, synthetic-language, simulation,
  counter-parametric) and 0.000 on induction, whose 12 failures are all
  attributed to **generalization** — the evidence was delivered, the reader
  simply has no executor for a rule that is never stated.
- pack: 1.000 on the five workloads with 3 failures attributed to retrieval
  (the whole-document delivery pushed a gold line out of the 256-word
  budget) and 9 to generalization.

**Frozen held-out run** (config digest
`1d8518bb609c4e39d1b14974cecc131e8b56a8992823db4221cb4f7d3f69b813`, 5
entropy-seeded worlds, 180 questions, held-out question templates;
`report-frozen-run.json`, `stdout-frozen-run.txt`): identical pattern —
1.000 on the five rule-stated workloads for every retrieving arm, pack with
3 retrieval failures, induction 0.000 with every failure attributed to
generalization. The frozen result is therefore the development result: the
suite's deterministic behaviour does not depend on the question templates
seen during development.

**Local-reader mechanism check** (`report-local-mock.json`,
`stdout-local-mock.txt`, produced by `mock_weaver.py`): Weaver was not
available, so `--reader local` was exercised end to end against an
in-process loopback mock serving `/v1/models` (id `weaver-test`), `/props`
and a fixed chat reply (`42`, usage 100/2). The run verified: loopback
preflight, single-id identity resolution, greedy request bodies (model
`weaver-test`, temperature 0), the per-run reply cache, and token
accounting (`config.json` `model_identity.served_model = weaver-test`;
every COST line `prompt_tokens=3600 completion_tokens=72` for one 36-question
world, none arm included). This is a mechanism verification, **not** a model
result: the mock's answers are fixed text chosen to test the plumbing.

## 5. Diagnosis: retrieval, consumption, generalization

The DIAGNOSIS lines split each workload by the two gaps against
gold-evidence: `retrieval_gap = gold − best` (did the best conventional arm
fail to deliver what gold delivered?) and `consumption_gap = 1 − gold` (did
*perfect* delivery still fail?). A workload is consumption-limited when
`consumption_gap ≥ 0.100`, else retrieval-limited when
`retrieval_gap ≥ 0.100`, else solved.

- The five rule-stated workloads are **solved**: every retrieving arm
  delivers the gold line often enough that `retrieval_gap = 0.000`, and
  gold-evidence itself answers 1.000, so `consumption_gap = 0.000`. The
  deterministic executor consumes stated rules perfectly; the only arm that
  loses anything is pack, and only by budget accidents (3 retrieval
  failures in each recorded run).
- Induction is **consumption-limited** by construction: gold-evidence
  delivers exactly the example lines and still scores 0.000
  (`consumption_gap = 1.000`), because the rule was never written down for
  any reader to consume. Every induction failure in every arm is attributed
  to generalization, the stage reserved for exactly this.
- The CANDIDATE line names **induction** (`CANDIDATE induction
  class=consumption-limited`): it is the consumption-limited workload with
  the largest consumption gap, i.e. the workload where no amount of better
  retrieval helps and only a different *consumption* mechanism can score.

## 6. The cost of repeated delivery

`repeat_factor` is total gold-line words over the words of the distinct gold
lines a workload queries: in every recorded run every workload reads
**repeat_factor = 3.000** — each gold line is delivered three times per
world, once per question, because text delivery has no memory. `pack_words`
(the mean gold-line words per question) is 13 (rule-application), 38
(procedural-execution), 14 (synthetic-language), 21 (simulation), 9
(counter-parametric) and 21 (induction). With a local LLM, each of those
re-deliveries is a full prefill: the mock check's COST lines (3600 prompt
tokens per arm per world, none arm included) show the accounting the real
endpoint would carry. A delivery-side neural interface that stores a pack
once and reads it per question pays the prefill at least three times less
for the same knowledge — the quantitative reason a KBLaM-style comparison is
worth pre-registering on the workload §5 names.

## 7. Selected comparison workload and falsifiable protocol

**Selected workload: induction** (the tool's CANDIDATE). Secondary
observation: the five solved workloads at repeat_factor 3.000 bound the
*cost* side of any neural interface, even though their accuracy side is
already saturated at 1.000.

Protocol (pre-registered in the same machinery, falsifiable as stated):

1. **Claim.** A KBLaM-style associative-memory arm — pack lines ingested
   once into a trainable memory read through a learned gate — scores
   ≥ 0.100 above gold-evidence on the induction workload when both are
   given matched evidence (the example lines, uncapped), measured over
   ≥ 5 entropy-seeded frozen worlds.
2. **Measurement.** `run-retrieval --application --config <frozen
   induction-comparison digest> --fresh-worlds 5` with the neural arm added
   to `arms`; the existing gold-evidence arm is the text-delivery control;
   expected answers stay generator-computed and pre-registered; the
   world-cluster bootstrap intervals in `report.json` decide.
3. **Falsification.** If the neural arm's induction rate does not exceed
   0.100 over gold-evidence's 0.000 with non-overlapping 95% world-cluster
   intervals, the claim is falsified and the delivery-side neural hypothesis
   gains no support from this suite — the same fail-closed standard the 006
   audit set. A neural arm that *abstains* on induction is counted as
   incorrect (consumption stage), never excused.
4. **Identity and cost.** The neural arm runs behind the same verified
   identity (`IVIK_LOCAL_LLM_MODEL`, optional `IVIK_LOCAL_LLM_SHA256`) and
   the same per-question token accounting, so its repeated-delivery cost is
   directly comparable to §6's numbers.

No neural arm is run or assumed to win here; this section fixes what would
count as evidence.

## 8. Weaver availability and reproduction

**Weaver was not available on the executing machine** (`IVIK_LOCAL_LLM_URL`
unset; no loopback endpoint answering; see
`samples/experiment-006.3/environment.json`). No Weaver result is claimed
for either suite. The local reader fails closed with `error: local reader
unavailable` before any run state exists, which the archived unit tests
(`tests/unit/test_application_local_reader.py`) verify against a loopback
mock.

Exact reproduction commands (from the repository root, Python 3 standard
library only):

```bash
# Deterministic application runs (no endpoint needed).
python3 ivik.py freeze-retrieval --application
IVIK_HOME=$HOME python3 ivik.py run-retrieval --application --seeds 3,7
IVIK_HOME=$HOME python3 ivik.py run-retrieval --application \
  --config 1d8518bb609c4e39d1b14974cecc131e8b56a8992823db4221cb4f7d3f69b813 \
  --fresh-worlds 5

# Weaver application run (requires the local serving stack).
export IVIK_LOCAL_LLM_URL=http://127.0.0.1:PORT/v1/chat/completions
export IVIK_LOCAL_LLM_MODEL=weaver            # optional: pins the served id
export IVIK_LOCAL_LLM_SHA256=<digest>         # optional: pins the model file
IVIK_HOME=$HOME python3 ivik.py run-retrieval --application --seeds 3,7 \
  --reader local
IVIK_HOME=$HOME python3 ivik.py freeze-retrieval --application --reader local
IVIK_HOME=$HOME python3 ivik.py run-retrieval --application \
  --config 8e98a239fbf4a8e97508f21a98e74c36543e857a3335cda8caa0d21a1cdaeb6a \
  --fresh-worlds 5

# Weaver run of the unchanged 006.2 --workloads suite.
python3 ivik.py freeze-retrieval --workloads --reader local
IVIK_HOME=$HOME python3 ivik.py run-retrieval --workloads --seeds 3,7 \
  --reader local

# Mechanism check without any model (fixed reply '42', usage 100/2).
python3 samples/experiment-006.3/mock_weaver.py --port 0
IVIK_HOME=$HOME IVIK_LOCAL_LLM_URL=<printed URL> \
  python3 ivik.py run-retrieval --application --seeds 3 --reader local
```

Note: the frozen digests above were produced by the code fingerprint of
this revision; `code_fingerprint` covers the sources under `ivik/application`
(including the new `local_reader.py`), so a changed implementation yields a
different digest and a frozen run then refuses with `error: frozen
application inputs changed` — by design.