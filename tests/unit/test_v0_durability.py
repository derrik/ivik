"""Targeted regression and fault-injection tests for V0 durability hardening.

Covers:
1. Missing authoritative ledger fail-closed semantics, first-write interruption
   distinction, and safe backup-restore recovery.
2. Directory fsync durability before acknowledgement on authoritative PUT,
   DELETE, backup, and restore boundaries, including post-rename uncertain
   outcomes, retries, and best-effort disposable index/telemetry handling.
3. Idempotent PUT revision byte integrity verification (with and without
   expected_revision) over CLI, SourceStore, and the Unix-socket service API.
"""

import errno
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
UNIT_DIR = Path(__file__).resolve().parent
if str(UNIT_DIR) not in sys.path:
    sys.path.insert(0, str(UNIT_DIR))

import ivik.v0.backup as v0_backup
from ivik.v0.errors import V0Error
from ivik.v0.evidence import retrieve_evidence
from ivik.v0.service import HTTP_STATUS, ServiceStore
import ivik.v0.store as v0_store
from ivik.v0.store import SourceStore
from ivik.v0.telemetry import Telemetry
from test_v0_service import ServiceCase


class MissingLedgerTests(ServiceCase):
    def test_missing_ledger_with_surviving_revisions_fails_closed_and_recovers(self):
        self.put_cli("plan", "revision one\n", "--observed", "2026-01-01T00:00:00Z")
        self.put_cli("plan", "revision two\n", "--observed", "2026-02-01T00:00:00Z")
        backup_dir = self.root / "backup"
        self.assertEqual(
            self.cli("backup", "--out", backup_dir),
            "BACKUP sources=1 revisions=2 deleted=0\n",
        )

        rev1 = self.store / "sources/plan/1.txt"
        rev2 = self.store / "sources/plan/2.txt"
        rev1_before = rev1.read_bytes()
        rev2_before = rev2.read_bytes()

        # Simulate loss of authoritative ledger while revision files survive.
        (self.store / "ledger.jsonl").unlink()
        # Also leave a .tmp-* file to verify service recovery does not mutate a damaged store.
        leftover_tmp = self.store / ".tmp-damaged"
        leftover_tmp.write_text("keep", encoding="utf-8")

        new_file = self.root / "new.txt"
        new_file.write_text("overwrite attempt\n", encoding="utf-8")

        expected_cli_err = f"error: missing ledger: {self.store}\n"
        for cmd in (
            ("source", "list"),
            ("source", "show", "plan"),
            ("source", "check"),
            ("source", "put", "plan", "--file", new_file),
            ("source", "put", "other", "--file", new_file),
            ("source", "delete", "plan"),
            ("evidence", "revision"),
        ):
            code, out, err = self.run_cli(*cmd)
            self.assertEqual((code, out, err), (2, "", expected_cli_err), cmd)

        # Surviving revision bytes must never be overwritten or removed.
        self.assertEqual(rev1.read_bytes(), rev1_before)
        self.assertEqual(rev2.read_bytes(), rev2_before)
        self.assertFalse((self.store / "sources/other").exists())

        # Backup must refuse a missing-ledger store as unhealthy.
        bad_backup = self.root / "bad_backup"
        code, out, err = self.run_cli("backup", "--out", bad_backup)
        self.assertEqual((code, out, err), (2, "", f"error: store not healthy: {self.store}\n"))
        self.assertFalse(bad_backup.exists())

        # Service still starts on a corrupt/missing-ledger store, does not mutate it,
        # reports 503 corrupt readiness (never 200 orphans), and rejects PUT without overwriting.
        server = self.start()
        status, ready = self.request("GET", "/v1/health/ready")
        self.assertEqual(status, 503)
        self.assertEqual(
            ready,
            {"status": "unready", "store": "corrupt", "sources": 0, "revisions": 0, "deleted": 0},
        )
        self.assertError(
            self.request("PUT", "/v1/sources/plan", {"text": "api overwrite"}),
            500,
            "corrupt",
            "missing ledger",
        )
        self.assertError(self.request("GET", "/v1/sources"), 500, "corrupt", "missing ledger")
        self.assertError(self.request("GET", "/v1/check"), 500, "corrupt", "missing ledger")
        self.assertEqual(rev1.read_bytes(), rev1_before)
        self.assertEqual(rev2.read_bytes(), rev2_before)
        self.assertTrue(leftover_tmp.is_file())
        self.stop(server)

        # Safe recovery path: move damaged store aside (preserving revision bytes) and restore.
        damaged = self.root / "store.damaged"
        self.store.rename(damaged)
        self.assertEqual((damaged / "sources/plan/1.txt").read_bytes(), rev1_before)
        self.assertEqual((damaged / "sources/plan/2.txt").read_bytes(), rev2_before)

        self.assertEqual(
            self.cli("restore", "--from", backup_dir),
            "RESTORE sources=1 revisions=2 deleted=0\n",
        )
        self.assertEqual(
            self.cli("source", "check"),
            "CHECK sources=1 revisions=2 deleted=0 status=ok\n",
        )
        server = self.start()
        status, ready = self.request("GET", "/v1/health/ready")
        self.assertEqual((status, ready["store"], ready["revisions"]), (200, "ok", 2))
        self.assertEqual(self.request("GET", "/v1/sources/plan?revision=1")[1]["text"], "revision one\n")
        self.assertEqual(self.request("GET", "/v1/sources/plan?revision=2")[1]["text"], "revision two\n")
        self.stop(server)

    def test_missing_ledger_inconsistent_variants_fail_closed(self):
        # 1. Empty sources/ dir without ledger (e.g. store after all sources deleted)
        self.put_cli("gone", "secret\n")
        self.cli("source", "delete", "gone")
        self.assertEqual(list((self.store / "sources").iterdir()), [])
        (self.store / "ledger.jsonl").unlink()

        store = SourceStore(self.store)
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")
        with self.assertRaises(V0Error) as ctx:
            store.put_bytes("gone", b"resurrected\n")
        self.assertEqual(ctx.exception.code, "corrupt")
        self.assertFalse((self.store / "sources/gone").exists())

        # 2. index/ alone without ledger
        shutil.rmtree(self.store)
        (self.store / "index").mkdir(parents=True)
        (self.store / "index/bm25.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")
        with self.assertRaises(V0Error) as ctx:
            store.ledger_digest()
        self.assertEqual(ctx.exception.code, "corrupt")

        # 3. Arbitrary unexpected file without ledger
        shutil.rmtree(self.store)
        self.store.mkdir()
        (self.store / "notes.txt").write_text("ambiguous", encoding="utf-8")
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")

        # 4. Dangling symlink at ledger.jsonl
        shutil.rmtree(self.store)
        self.store.mkdir()
        os.symlink(self.root / "nonexistent", self.store / "ledger.jsonl")
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")

        # 5. Directory or symlink named .tmp-* without ledger
        shutil.rmtree(self.store)
        (self.store / ".tmp-dir").mkdir(parents=True)
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")

        shutil.rmtree(self.store)
        self.store.mkdir()
        os.symlink(self.root / "target", self.store / ".tmp-link")
        with self.assertRaises(V0Error) as ctx:
            store.load_ledger()
        self.assertEqual(ctx.exception.code, "corrupt")

    def test_genuine_init_and_uncommitted_first_write_interruption(self):
        # 1. Empty store dir is genuine initialization.
        self.store.mkdir(mode=0o700)
        self.assertEqual(self.cli("source", "list"), "SOURCES active=0 deleted=0\n")
        self.assertEqual(
            self.cli("source", "check"),
            "CHECK sources=0 revisions=0 deleted=0 status=ok\n",
        )

        # 2. First-write interruption while staging initial ledger (.tmp-* only in root).
        tmp_stage = self.store / ".tmp-initial"
        tmp_stage.write_bytes(b"")
        code, out, err = self.run_cli("source", "check")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("ORPHAN .tmp-initial\n", out)

        server = self.start()
        self.assertFalse(tmp_stage.exists())
        status, ready = self.request("GET", "/v1/health/ready")
        self.assertEqual((status, ready["store"]), (200, "ok"))
        self.stop(server)

        # 3. First-write interruption after empty 0-byte ledger.jsonl was created and
        #    sources/doc/1.txt was written, before put event committed to ledger.jsonl.
        (self.store / "ledger.jsonl").write_bytes(b"")
        (self.store / "sources/doc").mkdir(parents=True)
        (self.store / "sources/doc/1.txt").write_text("interrupted first write\n", encoding="utf-8")

        code, out, err = self.run_cli("source", "check")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("ORPHAN sources/doc/1.txt\n", out)

        server = self.start()
        status, ready = self.request("GET", "/v1/health/ready")
        self.assertEqual((status, ready["store"]), (200, "orphans"))
        status, put_res = self.request(
            "PUT", "/v1/sources/doc", {"text": "committed first write\n", "expected_revision": 0}
        )
        self.assertEqual((status, put_res["result"], put_res["revision"]), (201, "stored", 1))
        status, ready = self.request("GET", "/v1/health/ready")
        self.assertEqual((status, ready["store"], ready["revisions"]), (200, "ok", 1))
        self.stop(server)


class DurabilityBoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store_dir = self.root / "store"
        self.store = SourceStore(self.store_dir)

    def test_fsync_dir_propagates_errors_and_closes_fd(self):
        self.store_dir.mkdir(mode=0o700)
        opened = []
        closed = []
        orig_open = os.open
        orig_close = os.close

        def tracking_open(path, flags, *args, **kwargs):
            fd = orig_open(path, flags, *args, **kwargs)
            opened.append(fd)
            return fd

        def tracking_close(fd):
            closed.append(fd)
            return orig_close(fd)

        def fail_fsync(_fd):
            raise OSError(errno.EIO, "simulated dir fsync failure")

        with (
            mock.patch.object(v0_store.os, "open", side_effect=tracking_open),
            mock.patch.object(v0_store.os, "close", side_effect=tracking_close),
            mock.patch.object(v0_store.os, "fsync", side_effect=fail_fsync),
        ):
            with self.assertRaises(OSError):
                v0_store._fsync_dir(self.store_dir)

        self.assertEqual(len(opened), 1)
        self.assertEqual(closed, opened)

        with self.assertRaises(OSError):
            v0_store._fsync_dir(self.root / "missing-dir")

        # _fsync_file also propagates fsync errors, closes fd, and rejects non-regular files.
        reg = self.store_dir / "sample.txt"
        reg.write_bytes(b"data\n")
        opened.clear()
        closed.clear()
        with (
            mock.patch.object(v0_store.os, "open", side_effect=tracking_open),
            mock.patch.object(v0_store.os, "close", side_effect=tracking_close),
            mock.patch.object(v0_store.os, "fsync", side_effect=fail_fsync),
        ):
            with self.assertRaises(OSError):
                v0_store._fsync_file(reg)
        self.assertEqual(len(opened), 1)
        self.assertEqual(closed, opened)
        with self.assertRaises(OSError):
            v0_store._fsync_file(self.store_dir)
        link = self.store_dir / "link.txt"
        os.symlink(reg, link)
        with self.assertRaises(OSError):
            v0_store._fsync_file(link)

    def test_put_dir_fsync_failure_before_ledger_commit_rolls_back(self):
        orig_fsync_dir = v0_store._fsync_dir

        # Boundary A: dir fsync fails when initializing empty ledger.jsonl.
        def fail_root_once(path: Path):
            if path == self.store_dir:
                raise OSError(errno.EIO, "root dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root_once):
            with self.assertRaises(V0Error) as ctx:
                self.store.put_bytes("doc", b"first\n", observed="2026-01-01T00:00:00Z")
        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertFalse(self.store_dir.exists())

        # Boundary B: dir fsync fails on sources/doc right after writing 1.txt.
        def fail_rev_dir(path: Path):
            if path == self.store_dir / "sources/doc":
                raise OSError(errno.EIO, "rev dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_rev_dir):
            with self.assertRaises(V0Error) as ctx:
                self.store.put_bytes("doc", b"first\n", observed="2026-01-01T00:00:00Z")
        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertFalse((self.store_dir / "sources/doc/1.txt").exists())
        self.assertFalse(self.store_dir.exists())

        # Once fault clears, retry commits cleanly.
        status, rec = self.store.put_bytes(
            "doc", b"first\n", observed="2026-01-01T00:00:00Z", expected_revision=0
        )
        self.assertEqual((status, rec.revision), ("STORED", 1))
        self.assertTrue(self.store.check_integrity().ok)

    def test_put_dir_fsync_failure_after_ledger_replace_preserves_bytes_and_retries(self):
        orig_fsync_dir = v0_store._fsync_dir
        fail_root_after_ledger = {"active": True}

        def guarded_fsync_dir(path: Path):
            if (
                fail_root_after_ledger["active"]
                and path == self.store_dir
                and (self.store_dir / "ledger.jsonl").is_file()
                and (self.store_dir / "ledger.jsonl").stat().st_size > 0
            ):
                raise OSError(errno.EIO, "post-replace root dir fsync failure")
            return orig_fsync_dir(path)

        # First put: ledger.jsonl is replaced with rev 1, then _fsync_dir(root) fails.
        with mock.patch.object(v0_store, "_fsync_dir", side_effect=guarded_fsync_dir):
            with self.assertRaises(V0Error) as ctx:
                self.store.put_bytes(
                    "doc", b"v1 committed\n", observed="2026-01-01T00:00:00Z", expected_revision=0
                )
            self.assertEqual(ctx.exception.code, "unknown")

            # Committed revision bytes MUST NOT have been deleted by rollback.
            self.assertEqual(
                (self.store_dir / "sources/doc/1.txt").read_bytes(), b"v1 committed\n"
            )
            self.assertTrue(self.store.check_integrity().ok)

            # Retrying while dir fsync is still failing must NOT falsely acknowledge UNCHANGED.
            for exp_rev in (0, 1, None):
                with self.assertRaises(V0Error) as retry_ctx:
                    self.store.put_bytes(
                        "doc",
                        b"v1 committed\n",
                        observed="2026-01-01T00:00:00Z",
                        expected_revision=exp_rev,
                    )
                self.assertEqual(retry_ctx.exception.code, "unknown")

        # Once the dir fsync fault clears, retrying with expected_revision=0, 1, or None
        # verifies integrity, fsyncs directories, and returns UNCHANGED.
        fail_root_after_ledger["active"] = False
        for exp_rev in (0, 1, None):
            status, rec = self.store.put_bytes(
                "doc",
                b"v1 committed\n",
                observed="2026-01-01T00:00:00Z",
                expected_revision=exp_rev,
            )
            self.assertEqual((status, rec.revision), ("UNCHANGED", 1))

        # Now repeat the same post-replace dir fsync failure on revision 2 update.
        orig_ledger_size = (self.store_dir / "ledger.jsonl").stat().st_size

        def fail_on_rev2_commit(path: Path):
            if (
                path == self.store_dir
                and (self.store_dir / "ledger.jsonl").stat().st_size > orig_ledger_size
            ):
                raise OSError(errno.EIO, "rev2 post-replace root dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_on_rev2_commit):
            with self.assertRaises(V0Error) as ctx:
                self.store.put_bytes(
                    "doc", b"v2 committed\n", observed="2026-01-02T00:00:00Z", expected_revision=1
                )
            self.assertEqual(ctx.exception.code, "unknown")

        self.assertEqual((self.store_dir / "sources/doc/2.txt").read_bytes(), b"v2 committed\n")
        self.assertTrue(self.store.check_integrity().ok)
        status, rec = self.store.put_bytes(
            "doc", b"v2 committed\n", observed="2026-01-02T00:00:00Z", expected_revision=1
        )
        self.assertEqual((status, rec.revision), ("UNCHANGED", 2))

    def test_put_uncertain_ledger_append_exception_preserves_committed_revision(self):
        # Even if a fault raises a generic V0Error AFTER modifying ledger.jsonl,
        # _put must not remove the revision file referenced by the updated ledger.
        self.store.put_bytes("doc", b"v1\n", observed="2026-01-01T00:00:00Z")
        orig_append = self.store._append_ledger_event

        def write_then_fail(event):
            orig_append(event)
            raise V0Error("transient fault after replace", code="unavailable")

        with mock.patch.object(self.store, "_append_ledger_event", side_effect=write_then_fail):
            with self.assertRaises(V0Error):
                self.store.put_bytes("doc", b"v2\n", observed="2026-01-02T00:00:00Z")

        self.assertEqual((self.store_dir / "sources/doc/2.txt").read_bytes(), b"v2\n")
        self.assertTrue(self.store.check_integrity().ok)

    def test_delete_dir_fsync_boundaries_and_retries(self):
        orig_fsync_dir = v0_store._fsync_dir

        # --- Boundary 1: root dir fsync fails right after delete_pending replace ---
        self.store.put_bytes("s1", b"secret one\n", observed="2026-01-01T00:00:00Z")
        retrieve_evidence(self.store, "secret")
        s1_rev = self.store_dir / "sources/s1/1.txt"

        def fail_root(path: Path):
            if path == self.store_dir:
                raise OSError(errno.EIO, "root dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s1", observed="2026-01-02T00:00:00Z")
        self.assertEqual(ctx.exception.code, "incomplete")
        self.assertTrue(self.store.load_ledger()["s1"].delete_pending)
        self.assertEqual(s1_rev.read_bytes(), b"secret one\n")
        self.assertTrue((self.store_dir / "index/bm25.json").is_file())
        self.assertFalse(self.store.check_integrity().ok)

        # Retry while root dir fsync still fails: tombstone durability cannot be
        # established, so authoritative revision bytes must remain intact.
        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s1")
        self.assertEqual(ctx.exception.code, "incomplete")
        self.assertTrue(self.store.load_ledger()["s1"].delete_pending)
        self.assertEqual(s1_rev.read_bytes(), b"secret one\n")
        self.assertTrue((self.store_dir / "index/bm25.json").is_file())

        # Retry while ledger file fsync fails must also preserve authoritative bytes.
        orig_fsync_file = v0_store._fsync_file

        def fail_ledger_file(path: Path):
            if path == self.store_dir / "ledger.jsonl":
                raise OSError(errno.EIO, "ledger file fsync failure")
            return orig_fsync_file(path)

        with mock.patch.object(v0_store, "_fsync_file", side_effect=fail_ledger_file):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s1")
        self.assertEqual(ctx.exception.code, "incomplete")
        self.assertTrue(self.store.load_ledger()["s1"].delete_pending)
        self.assertEqual(s1_rev.read_bytes(), b"secret one\n")

        # Clear fault and retry: confirms durability and completes deletion safely.
        self.assertEqual(self.store.delete_idempotent("s1"), ("deleted", 1))
        self.assertFalse((self.store_dir / "sources/s1").exists())
        self.assertFalse((self.store_dir / "index").exists())
        self.assertFalse(self.store.load_ledger()["s1"].delete_pending)
        self.assertTrue(self.store.check_integrity().ok)

        # --- Boundary 2: sources/ dir fsync fails right after rmtree(sources/s2) ---
        self.store.put_bytes("s2", b"secret two\n", observed="2026-01-03T00:00:00Z")
        retrieve_evidence(self.store, "secret")

        def fail_sources_dir(path: Path):
            if path == self.store_dir / "sources":
                raise OSError(errno.EIO, "sources dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_sources_dir):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s2", observed="2026-01-04T00:00:00Z")
            self.assertEqual(ctx.exception.code, "incomplete")
            self.assertFalse((self.store_dir / "sources/s2").exists())
            self.assertTrue(self.store.load_ledger()["s2"].delete_pending)

            # Retry while sources/ dir fsync STILL fails (even though sources/s2 is already gone)
            # must STILL fail with incomplete and must NOT write the final delete tombstone!
            with self.assertRaises(V0Error) as retry_ctx:
                self.store.delete_idempotent("s2")
            self.assertEqual(retry_ctx.exception.code, "incomplete")
            self.assertTrue(self.store.load_ledger()["s2"].delete_pending)

        # Clear fault and retry -> finalizes cleanly.
        self.assertEqual(self.store.delete_idempotent("s2"), ("deleted", 1))
        self.assertFalse(self.store.load_ledger()["s2"].delete_pending)
        self.assertTrue(self.store.check_integrity().ok)

        # --- Boundary 3: root dir fsync fails right after final delete tombstone replace ---
        self.store.put_bytes("s3", b"secret three\n", observed="2026-01-05T00:00:00Z")
        fail_on_final = {"active": True}

        def fail_final_tombstone_fsync(path: Path):
            if fail_on_final["active"] and path == self.store_dir:
                text = (self.store_dir / "ledger.jsonl").read_text(encoding="utf-8")
                if '"event":"delete","id":"s3"' in text:
                    raise OSError(errno.EIO, "final delete root dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_final_tombstone_fsync):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s3", observed="2026-01-06T00:00:00Z")
            self.assertEqual(ctx.exception.code, "unknown")

            # Retrying while dir fsync is still failing must NOT acknowledge already_deleted.
            with self.assertRaises(V0Error) as retry_ctx:
                self.store.delete_idempotent("s3")
            self.assertEqual(retry_ctx.exception.code, "unknown")

        # Once fault clears, retry confirms durability and returns already_deleted.
        fail_on_final["active"] = False
        self.assertEqual(self.store.delete_idempotent("s3"), ("already_deleted", 1))
        self.assertTrue(self.store.check_integrity().ok)

    def test_startup_recovery_requires_tombstone_durability_before_cleanup(self):
        self.store.put_bytes("s1", b"authoritative bytes\n", observed="2026-01-01T00:00:00Z")
        retrieve_evidence(self.store, "authoritative")
        s1_rev = self.store_dir / "sources/s1/1.txt"
        orig_fsync_dir = v0_store._fsync_dir
        orig_fsync_file = v0_store._fsync_file

        def fail_root(path: Path):
            if path == self.store_dir:
                raise OSError(errno.EIO, "root dir fsync failure")
            return orig_fsync_dir(path)

        def fail_ledger_file(path: Path):
            if path == self.store_dir / "ledger.jsonl":
                raise OSError(errno.EIO, "ledger file fsync failure")
            return orig_fsync_file(path)

        # Leave delete_pending in ledger.jsonl after a root dir fsync failure.
        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root):
            with self.assertRaises(V0Error) as ctx:
                self.store.delete_idempotent("s1", observed="2026-01-02T00:00:00Z")
        self.assertEqual(ctx.exception.code, "incomplete")
        self.assertEqual(s1_rev.read_bytes(), b"authoritative bytes\n")

        with mock.patch.dict(os.environ, {"IVIK_V0_STORE": str(self.store_dir)}):
            svc_store = ServiceStore()

        # Startup recovery while root dir fsync fails must preserve authoritative bytes.
        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root):
            svc_store.recover()
        self.assertTrue(self.store.load_ledger()["s1"].delete_pending)
        self.assertEqual(s1_rev.read_bytes(), b"authoritative bytes\n")
        self.assertEqual(svc_store.sample()[0], "incomplete")

        # Startup recovery while ledger file fsync fails must also preserve authoritative bytes.
        with mock.patch.object(v0_store, "_fsync_file", side_effect=fail_ledger_file):
            svc_store.recover()
        self.assertTrue(self.store.load_ledger()["s1"].delete_pending)
        self.assertEqual(s1_rev.read_bytes(), b"authoritative bytes\n")
        self.assertEqual(svc_store.sample()[0], "incomplete")

        # Once the fault clears, startup recovery confirms durability and completes deletion.
        svc_store.recover()
        self.assertFalse((self.store_dir / "sources/s1").exists())
        self.assertFalse((self.store_dir / "index").exists())
        self.assertFalse(self.store.load_ledger()["s1"].delete_pending)
        self.assertTrue(self.store.check_integrity().ok)
        self.assertEqual(svc_store.sample()[0], "ok")

    def test_disposable_index_and_telemetry_remain_best_effort(self):
        self.store.put_bytes("doc", b"searchable phrase here\n", observed="2026-01-01T00:00:00Z")
        orig_fsync_dir = v0_store._fsync_dir

        def fail_index_fsync(path: Path):
            if path == self.store_dir / "index":
                raise OSError(errno.EIO, "disposable index dir fsync failure")
            return orig_fsync_dir(path)

        # Patch both modules' references to _fsync_dir.
        with (
            mock.patch("ivik.v0.index._fsync_dir", side_effect=fail_index_fsync),
            mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_index_fsync),
        ):
            resp = retrieve_evidence(self.store, "searchable")
        self.assertEqual(resp.matched, 1)

        # Telemetry export to an unwritable directory path remains best-effort.
        with mock.patch.dict(os.environ, {"IVIK_V0_METRICS_FILE": str(self.root)}):
            t = Telemetry()
            t.export()  # must not raise

    def test_backup_and_restore_fail_when_dir_fsync_fails(self):
        self.store.put_bytes("doc", b"backup payload\n", observed="2026-01-01T00:00:00Z")
        orig_fsync_dir = v0_store._fsync_dir

        # Fail dir fsync inside staging tree during backup.
        def fail_staging_fsync(path: Path):
            if ".tmp-backup-" in str(path):
                raise OSError(errno.EIO, "backup staging dir fsync failure")
            return orig_fsync_dir(path)

        out_dir = self.root / "bak_fail"
        with mock.patch.object(v0_backup, "_fsync_dir", side_effect=fail_staging_fsync):
            with self.assertRaises(V0Error):
                v0_backup.backup_store(self.store, out_dir)
        self.assertFalse(out_dir.exists())

        # Create a valid backup, then fail dir fsync during restore commit.
        good_bak = self.root / "bak_ok"
        v0_backup.backup_store(self.store, good_bak)

        restored_dir = self.root / "restored_fail"

        def fail_parent_fsync(path: Path):
            if path == self.root:
                raise OSError(errno.EIO, "restore parent dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_backup, "_fsync_dir", side_effect=fail_parent_fsync):
            with self.assertRaises(V0Error):
                v0_backup.restore_store(SourceStore(restored_dir), good_bak)

    def test_service_store_error_codes_and_no_path_leak(self):
        with mock.patch.dict(os.environ, {"IVIK_V0_STORE": str(self.store_dir)}):
            svc_store = ServiceStore()
        orig_fsync_dir = v0_store._fsync_dir

        def fail_root_after_commit(path: Path):
            if (
                path == self.store_dir
                and (self.store_dir / "ledger.jsonl").is_file()
                and (self.store_dir / "ledger.jsonl").stat().st_size > 0
            ):
                raise OSError(errno.EIO, "root dir fsync failure")
            return orig_fsync_dir(path)

        with mock.patch.object(v0_store, "_fsync_dir", side_effect=fail_root_after_commit):
            with self.assertRaises(V0Error) as ctx:
                svc_store.put_bytes("doc", b"hello\n", expected_revision=0)
        self.assertEqual(ctx.exception.code, "unknown")
        self.assertEqual(HTTP_STATUS[ctx.exception.code][0], 500)
        self.assertNotIn(str(self.store_dir), ctx.exception.public_message)

        # Missing ledger error also maps to 500 corrupt without leaking store path.
        (self.store_dir / "ledger.jsonl").unlink()
        with self.assertRaises(V0Error) as ctx2:
            svc_store.load_ledger()
        self.assertEqual(ctx2.exception.code, "corrupt")
        self.assertEqual(HTTP_STATUS[ctx2.exception.code][0], 500)
        self.assertNotIn(str(self.store_dir), ctx2.exception.public_message)


class IdempotentPutIntegrityTests(ServiceCase):
    def test_unchanged_put_verifies_bytes_with_and_without_expected_revision(self):
        self.start()
        url = "/v1/sources/doc"
        self.assertEqual(
            self.request("PUT", url, {"text": "alpha v1\n", "expected_revision": 0})[0], 201
        )
        self.assertEqual(
            self.request("PUT", url, {"text": "alpha v2\n", "expected_revision": 1})[0], 201
        )

        # Healthy idempotent PUTs succeed across all three forms:
        # without expected_revision, expected_revision == L, expected_revision == L - 1.
        for body in (
            {"text": "alpha v2\n"},
            {"text": "alpha v2\n", "expected_revision": 2},
            {"text": "alpha v2\n", "expected_revision": 1},
        ):
            status, data = self.request("PUT", url, body)
            self.assertEqual((status, data["result"], data["revision"]), (200, "unchanged", 2))

        rev2_path = self.store / "sources/doc/2.txt"
        orig_bytes = rev2_path.read_bytes()
        expected_msg = "source corrupted: doc revision 2"

        # 1. Altered bytes (same length and different length)
        for tampered in (b"ALPHA v2\n", b"tampered content\n"):
            rev2_path.write_bytes(tampered)
            for body in (
                {"text": "alpha v2\n"},
                {"text": "alpha v2\n", "expected_revision": 2},
                {"text": "alpha v2\n", "expected_revision": 1},
            ):
                with self.subTest(case="altered", tampered=tampered, body=body):
                    self.assertError(
                        self.request("PUT", url, body), 500, "corrupt", expected_msg
                    )
            # CLI put without expected_revision must also fail closed with corruption error.
            f = self.root / "v2.txt"
            f.write_bytes(orig_bytes)
            self.assertEqual(
                self.run_cli("source", "put", "doc", "--file", f),
                (2, "", f"error: {expected_msg}\n"),
            )

        # 2. Missing revision file
        rev2_path.unlink()
        for body in (
            {"text": "alpha v2\n"},
            {"text": "alpha v2\n", "expected_revision": 2},
            {"text": "alpha v2\n", "expected_revision": 1},
        ):
            with self.subTest(case="missing", body=body):
                self.assertError(self.request("PUT", url, body), 500, "corrupt", expected_msg)
        f = self.root / "v2.txt"
        f.write_bytes(orig_bytes)
        self.assertEqual(
            self.run_cli("source", "put", "doc", "--file", f),
            (2, "", f"error: {expected_msg}\n"),
        )

        # 3. Symlinked revision file (even pointing to identical bytes)
        decoy = self.root / "decoy.txt"
        decoy.write_bytes(orig_bytes)
        os.symlink(decoy, rev2_path)
        for body in (
            {"text": "alpha v2\n"},
            {"text": "alpha v2\n", "expected_revision": 2},
            {"text": "alpha v2\n", "expected_revision": 1},
        ):
            with self.subTest(case="symlink", body=body):
                self.assertError(self.request("PUT", url, body), 500, "corrupt", expected_msg)
        rev2_path.unlink()

        # 4. Unreadable revision file (I/O error distinguished in ServiceStore)
        rev2_path.write_bytes(orig_bytes)
        if os.geteuid() != 0:
            rev2_path.chmod(0)
            try:
                for body in (
                    {"text": "alpha v2\n"},
                    {"text": "alpha v2\n", "expected_revision": 2},
                    {"text": "alpha v2\n", "expected_revision": 1},
                ):
                    with self.subTest(case="unreadable", body=body):
                        self.assertError(
                            self.request("PUT", url, body),
                            503,
                            "unavailable",
                            "cannot access store",
                        )
            finally:
                rev2_path.chmod(0o600)

        # 5. Restored valid bytes -> idempotent retries succeed again.
        for body in (
            {"text": "alpha v2\n"},
            {"text": "alpha v2\n", "expected_revision": 2},
            {"text": "alpha v2\n", "expected_revision": 1},
        ):
            status, data = self.request("PUT", url, body)
            self.assertEqual((status, data["result"], data["revision"]), (200, "unchanged", 2))


if __name__ == "__main__":
    unittest.main()
