import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class V0SourceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "store"
        self.env = dict(
            os.environ,
            IVIK_HOME=str(self.root / "home"),
            IVIK_MODEL_DIR=str(self.root / "models"),
            IVIK_V0_STORE=str(self.store),
        )
        self.repo_root = os.getcwd()

    def run_cli(self, *args, env=None, cwd=None):
        return subprocess.run(
            [sys.executable, os.path.join(self.repo_root, "ivik.py"), *map(str, args)],
            cwd=cwd or self.repo_root,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def write_input(self, name, content):
        path = self.root / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def test_ac1_put_and_default_store_creation(self):
        data = b"Alpha launch is proposed.\n"
        f = self.write_input("f.txt", data)
        res = self.run_cli(
            "source", "put", "plan",
            "--file", f,
            "--author", "dana",
            "--observed", "2026-01-01T00:00:00Z",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        expected_sha = hashlib.sha256(data).hexdigest()
        self.assertEqual(
            res.stdout,
            f"STORED plan revision=1 sha256={expected_sha} bytes={len(data)}\n",
        )
        self.assertEqual((self.store / "sources/plan/1.txt").read_bytes(), data)
        # Ledger must never contain source text
        ledger_text = (self.store / "ledger.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("Alpha launch", ledger_text)

    def test_default_store_path_and_no_create_on_read(self):
        workdir = self.root / "wd"
        workdir.mkdir()
        env = dict(self.env)
        env.pop("IVIK_V0_STORE", None)

        res = self.run_cli("source", "list", env=env, cwd=str(workdir))
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout, "SOURCES active=0 deleted=0\n")
        self.assertFalse((workdir / ".ivik_v0").exists())

        res = self.run_cli("source", "check", env=env, cwd=str(workdir))
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout, "CHECK sources=0 revisions=0 deleted=0 status=ok\n")
        self.assertFalse((workdir / ".ivik_v0").exists())

        f = self.write_input("d.txt", "hello\n")
        res = self.run_cli("source", "put", "doc1", "--file", f, env=env, cwd=str(workdir))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((workdir / ".ivik_v0/sources/doc1/1.txt").is_file())

    def test_ac2_revisions_unchanged_and_show(self):
        d1 = b"Alpha launch is proposed.\n"
        d2 = b"Alpha launch is approved."  # no trailing LF
        f1 = self.write_input("f1.txt", d1)
        f2 = self.write_input("f2.txt", d2)

        r1 = self.run_cli(
            "source", "put", "plan",
            "--file", f1, "--author", "dana", "--observed", "2026-01-01T00:00:00Z",
        )
        self.assertEqual(r1.returncode, 0)

        r2 = self.run_cli(
            "source", "put", "plan",
            "--file", f2, "--author", "eli", "--observed", "2026-02-01T00:00:00Z",
            "--effective", "2026-02-15",
        )
        self.assertEqual(r2.returncode, 0)
        sha2 = hashlib.sha256(d2).hexdigest()
        self.assertEqual(
            r2.stdout,
            f"STORED plan revision=2 sha256={sha2} bytes={len(d2)}\n",
        )

        # Identical text -> UNCHANGED
        r3 = self.run_cli(
            "source", "put", "plan",
            "--file", f2, "--observed", "2026-03-01T00:00:00Z",
        )
        self.assertEqual(r3.returncode, 0)
        self.assertEqual(r3.stderr, "")
        self.assertEqual(r3.stdout, "UNCHANGED plan revision=2\n")

        # Show revision 1
        s1 = self.run_cli("source", "show", "plan", "--revision", "1")
        self.assertEqual(s1.returncode, 0)
        sha1 = hashlib.sha256(d1).hexdigest()
        self.assertEqual(
            s1.stdout,
            f"SOURCE plan kind=document revision=1 of=2 observed=2026-01-01T00:00:00Z "
            f"effective=- author=dana sha256={sha1} bytes={len(d1)}\n"
            f"Alpha launch is proposed.\n",
        )

        # Show latest (revision 2; final LF added because d2 lacked one)
        s2 = self.run_cli("source", "show", "plan")
        self.assertEqual(s2.returncode, 0)
        self.assertEqual(
            s2.stdout,
            f"SOURCE plan kind=document revision=2 of=2 observed=2026-02-01T00:00:00Z "
            f"effective=2026-02-15 author=eli sha256={sha2} bytes={len(d2)}\n"
            f"Alpha launch is approved.\n",
        )

        # Invalid revision number
        s_bad = self.run_cli("source", "show", "plan", "--revision", "3")
        self.assertEqual(s_bad.returncode, 2)
        self.assertEqual(s_bad.stdout, "")
        self.assertEqual(s_bad.stderr, "error: revision not found: plan 3\n")

    def test_ac3_validation_and_conversation(self):
        f = self.write_input("f.txt", "hello\n")

        res = self.run_cli("source", "put", "Bad_ID", "--file", f)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: invalid source id: Bad_ID\n")

        res = self.run_cli("source", "show", "nosuch")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: source not found: nosuch\n")

        conv_bad = self.write_input("c_bad.txt", "alice: hello\nno separator here\n")
        res = self.run_cli("source", "put", "c", "--file", conv_bad, "--kind", "conversation")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: invalid conversation line 2\n")

        # Nothing stored
        lst = self.run_cli("source", "list")
        self.assertEqual(lst.returncode, 0)
        self.assertEqual(lst.stdout, "SOURCES active=0 deleted=0\n")

        # Valid conversation with blank line
        conv_ok = self.write_input("c_ok.txt", "alice: hello\n\nbob: hi there\n")
        res = self.run_cli("source", "put", "c", "--file", conv_ok, "--kind", "conversation")
        self.assertEqual(res.returncode, 0, res.stderr)

        # Kind immutability
        res = self.run_cli("source", "put", "c", "--file", f, "--kind", "document")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stderr, "error: source kind cannot change: c\n")

        # Putting conversation again without --kind inherits conversation kind
        res = self.run_cli("source", "put", "c", "--file", conv_bad)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stderr, "error: invalid conversation line 2\n")

    def test_check_order_and_input_validation(self):
        # Missing file
        res = self.run_cli("source", "put", "s1", "--file", self.root / "missing.txt")
        self.assertEqual(res.returncode, 2)
        self.assertTrue(res.stderr.startswith("error: cannot read file: "))

        # Invalid UTF-8
        bad_utf8 = self.write_input("bad.bin", b"\xff\xfe\x00")
        res = self.run_cli("source", "put", "s1", "--file", bad_utf8)
        self.assertEqual(res.returncode, 2)
        self.assertTrue(res.stderr.startswith("error: cannot read file: "))

        # Empty / whitespace-only text
        empty = self.write_input("empty.txt", "   \n\t\n")
        res = self.run_cli("source", "put", "s1", "--file", empty)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stderr, "error: source text is empty\n")

        # Invalid author
        ok = self.write_input("ok.txt", "content\n")
        for bad_author in ("", "alice smith", "a" * 65):
            res = self.run_cli("source", "put", "s1", "--file", ok, "--author", bad_author)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stderr, f"error: invalid author: {bad_author}\n")

        # Invalid observed time
        for bad_ts in ("2026-01-01", "2026-02-29T00:00:00Z", "2026-01-01T24:00:00Z"):
            res = self.run_cli("source", "put", "s1", "--file", ok, "--observed", bad_ts)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stderr, f"error: invalid time: {bad_ts}\n")

        # Invalid effective date
        for bad_date in ("2026-02-29", "2026-1-1", "2026-13-01"):
            res = self.run_cli("source", "put", "s1", "--file", ok, "--effective", bad_date)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stderr, f"error: invalid date: {bad_date}\n")

    def test_ac4_as_of_and_monotonic_observed(self):
        f1 = self.write_input("f1.txt", "rev one\n")
        f2 = self.write_input("f2.txt", "rev two\n")
        f3 = self.write_input("f3.txt", "rev three\n")

        self.assertEqual(
            self.run_cli("source", "put", "plan", "--file", f1, "--observed", "2026-01-01T00:00:00Z").returncode,
            0,
        )
        self.assertEqual(
            self.run_cli("source", "put", "plan", "--file", f2, "--observed", "2026-02-01T00:00:00Z").returncode,
            0,
        )

        # --as-of between rev 1 and rev 2 -> rev 1
        res = self.run_cli("source", "show", "plan", "--as-of", "2026-01-15T00:00:00Z")
        self.assertEqual(res.returncode, 0)
        self.assertIn("revision=1 of=2", res.stdout)
        self.assertTrue(res.stdout.endswith("rev one\n"))

        # --as-of exact rev 2 timestamp -> rev 2
        res = self.run_cli("source", "show", "plan", "--as-of", "2026-02-01T00:00:00Z")
        self.assertEqual(res.returncode, 0)
        self.assertIn("revision=2 of=2", res.stdout)

        # --as-of before rev 1
        res = self.run_cli("source", "show", "plan", "--as-of", "2025-12-31T00:00:00Z")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: source not visible at 2025-12-31T00:00:00Z: plan\n")

        # Monotonic observed time violation (new text)
        res = self.run_cli("source", "put", "plan", "--file", f3, "--observed", "2026-01-10T00:00:00Z")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: observed time precedes revision 2 of plan\n")

        # Monotonic observed time violation even with identical text (checked before UNCHANGED)
        res = self.run_cli("source", "put", "plan", "--file", f2, "--observed", "2026-01-10T00:00:00Z")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stderr, "error: observed time precedes revision 2 of plan\n")

        # Still of=2
        res = self.run_cli("source", "show", "plan")
        self.assertEqual(res.returncode, 0)
        self.assertIn("revision=2 of=2", res.stdout)

        # Equal observed time is allowed
        res = self.run_cli("source", "put", "plan", "--file", f3, "--observed", "2026-02-01T00:00:00Z")
        self.assertEqual(res.returncode, 0)
        self.assertIn("STORED plan revision=3", res.stdout)

    def test_ac5_erasing_delete(self):
        token = "zqxwunique"
        f1 = self.write_input("f1.txt", f"First {token} text\n")
        f2 = self.write_input("f2.txt", f"Second {token} text\n")

        self.assertEqual(
            self.run_cli("source", "put", "plan", "--file", f1, "--observed", "2026-01-01T00:00:00Z").returncode,
            0,
        )
        self.assertEqual(
            self.run_cli("source", "put", "plan", "--file", f2, "--observed", "2026-02-01T00:00:00Z").returncode,
            0,
        )

        # Simulate derived index containing the token
        idx_dir = self.store / "index"
        idx_dir.mkdir(parents=True, exist_ok=True)
        (idx_dir / "postings.json").write_text(json.dumps({"token": token}), encoding="utf-8")

        res = self.run_cli("source", "delete", "plan")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stderr, "")
        self.assertEqual(res.stdout, "DELETED plan revisions=2\n")

        # No file under store contains the token
        for dirpath, _, filenames in os.walk(self.store):
            for fname in filenames:
                raw = Path(dirpath, fname).read_bytes()
                self.assertNotIn(token.encode("utf-8"), raw)

        # show, put, and delete on deleted source fail with 'source deleted: plan'
        for cmd in (
            ("source", "show", "plan"),
            ("source", "put", "plan", "--file", f1),
            ("source", "delete", "plan"),
        ):
            r = self.run_cli(*cmd)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")
            self.assertEqual(r.stderr, "error: source deleted: plan\n")

        # source list shows deleted source
        lst = self.run_cli("source", "list")
        self.assertEqual(lst.returncode, 0)
        self.assertEqual(
            lst.stdout,
            "plan kind=document revisions=2 status=deleted\n"
            "SOURCES active=0 deleted=1\n",
        )

    def test_ac6_check_and_corruption(self):
        f1 = self.write_input("f1.txt", "plan text\n")
        f2 = self.write_input("f2.txt", "notes text\n")

        self.assertEqual(self.run_cli("source", "put", "plan", "--file", f1).returncode, 0)
        self.assertEqual(self.run_cli("source", "put", "notes", "--file", f2).returncode, 0)

        res = self.run_cli("source", "check")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stderr, "")
        self.assertEqual(res.stdout, "CHECK sources=2 revisions=2 deleted=0 status=ok\n")

        # Append a byte to plan/1.txt
        rev_file = self.store / "sources/plan/1.txt"
        rev_file.write_bytes(rev_file.read_bytes() + b"x")

        res = self.run_cli("source", "check")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stderr, "")
        self.assertEqual(
            res.stdout,
            "CORRUPT plan revision=1\n"
            "CHECK sources=2 revisions=2 deleted=0 status=corrupt\n",
        )

        # source show refuses corrupted revision
        res = self.run_cli("source", "show", "plan")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: source corrupted: plan revision 1\n")

        # Missing revision file is also detected as corrupt
        (self.store / "sources/notes/1.txt").unlink()
        res = self.run_cli("source", "check")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(
            res.stdout,
            "CORRUPT notes revision=1\n"
            "CORRUPT plan revision=1\n"
            "CHECK sources=2 revisions=2 deleted=0 status=corrupt\n",
        )

    def test_unusable_store(self):
        # Store path is a regular file
        file_store = self.root / "not_a_dir"
        file_store.write_text("oops", encoding="utf-8")
        env = dict(self.env, IVIK_V0_STORE=str(file_store))
        res = self.run_cli("source", "list", env=env)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: cannot access store: {file_store}\n")

        # Corrupted ledger.jsonl
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "ledger.jsonl").write_text("not json\n", encoding="utf-8")
        res = self.run_cli("source", "list")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: cannot access store: {self.store}\n")

    def test_metadata_only_revisions_and_idempotent_retries(self):
        data = b"Same authoritative text.\n"
        f = self.write_input("same.txt", data)

        # Initial put with author and effective date
        r1 = self.run_cli(
            "source", "put", "doc",
            "--file", f,
            "--author", "dana",
            "--observed", "2026-01-01T00:00:00Z",
            "--effective", "2026-01-05",
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertIn("STORED doc revision=1", r1.stdout)

        # Idempotent retry: omitted metadata + default timestamp -> UNCHANGED
        r_retry_default = self.run_cli("source", "put", "doc", "--file", f)
        self.assertEqual(r_retry_default.returncode, 0, r_retry_default.stderr)
        self.assertEqual(r_retry_default.stdout, "UNCHANGED doc revision=1\n")

        # Idempotent retry: identical explicit author/effective + later observed -> UNCHANGED
        r_retry_same = self.run_cli(
            "source", "put", "doc",
            "--file", f,
            "--author", "dana",
            "--effective", "2026-01-05",
            "--observed", "2026-01-02T00:00:00Z",
        )
        self.assertEqual(r_retry_same.returncode, 0, r_retry_same.stderr)
        self.assertEqual(r_retry_same.stdout, "UNCHANGED doc revision=1\n")

        # Explicit effective date correction with identical bytes -> STORED revision 2
        # Preserves existing author when --author is omitted
        r2 = self.run_cli(
            "source", "put", "doc",
            "--file", f,
            "--observed", "2026-01-03T00:00:00Z",
            "--effective", "2026-01-10",
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("STORED doc revision=2", r2.stdout)

        s2 = self.run_cli("source", "show", "doc")
        self.assertEqual(s2.returncode, 0, s2.stderr)
        self.assertIn("revision=2 of=2 observed=2026-01-03T00:00:00Z effective=2026-01-10 author=dana", s2.stdout)

        # Retrying the same effective date correction -> UNCHANGED
        r2_retry = self.run_cli(
            "source", "put", "doc",
            "--file", f,
            "--observed", "2026-01-04T00:00:00Z",
            "--effective", "2026-01-10",
        )
        self.assertEqual(r2_retry.returncode, 0, r2_retry.stderr)
        self.assertEqual(r2_retry.stdout, "UNCHANGED doc revision=2\n")

        # Explicit author correction with identical bytes -> STORED revision 3
        # Preserves existing effective date when --effective is omitted
        r3 = self.run_cli(
            "source", "put", "doc",
            "--file", f,
            "--author", "eli",
            "--observed", "2026-01-05T00:00:00Z",
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertIn("STORED doc revision=3", r3.stdout)

        s3 = self.run_cli("source", "show", "doc")
        self.assertEqual(s3.returncode, 0, s3.stderr)
        self.assertIn("revision=3 of=3 observed=2026-01-05T00:00:00Z effective=2026-01-10 author=eli", s3.stdout)

        # Original revision 1 provenance remains intact
        s1 = self.run_cli("source", "show", "doc", "--revision", "1")
        self.assertEqual(s1.returncode, 0, s1.stderr)
        self.assertIn("revision=1 of=3 observed=2026-01-01T00:00:00Z effective=2026-01-05 author=dana", s1.stdout)

    def test_put_fault_injection_rollback_and_orphan_recovery(self):
        from ivik.v0.errors import V0Error
        from ivik.v0.store import SourceStore

        store = SourceStore(self.store)
        f1 = self.write_input("p1.txt", "first version\n")
        f2 = self.write_input("p2.txt", "second version\n")

        # Fault-inject ledger append failure on first put -> rolls back revision file
        orig_append = store._append_ledger_event

        def fail_append(_event):
            raise V0Error(f"cannot access store: {self.store}")

        store._append_ledger_event = fail_append
        with self.assertRaises(V0Error):
            store.put("plan", str(f1), observed="2026-01-01T00:00:00Z")
        store._append_ledger_event = orig_append

        self.assertFalse((self.store / "sources/plan/1.txt").exists())
        self.assertFalse((self.store / "sources/plan").exists())
        chk = self.run_cli("source", "check")
        self.assertEqual(chk.returncode, 0, chk.stdout)

        # Retry succeeds cleanly
        status, rec = store.put("plan", str(f1), observed="2026-01-01T00:00:00Z")
        self.assertEqual(status, "STORED")
        self.assertEqual(rec.revision, 1)

        # Simulate hard crash leaving an uncommitted orphan revision file + leftover .tmp
        (self.store / "sources/plan/2.txt").write_text("uncommitted crash bytes\n", encoding="utf-8")
        (self.store / "sources/plan/.tmp-crash").write_text("partial", encoding="utf-8")
        (self.store / "sources/ghost").mkdir(parents=True, exist_ok=True)
        (self.store / "sources/ghost/1.txt").write_text("orphan source\n", encoding="utf-8")

        chk_orphan = self.run_cli("source", "check")
        self.assertEqual(chk_orphan.returncode, 1)
        self.assertEqual(chk_orphan.stderr, "")
        self.assertIn("ORPHAN sources/ghost/1.txt\n", chk_orphan.stdout)
        self.assertIn("ORPHAN sources/plan/.tmp-crash\n", chk_orphan.stdout)
        self.assertIn("ORPHAN sources/plan/2.txt\n", chk_orphan.stdout)
        self.assertIn("status=corrupt\n", chk_orphan.stdout)

        # Retrying put on plan recovers its orphan 2.txt and leftover .tmp file
        r2 = self.run_cli("source", "put", "plan", "--file", f2, "--observed", "2026-02-01T00:00:00Z")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("STORED plan revision=2", r2.stdout)
        self.assertFalse((self.store / "sources/plan/.tmp-crash").exists())
        self.assertEqual((self.store / "sources/plan/2.txt").read_text(encoding="utf-8"), "second version\n")

        # After removing unrelated ghost orphan, store check is clean again
        (self.store / "sources/ghost/1.txt").unlink()
        (self.store / "sources/ghost").rmdir()
        chk_ok = self.run_cli("source", "check")
        self.assertEqual(chk_ok.returncode, 0, chk_ok.stdout)
        self.assertEqual(chk_ok.stdout, "CHECK sources=1 revisions=2 deleted=0 status=ok\n")

    def test_delete_fault_injection_at_transaction_boundaries(self):
        from ivik.v0.errors import V0Error
        from ivik.v0.store import SourceStore

        token = "secretfaulttoken"
        f1 = self.write_input("d1.txt", f"Body with {token}\n")
        f2 = self.write_input("d2.txt", "Keep me alive\n")

        # Boundary 1: failure while removing sources/<id> after delete_pending
        self.assertEqual(self.run_cli("source", "put", "s1", "--file", f1, "--observed", "2026-01-01T00:00:00Z").returncode, 0)
        self.assertEqual(self.run_cli("source", "put", "keep", "--file", f2, "--observed", "2026-01-01T00:00:00Z").returncode, 0)
        # Warm derived index containing token
        self.assertEqual(self.run_cli("evidence", token).returncode, 0)
        self.assertTrue((self.store / "index/bm25.json").is_file())

        store = SourceStore(self.store)
        orig_remove = store._remove_tree

        def fail_on_sources(target):
            if target == store.sources_dir / "s1":
                raise V0Error(f"cannot access store: {self.store}")
            return orig_remove(target)

        store._remove_tree = fail_on_sources
        with self.assertRaises(V0Error):
            store.delete("s1", observed="2026-01-02T00:00:00Z")
        store._remove_tree = orig_remove

        # Show and put immediately reject s1 as deleted, and check flags residual files + incomplete delete
        self.assertEqual(self.run_cli("source", "show", "s1").returncode, 2)
        self.assertEqual(self.run_cli("source", "put", "s1", "--file", f1).returncode, 2)
        chk1 = self.run_cli("source", "check")
        self.assertEqual(chk1.returncode, 1)
        self.assertIn("RESIDUAL s1 delete-incomplete\n", chk1.stdout)
        self.assertIn("RESIDUAL s1 sources/s1/1.txt\n", chk1.stdout)
        self.assertIn("RESIDUAL s1 index/bm25.json\n", chk1.stdout)
        self.assertIn("status=corrupt\n", chk1.stdout)

        # Boundary 2: retry removes sources/s1, then fails removing index/
        def fail_on_index(target):
            if target == store.index_dir:
                raise V0Error(f"cannot access store: {self.store}")
            return orig_remove(target)

        store._remove_tree = fail_on_index
        with self.assertRaises(V0Error):
            store.delete("s1")
        store._remove_tree = orig_remove

        self.assertFalse((self.store / "sources/s1").exists())
        self.assertTrue((self.store / "index/bm25.json").is_file())
        chk2 = self.run_cli("source", "check")
        self.assertEqual(chk2.returncode, 1)
        self.assertIn("RESIDUAL s1 delete-incomplete\n", chk2.stdout)
        self.assertIn("RESIDUAL s1 index/bm25.json\n", chk2.stdout)

        # Boundary 3: retry removes index/, then fails appending final delete tombstone
        orig_append = store._append_ledger_event

        def fail_final_delete(event):
            if event.get("event") == "delete":
                raise V0Error(f"cannot access store: {self.store}")
            return orig_append(event)

        store._append_ledger_event = fail_final_delete
        with self.assertRaises(V0Error):
            store.delete("s1")
        store._append_ledger_event = orig_append

        self.assertFalse((self.store / "index").exists())
        chk3 = self.run_cli("source", "check")
        self.assertEqual(chk3.returncode, 1)
        self.assertIn("RESIDUAL s1 delete-incomplete\n", chk3.stdout)

        # Final retry completes idempotently and reports DELETED
        res_ok = self.run_cli("source", "delete", "s1")
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
        self.assertEqual(res_ok.stdout, "DELETED s1 revisions=1\n")

        # No residual token anywhere in store, check is ok, further delete rejected
        for path in self.store.rglob("*"):
            if path.is_file():
                self.assertNotIn(token.encode("utf-8"), path.read_bytes())
        chk_done = self.run_cli("source", "check")
        self.assertEqual(chk_done.returncode, 0, chk_done.stdout)
        self.assertEqual(chk_done.stdout, "CHECK sources=1 revisions=1 deleted=1 status=ok\n")

        res_again = self.run_cli("source", "delete", "s1")
        self.assertEqual(res_again.returncode, 2)
        self.assertEqual(res_again.stderr, "error: source deleted: s1\n")

    def test_delete_recovery_from_residual_files_after_final_tombstone(self):
        # Simulate a legacy/interrupted store where a final 'delete' tombstone exists
        # alongside residual source files and index postings for the deleted source.
        f1 = self.write_input("r1.txt", "sensitive residual phrase\n")
        self.assertEqual(self.run_cli("source", "put", "old", "--file", f1, "--observed", "2026-01-01T00:00:00Z").returncode, 0)
        self.assertEqual(self.run_cli("evidence", "sensitive").returncode, 0)

        # Append a final delete tombstone directly without cleaning files/index
        ledger = self.store / "ledger.jsonl"
        with open(ledger, "ab") as handle:
            handle.write(b'{"event":"delete","id":"old","observed":"2026-01-02T00:00:00Z"}\n')

        chk = self.run_cli("source", "check")
        self.assertEqual(chk.returncode, 1)
        self.assertIn("RESIDUAL old sources/old/1.txt\n", chk.stdout)
        self.assertIn("RESIDUAL old index/bm25.json\n", chk.stdout)

        # Retrying delete cleans up residual files & index idempotently
        res = self.run_cli("source", "delete", "old")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "DELETED old revisions=1\n")

        chk_ok = self.run_cli("source", "check")
        self.assertEqual(chk_ok.returncode, 0, chk_ok.stdout)
        self.assertEqual(chk_ok.stdout, "CHECK sources=0 revisions=0 deleted=1 status=ok\n")

        # Subsequent delete now fails as already deleted
        res_dup = self.run_cli("source", "delete", "old")
        self.assertEqual(res_dup.returncode, 2)
        self.assertEqual(res_dup.stderr, "error: source deleted: old\n")


if __name__ == "__main__":
    unittest.main()
