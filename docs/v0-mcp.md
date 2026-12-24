# IVIK V0 Optional MCP Adapter — Design, Operator Guide & Handoff

This document describes `python3 ivik.py mcp`: an optional, separately launched
Model Context Protocol (MCP) server over stdio that exposes IVIK V0's local
knowledge API (`serve`) to MCP-compatible clients.

Merging deploys nothing, and nothing registers the adapter with a client. On a host
where `scripts/deploy.sh` has installed IVIK, clients should start the adapter from the
deployed release, `~/.local/lib/ivik/current/ivik.py`, and not from a checkout.

## 1. Launching from a Clean Checkout

`mcp` is a client of a running `serve` process. Its only access to knowledge is
the authenticated `/v1` HTTP/JSON API on `IVIK_V0_SOCKET` using the bearer token
in `IVIK_V0_TOKEN_FILE`. It never opens `IVIK_V0_STORE`, starts `serve`, binds a
listening socket, or creates files.

1. Start the local V0 knowledge service (see [docs/v0-service.md](v0-service.md)):

   ```bash
   cd /path/to/ivik
   export IVIK_V0_STORE=/home/user/.local/share/ivik-v0
   export IVIK_V0_SOCKET=/run/user/1000/ivik-v0/ivik-v0.sock
   export IVIK_V0_TOKEN_FILE=/home/user/.local/share/ivik-v0/token
   python3 ivik.py serve
   ```

2. Launch the MCP adapter (normally spawned by an MCP client over stdin/stdout):

   ```bash
   cd /path/to/ivik
   IVIK_V0_SOCKET=/run/user/1000/ivik-v0/ivik-v0.sock \
   IVIK_V0_TOKEN_FILE=/home/user/.local/share/ivik-v0/token \
   python3 ivik.py mcp
   ```

`mcp` starts even if `serve` or the token file is not yet present; both are
looked up and checked on every tool call. After startup, stderr stays empty and
stdout carries only newline-delimited JSON-RPC 2.0 messages. On stdin EOF,
`mcp` finishes answering already-received requests and exits `0`. On `SIGTERM`,
`SIGINT`, or closed stdout, it exits `0` cleanly without a traceback.

## 2. Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `IVIK_V0_SOCKET` | `./.ivik_v0.sock` | Unix-domain socket path of the running `serve` instance (< 100 bytes). |
| `IVIK_V0_TOKEN_FILE` | `./.ivik_v0_token` | Bearer token file (`0600`, >= 32 chars). Read and permission-checked on each tool call; never created or modified by `mcp`. |
| `IVIK_MCP_ALLOW_DELETE` | *(unset)* | Set to `1` to expose `ivik_source_delete`. Allowed values: unset, empty, `0`, `1`. Any other value exits `2` at startup. |
| `IVIK_MCP_TIMEOUT` | `30` | Total seconds allowed for one native HTTP exchange (connect, send, and receive). Must be finite, `> 0` and `<= 600`. |
| `IVIK_MCP_MAX_RESPONSE` | `8388608` | Maximum native response body size in bytes accepted by `mcp` (8 MiB default). Integer in `1024..67108864`. |

`IVIK_V0_STORE` is **never** read or opened by `mcp`.

## 3. Generic Client Configuration Example

Any stdio MCP client that supports an `mcpServers` JSON block can launch the
adapter directly using absolute paths (independent of Workbench or any specific
host):

```json
{
  "mcpServers": {
    "ivik-v0": {
      "command": "/usr/bin/python3",
      "args": [
        "/abs/path/to/ivik/ivik.py",
        "mcp"
      ],
      "env": {
        "IVIK_V0_SOCKET": "/run/user/1000/ivik-v0/ivik-v0.sock",
        "IVIK_V0_TOKEN_FILE": "/home/user/.local/share/ivik-v0/token",
        "IVIK_MCP_TIMEOUT": "30",
        "IVIK_MCP_MAX_RESPONSE": "8388608"
      }
    }
  }
}
```

To opt in to `ivik_source_delete`, add `"IVIK_MCP_ALLOW_DELETE": "1"` to `env`.
Keep deletion disabled unless the client enforces explicit confirmation.

## 4. Tool Table

