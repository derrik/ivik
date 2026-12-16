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
| `memory.query` | `POST /v1/query` | default mode `evidence`: no generation; the caller reasons over assessed evidence and `evidence.summary` |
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
| `assist` | `none` | reader modes only. `assessment` gives the reader the contract's assessment, with values, plus terse rules. The answer is labelled (see below). Rejected in evidence mode |
| `limit` | 6 | memories delivered to a reader (capped by config) |

Result:

* `status` (above), `evidence.as_of`, `evidence.at`;
* `evidence.assessments[]`: per structured key, `status`, `value`,
  `candidates` (conflicts), `premise`, and `roles`: memory ids as
  `established`, `superseded`, `conflicting`, `weak`, `denied`, `expired`,
  `not_yet_valid`, `not_yet_observed`, `open_questions`. Retrieval pulls
  every memory that shares a key with a hit, so competing and superseding
  statements are always present;
* `evidence.summary` (Alpha.1): the contract's assessment as a
  structured summary.
  - **Deterministic.** No reader is involved. It is returned in every
    mode, and it is the intended answer source in evidence mode.
  - **Fields.** `status`, `as_of`, `at`, `queried_key_without_records`,
    `note`, and `keys[]`.
  - **Each entry in `keys[]`.** `subject`, `attribute`, `queried`,
    `status` and `says`. `answer` is the value only for `known` or
    `inferred`, and null for conflicting, uncertain and unknown keys.
    `candidates[]` gives each value with its `role`, `memory` id and
    provenance: `observed_at`, `last_observed_at`, `valid_from`,
    `valid_to`, `basis`, `modality`. Optional: `conflicting_values`,
    `assumption`, `premise`.
  - **`text`.** A one-string rendering of the same entries.
  - **Use it instead of a reader** when all you need is the contract's
    answer in words. Rewording it with the local reader adds latency,
    not knowledge;
* **Assisted reader answers (`assist: "assessment"`).**
  - **What the reader gets.** The summary's text and terse rules, in
    the live part of its prompt.
  - **Labelling.** The response carries `assist`
    (`{"mode", "note"}`). Each reader record carries `assist` and
    `assist_note`.
  - **What it shows.** Such an answer rewords the contract's assessment
    and is **not** evidence that the reader, or neural memory, read the
    memories. On the Alpha.1 held-out suite, the c2 backend under assist
    was not distinguished from the untrained control. Use plain `text`
    and `neural` modes for that question;
* `evidence.unstructured[]`: retrieved memories without a key;
* `evidence.memories`: the retrieved memories by id;
* `text` and `neural` add `reader` (`delivery`, `answer`, `cited`,
  `abstained`, `delivered`, `withheld`, `ttft_s`, `total_s`,
  `new_tokens`, `tok_per_s`, `prompt_tokens`, `timed_out`, `truncated`)
  and `verification` (`outcome`: `pass`, `fail`, `disagrees`,
  `not_applicable`, `not_checked`; `version`; `checks[]`). Verification
  reports. It never replaces the reader's answer. See *Verification*
  below;
* `evidence.query` echoes the structured key and premise the query asked
  about (`subject`, `attribute`, `presumed`). Added in Alpha.1;
* `evidence.memories[id].last_observed_at`: the latest time the statement
  was made, up to `as_of`. A statement made again (merged into the
  existing memory) counts as the later statement when competing values
  are ordered by recency: A, then B, then A again means A. Visibility
  still uses the first observation (`observed_at`). Dated memories
  (`valid_from`) are ordered by their dates. The reader sees the
  restatement too: "(recorded 2026-02-01, restated 2026-05-01)".
  Added in Alpha.1;
* **Deletion during a query.**
  - **Answer withheld.** If a memory delivered to a reader is deleted
    while the query runs, generation is cancelled. The reader record
    keeps its timing but has `answer: null`, `raw: null` and
    `answer_withheld: "memory_deleted_during_query"`.
  - **Outcome.** Verification is
    `{"outcome": "invalidated_by_deletion"}`. The response carries
    `invalidated` (`reason`, `deleted` ids, `note`).
  - **Evidence.** `evidence` and `status` are read again after the
    deletion. A memory deleted while evidence-only results are being
    read is also handled by reading again.
  - **HTTP status.** Still 200. The withheld answer is an explicit
    outcome, not an error.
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

