"""Operational telemetry: OpenTelemetry traces, metrics and logs.

Exported over OTLP/HTTP to the collector Weaver already runs
(Workbench's ``otel-collector``: traces to Jaeger, metrics to
Prometheus, logs to Loki). Incoming W3C ``traceparent`` headers are
honoured, so a call from Lisa (whose httpx client is instrumented)
continues Lisa's trace.

Privacy rule: telemetry carries **no personal content and no memory
identifiers**. No memory text, subject, attribute, value, question,
answer, memory or tombstone id, token, or exception message (which may
echo input) is ever recorded. Every attribute goes through ``_clean``,
which keeps only allow-listed keys with numeric, boolean or
allow-listed enumeration values. Routes are recorded as templates
(``/v1/memories/{id}``), never as paths.

When disabled (``otel_enabled: false``) or if the SDK is missing,
everything here is a no-op.
"""

import contextlib
import json
import logging
import time

from ivik_alpha import __version__

log = logging.getLogger("ivik_alpha")

# -- allow-lists ----------------------------------------------------------------
ENUMS = {
    "operation": {"health", "status", "doctor", "add", "list", "inspect",
                  "delete", "lift_block", "query", "export", "unknown"},
    "outcome": {"ok", "client_error", "unauthorized", "not_found",
                "unavailable", "error", "added", "revised", "merged",
                "suppressed", "rejected", "pass", "fail", "disagrees",
                "not_applicable", "not_checked", "done", "retry", "failed",
                "invalidated_by_deletion"},
    "reason": {"source_deleted", "observed_before_deletion", "blocked",
               "none"},
    "origin": {"explicit", "automatic"},
    "mode": {"evidence", "text", "neural", "compare"},
    "backend": {"text", "neural"},
    "status": {"known", "inferred", "uncertain", "conflicting",
               "false_premise", "unknown", "evidence"},
    "verify": {"none", "light", "contract"},
    "check": {"citations_delivered", "answer_cites_source",
              "citations_visible", "conflict_not_resolved_silently",
              "conflict_acknowledged",
              "uses_only_established_values", "states_established_value",
              "cites_queried_evidence", "abstention_consistent",
              "does_not_affirm_false_premise", "addresses_queried_key",
              "rejects_false_premise", "link_consistent",
              "no_evidence_for_queried_key", "values_bound_to_subject",
              "hedged_values_reported_as_uncertain", "other"},
    "severity": {"failure", "disagreement", "note"},
    "source": {"ram", "disk", "compiled"},
    "trigger": {"background", "inline"},
    "component": {"reader", "neural"},
    "state": {"not_loaded", "loading", "ready", "failed", "disabled",
              "pending", "running", "done"},
    "error.type": None,          # exception class name (checked below)
    "http.request.method": {"GET", "POST", "DELETE"},
    "http.route": {"/v1/health", "/v1/status", "/v1/doctor", "/v1/memories",
                   "/v1/memories/{id}", "/v1/delete",
                   "/v1/blocks/{id}/lift", "/v1/query", "/v1/export",
                   "unmatched"},
}
NUMERIC = {"http.response.status_code", "memories.retrieved",
           "memories.delivered", "memories.withheld", "assessments",
           "batch.size", "deleted", "tokens.prompt", "tokens.new",
           "ttft_s", "tokens_per_s", "artifacts", "attempts", "seconds"}
BOOLEAN = {"abstained", "truncated", "timed_out", "block_future",
           "cancelled", "invalidated", "assisted",
           "replayed", "capabilities.ablated", "same_values"}


def _clean(attrs):
    out = {}
    for k, v in attrs.items():
        if v is None:
            continue
        if k in BOOLEAN and isinstance(v, bool):
            out[k] = v
        elif k in NUMERIC and isinstance(v, (int, float)) and \
                not isinstance(v, bool):
            out[k] = v
        elif k in ENUMS:
            allowed = ENUMS[k]
            v = str(v)
            if allowed is None:
                if v.isidentifier() and len(v) <= 64:
                    out[k] = v
            elif v in allowed:
                out[k] = v
    return out


