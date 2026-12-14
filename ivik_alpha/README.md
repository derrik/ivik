# IVIK Alpha

A small, persistent, CPU-only knowledge service on Weaver: the first
usable form of IVIK memory. It is a research demonstrator, not a
production system and not a general assistant. The caller (Lisa, the
CLI, a script) supplies memories that are already extracted; IVIK Alpha
stores them, forgets them on request, and answers queries with assessed
evidence and, optionally, a local reader's answer that is independently
verified.

Status: **step 1 of 4**.

| Step | Scope | State |
|---|---|---|
| 0 | CPU feasibility spike (006.7 C2 compiler + Qwen3-4B on CPU) | done: see `docs/STEP0-SPIKE.md` |
| 1 | store, lifecycle, API, CLI, systemd unit, evidence + text modes, epistemic layer, tests | done |
| 2 | neural backend (006.7 C2 compiled memories), compare mode, compile worker | — |
| 3 | OpenTelemetry metrics, traces, logs into the existing collector | — |
| 4 | demo, fictional research probes, performance report | — |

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
     query.py      modes: evidence (default) | text; verification
     reader.py     Qwen3-4B-Instruct-2507, bf16, CPU, frozen; 006.7 layout
```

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
    "transformers==5.25.1" safetensors pytest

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

Configuration: `~/.config/ivik-alpha/config.json`, overridden by
`IVIK_ALPHA_<KEY>` environment variables. Keys: `host` (loopback only),
`port` (8097), `data_dir`, `token_file`, `model_dir`, `threads` (4),
`max_memories_per_query` (6), `max_new_tokens` (96),
`request_timeout_s` (120), `max_waiting_queries` (4), `load_reader`.

Resources: the unit caps memory at 16 GiB with `CPUWeight=50` and
`Nice=5`. The reader uses `threads` CPU threads, and generation is
serialised (one at a time; at most `max_waiting_queries` wait, the rest
get 503 `busy`). No GPU: CUDA is hidden and the venv's torch is the CPU
build. The weights are memory-mapped, so systemd's `MemoryCurrent` may
not count them (page cache charged elsewhere); watch RSS in `status`.
Measured on Weaver: about 8.5 GiB resident with the reader loaded,
about 0.45 GiB without.

Data: `~/.local/share/ivik-alpha/data/store.db` (SQLite). Back it up with
`sqlite3 .backup` or `ivik-alpha export`.

## Tests

```sh
cd ~/Code/ivik
CUDA_VISIBLE_DEVICES= ~/.local/share/ivik-alpha/venv/bin/python -m pytest ivik_alpha/tests -q
```

The suite runs without the model (it starts real service processes with
the reader disabled).

## Limitations (step 1)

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
* **The neural backend, telemetry, demo and probes are not built yet**
  (steps 2–4).
