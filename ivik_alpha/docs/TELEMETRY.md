# IVIK Alpha operational telemetry

OpenTelemetry traces, metrics and logs, exported over OTLP/HTTP to the
collector Weaver already runs (`localhost:4318`, Workbench's
`otel-collector`). The collector sends traces to Jaeger, metrics to
Prometheus and logs to Loki. Nothing in Workbench was changed.

Resource: `service.name=ivik-alpha`, `service.namespace=ivik`,
`service.version`, `service.instance.id` (`otel_instance`, default
`weaver`). In Prometheus that becomes `job="ivik/ivik-alpha"` and
`instance="weaver"`.

Configuration: `otel_enabled` (true), `otel_endpoint`
(`http://localhost:4318`), `otel_metric_interval_s` (15),
`otel_instance` (`weaver`). The tests export nothing: service tests
disable telemetry, and the telemetry tests use in-memory exporters.

This is operational telemetry. Research instrumentation (step 4) is
separate, local and opt-in.

## Privacy

No personal content and no memory identifiers are recorded: no memory
text, subject, attribute, value, question, answer, memory or tombstone
id, token, or exception message (messages can echo input). Every
attribute passes through an allow-list. Keys are listed, and values are
numbers, booleans or members of small fixed enumerations; anything else
is dropped. Routes are templates (`/v1/memories/{id}`). Errors carry
only the exception class name.

`tests/test_telemetry.py` runs a full lifecycle. It adds, queries in
all four modes, triggers errors that echo input, inspects, deletes,
lifts a block and exports. It then fails if any of the fictional
content, or any `m_…`/`t_…` id, appears in the serialised spans,
metrics or logs.

## Traces

Incoming W3C `traceparent` is continued, so a call from Lisa, whose
httpx client is instrumented, appears inside Lisa's trace.

| Span | Attributes |
|---|---|
| `GET /v1/status`, `POST /v1/query`, … (SERVER) | `http.request.method`, `http.route`, `http.response.status_code`, `operation`, `outcome` |
| `evidence` | `mode`, `status`, `assessments`, `memories.retrieved`, `capabilities.ablated` |
| `reader.text`, `reader.neural` | `backend`, `memories.delivered`, `memories.withheld`, `abstained`, `truncated`, `timed_out`, `ttft_s`, `tokens_per_s`, `tokens.prompt`, `tokens.new` |
| `artifacts.fetch`, `compile` (inline), `assemble` | `memories.delivered`, `artifacts`, `trigger`, `tokens.prompt` |
| `generate` | `tokens.prompt`, `tokens.new`, `ttft_s`, `timed_out` |
| `verify` | `backend`, `verify`, `outcome` |
| `compile.job` → `compile` (background, own trace) | `trigger`, `attempts` |
| `load.reader`, `load.neural` | `component`, `state` |

## Metrics (Prometheus names)

| Metric | Labels |
|---|---|
| `ivik_alpha_requests_total` | `operation`, `outcome` |
| `ivik_alpha_request_duration_seconds` (histogram) | `operation`, `outcome` |
| `ivik_alpha_ingest_total` | `outcome` (added, merged, revised, suppressed, rejected), `reason`, `origin`, `replayed` |
| `ivik_alpha_forgotten_total` | `block_future` |
| `ivik_alpha_query_status_total` | `mode`, `status` |
| `ivik_alpha_verification_total` | `backend`, `verify`, `outcome` |
| `ivik_alpha_verification_failed_checks_total` | `backend`, `verify`, `check` (fixed set, see API.md), `severity` (failure, disagreement, note) |
| `ivik_alpha_reader_ttft_seconds`, `ivik_alpha_reader_duration_seconds`, `ivik_alpha_reader_tokens_per_second` (histograms) | `backend` |
| `ivik_alpha_reader_tokens_total`, `ivik_alpha_reader_answers_total` | `backend` (+ `abstained`, `truncated`, `timed_out`) |

A query whose answer is withheld because a delivered memory was deleted
logs `query invalidated by deletion` (`mode`, `deleted` count). Its
`generate` span carries `cancelled=true`.

Reader spans carry `assisted` (true when the request used
`assist: "assessment"`). `conflict_acknowledged` (verification v2.2) is
one of the `check` label values of
`ivik_alpha_verification_failed_checks_total`.
| `ivik_alpha_compile_duration_seconds` (histogram) | `trigger` |
| `ivik_alpha_compile_jobs_total` | `outcome` (done, retry, failed) |
| `ivik_alpha_artifact_fetches_total` | `source` (ram, disk, compiled) |
| `ivik_alpha_busy_rejections_total` | — |
| `ivik_alpha_store_records` (gauge) | `kind` (memories, tombstones, active_blocks, db_bytes) |
| `ivik_alpha_compile_queue` (gauge) | `state` |
| `ivik_alpha_artifact_cache_bytes` (gauge) | `tier` (disk, ram) |
| `ivik_alpha_component_ready` (gauge, 0/1) | `component` |
| `ivik_alpha_process_rss_bytes` (gauge) | — |

## Logs

Fixed messages with allow-listed attributes, in the trace context when
inside a span. They go to Loki over OTLP and to the journal (`journalctl
--user -u ivik-alpha`): `service started`, `service stopped`,
`reader ready|failed` (with `seconds` to load), `neural ready|failed`,
`backend failed`, `internal error`, `compile job failed` (with
`error.type`, `attempts`).

## Verified on Weaver (2026-12-13)

An isolated smoke instance (`otel_instance=smoke`, temporary store, port
8197) ran adds, a merge, queries in all four modes, a query carrying a
`traceparent`, a not-found inspect and a deletion. Then:

- **Prometheus.** Every counter matched the script: 4 adds (1 merged), 5
  queries by mode and status, verification outcomes per backend, reader
  time-to-first-token counts, 3 compile jobs (2 background, 1 inline),
  artifact fetches by source.
- **Jaeger.** The trace with the given id contained `POST /v1/query`,
  whose parent was the incoming span id, then `evidence`,
  `reader.neural` (`artifacts.fetch`, `assemble`, `generate`) and
  `verify`.
- **Loki.** Lifecycle records for both the `weaver` and the `smoke`
  instance.
- **Privacy sweep.** Everything the three backends held for `ivik-alpha`
  (87 KB, 157 trace-id fields, plus all Prometheus label values) was
  searched for the smoke run's fictional names and values and for
  `m_…`/`t_…` ids. Nothing was found.

The smoke data stays in the stack, labelled `instance="smoke"` /
`service_instance_id="smoke"`.