# -- state ----------------------------------------------------------------------
class _State:
    enabled = False
    tracer = None
    meter = None
    providers = ()
    inst = {}


S = _State()


def init(cfg, span_exporter=None, metric_reader=None, log_exporter=None):
    """Configure providers. Exporters may be injected (tests); by default
    OTLP/HTTP to ``cfg['otel_endpoint']``."""
    if not cfg.get("otel_enabled", True):
        return False
    try:
        from opentelemetry.logs import SeverityNumber
        from opentelemetry.sdk.logs import LoggerProvider
        from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import \
            PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as exc:
        log.warning("telemetry disabled: missing %s", exc.name)
        return False
    ep = cfg.get("otel_endpoint", "http://localhost:4318").rstrip("/")
    if span_exporter is None:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import \
            OTLPSpanExporter
        span_exporter = OTLPSpanExporter(endpoint=ep + "/v1/traces")
    if metric_reader is None:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import \
            OTLPMetricExporter
        metric_reader = PeriodicExportingMetricReader(
            OTLPMetricExporter(endpoint=ep + "/v1/metrics"),
            export_interval_millis=int(cfg.get("otel_metric_interval_s", 15)
                                       * 1000))
    if log_exporter is None:
        from opentelemetry.exporter.otlp.proto.http.log_exporter import \
            OTLPLogExporter
        log_exporter = OTLPLogExporter(endpoint=ep + "/v1/logs")
    res = Resource.create({"service.name": "ivik-alpha",
                           "service.version": __version__,
                           "service.namespace": "ivik",
                           "service.instance.id": str(
                               cfg.get("otel_instance", "weaver"))})
    tp = TracerProvider(resource=res)
    tp.add_span_processor(BatchSpanProcessor(span_exporter))
    mp = MeterProvider(resource=res, metric_readers=[metric_reader])
    lp = LoggerProvider(resource=res)
    lp.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
    S.logger = lp.get_logger("ivik_alpha", __version__)
    S.severity = {logging.INFO: SeverityNumber.INFO,
                  logging.WARNING: SeverityNumber.WARN,
                  logging.ERROR: SeverityNumber.ERROR}
    S.tracer = tp.get_tracer("ivik_alpha", __version__)
    S.meter = mp.get_meter("ivik_alpha", __version__)
    S.providers = (tp, mp, lp)
    S.inst = _instruments(S.meter)
    S.enabled = True
    return True


def shutdown():
    if not S.enabled:
        return
    for p in S.providers:
        try:
            p.force_flush()
            p.shutdown()
        except Exception:
            pass
    S.enabled = False


def _instruments(m):
    c, h = m.create_counter, m.create_histogram
    return {
        "requests": c("ivik_alpha.requests", description="API requests"),
        "request_duration": h("ivik_alpha.request.duration", unit="s"),
        "ingest": c("ivik_alpha.ingest", description="memory submissions "
                    "by outcome"),
        "forget": c("ivik_alpha.forgotten", description="memories forgotten"),
        "query_status": c("ivik_alpha.query.status"),
        "verification": c("ivik_alpha.verification"),
        "verification_checks": c("ivik_alpha.verification.failed_checks",
                                 description="failed verification checks "
                                 "by check name and severity"),
        "reader_ttft": h("ivik_alpha.reader.ttft", unit="s"),
        "reader_duration": h("ivik_alpha.reader.duration", unit="s"),
        "reader_tps": h("ivik_alpha.reader.tokens_per_second"),
        "reader_tokens": c("ivik_alpha.reader.tokens"),
        "reader_answers": c("ivik_alpha.reader.answers"),
        "compile_duration": h("ivik_alpha.compile.duration", unit="s"),
        "compile_jobs": c("ivik_alpha.compile.jobs"),
        "artifact_fetch": c("ivik_alpha.artifact.fetches"),
        "rejections": c("ivik_alpha.busy_rejections"),
    }


