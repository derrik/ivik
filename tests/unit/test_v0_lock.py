"""Unit tests for IVIK V0 store-wide directory locking and private permissions."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from ivik.v0.errors import V0Error
from ivik.v0.store import SourceStore

REPO_ROOT = Path(__file__).resolve().parents[2]
IVIK_PY = str(REPO_ROOT / "ivik.py")


@contextmanager
def hold_external_dir_lock(directory: Path):
    """Hold an exclusive flock(2) on `directory` in a separate child process."""
    script = (
        "import fcntl, os, sys\n"
        "fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY)\n"
        "fcntl.flock(fd, fcntl.LOCK_EX)\n"
        "sys.stdout.write('LOCKED\\n')\n"
        "sys.stdout.flush()\n"
        "sys.stdin.readline()\n"
        "fcntl.flock(fd, fcntl.LOCK_UN)\n"
        "os.close(fd)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", script, str(directory)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        line = proc.stdout.readline()
        if line != "LOCKED\n":
            err = proc.stderr.read()
            raise RuntimeError(f"Lock helper failed: {line!r} stderr={err!r}")
        yield proc
    finally:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.write("UNLOCK\n")
                proc.stdin.flush()
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None and not stream.closed:
                stream.close()


class TestV0LockAndPermissions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.store = self.root / "store"
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()

    def _env(self, **extra):
        env = dict(os.environ)
        env["IVIK_V0_STORE"] = str(self.store)
        env["IVIK_HOME"] = str(self.root / "home")
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
        return env

    def run_cli(self, *args, env_extra=None, preexec_fn=None):
        env = self._env(**(env_extra or {}))
        return subprocess.run(
            [sys.executable, IVIK_PY, *[str(a) for a in args]],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            preexec_fn=preexec_fn,
        )

    def write_input(self, name: str, content: str) -> Path:
        p = self.inputs / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_ac1_lock_busy_all_commands_and_release(self):
        f1 = self.write_input("v1.txt", "alpha launch plan\n")
        f2 = self.write_input("v2.txt", "alpha launch plan updated\n")
        r_seed = self.run_cli("source", "put", "plan", "--file", f1)
        self.assertEqual(r_seed.returncode, 0, r_seed.stderr)

        records = self.write_input(
            "records.json",
            json.dumps(
                {
                    "scope": {"subjects": ["launch"], "relations": ["date"]},
                    "coverage": {"complete": True, "missing": []},
                    "records": [],
                }
            ),
        )
        records_incomplete = self.write_input(
            "records_inc.json",
            json.dumps(
                {
                    "scope": {"subjects": ["launch"], "relations": ["date"]},
                    "coverage": {"complete": False, "missing": ["plan"]},
                    "records": [],
                }
            ),
        )
        expected_err = f"error: store busy: {self.store}\n"
        before_ledger = (self.store / "ledger.jsonl").read_bytes()

        with hold_external_dir_lock(self.store):
            busy_commands = [
                ("source", "put", "plan", "--file", f2),
                ("source", "show", "plan"),
                ("source", "list"),
                ("source", "delete", "plan"),
                ("source", "check"),
                ("evidence", "launch"),
                ("assess", "--records", records, "--subject", "launch", "--relation", "date"),
            ]
            for cmd in busy_commands:
                res = self.run_cli(*cmd, env_extra={"IVIK_V0_LOCK_TIMEOUT": "0.3"})
                self.assertEqual(res.returncode, 2, f"cmd={cmd} stdout={res.stdout} stderr={res.stderr}")
                self.assertEqual(res.stdout, "", f"cmd={cmd}")
                self.assertEqual(res.stderr, expected_err, f"cmd={cmd}")

            # outside-scope and coverage-incomplete assess must NOT touch the store or lock
            res_oos = self.run_cli(
                "assess", "--records", records, "--subject", "other", "--relation", "date",
                env_extra={"IVIK_V0_LOCK_TIMEOUT": "0.3"},
            )
            self.assertEqual(res_oos.returncode, 0, res_oos.stderr)
            self.assertIn("REASON outside-scope\n", res_oos.stdout)

            res_inc = self.run_cli(
                "assess", "--records", records_incomplete, "--subject", "launch", "--relation", "date",
                env_extra={"IVIK_V0_LOCK_TIMEOUT": "0.3"},
            )
            self.assertEqual(res_inc.returncode, 0, res_inc.stderr)
            self.assertIn("REASON coverage-incomplete missing=plan\n", res_inc.stdout)

            # Nothing changed in the store while locked
            self.assertEqual((self.store / "ledger.jsonl").read_bytes(), before_ledger)
            self.assertFalse((self.store / "sources/plan/2.txt").exists())

        # After lock release, all commands succeed
        self.assertEqual(self.run_cli("source", "put", "plan", "--file", f2).returncode, 0)
        self.assertEqual(self.run_cli("source", "show", "plan").returncode, 0)
        self.assertEqual(self.run_cli("source", "list").returncode, 0)
        self.assertEqual(self.run_cli("source", "check").returncode, 0)
        self.assertEqual(self.run_cli("evidence", "launch").returncode, 0)
        self.assertEqual(
            self.run_cli(
                "assess", "--records", records, "--subject", "launch", "--relation", "date"
            ).returncode,
            0,
        )
        self.assertEqual(self.run_cli("source", "delete", "plan").returncode, 0)

    def test_ac1_invalid_lock_timeout(self):
        for bad in ("abc", "-1", "-0.1", "nan", "inf", "-inf", ""):
            res = self.run_cli("source", "list", env_extra={"IVIK_V0_LOCK_TIMEOUT": bad})
            self.assertEqual(res.returncode, 2, f"bad={bad!r}")
            self.assertEqual(res.stdout, "")
            self.assertEqual(res.stderr, f"error: invalid IVIK_V0_LOCK_TIMEOUT: {bad}\n")

    def test_ac2_waits_for_lock_then_succeeds(self):
        f1 = self.write_input("v1.txt", "initial content\n")
        f2 = self.write_input("v2.txt", "waiting content\n")
        self.assertEqual(self.run_cli("source", "put", "doc", "--file", f1).returncode, 0)

        with hold_external_dir_lock(self.store):
            proc = subprocess.Popen(
                [sys.executable, IVIK_PY, "source", "put", "doc", "--file", str(f2)],
                cwd=str(REPO_ROOT),
                env=self._env(IVIK_V0_LOCK_TIMEOUT="30"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            time.sleep(0.35)
            self.assertIsNone(proc.poll(), "put should still be waiting on the store lock")

        out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(out.startswith("STORED doc revision=2 "), out)

    def test_ac2_concurrent_puts_distinct_consecutive_revisions(self):
        n = 8
        files = [self.write_input(f"c{i}.txt", f"distinct payload {i}\n") for i in range(n)]
        procs = [
            subprocess.Popen(
                [sys.executable, IVIK_PY, "source", "put", "shared", "--file", str(f)],
                cwd=str(REPO_ROOT),
                env=self._env(IVIK_V0_LOCK_TIMEOUT="30"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for f in files
        ]
        revisions = []
        for proc in procs:
            out, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, f"stderr={err!r} stdout={out!r}")
            self.assertEqual(err, "")
            self.assertTrue(out.startswith("STORED shared revision="), out)
            rev_token = out.split()[2]
            revisions.append(int(rev_token.split("=")[1]))

        self.assertEqual(sorted(revisions), list(range(1, n + 1)))
        chk = self.run_cli("source", "check")
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(chk.stdout, f"CHECK sources=1 revisions={n} deleted=0 status=ok\n")

    def test_ac3_private_permissions_under_umask_022(self):
        f1 = self.write_input("priv.txt", "private launch notes\n")
        res = self.run_cli(
            "source", "put", "plan", "--file", f1,
            preexec_fn=lambda: os.umask(0o022),
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Verify no extra lock file was added to store root
        self.assertEqual(sorted(p.name for p in self.store.iterdir()), ["ledger.jsonl", "sources"])

        self.assertEqual(stat.S_IMODE(self.store.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.store / "sources").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.store / "sources/plan").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.store / "ledger.jsonl").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.store / "sources/plan/1.txt").stat().st_mode), 0o600)

        # Also verify index/ and index/bm25.json created by evidence have 0700/0600
        ev = self.run_cli("evidence", "launch", preexec_fn=lambda: os.umask(0o022))
        self.assertEqual(ev.returncode, 0, ev.stderr)
        self.assertEqual(stat.S_IMODE((self.store / "index").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.store / "index/bm25.json").stat().st_mode), 0o600)

    def test_absent_store_not_created_by_reads_or_failed_put(self):
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("source", "list").returncode, 0)
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("source", "check").returncode, 0)
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("source", "show", "missing").returncode, 2)
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("source", "delete", "missing").returncode, 2)
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("evidence", "anything").returncode, 0)
        self.assertFalse(self.store.exists())

        records = self.write_input(
            "rec.json",
            json.dumps(
                {
                    "scope": {"subjects": ["s"], "relations": ["r"]},
                    "coverage": {"complete": True, "missing": []},
                    "records": [],
                }
            ),
        )
        self.assertEqual(
            self.run_cli("assess", "--records", records, "--subject", "s", "--relation", "r").returncode,
            0,
        )
        self.assertFalse(self.store.exists())

        # Failed puts must leave absent store absent
        empty_file = self.write_input("empty.txt", "   \n")
        self.assertEqual(self.run_cli("source", "put", "doc", "--file", empty_file).returncode, 2)
        self.assertFalse(self.store.exists())

        self.assertEqual(self.run_cli("source", "put", "doc", "--file", self.root / "nope.txt").returncode, 2)
        self.assertFalse(self.store.exists())

        # Fault-injected ledger append failure on absent store also removes empty store root
        good_file = self.write_input("good.txt", "hello\n")
        store = SourceStore(self.store)

        def fail_append(_event):
            raise V0Error(f"cannot access store: {self.store}")

        store._append_ledger_event = fail_append
        with self.assertRaises(V0Error):
            store.put("doc", str(good_file))
        self.assertFalse(self.store.exists())

    def test_reentrant_lock_same_thread_and_serialized_across_threads(self):
        f1 = self.write_input("t1.txt", "thread test\n")
        store = SourceStore(self.store)
        store.put("doc", str(f1))

        # Reentrant within the same thread
        with store.locked():
            with store.locked():
                entries = store.list_sources()
                self.assertEqual(len(entries), 1)
                self.assertTrue(store.check_integrity().ok)

        # Serialized across different threads on the same SourceStore instance
        entered = threading.Event()
        release = threading.Event()
        events = []

        def holder():
            with store.locked():
                events.append("holder_acquired")
                entered.set()
                release.wait(timeout=5)
                events.append("holder_releasing")

        def waiter():
            entered.wait(timeout=5)
            with store.locked():
                events.append("waiter_acquired")

        t1 = threading.Thread(target=holder)
        t2 = threading.Thread(target=waiter)
        t1.start()
        t2.start()
        entered.wait(timeout=5)
        time.sleep(0.15)
        self.assertEqual(events, ["holder_acquired"])
        release.set()
        t1.join(timeout=5)
        t2.join(timeout=5)
        self.assertEqual(events, ["holder_acquired", "holder_releasing", "waiter_acquired"])


if __name__ == "__main__":
    unittest.main()
