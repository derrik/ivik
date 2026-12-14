"""Telemetry: signals are produced, trace context is continued, and no
personal content or memory identifier ever leaves in a span, metric or
log (in-memory exporters; nothing is sent anywhere)."""
import contextlib
import json
import re
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest
from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import \
    InMemorySpanExporter

from ivik_alpha import config, query, service
from ivik_alpha import telemetry as tel

SECRETS = ["Zephyrine", "quillwort", "Obsidian Lantern", "mauve-falcon",
           "Brannoch", "sentinel answer text"]
ID = re.compile(r"\b[mt]_[0-9a-f]{12}\b")


class FakeReader:
    state = "ready"
    waiting = 0
    identity = {}

    @contextlib.contextmanager
    def turn(self):
        yield

    def answer_text(self, docs, q, deadline=None, cancel=None):
        return {"text": "Zephyrine likes quillwort, sentinel answer text.",
                "ttft_s": 0.1, "total_s": 0.5, "new_tokens": 9,
                "prompt_tokens": 50, "tok_per_s": 20.0, "timed_out": False,
                "truncated": False}


class FakeNeural(FakeReader):
    wake = threading.Event()

    def disk_usage(self):
        return {"bytes": 1024, "ram_bytes": 512}

    def answer(self, mems, q, deadline=None, cancel=None):
        out = self.answer_text(None, q)
        out.update(prepare_s=0.01, artifacts={"ram": len(mems)})
        return out


@pytest.fixture
def running(tmp_path):
    spans, logs = InMemorySpanExporter(), InMemoryLogRecordExporter()
    metrics = InMemoryMetricReader()
    cfg = config.load({"data_dir": str(tmp_path), "load_reader": False,
                       "token_file": str(tmp_path / "token"),
                       "port": 0})
    assert tel.init(cfg, spans, metrics, logs)
    svc = service.Service(cfg)
    svc.reader, svc.neural = FakeReader(), FakeNeural()
    tel.observe(svc)
    service.Handler.svc = svc
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield svc, httpd.server_address[1], spans, metrics, logs
    httpd.shutdown()
    tel.shutdown()
    svc.store.close()


def call(port, svc, method, path, body=None, headers=None):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method=method,
        data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Authorization", "Bearer " + svc.token)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def dump_all(spans, metrics, logs):
    tp, mp, lp = tel.S.providers
    tp.force_flush()
    lp.force_flush()
    m = metrics.get_metrics_data().to_json()
    s = [json.loads(x.to_json()) for x in spans.get_finished_spans()]
    lg = [json.loads(x.to_json()) for x in logs.get_finished_logs()]
    return s, json.loads(m), lg


def test_no_content_or_ids_in_any_signal(running):
    svc, port, spans, metrics, logs = running
    code, out = call(port, svc, "POST", "/v1/memories", {
        "text": "Zephyrine's favourite herb is quillwort.",
        "subject": "Zephyrine", "attribute": "herb", "value": "quillwort",
        "source": {"system": "lisa", "ref": "mauve-falcon/7"}})
    mid = out["result"]["id"]
    call(port, svc, "POST", "/v1/memories", {"memories": [
        {"text": "Obsidian Lantern is a pub in Brannoch."},
        {"text": ""}]})
    call(port, svc, "POST", "/v1/memories",              # error echoes input
         {"text": "x", "observed_at": "Brannoch o'clock"})
    for mode in ("evidence", "text", "neural", "compare"):
        code, q = call(port, svc, "POST", "/v1/query", {
            "question": "What herb does Zephyrine like?", "mode": mode,
            "subject": "Zephyrine", "attribute": "herb",
            "presumed": "quillwort"})
        assert code == 200, q
    call(port, svc, "GET", "/v1/memories/" + mid)
    call(port, svc, "GET", "/v1/memories?subject=Zephyrine")
    call(port, svc, "GET", "/v1/memories/m_0123456789ab")  # 404 with id
    code, d = call(port, svc, "POST", "/v1/delete", {"ids": [mid],
                                                     "block_future": True})
    tomb = d["result"]["tombstones"][0]
    call(port, svc, "POST", "/v1/blocks/%s/lift" % tomb)
    call(port, svc, "GET", "/v1/export")
    tel.event("probe", 20, subject="Zephyrine", text="quillwort")  # dropped
    s, m, lg = dump_all(spans, metrics, logs)
    blob = json.dumps([s, m, lg])
    for secret in SECRETS:
        assert secret not in blob, secret
    assert not ID.search(blob), ID.search(blob).group(0)
    assert mid not in blob and tomb not in blob

    names = {x["name"] for x in s}
    for want in ("POST /v1/memories", "POST /v1/query",
                 "GET /v1/memories/{id}", "POST /v1/blocks/{id}/lift",
                 "evidence", "reader.text", "reader.neural", "verify"):
        assert want in names, want
    metric_names = {mm["name"] for rm in m["resource_metrics"]
                    for sm in rm["scope_metrics"] for mm in sm["metrics"]}
    for want in ("ivik_alpha.requests", "ivik_alpha.request.duration",
                 "ivik_alpha.ingest", "ivik_alpha.query.status",
                 "ivik_alpha.verification", "ivik_alpha.reader.ttft",
                 "ivik_alpha.forgotten", "ivik_alpha.store.records",
                 "ivik_alpha.compile.queue", "ivik_alpha.process.rss"):
        assert want in metric_names, want


def test_incoming_trace_context_is_continued(running):
    svc, port, spans, metrics, logs = running
    trace_id, parent = "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7"
    call(port, svc, "POST", "/v1/query",
         {"subject": "nobody", "attribute": "x"},
         headers={"traceparent": "00-%s-%s-01" % (trace_id, parent)})
    s, _, _ = dump_all(spans, metrics, logs)
    server = [x for x in s if x["name"] == "POST /v1/query"][0]
    assert server["context"]["trace_id"] == "0x" + trace_id
    assert server["parent_id"] == "0x" + parent
    child = [x for x in s if x["name"] == "evidence"][0]
    assert child["context"]["trace_id"] == "0x" + trace_id


def test_clean_allows_only_listed_values():
    assert tel._clean({"status": "known", "mode": "Zephyrine",
                       "subject": "x", "memories.delivered": 3,
                       "abstained": "yes", "error.type": "KeyError",
                       "outcome": "pass"}) == {
        "status": "known", "memories.delivered": 3,
        "error.type": "KeyError", "outcome": "pass"}