def count(name, value=1, **attrs):
    if S.enabled:
        S.inst[name].add(value, _clean(attrs))


def record(name, value, **attrs):
    if S.enabled:
        S.inst[name].record(value, _clean(attrs))


def observe(svc):
    """Gauges read from the running service at each export."""
    if not S.enabled:
        return
    from opentelemetry.metrics import Observation

    def store_obs(options):
        st = svc.store.stats()
        yield Observation(st["memories"], {"kind": "memories"})
        yield Observation(st["tombstones"], {"kind": "tombstones"})
        yield Observation(st["active_blocks"], {"kind": "active_blocks"})
        yield Observation(st["db_bytes"], {"kind": "db_bytes"})

    def queue_obs(options):
        q = svc.store.stats()["compile_queue"]
        for state in ("pending", "running", "done", "failed"):
            yield Observation(q.get(state, 0), {"state": state})

    def cache_obs(options):
        n = svc.neural
        if n is not None and n.state == "ready":
            u = n.disk_usage()
            yield Observation(u["bytes"], {"tier": "disk"})
            yield Observation(u["ram_bytes"], {"tier": "ram"})

    def ready_obs(options):
        for comp, obj in (("reader", svc.reader), ("neural", svc.neural)):
            state = "disabled" if obj is None else obj.state
            yield Observation(1 if state == "ready" else 0,
                              {"component": comp})

    def rss_obs(options):
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS"):
                    yield Observation(int(line.split()[1]) * 1024)

    m = S.meter
    m.create_observable_gauge("ivik_alpha.store.records", [store_obs])
    m.create_observable_gauge("ivik_alpha.compile.queue", [queue_obs])
    m.create_observable_gauge("ivik_alpha.artifact.cache_bytes", [cache_obs],
                              unit="By")
    m.create_observable_gauge("ivik_alpha.component.ready", [ready_obs])
    m.create_observable_gauge("ivik_alpha.process.rss", [rss_obs], unit="By")


# -- tracing ----------------------------------------------------------------------
@contextlib.contextmanager
def span(name, kind=None, context=None, **attrs):
    """A span (no-op when disabled). Yields an object with ``set(**a)``."""
    if not S.enabled:
        yield _NoSpan()
        return
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode
    k = getattr(trace.SpanKind, kind) if kind else trace.SpanKind.INTERNAL
    with S.tracer.start_as_current_span(
            name, context=context, kind=k, attributes=_clean(attrs),
            record_exception=False, set_status_on_exception=False) as sp:
        wrapper = _Span(sp)
        try:
            yield wrapper
        except BaseException as exc:
            sp.set_attribute("error.type", type(exc).__name__)
            sp.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            raise


class _NoSpan:
    def set(self, **attrs):
        pass

    def error(self, kind):
        pass


class _Span:
    def __init__(self, sp):
        self.sp = sp

    def set(self, **attrs):
        self.sp.set_attributes(_clean(attrs))

    def error(self, kind):
        from opentelemetry.trace import Status, StatusCode
        self.sp.set_attribute("error.type", kind)
        self.sp.set_status(Status(StatusCode.ERROR, kind))


def extract(headers):
    """Trace context from incoming W3C headers (None if disabled)."""
    if not S.enabled:
        return None
    from opentelemetry.trace.propagation.tracecontext import \
        TraceContextTextMapPropagator
    carrier = {k.lower(): v for k, v in headers.items()
               if k.lower() in ("traceparent", "tracestate")}
    return TraceContextTextMapPropagator().extract(carrier)


def event(msg, level=logging.INFO, **attrs):
    """A structured log record: a fixed message and cleaned attributes,
    to the journal (stderr) and, when enabled, to OTLP logs with the
    current trace context."""
    a = _clean(attrs)
    log.log(level, "%s %s", msg, json.dumps(a, sort_keys=True) if a else "")
    if S.enabled:
        S.logger.emit(body=msg, attributes=a,
                      severity_number=S.severity.get(level),
                      severity_text=logging.getLevelName(level))


class timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.s = time.perf_counter() - self.t0
