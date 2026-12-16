# IVIK Alpha

A small, persistent, CPU-only knowledge service on Weaver: the first
usable form of IVIK memory. It is a research demonstrator, not a
production system and not a general assistant. The caller (Lisa, the
CLI, a script) supplies memories that are already extracted; IVIK Alpha
stores them, forgets them on request, and answers queries with assessed
evidence and, optionally, a local reader's answer that is independently
verified.

Status: **all four steps done** (alpha complete). Results: `docs/RESEARCH.md`,
`docs/PERFORMANCE.md`; limitations and next steps: `docs/NEXT.md`.

| Step | Scope | State |
|---|---|---|
| 0 | CPU feasibility spike (006.7 C2 compiler + Qwen3-4B on CPU) | done: see `docs/STEP0-SPIKE.md` |
| 1 | store, lifecycle, API, CLI, systemd unit, evidence + text modes, epistemic layer, tests | done |
| 2 | neural backend (006.7 C2 compiled memories), compare mode, compile worker | done |
| 3 | OpenTelemetry metrics, traces, logs into the existing collector | done: see `docs/TELEMETRY.md` |
| 4 | demo, fictional research probes, performance report | done: see `docs/RESEARCH.md`, `docs/PERFORMANCE.md`, `docs/NEXT.md` |
| Alpha.1 | verification v2.2, in-flight deletion, A→B→A recency, `evidence.summary`, labelled `assist` mode, reader ablations, preregistered fresh held-out suite | done: see `research/probes-alpha1/RESULTS.md` |

## Architecture

```
 caller (CLI / Lisa)  --HTTP, loopback, bearer token-->  service.py
                                                          |
     store.py   SQLite (WAL, synchronous=FULL): the only authority
       memories, revisions, provenance, content-free tombstones,
       ingest log (idempotency), compile queue (durable; used in step 2)
                                                          |
     retrieval.py  BM25 + key expansion (every memory sharing a
                   subject/attribute with a hit comes along)
     epistemic.py  deterministic contract from Experiment 007:
                   visibility, modality, supersession, conflict, premise
     query.py      modes: evidence (default) | text | neural | compare;
                   verification of every reader answer
     reader.py     Qwen3-4B-Instruct-2507, bf16, CPU, frozen; 006.7 layout
     neural.py     006.7 C2 compiler (joint.pt) bound to the same model:
                   per-memory KV artifacts (RAM LRU + disk, 1 GiB),
                   background compile worker draining the durable queue
```

### Neural delivery

Each memory version is compiled once, alone, after the shared header, by
the 006.7 C2 compiler (`interfaces.load`, rank-16 LoRA on q/k/v/o,
enabled only while compiling). At query time the selected memories' KV
is re-rotated to its bundle offsets and concatenated (006.7
`Engine.assemble_at`), and the unmodified reader generates from it. Only
the question is prefilled. The code is imported from
`samples/experiment-006.7`, not copied. Its file digests, the compiler
digest and the backbone digest are checked at load and reported in every
neural result. **Deviation:** the header is the alpha memory-reader
prompt, not 006.7's integer-answer prompt (see `docs/STEP0-SPIKE.md`).

Artifacts are disposable. The key covers memory id, version, rendered
text, header and compiler, so a stale artifact cannot match. Revising or
deleting a memory removes its artifacts from RAM and disk. A memory
deleted while it is being compiled leaves nothing behind. Start-up
sweeps artifacts that are not current, and `doctor` checks that none
remain. The compile queue lives in SQLite: an interrupted job returns to
`pending` on restart, failures are retried 3 times, and queries compile
any missing artifact inline.

Background compilation yields to queries (it waits while any query
wants the model, and pauses between jobs). This is cooperative
scheduling inside one process. The OS-level priority is the unit's
`Nice=5`/`CPUWeight=50` for the whole service.

* **Knowledge lives in SQLite.** Readers and (in step 2) compiled
  artifacts are disposable views, keyed by memory version and store
  generation, and are rebuilt from the store.
* **Two time axes.** `as_of` is knowledge time (what had been observed
  by then). `at` is world time (what held then). "Where did Marlo live in
  2024?" asked today uses everything known now, judged at 2024.
