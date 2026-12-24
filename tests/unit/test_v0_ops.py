"""Snapshots and metrics (ivik/v0/ops.py), through the CLI against a real service."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import socket
import threading
import time
import unittest

from test_v0_service import REPO, ServiceCase

from ivik.v0 import ops

NAME = r"ivik-v0-\d{8}T\d{6}Z"


class OpsCase(ServiceCase):
    def setUp(self):
        super().setUp()
        self.backups, self.metrics = self.root / "backups", self.root / "v0.prom"
        self.env.update(IVIK_V0_BACKUPS=str(self.backups), IVIK_V0_METRICS_FILE=str(self.metrics))

    def names(self):
        return sorted(d.name for d in self.backups.iterdir() if not d.name.startswith("."))


class SnapshotTests(OpsCase):
    def setUp(self):
        super().setUp()
        text = self.root / "a.txt"
        text.write_text("hello\n")
        self.cli("source", "put", "a", "--file", text)

    def test_snapshot_restores_to_the_same_text(self):
        out = self.cli("snapshot")
        self.assertRegex(out, rf"^SNAPSHOT {NAME} sources=1 revisions=1 deleted=0 expired=0\n$")
        snap = self.backups / self.names()[0]
        manifest = json.loads((snap / "manifest.json").read_text())
        self.assertEqual(manifest["tool"], "ivik/v0")
        self.assertIn("snapshot/ledger.jsonl", manifest["files"])
        self.assertEqual(self.backups.stat().st_mode & 0o777, 0o700)
        self.env["IVIK_V0_STORE"] = str(self.root / "restored")
        self.cli("restore", "--from", snap / "snapshot")
        self.assertTrue(self.cli("source", "show", "a").endswith("\nhello\n"))

    def test_it_works_while_the_service_runs(self):
        self.start()
        self.cli("snapshot")
        first = self.names()
        self.assertIn("expired=1", self.cli("snapshot"))
        self.assertEqual((len(first), len(self.names())), (1, 1))
        self.assertGreater(self.names(), first)

    def test_only_its_own_expired_snapshots_go(self):
        def old(name, tool):
            (self.backups / name).mkdir(parents=True)
            (self.backups / name / "manifest.json").write_text(json.dumps({"tool": tool}))
        for day in range(1, 10):
            old(f"ivik-v0-202001{day:02}T000000Z", "workbench/ivik-v0" if day % 2 else "ivik/v0")
        old("ivik-v0-20200109T120000Z", "ivik/v0")
        old("ivik-v0-20190101T000000Z", "someone else")
        (self.backups / "notes").mkdir()
        self.cli("snapshot")
        kept = self.names()
        self.assertIn("notes", kept)
        self.assertIn("ivik-v0-20190101T000000Z", kept)
        days = [n for n in kept if n.startswith("ivik-v0-2020")]
        self.assertEqual(days, [f"ivik-v0-202001{d:02}T000000Z" for d in range(4, 9)] + ["ivik-v0-20200109T120000Z"])

    def test_a_damaged_store_leaves_no_snapshot_and_drops_none(self):
        self.cli("snapshot")
        before = self.names()
        next(self.store.glob("sources/a/*.txt")).write_text("changed")
        code, _, err = self.run_cli("snapshot")
        self.assertNotEqual(code, 0)
        self.assertIn("not healthy", err)
        self.assertEqual(self.names(), before)
        self.assertEqual([d for d in self.backups.iterdir() if d.name.startswith(".partial")], [])


class Collector(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class MetricsTests(OpsCase):
    def setUp(self):
        super().setUp()
        self.collector = HTTPServer(("127.0.0.1", 0), Collector)
        self.collector.got = []
        threading.Thread(target=self.collector.serve_forever, daemon=True).start()
        self.addCleanup(self.collector.server_close)
        self.addCleanup(self.collector.shutdown)
        self.env["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://127.0.0.1:%d" % self.collector.server_port

    def sent(self):
        path, payload = self.collector.got.pop()
        self.assertEqual(path, "/v1/metrics")
        scope = payload["resourceMetrics"][0]["scopeMetrics"][0]
        return {m["name"]: m for m in scope["metrics"]}

    def test_a_running_service(self):
        self.start()
        self.request("PUT", "/v1/sources/private-name", {"text": "private text"})
        self.cli("snapshot")
        self.assertRegex(self.cli("push-metrics"), r"^METRICS sent=\d+ held_back=0 fresh=yes collector=200\n$")
        raw = json.dumps(self.collector.got[-1])
        for private in ("private", self.token_file.read_text().strip(), str(self.root)):
            self.assertNotIn(private, raw)
        sent = self.sent()
        self.assertEqual({n for n in ops.ALLOWED if n.removesuffix("_total") not in sent}, set())
        self.assertEqual(sent["ivik_v0_store_healthy"]["gauge"]["dataPoints"][0]["asDouble"], 1)
        self.assertLess(sent["ivik_v0_backup_age_seconds"]["gauge"]["dataPoints"][0]["asDouble"], 60)
        self.assertTrue(sent["ivik_v0_requests"]["sum"]["isMonotonic"])
        for row in sent["ivik_v0_request_duration_seconds"]["histogram"]["dataPoints"]:
            self.assertEqual(sum(map(int, row["bucketCounts"])), int(row["count"]))

    def test_an_idle_service_is_not_stale(self):
        self.start()
        self.cli("push-metrics")
        os.utime(self.metrics, (time.time() - 9999,) * 2)
        self.assertIn("fresh=yes", self.cli("push-metrics"))

    def test_a_stopped_service_sends_only_its_age(self):
        self.stop(self.start())
        os.utime(self.metrics, (time.time() - 9999,) * 2)
        code, out, _ = self.run_cli("push-metrics")
        self.assertEqual(code, 1)
        self.assertIn("fresh=no", out)
        sent = self.sent()
        self.assertEqual(list(sent), ["ivik_v0_metrics_age_seconds"])
        self.assertGreater(sent["ivik_v0_metrics_age_seconds"]["gauge"]["dataPoints"][0]["asDouble"], 9000)

    def test_a_stuck_service_does_not_hang_the_job(self):
        self.token_file.write_text("x" * 40)
        self.token_file.chmod(0o600)
        with socket.socket(socket.AF_UNIX) as deaf:
            deaf.bind(self.sock)
            deaf.listen()
            start = time.monotonic()
            code, _, _ = self.run_cli("push-metrics")
        self.assertEqual(code, 1)
        self.assertLess(time.monotonic() - start, 15)

    def test_it_only_talks_to_this_machine(self):
        self.env["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://example.com:4318"
        code, _, err = self.run_cli("push-metrics")
        self.assertEqual((code, "not on this machine" in err), (2, True))

    def test_unknown_metrics_and_labels_are_held_back(self):
        text = ('# TYPE ivik_v0_requests_total counter\nivik_v0_requests_total{route="a",outcome="ok"} 1\n'
                'ivik_v0_requests_total{route="a",outcome="ok",source="secret"} 1\n'
                "# TYPE ivik_v0_new gauge\nivik_v0_new 1\n# TYPE ivik_v0_store_healthy gauge\nivik_v0_store_healthy 1\n")
        metrics, held = ops.to_otlp(text, 1)
        self.assertEqual([m["name"] for m in metrics], ["ivik_v0_store_healthy"])
        self.assertEqual(held, {"ivik_v0_requests_total", "ivik_v0_new"})


class DeployFilesTests(unittest.TestCase):
    def test_units_run_commands_that_exist_and_never_a_checkout(self):
        help_text = (REPO / "ivik" / "cli.py").read_text()
        for unit in (REPO / "deploy").glob("*.service"):
            text = unit.read_text()
            self.assertNotIn("Code/", text)
            self.assertIn("WorkingDirectory=%h/.local/lib/ivik/current\n", text)
            for command in re.findall(r'ivik\.py" ([\w-]+)', text):
                self.assertIn(f'sub.add_parser("{command}"', help_text)
        for timer in (REPO / "deploy").glob("*.timer"):
            self.assertTrue(timer.with_suffix(".service").is_file())
