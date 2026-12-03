"""Unit tests for the incremental lifecycle study (T3: AC13, AC14, AC15)."""

import contextlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import unittest

from ivik.candidates import CANDIDATES
from ivik.candidates.base import Candidate
from ivik.cli import main
from ivik.render import get_renderer, write_corpus
from ivik.runner.lifecycle import (PHASES, evaluate_candidate,
                                   event_fact, phase_probes,
                                   parse_lifecycle_candidates)
from ivik.world import generate_world, index


def run_cli(*argv):
    # Preserve the Phase II regression assertions under their explicit scoring
    # version. Phase II.1 default/strict lifecycle behavior has separate tests.
    if argv and argv[0] == 'run-lifecycle':
        argv = (*argv, '--measurement-version', '1')
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(map(str, argv)))
    return code, out.getvalue().splitlines(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.home = os.path.join(self.root, "home")
        self._environ = dict(os.environ)
        os.environ["IVIK_HOME"] = self.home
        for key in ("IVIK_LLM_API_KEY", "IVIK_LLM_MODEL", "IVIK_LLM_URL"):
            os.environ.pop(key, None)
        self.addCleanup(self._restore)

    def _restore(self):
        os.environ.clear()
        os.environ.update(self._environ)

    def lc_dir(self, index=1):
        return os.path.join(self.home, "lifecycle", "lc-%04d" % index)

    def record(self, index=1):
        with open(os.path.join(self.lc_dir(index), "result.json"),
                  encoding="utf-8") as handle:
            return json.load(handle)

    def candidate(self, record, name):
        return [c for c in record["candidates"] if c["name"] == name][0]


class TestRunLifecycle(Base):
    def test_ac13_phases_ingest_line(self):
        code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                   "--candidates", "grep")
        self.assertEqual(code, 0, err)
        phases = [l.split()[1] for l in lines if l.startswith("PHASE ")]
        self.assertEqual(phases, ["before", "after-update", "after-delete"])
        self.assertIn("INGEST grep full=1 incremental=2", lines)
        self.assertTrue(lines[-1].startswith("RESULT "))
        self.assertTrue(os.path.isfile(lines[-1].split(" ", 1)[1]))

    def test_ac13_after_update_retrievable(self):
        run_cli("run-lifecycle", "--seed", 2, "--candidates", "grep")
        grep = self.candidate(self.record(), "grep")
        updated = grep["phases"]["after-update"]
        self.assertTrue(updated["historical"]["pass"])
        self.assertTrue(updated["current"]["pass"])

    def test_ac14_grep_correction_and_deletion(self):
        code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                   "--candidates", "grep")
        self.assertEqual(code, 0, err)
        self.assertIn("PHASE before candidate=grep historical=pass current=fail",
                      lines)
        self.assertIn("PHASE after-update candidate=grep historical=pass "
                      "current=pass", lines)
        self.assertIn("PHASE after-delete candidate=grep historical=pass "
                      "current=fail", lines)
        self.assertIn("CLASSIFY grep stale_before=yes correction=pass "
                      "deletion=pass", lines)
        record = self.record()
        grep = self.candidate(record, "grep")
        self.assertTrue(grep["stale_before"])
        self.assertTrue(grep["correction"])
        self.assertTrue(grep["deletion"])
        # 'before' sees the pre-event value only; deleting reverts to it.
        before = grep["phases"]["before"]["current"]
        self.assertIn(record["pre_value"], before["answer"])
        self.assertNotIn(record["post_value"], before["answer"])
        deleted = grep["phases"]["after-delete"]["current"]
        self.assertIn(record["pre_value"], deleted["answer"])
        self.assertNotIn(record["post_value"], deleted["answer"])

    def test_ac14_none_fails_everything(self):
        code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                   "--candidates", "none")
        self.assertEqual(code, 0, err)
        self.assertEqual([l for l in lines if l.startswith("PHASE ")], [
            "PHASE before candidate=none historical=fail current=fail",
            "PHASE after-update candidate=none historical=fail current=fail",
            "PHASE after-delete candidate=none historical=fail current=fail",
        ])
        self.assertIn("CLASSIFY none stale_before=no correction=fail "
                      "deletion=fail", lines)
        self.assertIn("INGEST none full=1 incremental=2", lines)

    def test_defaults_cover_all_three_candidates(self):
        code, lines, err = run_cli("run-lifecycle", "--seed", 2)
        self.assertEqual(code, 0, err)
        self.assertEqual(len([l for l in lines if l.startswith("PHASE ")]), 9)
        for name in ("none", "grep", "sqlite-fts"):
            self.assertIn("INGEST %s full=1 incremental=2" % name, lines)
        self.assertEqual([c["name"] for c in self.record()["candidates"]],
                         ["none", "grep", "sqlite-fts"])

    def test_ac15_event_out_of_range(self):
        for event in (0, -1, 5):
            code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                       "--event", event)
            self.assertEqual(code, 2)
            self.assertEqual(lines, [])
            self.assertEqual(err.strip(), "error: event out of range")
        self.assertFalse(os.path.isdir(os.path.join(self.home, "lifecycle")))

    def test_ac15_event_range_follows_mutations(self):
        code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                   "--mutations", "7", "--event", "7")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.record()["event"], 7)
        code, _, err = run_cli("run-lifecycle", "--seed", 2,
                               "--mutations", "7", "--event", "8")
        self.assertEqual(code, 2)
        self.assertEqual(err.strip(), "error: event out of range")

    def test_ac15_unsupported_candidates(self):
        for name in ("llm", "oracle", "probe"):
            code, lines, err = run_cli("run-lifecycle", "--seed", 2,
                                       "--candidates", name)
            self.assertEqual(code, 2)
            self.assertEqual(lines, [])
            self.assertEqual(err.strip(),
                             "error: candidate does not support lifecycle: %s"
                             % name)
        code, _, err = run_cli("run-lifecycle", "--seed", 2,
                               "--candidates", "grep,bogus")
        self.assertEqual(code, 2)
        self.assertEqual(err.strip(), "error: unknown candidate: bogus")

    def test_ac15_two_studies_get_lc_0001_and_lc_0002(self):
        run_cli("run-lifecycle", "--seed", 2, "--candidates", "grep")
        run_cli("run-lifecycle", "--seed", 2, "--candidates", "grep",
                "--event", "2")
        self.assertEqual(sorted(os.listdir(os.path.join(self.home,
                                                        "lifecycle"))),
                         ["lc-0001", "lc-0002"])
        for index in (1, 2):
            self.assertTrue(os.path.isfile(os.path.join(self.lc_dir(index),
                                                        "result.json")))
        self.assertEqual(run_cli("list-runs")[1], [])
        self.assertFalse(os.path.exists(os.path.join(self.home,
                                                     "registry.jsonl")))

    def test_study_layout_has_no_private_state(self):
        run_cli("run-lifecycle", "--seed", 2, "--candidates", "sqlite-fts")
        record = self.record()
        self.assertEqual(record["document"], record["event_id"] + ".md")
        corpus = os.path.join(self.lc_dir(), "corpus")
        names = sorted(os.listdir(corpus))
        self.assertNotIn(record["document"], names)
        self.assertTrue(all(n.endswith(".md") for n in names))
        # Scratch is now per-process and destroyed after the isolated run.
        self.assertFalse(os.path.exists(os.path.join(self.lc_dir(), "work")))
        self.assertEqual(self.candidate(record, 'sqlite-fts')['security']['backend'],
                         'landlock-seccomp')
        self.assertGreater(self.candidate(record, "sqlite-fts")["storage_bytes"],
                           0)

    def test_deterministic(self):
        run_cli("run-lifecycle", "--seed", 3, "--candidates", "grep")
        run_cli("run-lifecycle", "--seed", 3, "--candidates", "grep")
        first, second = self.record(1), self.record(2)
        for key in ("hashes", "pre_value", "post_value", "year", "type",
                    "entity", "document", "phases"):
            self.assertEqual(first[key], second[key])
        for a, b in zip(first["candidates"], second["candidates"]):
            for verdict in ("stale_before", "correction", "deletion"):
                self.assertEqual(a[verdict], b[verdict])
            self.assertGreaterEqual(a["ingestion_seconds"], 0.0)
            self.assertEqual(
                [p["answer"] for ph in PHASES for p in a["phases"][ph].values()],
                [p["answer"] for ph in PHASES for p in b["phases"][ph].values()])