All tools use `additionalProperties: false` and omit `outputSchema`. Omitted
optional arguments are omitted from the native request so native defaults and
limits apply. Successful tool calls return:

```json
{
  "content": [{"type": "text", "text": "<native JSON body>"}],
  "structuredContent": {"...": "..."},
  "isError": false
}
```

`ivik_health` also returns `isError: false` for a native `503` whose body has
`"status": "unready"`. Unassessed, unknown, and conflict assessment outcomes are
normal successes (`isError: false`).

| Tool | Arguments (`?` = optional) | Native Request | Annotations (`openWorldHint: false` for all) | Default |
|---|---|---|---|---|
| `ivik_health` | `{}` | `GET /v1/health/ready` | `readOnlyHint: true` | Enabled |
| `ivik_source_list` | `{}` | `GET /v1/sources` | `readOnlyHint: true` | Enabled |
| `ivik_source_get` | `id`, `revision?: int`, `as_of?` | `GET /v1/sources/{id}` | `readOnlyHint: true` | Enabled |
| `ivik_evidence_search` | `query`, `limit?: int`, `budget?: int`, `as_of?`, `source?` | `POST /v1/evidence` | `readOnlyHint: true` | Enabled |
| `ivik_assess` | `bundle: object`, `subject`, `relation`, `as_of?` | `POST /v1/assess` | `readOnlyHint: true` | Enabled |
| `ivik_source_put` | `id`, `text`, `expected_revision: int >= 0`, `kind?`, `author?`, `observed?`, `effective?` | `PUT /v1/sources/{id}` | `readOnlyHint: false`, `destructiveHint: false`, `idempotentHint: true` | Enabled |
| `ivik_source_delete` | `id`, `observed?` | `DELETE /v1/sources/{id}` | `readOnlyHint: false`, `destructiveHint: true`, `idempotentHint: true` | **Opt-in** (`IVIK_MCP_ALLOW_DELETE=1`) |

Unmarked argument types are strings. Descriptions steer callers to use
`ivik_evidence_search` (which returns unassessed evidence spans and whose misses
do not establish absence) whenever complete coverage cannot be justified for
`ivik_assess`.

> **Conditional idempotency of `ivik_source_put`:** Every `ivik_source_put`
> call requires an explicit nonnegative integer `expected_revision` (`0` for
> creation, or the current latest revision of an existing source); omitting it
> or passing an invalid value is rejected by the adapter as
> `invalid_request` / `not_applied` before contacting `serve`. Because the
> native service compares `expected_revision` under its store lock, repeating
> an applied call with identical arguments has no further effect: it stores
> revision `expected_revision + 1` if nothing was written since, returns
> `unchanged` if that write is already the latest revision, or fails with
> `409 conflict` without appending over a newer revision. This makes
> `idempotentHint: true` accurate for `ivik_source_put`. (In the native HTTP
> API and CLI, `expected_revision` remains optional.)

## 5. Error Tables

Error messages never include the socket path, token file path, store path, or
token value.

### 5.1 Startup CLI Errors

Invalid CLI arguments or environment configuration exit `2` with empty stdout
and a single stderr line:

- `error: invalid IVIK_MCP_ALLOW_DELETE: <v>`
- `error: invalid IVIK_MCP_TIMEOUT: <v>`
- `error: invalid IVIK_MCP_MAX_RESPONSE: <v>`

### 5.2 JSON-RPC Protocol Errors

Protocol errors return `{"jsonrpc":"2.0","id":ID,"error":{"code":N,"message":M}}`
and the server continues processing subsequent lines:

| Code | `id` | Condition |
|---|---|---|
| `-32700` | `null` | Invalid UTF-8 or malformed JSON. |
| `-32600` | `null` | Line over `8388608` bytes (discarded), JSON array/batch or non-object, or `id` not a string or integer. |
| `-32600` | echoed | `jsonrpc` not `"2.0"`, `method` not a string, known method other than `ping`/`initialize` before `initialize`, or a second `initialize`. |
| `-32601` | echoed | Unknown method at any time (including `server/discover`). |
| `-32602` | echoed | Non-object `params`, `initialize` missing string `protocolVersion`, `tools/list` with `cursor`, or `tools/call` with non-string/unknown tool name (message `'Unknown tool'`, including `ivik_source_delete` when disabled) or non-object `arguments`. |