### Verification (v2.2, Alpha.1)

`version` is `2.2`.
- **New in 2.2: strict conflict recognition.** If an answer states two
  or more conflicting values without naming the conflict (for example
  "has two boats: the Tern and the Gannet"), it fails
  `conflict_acknowledged`. On the 330 archived answers, this changes 5
  outcomes, all of them such text answers.
- **Earlier, in 2.1:** the same checks as v2, but answers are read
  better in these ways:
- **Set-aside records.** A value named only as a set-aside record
  ("supersedes the earlier record stating X") or inside a quoted
  record is not treated as asserted.
- **Abstention wording.** Passive abstentions count ("No records
  indicate …", "… is not recorded").
- **Values bind to the nearest person.** A value binds to the nearest
  person named before it ("P's sister is Q, who works as V" binds V to
  Q), so a misbound value fails `values_bound_to_subject`.

On the 330 archived step-4 answers, v2.1's outcomes are identical to
v2's. On the fresh Alpha.1 held-out suite (432 hand-labelled answers),
it flagged 107 of 123 non-correct answers and 3 of 309 correct ones.
Most misses are on **unkeyed** questions (no `subject`/`attribute`).
Supply the structured key when you have it
(`research/probes-alpha1/RESULTS.md`).

Each entry in `checks[]` has `check`, `ok`, and sometimes `severity`.
The severity decides the outcome:

| Severity | Effect on `outcome` |
|---|---|
| (none) | a failed check makes the outcome `fail` |
| `disagreement` | `disagrees`, unless another check fails |
| `note` | none. Recorded for observability only |

| Check | Fails when |
|---|---|
| `citations_delivered` | the answer cites a memory it was not given |
| `answer_cites_source` | a non-abstaining answer cites nothing |
| `citations_visible` | it cites a memory not yet observed at `as_of` |
| `conflict_not_resolved_silently` | a conflicting key is answered with one candidate, in the body or in the conclusion, without saying it is disputed |
| `conflict_acknowledged` | (v2.2) the answer states two or more conflicting values, but never names the conflict |
| `uses_only_established_values` | the conclusion asserts a superseded, denied, expired or (unhedged) weak value, or the answer uses one without the established value. `where: conclusion` marks the first case |
| `hedged_values_reported_as_uncertain` | never fails. Records that a weak value was restated with a hedge |
| `states_established_value` | *disagreement*: a queried known key is answered without its value |
| `addresses_queried_key` | *disagreement*: a queried uncertain or conflicting key is answered without mentioning it |
| `abstention_consistent` | *disagreement*: the answer abstains although the key is known |
| `rejects_false_premise` | the answer accepts a premise the contract found false |
| `does_not_affirm_false_premise` | the answer states the presumed value as fact, even while abstaining |
| `link_consistent` | for a link (P's sister is Q), the answer names another subject in Q's place |
| `no_evidence_for_queried_key` | a queried key has no visible memories, and the answer does not abstain |
| `values_bound_to_subject` | the answer gives a value from one subject's memories as a fact about another |
| `cites_queried_evidence` | *note*: the answer is about a queried known key but cites none of its memories |

Clients should treat an unknown check name, or an unknown `outcome`,
as "not verified".

**How sentences are read.** A value counts only in sentences about its
key's subject. A sentence is about the subjects it names (the full name,
a name token unique to one subject, or *you / your* for `user`);
otherwise it is about the subjects of the sentence before. Abstention
and the conclusion are read from the conclusion, not the first
sentence:

1. an `Answer:` line;
2. a plain final statement;
3. the latest sentence with a conclusion marker (*therefore*, *so*,
   *the answer is*, *as of DATE,* …);
4. an opening "I do not know …";
5. the first sentence.

A value that is negated where it appears ("…is overridden", "not X",
"previously X") does not count as asserted.

### `GET /v1/export` · `ivik-alpha export [--out FILE]`
`{"records": [...]}`: memories with revisions and provenance, then
content-free tombstones. The CLI writes JSON lines.
