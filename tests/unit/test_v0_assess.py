"""Unit and CLI tests for IVIK V0 scoped structured assessment (T3 / AC16-AC21)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]


class AssessCLITest(unittest.TestCase):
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

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=str(REPO_ROOT),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def put_source(self, source_id, text, *, observed="2026-01-01T00:00:00Z", author="dana"):
        src_file = self.root / f"src_{source_id}_{observed.replace(':', '_')}.txt"
        src_file.write_text(text, encoding="utf-8")
        res = self.run_cli(
            "source",
            "put",
            source_id,
            "--file",
            src_file,
            "--author",
            author,
            "--observed",
            observed,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        return res

    def write_records(self, payload, name="records.json"):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_ac16_supported_single_assertion(self):
        self.put_source("rel", "Launch date is March 1.")
        rec_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "rel",
                        "revision": 1,
                    }
                ],
            }
        )
        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-01\n"
            "SUPPORT r1 modality=assertion source=rel revision=1 value=2026-03-01\n",
        )

    def test_ac17_outside_scope_and_coverage_incomplete(self):
        self.put_source("rel", "Launch date is March 1.")
        rec_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "rel",
                        "revision": 1,
                    }
                ],
            }
        )
        # Relation outside scope
        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "owner"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=owner as_of=latest value=-\n"
            "REASON outside-scope\n",
        )

        # Subject outside scope
        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "other", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=other relation=date as_of=latest value=-\n"
            "REASON outside-scope\n",
        )

        # Coverage incomplete with missing list
        inc_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": False, "missing": ["q4-notes"]},
                "records": [],
            },
            name="incomplete.json",
        )
        res = self.run_cli(
            "assess", "--records", inc_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-incomplete missing=q4-notes\n",
        )

        # Outside scope takes precedence over coverage incomplete
        res = self.run_cli(
            "assess", "--records", inc_file, "--subject", "launch", "--relation", "owner"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=owner as_of=latest value=-\n"
            "REASON outside-scope\n",
        )

        # Coverage complete=False with empty missing -> missing=-
        inc_empty = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": False, "missing": []},
                "records": [],
            },
            name="incomplete_empty.json",
        )
        res = self.run_cli(
            "assess", "--records", inc_empty, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-incomplete missing=-\n",
        )

        # Coverage complete=True with non-empty missing -> still coverage-incomplete
        inc_nonempty = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": ["a", "b"]},
                "records": [],
            },
            name="incomplete_nonempty.json",
        )
        res = self.run_cli(
            "assess", "--records", inc_nonempty, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-incomplete missing=a,b\n",
        )

    def test_ac18_conflict_unconfirmed_unknown_and_errors(self):
        self.put_source("s1", "First source.")
        self.put_source("s2", "Second source.")

        # Conflict: two distinct current assertion values
        conflict_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-04-01",
                        "modality": "assertion",
                        "source": "s2",
                        "revision": 1,
                    },
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                ],
            },
            name="conflict.json",
        )
        res = self.run_cli(
            "assess", "--records", conflict_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=conflict subject=launch relation=date as_of=latest value=-\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=2026-03-01\n"
            "SUPPORT r2 modality=assertion source=s2 revision=1 value=2026-04-01\n",
        )

        # Two agreeing assertions -> supported
        agree_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                    {
                        "id": "r2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "s2",
                        "revision": 1,
                    },
                ],
            },
            name="agree.json",
        )
        res = self.run_cli(
            "assess", "--records", agree_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-01\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=2026-03-01\n"
            "SUPPORT r2 modality=assertion source=s2 revision=1 value=2026-03-01\n",
        )

        # Unconfirmed: proposal / hedge / attribution only
        for mod in ("proposal", "hedge", "attribution"):
            unconf_file = self.write_records(
                {
                    "scope": {"subjects": ["launch"], "relations": ["date"]},
                    "coverage": {"complete": True, "missing": []},
                    "records": [
                        {
                            "id": "p1",
                            "subject": "launch",
                            "relation": "date",
                            "value": "2026-03-01",
                            "modality": mod,
                            "source": "s1",
                            "revision": 1,
                        }
                    ],
                },
                name=f"unconf_{mod}.json",
            )
            res = self.run_cli(
                "assess", "--records", unconf_file, "--subject", "launch", "--relation", "date"
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout,
                "ASSESSMENT status=unconfirmed subject=launch relation=date as_of=latest value=-\n"
                f"SUPPORT p1 modality={mod} source=s1 revision=1 value=2026-03-01\n",
            )

        # Unknown: no relevant records (only irrelevant record present)
        empty_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "other1",
                        "subject": "launch",
                        "relation": "owner",
                        "value": "dana",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    }
                ],
            },
            name="no_relevant.json",
        )
        res = self.run_cli(
            "assess", "--records", empty_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unknown subject=launch relation=date as_of=latest value=-\n",
        )

        # Denial only -> unknown (still cited as SUPPORT)
        denial_only = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "d1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "denial",
                        "source": "s1",
                        "revision": 1,
                    }
                ],
            },
            name="denial_only.json",
        )
        res = self.run_cli(
            "assess", "--records", denial_only, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unknown subject=launch relation=date as_of=latest value=-\n"
            "SUPPORT d1 modality=denial source=s1 revision=1 value=2026-03-01\n",
        )

        # Non-JSON records file -> exit 2, stderr starts with 'error: invalid records: '
        bad_json = self.root / "not_json.txt"
        bad_json.write_text("{not valid json", encoding="utf-8")
        res = self.run_cli(
            "assess", "--records", bad_json, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertTrue(res.stderr.startswith("error: invalid records: "), res.stderr)

        # Missing records file -> exit 2, stderr 'error: cannot read file: <path>'
        missing_path = self.root / "does_not_exist.json"
        res = self.run_cli(
            "assess", "--records", missing_path, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, f"error: cannot read file: {missing_path}\n")

    def test_ac19_deleted_source_and_missing_source(self):
        self.put_source("prop", "Proposal for launch date.")
        self.put_source("appr", "Approval for launch date.")
        rec_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "p1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-15",
                        "modality": "proposal",
                        "source": "prop",
                        "revision": 1,
                    },
                    {
                        "id": "a1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "appr",
                        "revision": 1,
                    },
                ],
            }
        )
        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-01\n"
            "SUPPORT a1 modality=assertion source=appr revision=1 value=2026-03-01\n"
            "SUPPORT p1 modality=proposal source=prop revision=1 value=2026-03-15\n",
        )

        # Delete appr
        del_res = self.run_cli("source", "delete", "appr")
        self.assertEqual(del_res.returncode, 0, del_res.stderr)

        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unconfirmed subject=launch relation=date as_of=latest value=-\n"
            "EXCLUDED a1 reason=deleted-source source=appr revision=1\n"
            "SUPPORT p1 modality=proposal source=prop revision=1 value=2026-03-15\n",
        )

        # Missing source and missing revision (even on deleted source -> missing-source precedes deleted-source)
        missing_rec = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "m1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "ghost",
                        "revision": 1,
                    },
                    {
                        "id": "m2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "appr",
                        "revision": 9,
                    },
                ],
            },
            name="missing_src.json",
        )
        res = self.run_cli(
            "assess", "--records", missing_rec, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        # Old AC19 semantics superseded: missing-source records invalidate coverage.
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1,m2 stale-revision=-\n"
            "EXCLUDED m1 reason=missing-source source=ghost revision=1\n"
            "EXCLUDED m2 reason=missing-source source=appr revision=9\n",
        )

    def test_ac20_stale_revision_and_not_visible(self):
        self.put_source("s", "Rev 1 text.", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2 text.", observed="2026-02-01T00:00:00Z")

        rec_r1 = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "s",
                        "revision": 1,
                    }
                ],
            },
            name="r1.json",
        )
        # Latest: r1 is stale
        res = self.run_cli(
            "assess", "--records", rec_r1, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        # Old AC20 semantics superseded: unreplaced stale-revision records invalidate coverage.
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n",
        )

        # As-of 2026-01-15: r1 is current
        res = self.run_cli(
            "assess",
            "--records",
            rec_r1,
            "--subject",
            "launch",
            "--relation",
            "date",
            "--as-of",
            "2026-01-15T00:00:00Z",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-01-15T00:00:00Z value=2026-03-01\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=2026-03-01\n",
        )

        # Both r1 (rev 1) and r2 (rev 2) at as-of 2026-01-15 -> r1 supported, r2 not-visible
        rec_both = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "s",
                        "revision": 1,
                    },
                    {
                        "id": "r2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-04-01",
                        "modality": "assertion",
                        "source": "s",
                        "revision": 2,
                    },
                ],
            },
            name="both.json",
        )
        res = self.run_cli(
            "assess",
            "--records",
            rec_both,
            "--subject",
            "launch",
            "--relation",
            "date",
            "--as-of",
            "2026-01-15T00:00:00Z",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-01-15T00:00:00Z value=2026-03-01\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=2026-03-01\n"
            "EXCLUDED r2 reason=not-visible source=s revision=2\n",
        )

    def test_ac21_supersession_and_denial_conflict(self):
        self.put_source("s1", "First source.")
        self.put_source("s2", "Second source.")

        # Supersession: r2 supersedes r1
        sup_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "A",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                    {
                        "id": "r2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "B",
                        "modality": "assertion",
                        "source": "s2",
                        "revision": 1,
                        "supersedes": ["r1"],
                    },
                ],
            },
            name="sup.json",
        )
        res = self.run_cli(
            "assess", "--records", sup_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=B\n"
            "EXCLUDED r1 reason=superseded source=s1 revision=1\n"
            "SUPPORT r2 modality=assertion source=s2 revision=1 value=B\n",
        )

        # Excluded record does NOT supersede r1
        sup_excl = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "A",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                    {
                        "id": "r2",
                        "subject": "launch",
                        "relation": "date",
                        "value": "B",
                        "modality": "assertion",
                        "source": "missing-src",
                        "revision": 1,
                        "supersedes": ["r1"],
                    },
                ],
            },
            name="sup_excl.json",
        )
        res = self.run_cli(
            "assess", "--records", sup_excl, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        # Old AC19 semantics superseded: r2 still does not supersede r1, and missing-source r2 invalidates coverage.
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=r2 stale-revision=-\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=A\n"
            "EXCLUDED r2 reason=missing-source source=missing-src revision=1\n",
        )

        # Denial of same value -> conflict
        denial_conflict = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "A",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                    {
                        "id": "d1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "A",
                        "modality": "denial",
                        "source": "s2",
                        "revision": 1,
                    },
                ],
            },
            name="denial_conflict.json",
        )
        res = self.run_cli(
            "assess", "--records", denial_conflict, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=conflict subject=launch relation=date as_of=latest value=-\n"
            "SUPPORT d1 modality=denial source=s2 revision=1 value=A\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=A\n",
        )

        # Denial of different value -> still supported
        denial_other = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "A",
                        "modality": "assertion",
                        "source": "s1",
                        "revision": 1,
                    },
                    {
                        "id": "d1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "B",
                        "modality": "denial",
                        "source": "s2",
                        "revision": 1,
                    },
                ],
            },
            name="denial_other.json",
        )
        res = self.run_cli(
            "assess", "--records", denial_other, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=A\n"
            "SUPPORT d1 modality=denial source=s2 revision=1 value=B\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=A\n",
        )

    def test_validation_errors(self):
        base_record = {
            "id": "r1",
            "subject": "launch",
            "relation": "date",
            "value": "2026-03-01",
            "modality": "assertion",
            "source": "rel",
            "revision": 1,
        }
        invalid_payloads = [
            [],
            {"coverage": {"complete": True, "missing": []}, "records": []},
            {
                "scope": {"subjects": "launch", "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": "yes", "missing": []},
                "records": [],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": [1]},
                "records": [],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [base_record, base_record],  # duplicate id
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [{**base_record, "modality": "rumor"}],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [{**base_record, "source": "Bad_Source"}],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [{**base_record, "revision": 0}],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [{**base_record, "revision": True}],
            },
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [{**base_record, "supersedes": "r0"}],
            },
        ]
        for idx, payload in enumerate(invalid_payloads):
            path = self.write_records(payload, name=f"bad_{idx}.json")
            res = self.run_cli(
                "assess", "--records", path, "--subject", "launch", "--relation", "date"
            )
            self.assertEqual(res.returncode, 2, f"payload {idx} should fail")
            self.assertEqual(res.stdout, "")
            self.assertTrue(
                res.stderr.startswith("error: invalid records: "),
                f"payload {idx}: {res.stderr}",
            )

        # Invalid --as-of timestamp
        valid_path = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [],
            },
            name="valid.json",
        )
        res = self.run_cli(
            "assess",
            "--records",
            valid_path,
            "--subject",
            "launch",
            "--relation",
            "date",
            "--as-of",
            "2026-01-15",
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: invalid time: 2026-01-15\n")

    def test_referenced_source_integrity_fails_closed(self):
        self.put_source("rel", "Launch date is March 1.", observed="2026-01-01T00:00:00Z")
        rec_file = self.write_records(
            {
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [
                    {
                        "id": "r1",
                        "subject": "launch",
                        "relation": "date",
                        "value": "2026-03-01",
                        "modality": "assertion",
                        "source": "rel",
                        "revision": 1,
                    }
                ],
            },
            name="integrity.json",
        )

        # Tampered revision bytes must fail closed instead of returning supported
        rev_path = self.store / "sources/rel/1.txt"
        original_bytes = rev_path.read_bytes()
        rev_path.write_bytes(original_bytes + b" tampered")
        res = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "error: source corrupted: rel revision 1\n")

        # Missing revision file on disk for an active source must also fail closed
        rev_path.unlink()
        res_missing = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res_missing.returncode, 2)
        self.assertEqual(res_missing.stdout, "")
        self.assertEqual(res_missing.stderr, "error: source corrupted: rel revision 1\n")

        # Restore rev 1, add rev 2, then corrupt rev 2: stale-revision check must fail closed
        rev_path.write_bytes(original_bytes)
        self.put_source("rel", "Launch date updated to April 1.", observed="2026-02-01T00:00:00Z")
        rev2_path = self.store / "sources/rel/2.txt"
        rev2_path.write_bytes(b"corrupted rev 2")
        res_stale = self.run_cli(
            "assess", "--records", rec_file, "--subject", "launch", "--relation", "date"
        )
        self.assertEqual(res_stale.returncode, 2)
        self.assertEqual(res_stale.stdout, "")
        self.assertEqual(res_stale.stderr, "error: source corrupted: rel revision 2\n")

        # At --as-of before rev 2, rev 1 is intact and visible so assessment still works
        res_past = self.run_cli(
            "assess",
            "--records",
            rec_file,
            "--subject",
            "launch",
            "--relation",
            "date",
            "--as-of",
            "2026-01-15T00:00:00Z",
        )
        self.assertEqual(res_past.returncode, 0, res_past.stderr)
        self.assertIn("ASSESSMENT status=supported", res_past.stdout)

    def test_supersession_safety_policy(self):
        self.put_source("s1", "First source.", observed="2026-01-01T00:00:00Z")
        self.put_source("s2", "Second source.", observed="2026-02-01T00:00:00Z")
        self.put_source("s3", "Third source.", observed="2026-03-01T00:00:00Z")

        def make_rec(rec_id, value="A", modality="assertion", source="s1", rev=1,
                     subject="launch", relation="date", supersedes=None):
            rec = {
                "id": rec_id,
                "subject": subject,
                "relation": relation,
                "value": value,
                "modality": modality,
                "source": source,
                "revision": rev,
            }
            if supersedes is not None:
                rec["supersedes"] = supersedes
            return rec

        def run_case(name, records, subjects=("launch",), relations=("date",)):
            path = self.write_records(
                {
                    "scope": {"subjects": list(subjects), "relations": list(relations)},
                    "coverage": {"complete": True, "missing": []},
                    "records": records,
                },
                name=f"sup_{name}.json",
            )
            return self.run_cli(
                "assess", "--records", path, "--subject", "launch", "--relation", "date"
            )

        # 1. Self-reference -> rejected fail closed
        res = run_case("self", [make_rec("r1", supersedes=["r1"])])
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("cannot supersede itself", res.stderr)

        # 2. 2-node cycle -> rejected fail closed
        res = run_case(
            "cycle2",
            [
                make_rec("r1", value="A", source="s1", supersedes=["r2"]),
                make_rec("r2", value="B", source="s2", supersedes=["r1"]),
            ],
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("supersession cycle", res.stderr)

        # 3. 3-node cycle -> rejected fail closed
        res = run_case(
            "cycle3",
            [
                make_rec("r1", value="A", source="s1", supersedes=["r2"]),
                make_rec("r2", value="B", source="s2", supersedes=["r3"]),
                make_rec("r3", value="C", source="s3", supersedes=["r1"]),
            ],
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("supersession cycle", res.stderr)

        # 4. Missing target -> rejected fail closed
        res = run_case("missing_target", [make_rec("r1", supersedes=["nonexistent"])])
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("unknown record: nonexistent", res.stderr)

        # 5. Cross-key link (different relation) -> rejected fail closed
        res = run_case(
            "cross_relation",
            [
                make_rec("r1", relation="owner", value="dana", source="s1"),
                make_rec("r2", relation="date", value="2026-03-01", source="s2", supersedes=["r1"]),
            ],
            relations=("date", "owner"),
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("cross-key record: r1", res.stderr)

        # 6. Cross-key link (different subject) -> rejected fail closed
        res = run_case(
            "cross_subject",
            [
                make_rec("r1", subject="other", value="2026-03-01", source="s1"),
                make_rec("r2", subject="launch", value="2026-04-01", source="s2", supersedes=["r1"]),
            ],
            subjects=("launch", "other"),
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("cross-key record: r1", res.stderr)

        # 7. Non-authoritative modalities (proposal/hedge/attribution) cannot supersede assertion/denial
        for low_mod in ("proposal", "hedge", "attribution"):
            for high_mod in ("assertion", "denial"):
                res = run_case(
                    f"{low_mod}_vs_{high_mod}",
                    [
                        make_rec("a1", value="A", modality=high_mod, source="s1"),
                        make_rec("p1", value="B", modality=low_mod, source="s2", supersedes=["a1"]),
                    ],
                )
                self.assertEqual(res.returncode, 2, f"{low_mod} must not supersede {high_mod}")
                self.assertEqual(res.stdout, "")
                self.assertIn("cannot supersede", res.stderr)

        # 8. Temporal violation: earlier-observed record cannot supersede strictly later-observed record
        res = run_case(
            "temporal_backwards",
            [
                make_rec("r_late", value="A", source="s2"),
                make_rec("r_early", value="B", source="s1", supersedes=["r_late"]),
            ],
        )
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("cannot supersede later record", res.stderr)

        # 9. Valid proposal superseding earlier proposal stays unconfirmed (never manufactures supported/unknown)
        res = run_case(
            "proposal_chain",
            [
                make_rec("p1", value="2026-03-01", modality="proposal", source="s1"),
                make_rec("p2", value="2026-03-15", modality="proposal", source="s2", supersedes=["p1"]),
            ],
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=unconfirmed subject=launch relation=date as_of=latest value=-\n"
            "EXCLUDED p1 reason=superseded source=s1 revision=1\n"
            "SUPPORT p2 modality=proposal source=s2 revision=1 value=2026-03-15\n",
        )

        # 10. Valid authoritative assertion superseding earlier proposal -> supported
        res = run_case(
            "assertion_supersedes_proposal",
            [
                make_rec("p1", value="2026-03-01", modality="proposal", source="s1"),
                make_rec("a1", value="2026-03-15", modality="assertion", source="s2", supersedes=["p1"]),
            ],
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-15\n"
            "SUPPORT a1 modality=assertion source=s2 revision=1 value=2026-03-15\n"
            "EXCLUDED p1 reason=superseded source=s1 revision=1\n",
        )

        # 11. Valid transitive DAG chain r3 -> r2 -> r1
        res = run_case(
            "transitive_dag",
            [
                make_rec("r1", value="A", source="s1"),
                make_rec("r2", value="B", source="s2", supersedes=["r1"]),
                make_rec("r3", value="C", source="s3", supersedes=["r2"]),
            ],
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=C\n"
            "EXCLUDED r1 reason=superseded source=s1 revision=1\n"
            "EXCLUDED r2 reason=superseded source=s2 revision=1\n"
            "SUPPORT r3 modality=assertion source=s3 revision=1 value=C\n",
        )

        # 12. Diamond supersession with conflicting values -> conflict (never manufactures supported)
        res = run_case(
            "diamond_conflict",
            [
                make_rec("r1", value="A", source="s1"),
                make_rec("r2", value="B", source="s2", supersedes=["r1"]),
                make_rec("r3", value="C", source="s3", supersedes=["r1"]),
            ],
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("ASSESSMENT status=conflict subject=launch relation=date as_of=latest value=-\n", res.stdout)
        self.assertIn("EXCLUDED r1 reason=superseded source=s1 revision=1\n", res.stdout)


if __name__ == "__main__":
    unittest.main()