Notifications (no `id`) and response messages never receive a reply.

### 5.3 Tool Error Envelope

Tool-level errors return `isError: true` with `structuredContent` (and matching
JSON in `content[0].text`):

```json
{
  "error": {
    "code": "<error_code>",
    "message": "<human-readable message>",
    "origin": "service | adapter",
    "http_status": 404,
    "mutation_outcome": "not_applied | unknown"
  }
}
```

- `http_status` is the native HTTP status code when `origin` is `"service"`, or
  `null` when `origin` is `"adapter"`.
- `mutation_outcome` is included **only** on `ivik_source_put` and
  `ivik_source_delete`, and describes **only the current attempt**, never an
  earlier attempt.

### 5.4 Adapter Error Codes (`origin: "adapter"`, `http_status: null`)

Checked in order:

| Code | Message | When | `mutation_outcome` (put/delete) |
|---|---|---|---|
| `invalid_request` | `unknown argument`, `missing argument: <name>`, `argument <name> must be <type>`, `invalid source id: <id>`, `arguments must be valid Unicode text` | Strict argument check failed before reading the token file or connecting; nothing sent. For `ivik_source_put`, required arguments are checked in the order `id`, `text`, `expected_revision` (`>= 0` integer). | `not_applied` |
| `credentials` | `cannot read token file` or `insecure token file` | Token file missing, non-regular (e.g. FIFO or directory; rejected promptly via nonblocking open + `fstat`), unreadable, group/other permissions set, or `< 32` chars; nothing sent. | `not_applied` |
| `unavailable` | `service unavailable` | Could not connect to `IVIK_V0_SOCKET`; nothing sent. | `not_applied` |
| `outcome_unknown` | `outcome unknown: the change may have been applied; an identical retry with the same expected_revision cannot append over a newer revision; if it conflicts, inspect and reconcile the current source before deciding on a new write` | **`ivik_source_put` only:** connected, but no complete, valid response arrived within `IVIK_MCP_TIMEOUT` and `IVIK_MCP_MAX_RESPONSE` (disconnect, timeout, oversized body, malformed response, or unexpected internal error). | `unknown` |
| `outcome_unknown` | `outcome unknown: the change may have been applied; retry with identical arguments` | **`ivik_source_delete` only:** connected, but no complete, valid response arrived within `IVIK_MCP_TIMEOUT` and `IVIK_MCP_MAX_RESPONSE` (disconnect, timeout, oversized body, malformed response, or unexpected internal error). | `unknown` |
| `timeout` | `no response within the time limit` | **Read tools only:** monotonic deadline (`IVIK_MCP_TIMEOUT`) expired during send or receive. | *(n/a)* |
| `unavailable` | `no complete response from service` | **Read tools only:** connection closed or broken before full response body arrived. | *(n/a)* |
| `response_too_large` | `response exceeds IVIK_MCP_MAX_RESPONSE` | **Read tools only:** native body exceeded `IVIK_MCP_MAX_RESPONSE`; no partial body returned. | *(n/a)* |
| `bad_response` | `invalid response from service` | **Read tools only:** malformed HTTP or unexpected non-object JSON body. | *(n/a)* |

### 5.5 Native Service Error Codes (`origin: "service"`)

Relayed unchanged from `serve` with the native `code`, `message`, and
`http_status`:

| Code | Typical HTTP Status | `mutation_outcome` (put/delete) |
|---|---:|---|
| `invalid_request` | `400` | `not_applied` |
| `unauthorized` | `401` | `not_applied` |
| `not_found` | `404` | `not_applied` |
| `method_not_allowed` | `405` | `not_applied` |
| `conflict` | `409` | `not_applied` |
| `deleted` | `410` | `not_applied` |
| `too_large` | `413` | `not_applied` |
| `busy` | `503` | `not_applied` |
| `overloaded` | `503` | `not_applied` |
| `corrupt` | `500` | `unknown` |
| `incomplete` | `500` | `unknown` |
| `unknown` | `500` | `unknown` |
| `unavailable` | `503` | `unknown` |