* **Epistemic status comes from the contract, never from the model.**
  The reader's answer is reported next to the contract's assessment, and
  verification lists disagreements. The answer is never replaced.
* **Failures are failures.** A backend that cannot answer returns HTTP
  503. It is never reported as an answer or as "unknown".

## Forgetting

Deletion is a hard delete. The memory, its revisions, provenance and
compile jobs go in one transaction, and derived caches are notified. A
*tombstone* records only salted hashes (of the normalised text, the
structured key and the source references), the time and the reason.
Then:

| Later submission | Outcome |
|---|---|
| a replay (same idempotency key) or anything from a deleted source (`source.ref`) | `suppressed: source_deleted` |
| automatic, matching the deleted claim, observed before the deletion (e.g. a dream pass over old transcripts) | `suppressed: observed_before_deletion` |
| matching the deleted claim, observed after the deletion (the user says it again) | `added`, a new memory marked "restates a memory forgotten on DATE" |
| automatic, about a subject/attribute whose tombstone has `block_future` | `suppressed: blocked` until `lift-block` |
| explicit (the user asked directly) | never blocked |

## Install

```sh
# 1. CPU-only environment (about 1 GB; does not touch any other venv)
uv venv --python 3.12 ~/.local/share/ivik-alpha/venv
VIRTUAL_ENV=~/.local/share/ivik-alpha/venv uv pip install \
    --index-url https://download.pytorch.org/whl/cpu "torch==2.14.1+cpu"
VIRTUAL_ENV=~/.local/share/ivik-alpha/venv uv pip install \
    "transformers==5.25.1" safetensors pytest \
    "opentelemetry-sdk==1.46.1" "opentelemetry-exporter-otlp-proto-http==1.46.1"

# 2. The model (already present on Weaver from Experiment 006.6)
ls ~/.local/share/ivik/exp0066/models/qwen3-4b-instruct-2507

# 3. Unit file + launcher (~/.local/bin/ivik-alpha); starts nothing
PYTHONPATH=~/Code/ivik ~/.local/share/ivik-alpha/venv/bin/python \
    -m ivik_alpha.cli install

# 4. Start (idempotent); --wait-ready waits for the reader (~20 s)
ivik-alpha start --wait-ready
ivik-alpha doctor
# optional: start at login/boot
systemctl --user enable ivik-alpha
```

## Operate

```sh
ivik-alpha status                      # add --json to any command
ivik-alpha add "Marlo prefers smoked lapsang." --kind preference \
    --subject Marlo --attribute "favourite tea" --value "smoked lapsang"
ivik-alpha query --subject Marlo --attribute "favourite tea"   # evidence
ivik-alpha query "What tea does Marlo like?" --mode text       # + reader
ivik-alpha list --subject Marlo
ivik-alpha inspect m_0123456789ab
ivik-alpha delete m_0123456789ab [--block-future]
ivik-alpha export --out knowledge.jsonl
ivik-alpha stop
```

### Demo

```sh
ivik-alpha demo                 # ~3 min; --skip-neural, --keep, --json
```

The demo starts a separate instance: its own store in
`~/.local/share/ivik-alpha/demo` (wiped first, removed afterwards unless
`--keep`), port 8098, and telemetry
instance `demo`. It walks through evidence mode, the two time axes,
conflict, hedge, false premise and missing knowledge, text answers with
verification, a matched text/neural comparison, and forgetting
(suppressed replays, restatement as a new memory, `block_future`).
Then it stops. Your store is never touched. A recorded run is in
`docs/demo-transcript.txt`. It needs about 8 GiB of
extra RAM while running.

### Research (local, opt-in)

```sh
PY=~/.local/share/ivik-alpha/venv/bin/python
$PY -m ivik_alpha.research.probes generate --seeds 7401 --out suite.json
$PY -m ivik_alpha.research.probes run --suite suite.json \
    --out results.jsonl --data-dir /tmp/probes   # ~30 s per item
$PY -m ivik_alpha.research.analyze results.jsonl
$PY -m ivik_alpha.research.perf --out perf.json --data-dir /tmp/perf
```

Research runs use their own stores and their own reader process, and
export no telemetry. Results are in `docs/RESEARCH.md` and
`docs/PERFORMANCE.md`.

