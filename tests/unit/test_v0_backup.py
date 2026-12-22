"""Unit tests for IVIK V0 backup and restore commands (AC22, AC23)."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from tests.unit.test_v0_lock import hold_external_dir_lock

REPO_ROOT = Path(__file__).resolve().parents[2]
IVIK_PY = str(REPO_ROOT / "ivik.py")


class TestV0BackupRestore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.store = self.root / "store"
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.token_file = self.root / "token"
        self.token_file.write_text("secret-token-value-should-never-appear-in-backup\n", encoding="utf-8")

    def _env(self, store=None, **extra):
        env = dict(os.environ)
        env["IVIK_V0_STORE"] = str(self.store if store is None else store)
        env["IVIK_V0_TOKEN_FILE"] = str(self.token_file)
        env["IVIK_HOME"] = str(self.root / "home")
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
        return env

    def run_cli(self, *args, store=None, env_extra=None, preexec_fn=None):
        env = self._env(store=store, **(env_extra or {}))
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

    def test_ac22_backup_and_restore_roundtrip_and_exclusions(self):
        f_doc1 = self.write_input("doc1.txt", "alpha release v1\n")
        f_doc2 = self.write_input("doc2.txt", "alpha release v2\n")
        f_conv = self.write_input("conv.txt", "alice: confirm launch date\nbob: 2026-06-01\n")
        f_del = self.write_input("del.txt", "TOP_SECRET_DELETED_PAYLOAD\n")

        self.assertEqual(
            self.run_cli(
                "source", "put", "plan", "--file", f_doc1,
                "--author", "alice", "--observed", "2026-01-01T00:00:00Z",
                "--effective", "2026-01-01",
            ).returncode,
            0,
        )
        self.assertEqual(
            self.run_cli(
                "source", "put", "plan", "--file", f_doc2,
                "--author", "bob", "--observed", "2026-02-01T00:00:00Z",
                "--effective", "2026-02-01",
            ).returncode,
            0,
        )
        self.assertEqual(
            self.run_cli(
                "source", "put", "chat", "--file", f_conv,
                "--kind", "conversation", "--observed", "2026-02-02T00:00:00Z",
            ).returncode,
            0,
        )
        self.assertEqual(
            self.run_cli(
                "source", "put", "secret", "--file", f_del,
                "--observed", "2026-02-03T00:00:00Z",
            ).returncode,
            0,
        )
        self.assertEqual(
            self.run_cli(
                "source", "delete", "secret", "--observed", "2026-02-04T00:00:00Z"
            ).returncode,
            0,
        )

        # Build index/ and add an orphan file (store is still healthy: only orphans, no corrupt/residuals)
        self.assertEqual(self.run_cli("evidence", "alpha").returncode, 0)
        self.assertTrue((self.store / "index" / "bm25.json").is_file())
        orphan_dir = self.store / "sources" / "orphan-src"
        orphan_dir.mkdir(mode=0o700)
        (orphan_dir / "1.txt").write_text("ORPHAN_CONTENT\n", encoding="utf-8")
        (self.store / "sources" / "plan" / "99.txt").write_text("ORPHAN_REV\n", encoding="utf-8")

        orig_list = self.run_cli("source", "list")
        orig_plan_r1 = self.run_cli("source", "show", "plan", "--revision", "1")
        orig_plan_r2 = self.run_cli("source", "show", "plan", "--revision", "2")
        orig_chat_r1 = self.run_cli("source", "show", "chat", "--revision", "1")
        for res in (orig_list, orig_plan_r1, orig_plan_r2, orig_chat_r1):
            self.assertEqual(res.returncode, 0, res.stderr)

        backup_dir = self.root / "backup"
        b_res = self.run_cli(
            "backup", "--out", backup_dir, preexec_fn=lambda: os.umask(0o022)
        )
        self.assertEqual(b_res.returncode, 0, b_res.stderr)
        self.assertEqual(b_res.stderr, "")
        self.assertEqual(b_res.stdout, "BACKUP sources=2 revisions=3 deleted=1\n")

        # Verify backup contents: no index, no token, no deleted source, no orphans
        self.assertEqual(sorted(p.name for p in backup_dir.iterdir()), ["ledger.jsonl", "sources"])
        self.assertEqual(sorted(p.name for p in (backup_dir / "sources").iterdir()), ["chat", "plan"])
        self.assertEqual(sorted(p.name for p in (backup_dir / "sources" / "plan").iterdir()), ["1.txt", "2.txt"])
        self.assertEqual(sorted(p.name for p in (backup_dir / "sources" / "chat").iterdir()), ["1.txt"])

        for path in backup_dir.rglob("*"):
            if path.is_file():
                content = path.read_text(encoding="utf-8")
                self.assertNotIn("TOP_SECRET_DELETED_PAYLOAD", content)
                self.assertNotIn("secret-token-value", content)
                self.assertNotIn("ORPHAN_CONTENT", content)
                self.assertNotIn("ORPHAN_REV", content)

        # Verify backup permissions (0700/0600 even under umask 022)
        self.assertEqual(stat.S_IMODE(backup_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((backup_dir / "sources").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((backup_dir / "sources" / "plan").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((backup_dir / "ledger.jsonl").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((backup_dir / "sources" / "plan" / "1.txt").stat().st_mode), 0o600)

        # Restore into an absent store
        restored = self.root / "restored"
        r_res = self.run_cli(
            "restore", "--from", backup_dir, store=restored,
            preexec_fn=lambda: os.umask(0o022),
        )
        self.assertEqual(r_res.returncode, 0, r_res.stderr)
        self.assertEqual(r_res.stderr, "")
        self.assertEqual(r_res.stdout, "RESTORE sources=2 revisions=3 deleted=1\n")

        # Verify restored permissions
        self.assertEqual(stat.S_IMODE(restored.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((restored / "sources").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((restored / "sources" / "plan").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((restored / "ledger.jsonl").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((restored / "sources" / "plan" / "2.txt").stat().st_mode), 0o600)

        # Verify restored store reproduces list, show of every active revision, and check status=ok
        self.assertEqual(self.run_cli("source", "list", store=restored).stdout, orig_list.stdout)
        self.assertEqual(self.run_cli("source", "show", "plan", "--revision", "1", store=restored).stdout, orig_plan_r1.stdout)
        self.assertEqual(self.run_cli("source", "show", "plan", "--revision", "2", store=restored).stdout, orig_plan_r2.stdout)
        self.assertEqual(self.run_cli("source", "show", "chat", "--revision", "1", store=restored).stdout, orig_chat_r1.stdout)

        chk = self.run_cli("source", "check", store=restored)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(chk.stdout, "CHECK sources=2 revisions=3 deleted=1 status=ok\n")

        # Deleted source stays deleted
        del_show = self.run_cli("source", "show", "secret", store=restored)
        self.assertEqual(del_show.returncode, 2)
        self.assertEqual(del_show.stderr, "error: source deleted: secret\n")

        ev = self.run_cli("evidence", "TOP_SECRET_DELETED_PAYLOAD", store=restored)
        self.assertEqual(ev.returncode, 0)
        self.assertNotIn("secret", ev.stdout)

    def test_backup_and_restore_absent_or_empty_store_and_empty_target_dirs(self):
        self.assertFalse(self.store.exists())
        backup_dir = self.root / "empty_backup"
        backup_dir.mkdir(mode=0o755)

        b_res = self.run_cli("backup", "--out", backup_dir)
        self.assertEqual(b_res.returncode, 0, b_res.stderr)
        self.assertEqual(b_res.stdout, "BACKUP sources=0 revisions=0 deleted=0\n")
        self.assertFalse(self.store.exists(), "backup of absent store must not create it")
        self.assertTrue((backup_dir / "ledger.jsonl").is_file())
        self.assertEqual((backup_dir / "ledger.jsonl").read_bytes(), b"")
        self.assertEqual(stat.S_IMODE(backup_dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((backup_dir / "ledger.jsonl").stat().st_mode), 0o600)

        restored = self.root / "empty_restored"
        restored.mkdir(mode=0o755)
        r_res = self.run_cli("restore", "--from", backup_dir, store=restored)
        self.assertEqual(r_res.returncode, 0, r_res.stderr)
        self.assertEqual(r_res.stdout, "RESTORE sources=0 revisions=0 deleted=0\n")
        self.assertEqual(stat.S_IMODE(restored.stat().st_mode), 0o700)
        chk = self.run_cli("source", "check", store=restored)
        self.assertEqual(chk.returncode, 0)
        self.assertEqual(chk.stdout, "CHECK sources=0 revisions=0 deleted=0 status=ok\n")

    def test_ac23_backup_errors_and_no_mutation(self):
        f1 = self.write_input("v1.txt", "hello world\n")
        self.assertEqual(self.run_cli("source", "put", "doc", "--file", f1).returncode, 0)

        # 1. Target inside store (store itself, subdir, symlink into store)
        for target in (self.store, self.store / "sub", self.store / "sources" / "sub"):
            res = self.run_cli("backup", "--out", target)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
            self.assertEqual(res.stderr, f"error: invalid target: {target}\n")
        self.assertFalse((self.store / "sub").exists())

        link_in = self.root / "link_in"
        os.symlink(self.store / "sub2", link_in)
        res = self.run_cli("backup", "--out", link_in)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid target: {link_in}\n")

        # 2. Non-empty target directory and existing regular file
        non_empty = self.root / "non_empty"
        non_empty.mkdir()
        keep = non_empty / "keep.txt"
        keep.write_text("keep me", encoding="utf-8")
        res = self.run_cli("backup", "--out", non_empty)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: target not empty: {non_empty}\n")
        self.assertEqual(keep.read_text(encoding="utf-8"), "keep me")

        existing_file = self.root / "file_target"
        existing_file.write_text("existing", encoding="utf-8")
        res = self.run_cli("backup", "--out", existing_file)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: target not empty: {existing_file}\n")
        self.assertEqual(existing_file.read_text(encoding="utf-8"), "existing")

        # 3. Store busy (external flock held)
        out_busy = self.root / "out_busy"
        with hold_external_dir_lock(self.store):
            res = self.run_cli("backup", "--out", out_busy, env_extra={"IVIK_V0_LOCK_TIMEOUT": "0.2"})
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: store busy: {self.store}\n")
        self.assertFalse(out_busy.exists())

        # 4. Corrupt revision file
        rev_file = self.store / "sources" / "doc" / "1.txt"
        orig_rev = rev_file.read_bytes()
        rev_file.write_bytes(b"TAMPERED!\n")
        out_corrupt = self.root / "out_corrupt"
        res = self.run_cli("backup", "--out", out_corrupt)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: store not healthy: {self.store}\n")
        self.assertFalse(out_corrupt.exists())
        rev_file.write_bytes(orig_rev)

        # 5. Incomplete deletion (delete_pending in ledger)
        ledger = self.store / "ledger.jsonl"
        orig_ledger = ledger.read_bytes()
        pending_evt = json.dumps(
            {"event": "delete_pending", "id": "doc", "observed": "2026-03-01T00:00:00Z"}
        ).encode("utf-8") + b"\n"
        ledger.write_bytes(orig_ledger + pending_evt)
        out_inc = self.root / "out_inc"
        res = self.run_cli("backup", "--out", out_inc)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: store not healthy: {self.store}\n")
        self.assertFalse(out_inc.exists())

        # 6. Corrupt ledger.jsonl (unparsable JSON)
        ledger.write_bytes(b"{not valid json\n")
        out_bad_ledger = self.root / "out_bad_ledger"
        res = self.run_cli("backup", "--out", out_bad_ledger)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: store not healthy: {self.store}\n")
        self.assertFalse(out_bad_ledger.exists())
        ledger.write_bytes(orig_ledger)

    def test_ac23_restore_errors_and_no_mutation(self):
        f1 = self.write_input("v1.txt", "original text\n")
        self.assertEqual(self.run_cli("source", "put", "doc", "--file", f1).returncode, 0)
        good_backup = self.root / "good_backup"
        self.assertEqual(self.run_cli("backup", "--out", good_backup).returncode, 0)

        # 1. Restore into non-empty store leaves existing data unchanged
        before_ledger = (self.store / "ledger.jsonl").read_bytes()
        before_rev = (self.store / "sources" / "doc" / "1.txt").read_bytes()
        res = self.run_cli("restore", "--from", good_backup, store=self.store)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: target not empty: {self.store}\n")
        self.assertEqual((self.store / "ledger.jsonl").read_bytes(), before_ledger)
        self.assertEqual((self.store / "sources" / "doc" / "1.txt").read_bytes(), before_rev)

        # 2. Restore from missing backup creates nothing
        target = self.root / "never_created"
        missing = self.root / "does_not_exist"
        res = self.run_cli("restore", "--from", missing, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {missing}\n")
        self.assertFalse(target.exists())

        # 3. Restore from empty dir (no ledger.jsonl) creates nothing
        empty_dir = self.root / "empty_dir"
        empty_dir.mkdir()
        res = self.run_cli("restore", "--from", empty_dir, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {empty_dir}\n")
        self.assertFalse(target.exists())

        # 4. Restore from tampered revision bytes creates nothing
        rev_path = good_backup / "sources" / "doc" / "1.txt"
        orig_bytes = rev_path.read_bytes()
        rev_path.write_bytes(b"TAMPERED text\n")
        res = self.run_cli("restore", "--from", good_backup, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {good_backup}\n")
        self.assertFalse(target.exists())

        # 5. Restore from missing revision file creates nothing
        rev_path.unlink()
        res = self.run_cli("restore", "--from", good_backup, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {good_backup}\n")
        self.assertFalse(target.exists())
        rev_path.write_bytes(orig_bytes)

        # 6. Restore from tampered ledger.jsonl (corrupt JSON) creates nothing
        ledger_path = good_backup / "ledger.jsonl"
        orig_ledger = ledger_path.read_bytes()
        ledger_path.write_bytes(b"not-json\n")
        res = self.run_cli("restore", "--from", good_backup, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {good_backup}\n")
        self.assertFalse(target.exists())

        # 7. Restore from tampered ledger.jsonl (path traversal id) creates nothing
        bad_id_evt = {
            "event": "put",
            "id": "../escape",
            "kind": "document",
            "revision": 1,
            "observed": "2026-01-01T00:00:00Z",
            "effective": None,
            "author": None,
            "sha256": "0" * 64,
            "bytes": 1,
        }
        ledger_path.write_bytes((json.dumps(bad_id_evt) + "\n").encode("utf-8"))
        res = self.run_cli("restore", "--from", good_backup, store=target)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: invalid backup: {good_backup}\n")
        self.assertFalse(target.exists())
        ledger_path.write_bytes(orig_ledger)

        # Verify no leftover staging directories in self.root
        leftovers = [p.name for p in self.root.iterdir() if p.name.startswith(".tmp-")]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
