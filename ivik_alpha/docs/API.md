# IVIK Alpha HTTP API (v1)

Base URL `http://127.0.0.1:8097` (loopback only; the service refuses to
bind anything else). Every endpoint except `GET /v1/health` requires

    Authorization: Bearer <contents of ~/.config/ivik-alpha/token>

The token file is created with mode 0600 on first start. Bodies are JSON
objects of at most 1 MiB. Every response is JSON:

    {"ok": true,  "result": ...}
    {"ok": false, "error": {"code": "...", "message": "..."}}

| HTTP | `error.code` | Meaning |
|---|---|---|
| 400 | `invalid`, `bad_json` | the request is wrong; nothing changed |
| 401 | `unauthorized` | missing or wrong token |
| 404 | `not_found`, `no_route` | unknown memory, tombstone or path |
| 413 | `too_large` | body over 1 MiB |
| 503 | `reader_not_ready`, `neural_not_ready`, `busy`, `backend_failed` | **service failure**: the backend could not answer. Never an answer and never "unknown" |
| 500 | `internal` | bug; message holds only the exception type |

Each endpoint has a CLI equivalent (`ivik-alpha <command> --json` prints
the same envelope).

## Lisa contract

| Operation | Endpoint | Notes |
|---|---|---|
| `memory.add` | `POST /v1/memories` | caller supplies extracted memories; set `origin: "automatic"` for extraction/dream output, `"explicit"` when the user asked directly |
| `memory.query` | `POST /v1/query` | default mode `evidence`: no generation; the caller reasons over assessed evidence |
| `memory.delete` | `POST /v1/delete` | optional `block_future` |

A query's `status` separates the outcomes Lisa must not confuse:

| `status` | Meaning |
|---|---|
| `known` | one value is established by asserted, stated, current, visible memories |
| `inferred` | established, but only by memories marked `basis: inferred` |
| `uncertain` | only hedged/reported/disputed statements or open questions |
| `conflicting` | equally current statements disagree; `candidates` lists them |
| `false_premise` | `presumed` contradicts the established value |
| `unknown` | nothing relevant is established (*missing knowledge*) |
| `evidence` | free-text question without a structured key: evidence is returned, the contract judged nothing |

A service failure is an HTTP 503, never one of these.

## Endpoints

### `GET /v1/health` (no token)
`{"status": "up"}`. Liveness only; no content.

### `GET /v1/status` · `ivik-alpha status`
Version, pid, uptime, RSS, store counts (memories by kind and modality,
tombstones, active blocks, compile queue by state), reader state and
identity (parameter digest, config digest, threads), neural backend
state, identity, artifact cache (`artifacts`, `bytes`, `limit_bytes`,
`ram_artifacts`) and counters (`compiled`, `hit_ram`, `hit_disk`,
`evicted`, `swept`, `compile_errors`), backend readiness (`evidence`,
`text`, `neural`, `compare`), limits and counters.

Compile queue states: `pending` (waiting, including after an interrupted
run), `running`, `done` (compiled at least once; an evicted artifact is
recompiled inline when next needed), `failed` (after 3 attempts; the
error is in `inspect`).

### `GET /v1/doctor` · `ivik-alpha doctor`
`{"healthy": bool, "checks": [{"check", "ok", "detail", "level"}]}`:
loopback bind, token file permissions, store integrity and WAL mode,
model and compiler presence, reader and neural state, **no artifacts of
forgotten or outdated memories on disk**, CPU-only torch, free disk. The CLI runs the
checks locally when the service is down.

### `POST /v1/memories` · `ivik-alpha add`
One memory, or `{"memories": [...]}` (at most 100; each is its own
transaction and gets its own result).

| Field | Type | Default | |
|---|---|---|---|
| `text` | string | required | the statement as it should be read |
| `kind` | `fact` `preference` `decision` `experience` `correction` `open_question` | `fact` | |
| `subject`, `attribute`, `value` | string | — | structured key; the epistemic contract only judges memories with subject+attribute (+value) |
| `modality` | `asserted` `hedged` `reported` `disputed` `denied` | `asserted` | `denied` refutes `value` |
| `basis` | `stated` `inferred` | `stated` | |
| `valid_from`, `valid_to` | ISO date/time | — | when it holds in the world |
| `observed_at` | ISO date/time | now | when it was said/learned |
| `supersedes` | memory id | — | explicit retirement of an older memory |
| `origin` | `explicit` `automatic` | `automatic` | explicit adds are never blocked by `block_future` |
| `source` | `{system, ref, actor}` | — | `ref`, e.g. `conversation/message`, drives deletion suppression |
| `idempotency_key` | string | derived from source + content | replaying a key returns the first outcome |
| `id` | memory id | — | revise this memory (new version; old artifacts invalidated) |