On `ivik_source_put`, `409 conflict` is not limited to revision conflicts
(`revision conflict: <id> latest <L>`); the native service also returns
`conflict` for a **kind conflict** (attempting to change an existing source's
`kind`) or an **observed-time conflict** (a revision's `observed` timestamp
predating the latest revision's `observed` timestamp).

## 6. Retry Rules

- **The adapter never retries, looks up `expected_revision`, or changes
  arguments.** Every tool call performs at most one Unix socket connection and
  one HTTP exchange.
- **Read tools** (`ivik_health`, `ivik_source_list`, `ivik_source_get`,
  `ivik_evidence_search`, `ivik_assess`) are side-effect-free with respect to
  knowledge state and may be retried by the client on transient `unavailable`,
  `timeout`, `busy`, or `overloaded` errors.
- **Mutations (`ivik_source_put`, `ivik_source_delete`):**
  - **`mutation_outcome` describes only the current attempt**, never an earlier
    attempt.
  - Every `ivik_source_put` call must include `expected_revision` (`0` for
    creation, or the current latest revision of an existing source). Keep
    `expected_revision` unchanged when retrying the same write.
  - If `mutation_outcome` is `"not_applied"`, the **current** attempt made no
    change in the store:
    - For transient conditions (`busy`, `overloaded`, `unavailable`), the
      caller may retry once the condition clears.
    - For validation errors (`invalid_request`), fix the arguments before
      retrying.
    - For `409 conflict` on `ivik_source_put`: **do not assume an earlier
      ambiguous attempt never committed, and do not blindly bump
      `expected_revision`.** A `conflict` rejects only the current attempt; an
      earlier attempt whose response was lost (`outcome_unknown`) may have
      committed revision `expected_revision + 1` before another writer moved
      the source on. Inspect the current source and read revision
      `expected_revision + 1` with `ivik_source_get` (for example,
      `{"id": "<id>", "revision": expected_revision + 1}` and
      `{"id": "<id>"}`) to reconcile whether the earlier write landed and what
      changed, and check whether the conflict was a revision, kind, or
      observed-time conflict, before deciding whether a new write with a new
      `expected_revision` is appropriate.
  - If `mutation_outcome` is `"unknown"` (`outcome_unknown`, or service
    `unknown`/`incomplete`/`corrupt`/`unavailable`), the change may or may not
    have been committed:
    - **`ivik_source_put`:** An identical retry with the **same**
      `expected_revision` and identical arguments can never append over a newer
      revision: it stores revision `expected_revision + 1` if nothing was
      written since, returns `200 {"result": "unchanged", ...}` if that write
      is already the latest revision, or fails with `409 conflict`
      (`mutation_outcome: "not_applied"`). If the retry conflicts, inspect and
      reconcile the source (including revision `expected_revision + 1`) with
      `ivik_source_get` before deciding whether a new write with a new
      `expected_revision` is appropriate.
    - **`ivik_source_delete`:** Retry with identical arguments; repeating an
      already-committed delete returns `200 {"result": "already_deleted", ...}`.
  - **Backup restores rewind revision numbers:** Restoring an older backup
    rewinds source revision counts to the backup point. Preconditions
    (`expected_revision`) obtained before a restore must **not** be replayed
    after the restore, because an old `expected_revision` could match the
    rewound revision number and apply an unintended write. Inspect the restored
    store with `ivik_source_get` / `ivik_source_list` before issuing writes.

## 7. Design Rationale: Stdio & Standard Library Only

- **Why stdio:** Local MCP clients spawn tool servers as child processes over
  stdin/stdout. Stdio opens no TCP port, requires no TLS or HTTP server
  hardening in the adapter, and inherits the OS user boundary. All knowledge
  authentication and store locking remain centralized in `serve` over its
  `0600` Unix-domain socket.
- **Why Python standard library only:** The subset of MCP needed here
  (newline-delimited JSON-RPC 2.0 with `initialize`, `ping`, `tools/list`, and
  `tools/call`) is small and self-contained (`ivik/v0/mcp.py` and
  `ivik/v0/mcp_client.py`). Avoiding third-party packages such as the `mcp` SDK
  keeps `ivik.py` zero-dependency, leaves `serve` and the rest of the CLI
  untouched (the adapter is lazily imported only by `mcp`), and eliminates
  external dependency churn.

## 8. Supported MCP Revisions & Verification

- **Supported revisions:** `2025-11-25` and `2025-06-18` (the `initialize`
  handshake revisions). If a client requests either version, `mcp` echoes it;
  otherwise `mcp` negotiates `2025-11-25`.
- **How they were checked:**
  - Protocol framing, version negotiation, lifecycle ordering, error codes,
    schemas, annotations, native parity, failure mapping, write safety (mandatory
    `expected_revision`, creation/update races, lost requests, timeouts,
    connection counts), bounds, isolation, and opt-in deletion were verified
    end-to-end against real `python3 ivik.py mcp` subprocesses over pipes in
    `tests/unit/test_v0_mcp_protocol.py`, `tests/unit/test_v0_mcp_tools.py`,
    `tests/unit/test_v0_mcp_failures.py`, `tests/unit/test_v0_mcp_delete.py`,
    `tests/unit/test_v0_mcp_write_safety.py`, `tests/anvil/p9f3da88/test_smoke.py`,
    and `tests/anvil/pb5fc7cc/test_mcp.py`.
  - An interoperability test using the official `mcp` Python SDK client
    (`tests/unit/test_v0_mcp_interop.py`, extended to cover a rejected
    `ivik_source_put` without `expected_revision` and an identical replay
    returning `unchanged`) is included and automatically skips when `mcp` is
    not installed. In this environment, attempting to install `mcp` in a
    temporary virtual environment outside the repository failed (`403 Forbidden`
    from PyPI), so the SDK test is **unrun** (skipped) for this revision.
  - **Historical Weaver SDK run (prior revision only):** Derrik previously ran
    `python -m unittest discover -s tests/unit -p 'test_v0_mcp_interop.py' -v`
    on Weaver (`1` test passed in `0.274s`, `0` skips), but that run covered
    the **original PR #4 revision**, not this mandatory-precondition revision.
    To verify this revision on Weaver with the official `mcp` SDK installed in
    an isolated virtual environment, run:

    ```bash
    python -m unittest discover -s tests/unit -p 'test_v0_mcp_interop.py' -v
    ```

## 9. Limitations

- **No `2026-07-28` revision:** Stateless `server/discover` is not implemented
  and returns JSON-RPC `-32601` (Method not found); clients supporting both
  revisions fall back to `initialize`. Revisions earlier than `2025-06-18` are
  also not targeted.
- **Sequential calls:** Requests are processed one at a time and answered in
  order, matching the native store's single-lock serialization.
- **No cancellation:** `notifications/cancelled` is accepted as a notification
  (no reply) and ignored; an in-flight tool call runs until completion or
  `IVIK_MCP_TIMEOUT`.
- **8 MiB stdin line limit:** Incoming JSON-RPC lines exceeding `8388608` bytes
  are discarded and answered with `-32600` (`id: null`).
- **Same-user trust boundary:** Security relies on `0600` Unix socket and token
  file permissions under the same OS user. Any process running as that user with
  read access to the socket and token has full API access.
- **Disposable index rebuild on evidence search:** `ivik_evidence_search` never
  modifies `ledger.jsonl` or `sources/`, but `serve` may rebuild the disposable
  BM25 index (`index/bm25.json`) on disk when it is missing or stale.
- **No network transport or extra MCP surfaces:** HTTP/SSE/Streamable HTTP
  transports, resources, prompts, sampling, tasks, progress notifications, and
  admin routes (`/v1/check`, `/v1/metrics`, backup, restore) are intentionally
  out of scope.

## 10. Client Authorization & Confirmation Duties

- **Annotations are not enforcement.** `readOnlyHint`, `destructiveHint`,
  `idempotentHint`, and `openWorldHint` are advisory metadata for clients and
  models; the adapter does not prompt or gate calls based on them.
- **Client responsibility:** The host/client launching `mcp` is responsible for
  deciding which tools to expose to an agent, requiring explicit user
  confirmation before mutations (`ivik_source_put` and especially opt-in
  `ivik_source_delete`), and enforcing any user-level authorization or audit
  policy.
- Leaving `IVIK_MCP_ALLOW_DELETE` unset removes `ivik_source_delete` from the
  server entirely, providing a hard local boundary against deletion.

## 11. Handoff for Later Workbench / Lisa Integration

This repository does not modify Workbench, Lisa, or Weaver. A follow-up
Workbench intent registering IVIK V0 with Lisa needs only to:

1. Ensure `ivik-v0.service` (`python3 ivik.py serve`) is running under the same
   OS user (see [docs/v0-service.md](v0-service.md)) with its Unix socket
   (`< 100` bytes, mode `0600`) and token file (mode `0600`).
2. Register a stdio MCP server entry for Lisa pointing to absolute paths for
   `python3`, `ivik.py`, `IVIK_V0_SOCKET`, and `IVIK_V0_TOKEN_FILE` (following
   the JSON shape in Section 3).
3. Keep `IVIK_MCP_ALLOW_DELETE` unset by default; enable it only if Lisa's
   confirmation UX explicitly guards destructive tool calls.
4. Configure Lisa's client-side approval policy for `ivik_source_put` (and
   `ivik_source_delete` if enabled), and do not rely on MCP tool annotations as
   an access control.
