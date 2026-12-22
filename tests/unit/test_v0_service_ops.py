"""Operational checks over the real Unix socket."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
import shutil
import signal
import time

from test_v0_service import ServiceCase, bundle, record


class ServiceOpsTests(ServiceCase):
    def test_admission_and_drain(self):
        self.env.update(IVIK_V0_MAX_CONCURRENCY="1", IVIK_V0_LOCK_TIMEOUT="2")
        server = self.start()
        fd = os.open(self.store, os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.request, "PUT", "/v1/sources/a", {"text": "hello"})
            try:
                deadline = time.monotonic() + 1
                while "ivik_v0_in_flight_requests 2\n" not in self.cli("api", "GET", "/v1/metrics"):
                    self.assertLess(time.monotonic(), deadline)
                self.assertError(self.request("GET", "/v1/sources"), 503, "overloaded")
                self.assertEqual(self.request("GET", "/v1/health/live")[0], 200)
                server.terminate()
                time.sleep(0.15)
                self.assertIsNone(server.poll())
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
            self.assertEqual(pending.result()[0], 201)
        self.assertEqual(server.wait(5), 0)
        self.assertFalse(os.path.exists(self.sock))
        self.assertTrue(self.cli("source", "show", "a").endswith("\nhello\n"))

    def test_busy(self):
        self.env.update(IVIK_V0_LOCK_TIMEOUT="0.05", IVIK_V0_METRICS_FILE=str(self.root))
        server = self.start()
        fd = os.open(self.store, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.assertError(self.request("GET", "/v1/sources"), 503, "busy", "store busy")
        finally:
            os.close(fd)
        self.assertEqual(self.request("GET", "/v1/sources")[0], 200)
        self.stop(server, signal.SIGINT)

    def ready(self, status, state):
        code, data = self.request("GET", "/v1/health/ready")
        self.assertEqual((code, data["store"]), (status, state))
        return data

    def test_recovery(self):
        self.put_cli("a", "hello")
        self.cli("evidence", "hello")
        orphan = self.store / "sources/b/1.txt"
        orphan.parent.mkdir()
        orphan.write_text("orphan")
        tmp = orphan.parent / ".tmp-leftover"
        tmp.touch()
        with (self.store / "ledger.jsonl").open("a") as ledger:
            ledger.write('{"event":"delete_pending","id":"a"}\n')
        self.start()
        self.assertEqual(self.ready(200, "orphans")["deleted"], 1)
        self.assertFalse(tmp.exists())
        self.assertFalse((self.store / "index").exists())
        self.assertFalse((self.store / "sources/a").exists())
        self.assertEqual(self.request("GET", "/v1/check")[1]["orphans"], ["sources/b/1.txt"])
        self.assertError(self.request("GET", "/v1/sources/a"), 410, "deleted")
        shutil.rmtree(orphan.parent)
        self.ready(200, "ok")

    def test_unavailable(self):
        if os.geteuid() == 0:
            self.skipTest("root bypasses file permissions")
        self.put_cli("a", "hello")
        self.start()
        revision = self.store / "sources/a/1.txt"
        revision.chmod(0)
        try:
            self.ready(503, "unavailable")
            self.assertError(self.request("GET", "/v1/sources/a"), 503, "unavailable")
        finally:
            revision.chmod(0o600)
        self.ready(200, "ok")

    def test_incomplete(self):
        if os.geteuid() == 0:
            self.skipTest("root bypasses directory permissions")
        self.put_cli("a", "hello")
        directory = self.store / "sources/a"
        server = self.start()
        directory.chmod(0o500)
        try:
            self.assertError(self.request("DELETE", "/v1/sources/a"), 500, "incomplete")
            self.stop(server)
            self.start()
            self.ready(503, "incomplete")
            self.assertError(self.request("GET", "/v1/sources/a"), 410, "deleted")
        finally:
            directory.chmod(0o700)
        self.assertEqual(self.request("DELETE", "/v1/sources/a")[1]["result"], "deleted")
        self.ready(200, "ok")

    def test_metrics_and_corruption(self):
        metrics = self.root / "export"
        self.env["IVIK_V0_METRICS_FILE"] = str(metrics)
        server = self.start()
        self.assertIn("ivik_v0_store_healthy 1", metrics.read_text())
        path = "/v1/sources/private-id"
        self.request("PUT", path, {"text": "secretphrase"})
        assessed = self.request("POST", "/v1/assess", {
            "subject": "s", "relation": "r",
            "bundle": bundle(record("1", "privatevalue", "private-id", 1)),
        })
        self.assertEqual(assessed[1]["value"], "privatevalue")

        def query():
            return self.request("POST", "/v1/evidence", {"query": "secretphrase"})

        first = query()
        self.assertEqual(first[0], 200)
        self.assertEqual(query(), first)
        shutil.rmtree(self.store / "index")
        self.assertEqual(query(), first)
        (self.store / "sources/private-id/1.txt").write_text("changed")
        self.ready(503, "corrupt")
        self.assertEqual(self.request("GET", "/v1/check")[1]["corrupt"],
                         [{"id": "private-id", "revision": 1}])
        output = self.cli("api", "GET", "/v1/metrics")
        self.stop(server)
        logs = server.stderr.read()
        self.assertEqual(len(logs.splitlines()), 8)
        for line in logs.splitlines():
            self.assertEqual(json.loads(line)["event"], "request")
        for text in (output, metrics.read_text()):
            self.assertIn("ivik_v0_index_builds_total 2", text)
            self.assertIn("ivik_v0_store_healthy 0", text)
            self.assertIn('ivik_v0_requests_total{route="evidence",outcome="ok"} 3', text)
            self.assertIn('ivik_v0_request_duration_seconds_bucket{route="evidence",le="+Inf"} 3', text)
            for private in ("secretphrase", "privatevalue", "private-id", self.token_file.read_text().strip()):
                self.assertNotIn(private, text + logs)
        (self.store / "ledger.jsonl").write_text("{")
        self.start()
        self.assertEqual(self.ready(503, "corrupt")["sources"], 0)
        self.assertError(self.request("PUT", path, {"text": "x"}), 500, "corrupt")
