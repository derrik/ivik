"""Unit and CLI tests for IVIK V0 evidence retrieval (T2: AC7-AC15)."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from ivik.v0.evidence import retrieve_evidence
from ivik.v0.index import RetrievalHit, RetrievalResult, Retriever
from ivik.v0.store import SourceStore
from ivik.v0.text import extract_context, segment_text, tokenize


class TestV0Text(unittest.TestCase):
    def test_tokenize_nfkc_casefold_and_cjk(self):
        self.assertEqual(tokenize("CAFÉ opening"), ["café", "opening"])
        self.assertEqual(tokenize("cafe\u0301"), ["café"])
        self.assertEqual(tokenize("東京都庁の会議"), ["東", "京", "都", "庁", "の", "会", "議"])
        self.assertEqual(tokenize("カタカナ テスト"), ["カ", "タ", "カ", "ナ", "テ", "ス", "ト"])
        self.assertEqual(tokenize("한글 테스트"), ["한", "글", "테", "스", "트"])
        self.assertEqual(tokenize("?! ... ---"), [])
        self.assertEqual(tokenize("v2.0 alpha_1"), ["v2", "0", "alpha", "1"])

    def test_document_segmentation(self):
        text = "line one\nline two\n\n  \nline five\n"
        segs = segment_text(text, "document")
        self.assertEqual(len(segs), 2)
        self.assertEqual((segs[0].start_line, segs[0].end_line), (1, 2))
        self.assertEqual(segs[0].text, "line one\nline two")
        self.assertEqual((segs[1].start_line, segs[1].end_line), (5, 5))
        self.assertEqual(segs[1].text, "line five")

    def test_conversation_exchange_frame(self):
        text = (
            "alice: hi\n"
            "alice: when do we ship\n"
            "bob: the launch is friday\n"
            "bob: confirmed\n"
            "alice: great thanks\n"
        )
        # Hit on line 3 (bob): preceding is alice (differs), following is bob (same).
        c_start, c_end, lines = extract_context(text, "conversation", 3, 3, turn_index=2)
        self.assertEqual((c_start, c_end), (2, 3))
        self.assertEqual(
            lines,
            [(2, "alice: when do we ship"), (3, "bob: the launch is friday")],
        )


class TestV0EvidenceCLI(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.store = self.root / "store"
        self.env = dict(
            os.environ,
            IVIK_HOME=str(self.root / "home"),
            IVIK_MODEL_DIR=str(self.root / "models"),
            IVIK_V0_STORE=str(self.store),
        )
        self.input_file = self.root / "input.txt"
        self.ts1 = "2026-01-01T00:00:00Z"
        self.ts2 = "2026-02-01T00:00:00Z"

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=os.getcwd(),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def put(self, name, text, *, kind=None, observed=None, author="dana"):
        self.input_file.write_text(text, encoding="utf-8")
        cmd = ["source", "put", name, "--file", str(self.input_file), "--author", author]
        if kind is not None:
            cmd.extend(["--kind", kind])
        cmd.extend(["--observed", observed or self.ts1])
        res = self.run_cli(*cmd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        return res.stdout

    def test_ac7_basic_document_evidence(self):
        self.put("a", "The launch was approved.")
        self.put("b", "Weather report.")
        res = self.run_cli("evidence", "launch")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        lines = res.stdout.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(
            lines[0],
            "EVIDENCE status=unassessed as_of=latest sources=2 segments=2 "
            "matched=1 hits=1 chars=24 budget=2000 truncated=no",
        )
        self.assertTrue(
            lines[1].startswith(
                f"HIT 1 source=a revision=1 observed={self.ts1} hit=1-1 context=1-1 score="
            ),
            lines[1],
        )
        score_str = lines[1].split("score=", 1)[1]
        self.assertRegex(score_str, r"^\d+\.\d{4}$")
        self.assertGreater(float(score_str), 0.0)
        self.assertEqual(lines[2], "  1| The launch was approved.")

    def test_ac8_language_aware_matching_and_empty_query(self):
        self.put("x", "CAFÉ opening")
        self.put("y", "東京都庁の会議")
        self.put("z", "unrelated")

        res_fr = self.run_cli("evidence", "café")
        self.assertEqual(res_fr.returncode, 0, res_fr.stderr)
        fr_lines = res_fr.stdout.splitlines()
        self.assertIn("matched=1 hits=1", fr_lines[0])
        self.assertIn("source=x ", fr_lines[1])

        res_ja = self.run_cli("evidence", "東京")
        self.assertEqual(res_ja.returncode, 0, res_ja.stderr)
        ja_lines = res_ja.stdout.splitlines()
        self.assertIn("matched=1 hits=1", ja_lines[0])
        self.assertIn("source=y ", ja_lines[1])

        res_empty = self.run_cli("evidence", "?!")
        self.assertEqual(res_empty.returncode, 2)
        self.assertEqual(res_empty.stdout, "")
        self.assertEqual(res_empty.stderr, "error: query has no searchable terms\n")

    def test_ac9_temporal_as_of_visibility(self):
        self.put("plan", "launch proposed", observed=self.ts1)
        self.put("plan", "launch approved", observed=self.ts2)

        res_latest = self.run_cli("evidence", "launch")
        self.assertEqual(res_latest.returncode, 0, res_latest.stderr)
        lines = res_latest.stdout.splitlines()
        self.assertIn("as_of=latest", lines[0])
        self.assertIn("matched=1 hits=1", lines[0])
        self.assertIn("source=plan revision=2", lines[1])
        self.assertEqual(lines[2], "  1| launch approved")

        res_past = self.run_cli("evidence", "launch", "--as-of", "2026-01-15T00:00:00Z")
        self.assertEqual(res_past.returncode, 0, res_past.stderr)
        past_lines = res_past.stdout.splitlines()
        self.assertIn("as_of=2026-01-15T00:00:00Z", past_lines[0])
        self.assertIn("matched=1 hits=1", past_lines[0])
        self.assertIn("source=plan revision=1", past_lines[1])
        self.assertEqual(past_lines[2], "  1| launch proposed")

        res_before = self.run_cli("evidence", "launch", "--as-of", "2025-12-31T00:00:00Z")
        self.assertEqual(res_before.returncode, 0, res_before.stderr)
        self.assertEqual(
            res_before.stdout,
            "EVIDENCE status=unassessed as_of=2025-12-31T00:00:00Z sources=0 segments=0 "
            "matched=0 hits=0 chars=0 budget=2000 truncated=no\n"
            "NOMATCH sources=0 segments=0 absence not established\n",
        )

    def test_ac10_conversation_exchange_frame(self):
        conv = (
            "alice: when do we ship\n"
            "bob: the launch is friday\n"
            "alice: great thanks\n"
            "bob: bye\n"
        )
        self.put("chat", conv, kind="conversation")
        res = self.run_cli("evidence", "launch")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertEqual(len(lines), 5)
        self.assertIn("HIT 1 source=chat revision=1", lines[1])
        self.assertIn("hit=2-2 context=1-3", lines[1])
        self.assertEqual(
            lines[2:],
            [
                "  1| alice: when do we ship",
                "  2| bob: the launch is friday",
                "  3| alice: great thanks",
            ],
        )

    def test_ac11_dedup_hits_inside_printed_context(self):
        conv = "alice: launch plan?\nbob: launch friday\n"
        self.put("chat", conv, kind="conversation")
        res = self.run_cli("evidence", "launch")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertIn("matched=2 hits=1", lines[0])
        self.assertIn("truncated=no", lines[0])
        self.assertEqual(sum(1 for l in lines if l.startswith("HIT ")), 1)

    def test_ac12_limit_truncation_and_validation(self):
        self.put("a", "launch alpha")
        self.put("b", "launch beta")
        self.put("c", "launch gamma")

        res = self.run_cli("evidence", "launch", "--limit", "1")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertIn("matched=3 hits=1", lines[0])
        self.assertIn("truncated=limit", lines[0])
        self.assertEqual(sum(1 for l in lines if l.startswith("HIT ")), 1)
        self.assertIn("source=a ", lines[1])

        res_bad_lim = self.run_cli("evidence", "launch", "--limit", "0")
        self.assertEqual(res_bad_lim.returncode, 2)
        self.assertEqual(res_bad_lim.stdout, "")
        self.assertEqual(res_bad_lim.stderr, "error: --limit must be between 1 and 50\n")

        res_bad_lim_hi = self.run_cli("evidence", "launch", "--limit", "51")
        self.assertEqual(res_bad_lim_hi.returncode, 2)
        self.assertEqual(res_bad_lim_hi.stderr, "error: --limit must be between 1 and 50\n")

        res_bad_bud = self.run_cli("evidence", "launch", "--budget", "99")
        self.assertEqual(res_bad_bud.returncode, 2)
        self.assertEqual(res_bad_bud.stdout, "")
        self.assertEqual(
            res_bad_bud.stderr, "error: --budget must be between 100 and 100000\n"
        )

        res_bad_bud_hi = self.run_cli("evidence", "launch", "--budget", "100001")
        self.assertEqual(res_bad_bud_hi.returncode, 2)
        self.assertEqual(
            res_bad_bud_hi.stderr, "error: --budget must be between 100 and 100000\n"
        )

    def test_ac13_budget_truncation(self):
        # 60-character paragraph with 'launch' twice
        para_a = "launch launch " + ("x" * 46)
        self.assertEqual(len(para_a), 60)
        # 80-character paragraph with 'launch' once
        para_b = "launch " + ("y" * 73)
        self.assertEqual(len(para_b), 80)
        self.put("a", para_a)
        self.put("b", para_b)

        res = self.run_cli("evidence", "launch", "--budget", "100")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertEqual(
            lines[0],
            "EVIDENCE status=unassessed as_of=latest sources=2 segments=2 "
            "matched=2 hits=1 chars=60 budget=100 truncated=budget",
        )
        self.assertEqual(sum(1 for l in lines if l.startswith("HIT ")), 1)
        self.assertIn("source=a ", lines[1])

    def test_ac14_nomatch_output(self):
        self.put("doc", "alpha beta\n\ngamma delta")
        res = self.run_cli("evidence", "zebra")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "EVIDENCE status=unassessed as_of=latest sources=1 segments=2 "
            "matched=0 hits=0 chars=0 budget=2000 truncated=no\n"
            "NOMATCH sources=1 segments=2 absence not established\n",
        )

    def test_ac15_disposable_index_and_delete_erasure(self):
        self.put("secret", "The token zqxwunique appears here.")
        self.put("other", "Normal text without token.")

        res1 = self.run_cli("evidence", "zqxwunique")
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertIn("matched=1 hits=1", res1.stdout)
        self.assertTrue((self.store / "index").is_dir())

        # Remove index directory and repeat -> byte-identical stdout
        shutil.rmtree(self.store / "index")
        res2 = self.run_cli("evidence", "zqxwunique")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertEqual(res1.stdout, res2.stdout)

        # Corrupt index file -> rebuilt transparently
        (self.store / "index" / "bm25.json").write_text("{corrupt", encoding="utf-8")
        res3 = self.run_cli("evidence", "zqxwunique")
        self.assertEqual(res3.returncode, 0, res3.stderr)
        self.assertEqual(res1.stdout, res3.stdout)

        # Delete source -> erased everywhere and evidence reports matched=0
        del_res = self.run_cli("source", "delete", "secret")
        self.assertEqual(del_res.returncode, 0, del_res.stderr)

        res4 = self.run_cli("evidence", "zqxwunique")
        self.assertEqual(res4.returncode, 0, res4.stderr)
        self.assertIn("matched=0 hits=0", res4.stdout)
        self.assertIn("NOMATCH sources=1 segments=1 absence not established", res4.stdout)

        for path in self.store.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"zqxwunique", path.read_bytes(), str(path))

    def test_source_filter_and_errors(self):
        self.put("a", "launch in a")
        self.put("b", "launch in b")

        res = self.run_cli("evidence", "launch", "--source", "b")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertIn("sources=1 segments=1 matched=1 hits=1", lines[0])
        self.assertIn("source=b ", lines[1])

        res_missing = self.run_cli("evidence", "launch", "--source", "nosuch")
        self.assertEqual(res_missing.returncode, 2)
        self.assertEqual(res_missing.stderr, "error: source not found: nosuch\n")

        self.run_cli("source", "delete", "a")
        res_del = self.run_cli("evidence", "launch", "--source", "a")
        self.assertEqual(res_del.returncode, 2)
        self.assertEqual(res_del.stderr, "error: source deleted: a\n")

    def test_corrupted_revision_verified_on_delivery(self):
        self.put("a", "launch approved")
        # Build warm index first
        res1 = self.run_cli("evidence", "launch")
        self.assertEqual(res1.returncode, 0, res1.stderr)

        # Tamper with stored revision file after index is warm
        rev_path = self.store / "sources" / "a" / "1.txt"
        rev_path.write_text("launch tampered", encoding="utf-8")

        res2 = self.run_cli("evidence", "launch")
        self.assertEqual(res2.returncode, 2)
        self.assertEqual(res2.stdout, "")
        self.assertEqual(res2.stderr, "error: source corrupted: a revision 1\n")

    def test_empty_store_does_not_create_directory(self):
        self.assertFalse(self.store.exists())
        res = self.run_cli("evidence", "launch")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "EVIDENCE status=unassessed as_of=latest sources=0 segments=0 "
            "matched=0 hits=0 chars=0 budget=2000 truncated=no\n"
            "NOMATCH sources=0 segments=0 absence not established\n",
        )
        self.assertFalse(self.store.exists())

    def test_custom_retriever_interface(self):
        self.put("a", "hello world")
        store = SourceStore(self.store)

        class StubRetriever(Retriever):
            def search(self, st, scope, query):
                entry, rev = scope[0]
                return RetrievalResult(
                    source_count=1,
                    segment_count=1,
                    candidates=[
                        RetrievalHit(
                            source_id=entry.source_id,
                            revision=rev.revision,
                            observed=rev.observed,
                            kind=entry.kind,
                            start_line=1,
                            end_line=1,
                            turn_index=None,
                            score=1.5,
                        )
                    ],
                )

        resp = retrieve_evidence(store, "anything", retriever=StubRetriever())
        self.assertEqual(resp.matched, 1)
        self.assertEqual(len(resp.hits), 1)
        self.assertEqual(resp.hits[0].score, 1.5)


if __name__ == "__main__":
    unittest.main()