class CountingGrep(CANDIDATES["grep"]):
    name = "grep"

    def __init__(self):
        super().__init__()
        self.ingests = 0

    def ingest(self, corpus_dir, config):
        self.ingests += 1
        super().ingest(corpus_dir, config)


class TestIncrementalCandidates(unittest.TestCase):
    """add_document / remove_document update an index without re-ingesting."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = generate_world(2, 5, 4)
        documents = get_renderer("template").render(self.world)
        self.event = self.world["events"][0]
        self.doc_name = self.event["id"] + ".md"
        self.document = documents[self.doc_name]
        self.documents = documents
        self.corpus = os.path.join(self.tmp.name, "corpus")
        write_corpus({n: t for n, t in documents.items()
                      if n != self.doc_name}, self.corpus)
        kind, entity_id = event_fact(self.event)
        self.kind = kind
        self.entity_id = entity_id
        self.entity = index(self.world)[entity_id]["name"]
        self.probes = phase_probes(self.world, self.event, kind, entity_id,
                                   self.entity)
        self.pre, self.post = (p["expected"] for p in self.probes)
        self.current = [p for p in self.probes if p["label"] == "current"][0]
        self.config = {"work_dir": os.path.join(self.tmp.name, "work")}

    def answers(self, results):
        return [results[phase]["current"]["answer"] for phase in PHASES]

    def run_candidate(self, cand):
        results = evaluate_candidate(cand, self.probes, self.corpus,
                                     self.documents, self.doc_name,
                                     dict(self.config))
        return results, cand

    def test_grep_adds_and_removes_without_reingest(self):
        cand = CountingGrep()
        results, cand = self.run_candidate(cand)
        self.assertEqual(cand.ingests, 1)
        self.assertEqual(results["ingest"], {"full": 1, "incremental": 2})
        before, updated, deleted = self.answers(results["phases"])
        self.assertIn(self.pre, before)
        self.assertNotIn(self.post, before)
        self.assertIn(self.post, updated)
        self.assertNotIn(self.post, deleted)
        self.assertIn(self.pre, deleted)
        self.assertEqual(results["phases"]["before"]["current"]["as_of"],
                         self.event["year"])
        self.assertEqual(results["phases"]["after-update"]["historical"]["pass"],
                         True)

    def test_sqlite_fts_adds_and_removes_without_reingest(self):
        cand = CANDIDATES["sqlite-fts"]()
        results, _ = self.run_candidate(cand)
        before, updated, deleted = self.answers(results["phases"])
        self.assertNotIn(self.post, before)
        self.assertIn(self.post, updated)
        self.assertNotIn(self.post, deleted)
        self.assertEqual(results["ingest"], {"full": 1, "incremental": 2})
        self.assertIsNone(cand.db)  # the study releases the index
        db = sqlite3.connect(cand.path)
        self.addCleanup(db.close)
        rows = db.execute("SELECT COUNT(*) FROM lines WHERE doc = ?",
                          (self.doc_name,)).fetchone()[0]
        self.assertEqual(rows, 0)

    def test_none_ignores_corpus_updates(self):
        cand = CANDIDATES["none"]()
        results, _ = self.run_candidate(cand)
        for phase in PHASES:
            for label in ("historical", "current"):
                self.assertFalse(results["phases"][phase][label]["pass"])
        self.assertEqual(results["ingest"], {"full": 1, "incremental": 2})

    def test_historical_expected_values(self):
        self.assertEqual(self.probes[0]["question"]["as_of"],
                         self.event["year"] - 1)
        self.assertEqual(self.probes[1]["question"]["as_of"],
                         self.event["year"])
        self.assertNotEqual(self.pre, self.post)
        if self.kind == "leader":
            self.assertEqual(self.pre,
                             index(self.world)[self.event["old_leader"]]["name"])
            self.assertEqual(self.post,
                             index(self.world)[self.event["new_leader"]]["name"])

    def test_parse_lifecycle_candidates(self):
        self.assertEqual(parse_lifecycle_candidates("none, grep ,sqlite-fts"),
                         ["none", "grep", "sqlite-fts"])
        for name in ("llm", "oracle", "probe"):
            with self.assertRaises(Exception) as ctx:
                parse_lifecycle_candidates(name)
            self.assertEqual(str(ctx.exception),
                             "candidate does not support lifecycle: %s" % name)
        with self.assertRaises(Exception):
            parse_lifecycle_candidates("bogus")


class TestCandidateInterface(unittest.TestCase):
    def test_support_flags(self):
        for name in ("none", "grep", "sqlite-fts"):
            self.assertTrue(CANDIDATES[name].supports_lifecycle, name)
        for name in ("llm", "probe"):
            self.assertFalse(CANDIDATES[name].supports_lifecycle, name)

    def test_base_and_llm_do_not_update_documents(self):
        for cand in (Candidate(), CANDIDATES["llm"]()):
            with self.assertRaises(NotImplementedError):
                cand.add_document("evt-001.md", "# x\nYear: 1\n\ntext\n")
            with self.assertRaises(NotImplementedError):
                cand.remove_document("evt-001.md")

    def test_add_document_accepts_a_path(self):
        world = generate_world(2, 5, 4)
        documents = get_renderer("template").render(world)
        doc_name = world["events"][0]["id"] + ".md"
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        path = os.path.join(tmp, doc_name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(documents[doc_name])
        corpus = os.path.join(tmp, "corpus")
        write_corpus({n: t for n, t in documents.items() if n != doc_name},
                     corpus)
        for name in ("grep", "sqlite-fts"):
            cand = CANDIDATES[name]()
            cand.ingest(corpus, {"work_dir": os.path.join(tmp, "work-" + name)})
            if name == "sqlite-fts":
                self.addCleanup(cand.db.close)
            before = len(cand.docs)
            cand.add_document(path)
            self.assertEqual(len(cand.docs), before + 1)
            self.assertIn(doc_name, cand.docs)
            cand.remove_document(path)
            self.assertEqual(len(cand.docs), before)
            self.assertNotIn(doc_name, cand.docs)