5. Ensure callers pass an explicit `expected_revision` (`0` for creation, or
   the current latest revision from `ivik_source_get`/`ivik_source_list`) on
   every `ivik_source_put`, keep it unchanged when retrying after
   `outcome_unknown`, and inspect/reconcile with `ivik_source_get` (including
   revision `expected_revision + 1`) after any `409 conflict` before deciding
   on a new write. Do not replay pre-restore `expected_revision` values across
   a backup restore.

## 12. Test Suite & Verification Record

- **Official MCP Python SDK interoperability test (`tests/unit/test_v0_mcp_interop.py`):**
  **Unrun** (skipped) for this revision. Attempting to install `mcp` in a
  temporary virtual environment outside the repository (`uv venv /tmp/ivik-mcp-sdk-XXXX`
  after `python3 -m venv` failed due to missing `ensurepip`) failed because
  PyPI returned `403 Forbidden` in this restricted environment. The earlier
  successful SDK run on Weaver (`1` test passed in `0.274s`, `0` skips) covered
  only the **original PR #4 revision**, not this revision. Owner rerun command
  on Weaver (from the repository root, using a virtual environment with `mcp`
  installed):

  ```bash
  python -m unittest discover -s tests/unit -p 'test_v0_mcp_interop.py' -v
  ```