Configuration: `~/.config/ivik-alpha/config.json`, overridden by
`IVIK_ALPHA_<KEY>` environment variables. Keys: `host` (loopback only),
`port` (8097), `data_dir`, `token_file`, `model_dir`, `threads` (4),
`max_memories_per_query` (6), `max_new_tokens` (96),
`request_timeout_s` (120), `max_waiting_queries` (4), `load_reader`,
`load_neural`, `c2_path` (`~/.local/share/ivik/exp0067/joint.pt`),
`artifact_cache_mib` (1024), `compile_pause_s` (0.05), `otel_enabled`
(true), `otel_endpoint` (`http://localhost:4318`),
`otel_metric_interval_s` (15), `otel_instance` (`weaver`).

Resources: the unit caps memory at 16 GiB with `CPUWeight=50` and
`Nice=5`. The reader uses `threads` CPU threads, and generation is
serialised (one at a time; at most `max_waiting_queries` wait, the rest
get 503 `busy`). No GPU: CUDA is hidden and the venv's torch is the CPU
build. The weights are memory-mapped, so systemd's `MemoryCurrent` may
not count them (page cache charged elsewhere); watch RSS in `status`.
Measured on Weaver: about 8.1–8.4 GiB resident with the reader loaded,
8.7 GiB after 27 compiled memories and 9 compare queries (step-2 smoke),
about 0.45 GiB without the reader.

Data: `~/.local/share/ivik-alpha/data/store.db` (SQLite) and
`data/artifacts/` (compiled KV, about 140 KiB per token, rebuildable). Back it up with
`sqlite3 .backup` or `ivik-alpha export`.

## Tests

```sh
cd ~/Code/ivik
CUDA_VISIBLE_DEVICES= ~/.local/share/ivik-alpha/venv/bin/python -m pytest ivik_alpha/tests -q
```

The suite runs without the model: it starts real service processes with
the reader disabled, and uses a stand-in compiler for the artifact
lifecycle. `IVIK_ALPHA_SLOW=1` adds an integration test with the real
reader and C2 compiler (about 20 s).

## Limitations

The full list, with measured evidence and recommendations, is in
`docs/NEXT.md`. In short:

* **The contract judges only structured memories.** A memory without
  subject and attribute is returned as unstructured evidence; its status
  is not assessed.
* **Retrieval is lexical.** A question that shares no words with a
  memory will not find it. A structured query (`--subject/--attribute`)
  does not depend on wording.
* **Verification is string-based.** It detects a superseded, denied,
  hedged or conflicting *value* appearing in the answer, and citations
  of undelivered or invisible memories. It cannot judge paraphrases or
  answers about unstructured memories (`not_applicable`).
* **Abstention detection is a phrase list.**
* **Experiment 007's guarantees were measured on synthetic worlds** with
  a closed question grammar. Here the caller supplies the structure; how
  well real extraction fills it is untested.
* **Neural answers are clearly worse than text.** On 110 held-out
  fictional probes: 53.6% vs 85.5% correct (−31.8 points, 95% CI
  [−41.8, −21.8]). C2 mostly loses epistemic status (conflict 0/10,
  hedged 2/10). It does beat an uncompiled control (+16.4 points). Its
  advantage is time to first token: about 0.2 s vs 0.7–2.5 s for text
  with 1–6 memories at 4 threads. See `docs/RESEARCH.md`.
* **Verification has four measured gaps.** Values are matched across
  subjects, and a key with no memories is not checked. Hedged
  restatements count as assertions, and abstention is read from the
  first sentence. See `docs/RESEARCH.md`.
* **Compare mode is one matched pair per question:** a demonstration,
  not a measurement.
* **Deletion during a query (Alpha.1).** If a memory a reader was given
  is deleted while the query runs, generation stops and the answer is
  withheld (`verification.outcome = invalidated_by_deletion`, with an
  `invalidated` block). The evidence is read again without the memory.
  One window is left: a deletion that lands after that final check but
  before the response is written.
* **Telemetry has no dashboard yet** (by decision). Data goes to
  Prometheus, Jaeger and Loki through the existing collector.
