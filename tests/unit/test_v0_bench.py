import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REQUIRED_OPERATIONS = (
    "put_new",
    "put_update",
    "delete",
    "evidence_cold",
    "evidence_warm",
    "assess_cold",
    "assess_warm",
    "index_rebuild",
)


class TestV0Bench(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "configured_store"
        self.sock = self.root / "configured.sock"
        self.token = self.root / "configured.token"
        self.metrics = self.root / "configured.metrics"
        self.env = dict(
            os.environ,
            IVIK_V0_STORE=str(self.store),
            IVIK_V0_SOCKET=str(self.sock),
            IVIK_V0_TOKEN_FILE=str(self.token),
            IVIK_V0_METRICS_FILE=str(self.metrics),
        )

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "ivik.py", *args],
            cwd=os.getcwd(),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_bench_report_schema_and_isolation(self):
        out = self.root / "report.json"
        res = self.run_cli(
            "bench",
            "--out",
            str(out),
            "--sources",
            "5",
            "--clients",
            "2",
            "--requests",
            "10",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        self.assertEqual(
            res.stdout,
            f"BENCH sources=5 clients=2 requests=10 out={out}\n",
        )

        # Configured store, socket, token, and metrics files must remain untouched.
        self.assertFalse(self.store.exists())
        self.assertFalse(self.sock.exists())
        self.assertFalse(self.token.exists())
        self.assertFalse(self.metrics.exists())

        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["errors"], 0)
        self.assertEqual(data["corpus"]["sources"], 5)
        self.assertGreater(data["corpus"]["bytes"], 0)
        self.assertEqual(data["workload"], {"clients": 2, "requests": 10})

        hw = data["hardware"]
        for key in ("platform", "machine", "python", "cpu_count", "memory_bytes"):
            self.assertIn(key, hw)
        self.assertIsInstance(hw["cpu_count"], int)
        self.assertGreaterEqual(hw["cpu_count"], 1)
        self.assertIsInstance(hw["memory_bytes"], int)
        self.assertGreaterEqual(hw["memory_bytes"], 0)

        ops = data["operations"]
        self.assertEqual(set(ops.keys()), set(REQUIRED_OPERATIONS))
        for name in REQUIRED_OPERATIONS:
            stat = ops[name]
            self.assertEqual(set(stat.keys()), {"count", "p50_ms", "p95_ms", "p99_ms", "max_ms"})
            self.assertGreaterEqual(stat["count"], 1)
            self.assertGreaterEqual(stat["p50_ms"], 0.0)
            self.assertLessEqual(stat["p50_ms"], stat["p95_ms"])
            self.assertLessEqual(stat["p95_ms"], stat["p99_ms"])
            self.assertLessEqual(stat["p99_ms"], stat["max_ms"])

        self.assertEqual(ops["put_new"]["count"], 5)
        self.assertEqual(ops["evidence_warm"]["count"], 10)
        self.assertEqual(ops["assess_warm"]["count"], 10)

        tp = data["throughput"]
        self.assertGreater(tp["evidence_rps"], 0.0)
        self.assertGreater(tp["assess_rps"], 0.0)

        st = data["storage"]
        self.assertGreater(st["index_bytes"], 0)
        self.assertGreaterEqual(st["store_bytes"], st["index_bytes"])

        self.assertIsInstance(data["limitations"], list)
        self.assertTrue(len(data["limitations"]) >= 1)
        self.assertTrue(all(isinstance(item, str) and item for item in data["limitations"]))

    def test_bench_leaves_existing_configured_files_unchanged(self):
        self.store.mkdir()
        sentinel = self.store / "sentinel.txt"
        sentinel.write_text("keep-me", encoding="utf-8")
        self.token.write_text("a" * 64 + "\n", encoding="utf-8")
        os.chmod(self.token, 0o600)

        out = self.root / "min.json"
        res = self.run_cli(
            "bench", "--out", str(out), "--sources", "1", "--clients", "1", "--requests", "1"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["errors"], 0)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep-me")
        self.assertEqual(self.token.read_text(encoding="utf-8"), "a" * 64 + "\n")

    def test_bench_invalid_arguments(self):
        out = str(self.root / "bad.json")
        cases = [
            (["--sources", "0"], "error: invalid --sources\n"),
            (["--sources", "10001"], "error: invalid --sources\n"),
            (["--sources", "abc"], "error: invalid --sources\n"),
            (["--clients", "0"], "error: invalid --clients\n"),
            (["--clients", "65"], "error: invalid --clients\n"),
            (["--clients", "xyz"], "error: invalid --clients\n"),
            (["--requests", "0"], "error: invalid --requests\n"),
            (["--requests", "100001"], "error: invalid --requests\n"),
            (["--requests", "-3"], "error: invalid --requests\n"),
        ]
        for extra, expected_err in cases:
            res = self.run_cli("bench", "--out", out, *extra)
            self.assertEqual(res.returncode, 2, extra)
            self.assertEqual(res.stdout, "")
            self.assertEqual(res.stderr, expected_err)
            self.assertFalse(Path(out).exists())


if __name__ == "__main__":
    unittest.main()