Result: `{"outcome", "id", "version", "replayed"}`, where `outcome` is
`added`, `revised`, `merged` (duplicate of an active memory, recorded as
extra provenance), `suppressed` (with `reason`: `source_deleted`,
`observed_before_deletion` or `blocked`), or in batches `rejected` (with
`error`). An `added` memory that restates a forgotten one carries
`restates_forgotten: {tombstone, deleted_at, reason}`.

### `GET /v1/memories?kind=&subject=&attribute=&modality=&limit=&offset=` · `ivik-alpha list`
`{"memories": [...], "total", "limit", "offset"}`, newest first.

### `GET /v1/memories/{id}` · `ivik-alpha inspect ID`
The memory with `revisions`, `provenance`, `superseded_by`,
`restates_forgotten` and `compile` state.

### `POST /v1/delete` · `ivik-alpha delete`
`{"ids": [...]}` or `{"subject", "attribute"?}`, plus `reason`, `actor`,
`block_future`. Result `{"deleted": [...], "tombstones": [...]}`. With
`block_future` and a subject+attribute that has no memories, a block-only
tombstone is created. `DELETE /v1/memories/{id}` forgets one memory.

Forgetting removes the memory, its revisions, provenance and compile jobs
in one transaction, and notifies derived caches. The tombstone keeps no
content: only salted hashes of the normalised text, the structured key
and the source references, which is what suppression compares against.

### `POST /v1/blocks/{tombstone}/lift` · `ivik-alpha lift-block T`
Ends a `block_future`.

### `POST /v1/query` · `ivik-alpha query`

| Field | Default | |
|---|---|---|
| `question` | — | free text (lexical retrieval) |
| `subject`, `attribute` | — | structured key (selected directly); give a question or a subject |
| `presumed` | — | value the question presupposes; checked (premise) |
| `as_of` | now | knowledge time: only memories observed by then are visible |
| `at` | `as_of` | world time the question is about |
| `mode` | `evidence` | `evidence`, `text`, `neural` or `compare` |
| `verify` | `contract` | `none`, `light` (citation checks), `contract` (plus epistemic checks) |
| `limit` | 6 | memories delivered to a reader (capped by config) |

Result:

* `status` (above), `evidence.as_of`, `evidence.at`;
* `evidence.assessments[]`: per structured key, `status`, `value`,
  `candidates` (conflicts), `premise`, and `roles`: memory ids as
  `established`, `superseded`, `conflicting`, `weak`, `denied`, `expired`,
  `not_yet_valid`, `not_yet_observed`, `open_questions`. Retrieval pulls
  every memory that shares a key with a hit, so competing and superseding
  statements are always present;
* `evidence.unstructured[]`: retrieved memories without a key;
* `evidence.memories`: the retrieved memories by id;
* `text` and `neural` add `reader` (`delivery`, `answer`, `cited`,
  `abstained`, `delivered`, `withheld`, `ttft_s`, `total_s`,
  `new_tokens`, `tok_per_s`, `prompt_tokens`, `timed_out`, `truncated`)
  and `verification` (`outcome`: `pass`, `fail`, `disagrees`,
  `not_applicable`, `not_checked`; `checks[]`). Verification reports. It
  never replaces the reader's answer.
* `neural` delivers the same selected memories as KV compiled by the
  006.7 C2 compiler. `reader` adds `prepare_s` (artifact fetch, inline
  compile and assembly), `artifacts` (how many came from `ram`, `disk`
  or were `compiled` inline) and `identity` (compiler, backbone, code and
  header digests, and the header deviation from 006.7). If anything in
  the neural path fails, the query is a 503. It never falls back to text.
* `compare` runs `text` and then `neural` on the identical selection and
  question. It returns `readers.{text,neural}`,
  `verifications.{text,neural}` and `comparison` (`matched`,
  `same_values`, `same_abstention`, per-backend `verification`, `ttft_s`,
  `total_s`). One matched pair is a demonstration, not evidence that
  either backend is better.

### `GET /v1/export` · `ivik-alpha export [--out FILE]`
`{"records": [...]}`: memories with revisions and provenance, then
content-free tombstones. The CLI writes JSON lines.