### 12.1 Superseded Historical Assertions

This revision supersedes the optional-`expected_revision` and unconditional-put-retry
contract of the earlier `mcp-adapter` specification (`docs/anvil/spec.md`, PR #4).
Existing MCP unit tests were updated only where they embodied that superseded
contract:

1. **`tests/unit/test_v0_mcp_tools.py` (`test_ac7_tools_list_schemas_annotations_and_descriptions`, `test_put_retry_guidance_and_spec_annotations`):**
   `ivik_source_put` `inputSchema.required` changed from `["id", "text"]` to
   `["id", "text", "expected_revision"]` because `expected_revision` is now
   mandatory on every MCP put (AC1).
2. **`tests/unit/test_v0_mcp_tools.py` (`test_put_retry_guidance_and_spec_annotations`):**
   Assertions expecting `'strongly recommended'`, `'not unconditionally idempotent'`,
   and `'intervening'` were replaced with exact assertions for the new
   mandatory-precondition tool description, `expected_revision` property
   description, and `initialize` instructions, plus negative checks forbidding
   optional-precondition phrasing (AC13, AC14).
3. **`tests/unit/test_v0_mcp_tools.py` (`test_put_intervening_writer_with_and_without_expected_revision`):**
   The omitted-`expected_revision` append case was replaced with rejection
   (`invalid_request`, `missing argument: expected_revision`, `origin: "adapter"`,
   `mutation_outcome: "not_applied"`) so a put without a precondition can no
   longer append stale content over an intervening writer (AC2).
4. **`tests/unit/test_v0_mcp_failures.py` (`test_ac14_strict_argument_checking`):**
   The invalid-id and unpaired-surrogate `ivik_source_put` cases previously
   omitted `expected_revision`; they now pass `expected_revision: 0` so
   validation reaches the source-id and UTF-8 checks after the required-argument
   check (AC4).
5. **`tests/unit/test_v0_mcp_failures.py` and `tests/unit/test_v0_mcp_delete.py`:**
   Failure-path tests that previously omitted `expected_revision` on
   `ivik_source_put` while expecting credential, transport, or service errors
   (missing/insecure/FIFO token, unavailable socket, fake peers, `410 deleted`
   after delete) now supply `expected_revision` so they still exercise the
   intended downstream failure instead of failing argument validation first (AC3).
6. **`tests/unit/test_v0_mcp_failures.py` (`test_ac17`, `test_ac18`, `test_ac20`):**
   Assertions expecting the old generic `outcome_unknown` message on
   `ivik_source_put` were updated to the new put-specific conditional-guarantee
   message (AC8); `ivik_source_delete` retains the original message (AC11).

### 12.2 Suite Results

Recorded on this host (`Python 3.14.4`, Linux `x86_64`, stdlib-only environment)
by running `python3 -m unittest discover -s <dir> -t <dir>` across all suites:

| Suite | Exit | Ran | Outcome | Notes |
|---|---:|---:|---|---|
| `ivik_alpha/tests` | 1 | 9 | FAILED (`errors=9`) | Pre-existing baseline: `pytest` not installed. |
| `samples/experiment-007` | 5 | 0 | NO TESTS RAN | Pre-existing baseline: no `test*.py` unittest modules. |
| `samples/experiment-008/report` | 1 | 1 | FAILED (`errors=1`) | Pre-existing baseline: `ModuleNotFoundError: No module named 'r8'`. |
| `samples/experiment-008/tests` | 1 | 2 | FAILED (`errors=2`) | Pre-existing baseline: `pytest` not installed (`test_harness.py` and companion). |
| `tests/anvil/p191463e` | 0 | 6 | OK | Passed. |
| `tests/anvil/p191c582` | 0 | 2 | OK | Passed. |
| `tests/anvil/p3423c59` | 0 | 6 | OK | Passed (V0 service smoke). |
| `tests/anvil/p47bbd65` | 0 | 2 | OK | Passed. |
| `tests/anvil/p49ec5da` | 0 | 3 | OK | Passed. |
| `tests/anvil/p4d372f0` | 0 | 2 | OK | Passed. |
| `tests/anvil/p60ae0f0` | 0 | 11 | OK | Passed. |
| `tests/anvil/p748f559` | 0 | 6 | OK | Passed. |
| `tests/anvil/p87540e9` | 0 | 2 | OK | Passed. |
| `tests/anvil/p8a4d7aa` | 0 | 6 | OK | Passed. |
| `tests/anvil/p9c873ad` | 0 | 7 | OK | Passed. |
| `tests/anvil/p9d31901` | 0 | 4 | OK | Passed. |
| `tests/anvil/p9f3da88` | 0 | 1 | OK | Passed (MCP public smoke). |
| `tests/anvil/pa1bf509` | 0 | 5 | OK | Passed. |
| `tests/anvil/pb23ab45` | 0 | 1 | OK | Passed. |
| `tests/anvil/pb5fc7cc` | 0 | 1 | OK | Passed (MCP write-safety public smoke). |
| `tests/anvil/pc869b43` | 0 | 7 | OK | Passed. |
| `tests/public` | 0 | 7 | OK | Passed. |
| `tests/unit` | 0 | 719 | OK (`skipped=12`) | Includes all 50 MCP unit tests (`test_v0_mcp_protocol.py`, `test_v0_mcp_tools.py`, `test_v0_mcp_failures.py`, `test_v0_mcp_delete.py`, `test_v0_mcp_write_safety.py` — 49 passed) plus `test_v0_mcp_interop.py` (1 skipped/unrun on this host). |

**Unavailable optional dependencies (not installed in this environment):**
- `mcp` (official Python MCP SDK) — `tests/unit/test_v0_mcp_interop.py` unrun/skipped (`1` skip on this host; cannot install from PyPI in this offline environment).
- `torch` / `numpy` / local model artifacts — `10` skips in pre-existing neural/memory unit tests, plus `1` pinned-revision skip in `test_model_registry.py`.
- `pytest` and `r8` — pre-existing import errors in `ivik_alpha/tests` and `samples/experiment-008/*`.

**Summary across runnable core suites (`tests/anvil/*`, `tests/public`, `tests/unit`):**
`798` tests ran, `786` passed, `0` failures, `0` errors, `12` skipped.
