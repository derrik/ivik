# IVIK V0 Local Knowledge Service — Design & Operator Guide

This document describes the architecture, HTTP/JSON API contract, locking and
failure semantics, known limits, observability integration, and day-2 operator
procedures for the IVIK V0 local knowledge service (`python3 ivik.py serve`).
For the optional stdio Model Context Protocol adapter (`python3 ivik.py mcp`)
that fronts this API, see [docs/v0-mcp.md](v0-mcp.md).

Merging deploys nothing. `scripts/deploy.sh` installs a release when someone runs it ([7.1](#71-install-systemd-user-service)).

## 1. Design & Transport / Storage Choices

- **One shared core:** `ivik/v0/service.py` adds HTTP/1.1 framing, bearer
  authentication, schema validation, concurrency admission, and telemetry over
  the exact same `ivik/v0` modules (`store.py`, `evidence.py`, `assess.py`,
  `index.py`) used by the CLI. There is no second store and no duplicated
  retrieval or assessment logic.
- **Unix-domain socket over loopback TCP:** `serve` listens exclusively on a
  local `AF_UNIX` stream socket (`IVIK_V0_SOCKET`, created with mode `0600`
  under a temporary `0177` umask). No TCP port is opened. Filesystem
  permissions restrict access to the owning user, no port can collide with
  IVIK Alpha, and the service is never network-reachable. Keep the socket path
  under 100 bytes (Linux `sun_path` limit).
- **Bearer token authentication:** Every route requires
  `Authorization: Bearer <token>`, compared in constant time via
  `hmac.compare_digest`. On first start, `serve` atomically creates
  `IVIK_V0_TOKEN_FILE` with 64 random hex characters (256 bits) and mode `0600`.
  Startup fails closed (`insecure token file`) if group/other permission bits
  are set or the token is shorter than 32 characters.
- **Unchanged on-disk storage format:** The store directory (`IVIK_V0_STORE`,
  mode `0700`) keeps the existing V0 layout:
  - `ledger.jsonl` (`0600`) — append-only event log (fsynced before ack)
  - `sources/<id>/<revision>.txt` (`0700`/`0600`) — immutable revision bytes
    verified by SHA-256
  - `index/bm25.json` (`0700`/`0600`) — disposable BM25 index keyed by
    `ledger.jsonl` digest; safe to delete at any time
- **Standard library only:** Runs on Python 3.10+ on Linux (`flock`, Unix
  sockets) with no external database, broker, LLM, or third-party packages.

## 2. Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `IVIK_V0_STORE` | `./.ivik_v0` | Store root directory (mode `0700`). |
| `IVIK_V0_SOCKET` | `./.ivik_v0.sock` | Unix-domain socket path (mode `0600`, < 100 bytes). |
| `IVIK_V0_TOKEN_FILE` | `./.ivik_v0_token` | Bearer token file (mode `0600`, >= 32 chars). |
| `IVIK_V0_LOCK_TIMEOUT` | `10` | Seconds (>= 0) to wait for the store directory `flock(2)`. |
| `IVIK_V0_MAX_CONCURRENCY` | `8` | Max in-flight knowledge requests (`1..64`); health/metrics exempt. |
| `IVIK_V0_MAX_BODY` | `1048576` | Max request body size in bytes (1 MiB). |
| `IVIK_V0_METRICS_FILE` | *(unset)* | Optional Prometheus textfile path, atomically rewritten on startup, after each request, and at shutdown. |

`IVIK_HOME` is unused by V0.

## 3. API Contract

All routes require `Authorization: Bearer <token>`. Request and response bodies
are JSON (`application/json`), except `GET /v1/metrics` (`text/plain`).
`Transfer-Encoding: chunked` is rejected; `Content-Length` is checked against
`IVIK_V0_MAX_BODY` before reading. Unknown body fields, unknown query
parameters, wrong types, invalid IDs (including path traversal such as `..`,
`%2e%2e`, `a%2fb`), and malformed JSON return `400 invalid_request`. Clients
can never supply host file paths. Query values are percent-decoded once.

### Endpoints

- **`GET /v1/health/live`** -> `200 {"status":"live"}`
  Process liveness check; exempt from `IVIK_V0_MAX_CONCURRENCY` and does not
  touch the store lock.
- **`GET /v1/health/ready`** -> `200` or `503`
  ```json
  {"status":"ready"|"unready","store":"ok"|"orphans"|"corrupt"|"incomplete"|"unavailable","sources":0,"revisions":0,"deleted":0}
  ```
  `corrupt` (unparsable ledger or altered revision bytes), `incomplete`
  (pending deletion or residual files), and `unavailable` (I/O error) return
  `503 unready`. `ok` and `orphans` return `200 ready`. Exempt from
  `IVIK_V0_MAX_CONCURRENCY`.
- **`GET /v1/check`** -> `200`
  ```json
  {"ok":true,"corrupt":[{"id":"...","revision":1}],"orphans":["..."],"residuals":[{"id":"...","detail":"..."}],"sources":0,"revisions":0,"deleted":0}
  ```
  Same integrity facts as `python3 ivik.py source check`.
- **`GET /v1/sources`** -> `200`
  ```json
  {"sources":[{"id":"...","kind":"document"|"conversation","revisions":1,"status":"active"|"deleted"}],"active":1,"deleted":0}
  ```
- **`PUT /v1/sources/{id}`**
  Body: `{"text":"..." (required), "kind"?, "author"?, "observed"?, "effective"?, "expected_revision"?: int >= 0}`
  - `201 {"result":"stored","id":"...","revision":1,"sha256":"...","bytes":12}`
  - `200 {"result":"unchanged","id":"...","revision":1,"sha256":"...","bytes":12}`
- **`GET /v1/sources/{id}[?revision=N | ?as_of=TS]`** -> `200`
  ```json
  {"id":"...","kind":"document","revision":1,"of":1,"observed":"...","effective":null,"author":null,"sha256":"...","bytes":12,"text":"..."}
  ```
- **`DELETE /v1/sources/{id}`**
  Optional body: `{"observed":"..."}`
  - `200 {"result":"deleted"|"already_deleted","id":"...","revisions":1}`
- **`POST /v1/evidence`**
  Body: `{"query":"...", "limit"?, "budget"?, "as_of"?, "source"?}`
  - `200 {"status":"unassessed","as_of":"...","sources":1,"segments":2,"matched":1,"chars":40,"budget":4000,"truncated":false,"hits":[{"rank":1,"source":"...","revision":1,"observed":"...","hit":[1,2],"context":[1,3],"score":1.2345,"lines":[{"line":1,"text":"..."}]}]}`
- **`POST /v1/assess`**
  Body: `{"bundle":<records object>, "subject":"...", "relation":"...", "as_of"?}`
  - `200 {"status":"...","subject":"...","relation":"...","as_of":"...","value":null|"...","reason":null|{...},"records":[{"id":"...","decision":"support"|"excluded","reason":null|"...","source":"...","revision":1,"modality":null|"...","value":null|"..."}]}`
  See [docs/v0-assessment.md](v0-assessment.md) for full assessment semantics.
- **`GET /v1/metrics`** -> `200` Prometheus text exposition format. Exempt from
  `IVIK_V0_MAX_CONCURRENCY`.

### CLI Client (`api`)

```bash
python3 ivik.py api METHOD PATH [--data JSON | --data-file FILE]
```

| Exit code | Meaning |
|---|---|
| `0` | HTTP `2xx`; response body written to stdout, stderr empty. |
| `1` | Non-`2xx` HTTP response; response body still written to stdout, stderr empty. |
| `2` | Client/connection error before sending (`cannot read token file`, `cannot read file`, `service unavailable`). |
| `3` | `outcome unknown: <socket>` — connected and sent request, but connection closed before a complete response arrived. |

## 4. Lock Ordering & Idempotency

- **Store-wide total order:** Every CLI command and service handler that reads
  or writes the store acquires an exclusive `flock(2)` (`LOCK_EX`) directly on
  an open file descriptor of the store directory itself (no separate lock file)
  from first read to last write. Non-blocking polling (`LOCK_NB`) stops after
  `IVIK_V0_LOCK_TIMEOUT` seconds and fails with `store busy` (HTTP `503 busy`,
  CLI exit `2`). Absent stores are never created by read or failed commands;
  `assess` outcomes `outside-scope` and `coverage-incomplete` do not acquire
  the lock or touch the store.
- **Durability before acknowledgement:** Revision files and `ledger.jsonl` are
  written to temporary files, `fsync`'d, atomically linked/renamed, and their
  parent directories `fsync`'d before the lock is released or an HTTP response
  is sent. Directory `fsync` failures on authoritative writes, deletes, or
  unlinks are never ignored:
  - A failure *before* `ledger.jsonl` replacement rolls back uncommitted files
    and returns `503 unavailable` (or `500 incomplete` during delete cleanup).
  - A directory `fsync` failure *after* `ledger.jsonl` replacement preserves
    committed revision bytes (never deleting them) and returns `500 unknown`
    (`durability outcome unknown`). Retrying the idempotent `PUT` or `DELETE`
    once the fault clears re-verifies revision integrity and directory
    durability before returning `200 unchanged` or `200 already_deleted`.
  - Disposable `index/` and `IVIK_V0_METRICS_FILE` updates remain best-effort.
- **Idempotent `PUT` & optimistic concurrency (`expected_revision`):**
  - Repeating a `PUT` with identical text, kind, author, and effective date
    returns `200 unchanged` with the existing revision only after verifying
    that the stored revision bytes on disk match the ledger's byte length,
    SHA-256, and payload (and confirming directory durability). Missing or
    altered bytes fail closed with `500 corrupt`
    (`source corrupted: <id> revision <n>`); unreadable bytes return
    `503 unavailable`.
  - When `expected_revision` is supplied (where `0` means the source does not
    yet exist), it is checked inside the same exclusive store lock as the
    write. If it differs from the current latest revision `L`, the service
    returns `200 unchanged` *only* when `expected_revision == L - 1`, the
    payload matches revision `L`, and revision `L`'s bytes on disk pass
    integrity verification (safe retry after an `outcome unknown` disconnect
    or durability uncertainty); otherwise it returns `409 conflict`
    (`revision conflict: <id> latest <L>`) and writes nothing.
- **Idempotent `DELETE` & two-phase tombstone:**
  - `DELETE` first appends a `delete_pending` ledger event (making the source
    immediately unreadable as `410 deleted` and invisible to `evidence`),
    confirms the tombstone is durable (`fsync` on `ledger.jsonl` and the store
    root directory), removes the source's revision directory and invalidates
    the index, and only then appends the final `delete` tombstone and returns
    `200 deleted`.
  - If tombstone durability cannot be confirmed (including on retries and
    startup recovery), `DELETE` returns `500 incomplete` without removing
    authoritative revision files. If cleanup fails (e.g. permission fault),
    `DELETE` returns `500 incomplete` and leaves `delete_pending` in the
    ledger. Once the fault is fixed, retrying `DELETE` (or restarting `serve`)
    finishes cleanup and writes the final tombstone.
  - Repeating `DELETE` on an already-deleted source returns
    `200 already_deleted`.

## 5. Error Outcomes

All JSON error responses have the form `{"error":{"code":"...","message":"..."}}`.
Host store paths are omitted from API error messages (`cannot access store`,
`store busy`).

| HTTP | Code | Meaning |
|---|---|---|
| `400` | `invalid_request` | Malformed JSON, unknown fields/params, invalid ID/timestamp/limit/records, empty text. |
| `401` | `unauthorized` | Missing or invalid bearer token. |
| `404` | `not_found` | Unknown route, unknown source/revision, or source not visible at `as_of`. |
| `405` | `method_not_allowed` | Unsupported HTTP method on a known route. |
| `409` | `conflict` | `expected_revision` mismatch, `observed` timestamp order violation, or kind change. |
| `410` | `deleted` | Source has been deleted (`source deleted: <id>`). |
| `413` | `too_large` | `Content-Length` exceeds `IVIK_V0_MAX_BODY`. |
| `500` | `corrupt` | Unparsable ledger, missing authoritative ledger in an existing store (`missing ledger`), or SHA-256 mismatch on revision bytes. |
| `500` | `incomplete` | Deletion cleanup failed; retry `DELETE` after resolving filesystem fault. |
| `500` | `unknown` | Unexpected internal fault or unconfirmed directory `fsync` after `ledger.jsonl` replacement (`durability outcome unknown`; retry the idempotent mutation). |
| `503` | `busy` | Store directory `flock(2)` not acquired within `IVIK_V0_LOCK_TIMEOUT`. |
| `503` | `unavailable` | Store I/O error (`cannot access store`). |
| `503` | `overloaded` | `IVIK_V0_MAX_CONCURRENCY` knowledge requests already in flight. |

When `api` exits `3` (`outcome unknown`), the client must not assume the write
failed: retry `PUT` with the same `expected_revision` (or `DELETE` on the same
ID) to converge safely.

## 6. Known Limits

1. **Same-user trust boundary:** Security relies on Unix user isolation
   (`0700` store, `0600` socket and token file). Any process running as the
   same UID can read the token file, connect to the socket, or read the store
   directly. Multi-user access and per-consumer permissions are non-goals.
2. **Serialized store operations:** All reads and writes (CLI and service
   alike) serialize on a single exclusive `flock(2)` on the store directory.
   Concurrent clients queue behind the lock; throughput does not scale across
   CPU cores.
3. **Local filesystems only:** Shared `flock(2)` coordination between CLI and
   service is only reliable on local Linux filesystems (ext4, xfs, btrfs,
   tmpfs). Do not place `IVIK_V0_STORE` on NFS, SMB, or FUSE network mounts.
4. **Restoring old backups revives later deletions:** A backup is a
   point-in-time snapshot of `ledger.jsonl` and active revisions. Restoring an
   older backup into a store brings back any sources that were deleted *after*
   that backup was taken.
5. **Full index rebuild after every change:** `index/bm25.json` is keyed by
   the SHA-256 digest of `ledger.jsonl`. Any `PUT` or `DELETE` invalidates the
   index, causing the next `evidence` query to rebuild the BM25 index across
   all active sources. Incremental indexing is a non-goal.

## 7. Operator Procedures

### 7.1 Install (systemd user service)

Paths are kept completely separate from IVIK Alpha:
- Persistent store & token: `~/.local/share/ivik-v0/`
- Runtime socket & optional metrics file: `%t/ivik-v0/` (`$XDG_RUNTIME_DIR/ivik-v0/`)

```bash
scripts/deploy.sh
```

This builds `~/.local/lib/ivik/release-<commit>/` from the newest commit on
`origin/main`, points `~/.local/lib/ivik/current` at it, installs the units from
`deploy/` and starts them. It also installs IVIK Alpha, which shares the release.
Each service resolves `current` once, when it starts, so it never mixes two
releases. Settings that differ from the unit's go in `~/.config/ivik-v0/env`
(mode `0600`; see `deploy/ivik-v0.env.example`).

The commands below run from a release and need the service's paths:

```bash
cd ~/.local/lib/ivik/current
export IVIK_V0_STORE="$HOME/.local/share/ivik-v0/store"
export IVIK_V0_SOCKET="$XDG_RUNTIME_DIR/ivik-v0/ivik-v0.sock"
export IVIK_V0_TOKEN_FILE="$HOME/.local/share/ivik-v0/token"
python3 ivik.py api GET /v1/health/ready
```

### 7.2 Stop, Start & Graceful Drain

```bash
systemctl --user stop ivik-v0.service
systemctl --user start ivik-v0.service
systemctl --user restart ivik-v0.service
```

On `SIGTERM` or `SIGINT`, `serve` stops accepting new connections, unlinks its
socket, waits for in-flight requests to complete (up to `TimeoutStopSec=30`),
flushes the optional metrics file, and exits `0`. A stale socket left by an
unclean crash (`SIGKILL`) is automatically detected and replaced on the next
start; a live socket causes a second `serve` to exit `2` with
`socket already in use`.

### 7.3 Health Checks

- **Liveness:** `python3 ivik.py api GET /v1/health/live` -> `{"status":"live"}`
- **Readiness:** `python3 ivik.py api GET /v1/health/ready` -> HTTP `200` and
  `"status":"ready"` (`"store":"ok"` or `"orphans"`)
- **Full integrity check:** `python3 ivik.py api GET /v1/check` (or offline
  `python3 ivik.py source check`)

### 7.4 Backup

`backup` acquires the store lock, verifies store integrity, and copies
`ledger.jsonl` plus all ledger-referenced revisions of active sources into an
absent or empty directory outside `IVIK_V0_STORE`. Deleted source text,
orphans, `index/`, and the bearer token are never copied.

```bash
IVIK_V0_STORE="$HOME/.local/share/ivik-v0/store" \
  python3 ivik.py backup --out "/var/backups/ivik-v0-$(date -u +%Y%m%dT%H%M%SZ)"
```

Expected output: `BACKUP sources=<N> revisions=<M> deleted=<D>`.
`backup` can safely run while `serve` is live (it coordinates via `flock(2)`).
It refuses to back up a corrupt or incomplete store (`store not healthy`).

**Daily snapshots.** `ivik-v0-backup.timer` runs `python3 ivik.py snapshot` every
night. It puts a backup and a manifest with its hashes in
`~/.local/share/ivik-v0-backups/ivik-v0-<time>/` (or `IVIK_V0_BACKUPS`), then keeps
the newest snapshot of each of the last seven days that have one. It leaves
everything else in that folder alone. The backup itself is in the snapshot's
`snapshot/` folder, which is what `restore --from` takes. Snapshots are on the same
disk as the store.

### 7.5 Restore

`restore` validates the entire backup (ledger + SHA-256 of every active
revision) before touching the target, stages into a sibling directory, fsyncs,
and atomically renames into `IVIK_V0_STORE`. The target must be absent or
empty (`target not empty` otherwise).

```bash
systemctl --user stop ivik-v0.service
mv ~/.local/share/ivik-v0/store ~/.local/share/ivik-v0/store.old
IVIK_V0_STORE="$HOME/.local/share/ivik-v0/store" \
  python3 ivik.py restore --from /path/to/backup-dir
systemctl --user start ivik-v0.service
```

Expected output: `RESTORE sources=<N> revisions=<M> deleted=<D>`.
Remember: restoring an older backup revives any sources deleted after that
backup was taken.

### 7.6 Recovery

- **Interrupted writes / pending deletions:** On first write to an empty store,
  `ledger.jsonl` is initialized durably before creating `sources/`, so an
  uncommitted first-write interruption either leaves only `.tmp-*` files in the
  store root or leaves an empty `ledger.jsonl` alongside an uncommitted orphan
  revision. Restarting `serve` runs startup recovery under the store lock: on a
  valid ledger (or genuine empty/`.tmp-*`-only initialization) it deletes
  leftover `.tmp-*` files and finishes any `delete_pending` deletions. Orphan
  revision files are never automatically deleted, and startup recovery never
  modifies a corrupt or missing-ledger store.
- **Missing authoritative ledger (`503 corrupt`, `missing ledger`):** If
  `ledger.jsonl` is absent while `sources/`, `index/`, or other unexpected
  entries exist in `IVIK_V0_STORE`, all reads, readiness checks, backups, and
  mutations fail closed (`corrupt`), and surviving revision files are never
  overwritten or auto-deleted. Safe recovery:
  1. Stop `serve` (`systemctl --user stop ivik-v0.service`).
  2. Move the damaged store aside (`mv ~/.local/share/ivik-v0/store ~/.local/share/ivik-v0/store.damaged`)
     so surviving `sources/<id>/<rev>.txt` files remain preserved.
  3. Restore from the last known-good backup (`python3 ivik.py restore --from /path/to/backup-dir`),
     or if no backup exists, inspect the preserved revision files and explicitly
     re-ingest them into a fresh store with their known provenance.
  4. Start `serve` and verify `/v1/health/ready` and `/v1/check`.
- **`incomplete` readiness (`503`):** Check filesystem permissions on
  `sources/<id>/`, fix the fault, and either retry `DELETE /v1/sources/{id}`
  or restart `serve`.
- **`corrupt` readiness (`503`):** `serve` starts even on a corrupt store so
  operators can inspect `/v1/check` (or diagnose a missing/unparsable ledger).
  Inspect the `corrupt` entries, stop `serve`, move the damaged store aside,
  and restore from the last known-good backup.
- **Corrupt or stale index:** Delete `$IVIK_V0_STORE/index/` (safe while
  stopped or running); the next `evidence` query rebuilds it automatically.

### 7.7 Upgrade & Rollback

**Upgrade:** `scripts/deploy.sh`. It runs V0's tests, takes a snapshot, switches,
restarts what was running, and waits up to two minutes for each service to be ready.
A service you had stopped stays stopped. If one isn't ready, the previous release and
units come back by themselves.

**Rollback:** `scripts/deploy.sh COMMIT`, with an earlier commit on `main`. A release
that was already built is reused, so this takes seconds. If V0 is too broken to take
a snapshot, add `NO_SNAPSHOT=1`.

Neither touches stored data. The V0 on-disk format is unchanged, so existing stores
remain readable. If the data must go back too, stop the service, move the store aside
and `restore --from` the snapshot taken before the upgrade.

## 8. Observability

Telemetry is optional and privacy-preserving: logs and metrics never contain
source IDs, source text, queries, assessed values, request bodies, or tokens.

### 8.1 Structured Logs (`journald` -> Loki)

`serve` writes one JSON object per line to stderr (captured by `journald`
under `SyslogIdentifier=ivik-v0`):

```json
{"ts":"2026-12-22T15:50:00Z","event":"request","route":"evidence","status":200,"outcome":"ok","duration_ms":1.423}
```

Route labels are bounded: `health_live`, `health_ready`, `check`,
`sources_list`, `source_put`, `source_get`, `source_delete`, `evidence`,
`assess`, `metrics`, `unmatched`.

To forward logs from `journald` to Loki using Grafana Alloy or Promtail,
match `_SYSTEMD_USER_UNIT="ivik-v0.service"` (or `SYSLOG_IDENTIFIER="ivik-v0"`):

```yaml
# Example Promtail scrape_configs snippet
scrape_configs:
  - job_name: ivik-v0
    journal:
      labels:
        job: ivik-v0
      matches: _SYSTEMD_USER_UNIT=ivik-v0.service
    pipeline_stages:
      - json:
          expressions:
            event: event
            route: route
            status: status
            outcome: outcome
      - labels:
          event:
          route:
          outcome:
```

### 8.2 Metrics (`IVIK_V0_METRICS_FILE` -> `node_exporter` / OTel Collector -> Prometheus / Grafana)

Exposed metrics (both via `GET /v1/metrics` and `IVIK_V0_METRICS_FILE`):
- `ivik_v0_requests_total{route,outcome}` (counter)
- `ivik_v0_request_duration_seconds{route}` (`_bucket`, `_sum`, `_count` histogram)
- `ivik_v0_in_flight_requests` (gauge)
- `ivik_v0_store_healthy` (gauge: `1` ready, `0` unready; sampled at startup and on each `ready`/`check`)
- `ivik_v0_recovery_seconds` (gauge)
- `ivik_v0_index_builds_total` (counter)
- `ivik_v0_index_build_seconds_total` (counter)

When `IVIK_V0_METRICS_FILE` is set, as it is in the installed unit, `serve`
atomically writes the Prometheus text exposition file via a temp file +
`os.replace()` at startup, after every request, and on shutdown (write
failures are ignored so telemetry faults never break requests).

- **Local OTLP collector (installed by default):** `ivik-v0-metrics.timer` runs
  `python3 ivik.py push-metrics` every minute. It sends the metrics above to
  `http://127.0.0.1:4318`, or to `OTEL_EXPORTER_OTLP_ENDPOINT`, which must also be on
  this machine. Only the names and labels listed in `ivik/v0/ops.py` leave. It adds
  `ivik_v0_metrics_age_seconds`, which grows when V0 stops, and
  `ivik_v0_backup_age_seconds`, the age of the newest snapshot.
- **`node_exporter` textfile collector:** Set `IVIK_V0_METRICS_FILE` to a
  `*.prom` file in a directory readable by `node_exporter` (for example
  `/var/lib/node_exporter/textfile_collector/ivik_v0.prom` or a dedicated
  directory passed to `--collector.textfile.directory`). Note that `UMask=0077`
  creates files as `0600`; if `node_exporter` runs as a different user, run a
  user-level collector or copy/expose via an OTel Collector running under the
  same user.
- **Prometheus / Grafana:** have the collector export to Prometheus, then
  build Grafana panels on request rate, error outcomes,
  p95/p99 `ivik_v0_request_duration_seconds`, `ivik_v0_store_healthy`, and
  `ivik_v0_index_build_seconds_total`.

## 9. Deployment Checklist

- [ ] Python 3.10+ installed on a Linux host with a **local filesystem** for
      `IVIK_V0_STORE` (not NFS/network storage).
- [ ] Distinct paths configured under `~/.local/share/ivik-v0` and
      `%t/ivik-v0` (no overlap with IVIK Alpha).
- [ ] `IVIK_V0_SOCKET` path length is strictly under 100 bytes.
- [ ] `UMask=0077` and `Restart=on-failure` present in
      `~/.config/systemd/user/ivik-v0.service`.
- [ ] `~/.config/ivik-v0/env` has mode `0600` (if used).
- [ ] `scripts/deploy.sh` succeeds and
      `journalctl --user -u ivik-v0.service` shows clean JSON logs with no
      startup errors.
- [ ] Token file (`~/.local/share/ivik-v0/token`) and socket
      (`%t/ivik-v0/ivik-v0.sock`) have mode `0600`; store directory has mode
      `0700`.
- [ ] `GET /v1/health/live` returns `200 {"status":"live"}` and
      `GET /v1/health/ready` returns `200` with `"store":"ok"`.
- [ ] Unauthenticated request returns `401 unauthorized`.
- [ ] `systemctl --user start ivik-v0-backup.service` succeeds, and
      `restore --from <snapshot>/snapshot` works into a temporary directory.
- [ ] Optional: `journald` -> Loki and `ivik-v0-metrics.timer` -> OTel ->
      Prometheus/Grafana verified end-to-end.
