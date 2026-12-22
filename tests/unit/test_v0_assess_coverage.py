"""Regression tests for IVIK V0 assess coverage semantics, replacement rules, and stale integrity (AC1-AC14)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]


class AssessCoverageCLITest(unittest.TestCase):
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
        self._file_seq = 0

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=str(REPO_ROOT),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def put_source(
        self,
        source_id,
        text,
        *,
        observed="2026-01-01T00:00:00Z",
        author="dana",
    ):
        self._file_seq += 1
        src_file = self.root / f"src_{source_id}_{self._file_seq}.txt"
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

    def write_records(
        self,
        records,
        *,
        subjects=("launch",),
        relations=("date",),
        complete=True,
        missing=(),
        name=None,
    ):
        self._file_seq += 1
        filename = name or f"records_{self._file_seq}.json"
        path = self.root / filename
        payload = {
            "scope": {"subjects": list(subjects), "relations": list(relations)},
            "coverage": {"complete": complete, "missing": list(missing)},
            "records": records,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    @staticmethod
    def rec(
        rec_id,
        value,
        source,
        revision=1,
        *,
        subject="launch",
        relation="date",
        modality="assertion",
        supersedes=None,
    ):
        item = {
            "id": rec_id,
            "subject": subject,
            "relation": relation,
            "value": value,
            "modality": modality,
            "source": source,
            "revision": revision,
        }
        if supersedes is not None:
            item["supersedes"] = list(supersedes)
        return item

    def assess(self, records_path, *, subject="launch", relation="date", as_of=None):
        args = [
            "assess",
            "--records",
            records_path,
            "--subject",
            subject,
            "--relation",
            relation,
        ]
        if as_of is not None:
            args.extend(["--as-of", as_of])
        res = self.run_cli(*args)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr, "")
        return res.stdout

    def test_ac1_mixed_valid_and_never_stored_source(self):
        self.put_source("rel", "Launch date A")
        path = self.write_records(
            [
                self.rec("a1", "A", "rel", 1),
                self.rec("m1", "B", "ghost", 1),
            ]
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
            "SUPPORT a1 modality=assertion source=rel revision=1 value=A\n"
            "EXCLUDED m1 reason=missing-source source=ghost revision=1\n",
        )

    def test_ac2_nonexistent_revision_overrides_conflict_and_all_modalities(self):
        self.put_source("rel", "Launch date A")

        # Single valid assertion + nonexistent revision on stored source
        path = self.write_records(
            [
                self.rec("a1", "A", "rel", 1),
                self.rec("m1", "B", "rel", 9),
            ]
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
            "SUPPORT a1 modality=assertion source=rel revision=1 value=A\n"
            "EXCLUDED m1 reason=missing-source source=rel revision=9\n",
        )

        # Two conflicting current assertions + missing revision -> unassessed, not conflict
        path_conflict = self.write_records(
            [
                self.rec("a1", "A", "rel", 1),
                self.rec("a2", "C", "rel", 1),
                self.rec("m1", "B", "rel", 9),
            ]
        )
        self.assertEqual(
            self.assess(path_conflict),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
            "SUPPORT a1 modality=assertion source=rel revision=1 value=A\n"
            "SUPPORT a2 modality=assertion source=rel revision=1 value=C\n"
            "EXCLUDED m1 reason=missing-source source=rel revision=9\n",
        )

        # Proposal or denial on missing revision -> still unassessed
        for modality in ("proposal", "denial"):
            path_mod = self.write_records(
                [
                    self.rec("a1", "A", "rel", 1),
                    self.rec("m1", "B", "rel", 9, modality=modality),
                ]
            )
            self.assertEqual(
                self.assess(path_mod),
                "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
                "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
                "SUPPORT a1 modality=assertion source=rel revision=1 value=A\n"
                "EXCLUDED m1 reason=missing-source source=rel revision=9\n",
            )

    def test_ac3_only_missing_source_records(self):
        self.put_source("appr", "Approval")
        del_res = self.run_cli("source", "delete", "appr")
        self.assertEqual(del_res.returncode, 0, del_res.stderr)

        path = self.write_records(
            [
                self.rec("m1", "A", "ghost", 1),
                self.rec("m2", "B", "appr", 9),
            ]
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1,m2 stale-revision=-\n"
            "EXCLUDED m1 reason=missing-source source=ghost revision=1\n"
            "EXCLUDED m2 reason=missing-source source=appr revision=9\n",
        )

    def test_ac4_stale_revision_alone_and_as_of_snapshot(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")

        path = self.write_records([self.rec("r1", "A", "s", 1)])
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n",
        )
        self.assertEqual(
            self.assess(path, as_of="2026-01-15T00:00:00Z"),
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-01-15T00:00:00Z value=A\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=A\n",
        )

    def test_ac5_other_source_is_not_replacement_coverage(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")
        self.put_source("t", "Other source", observed="2026-03-01T00:00:00Z")

        for val, sup in (("A", None), ("B", None), ("B", ["r1"])):
            path = self.write_records(
                [
                    self.rec("r1", "A", "s", 1),
                    self.rec("t1", val, "t", 1, supersedes=sup),
                ]
            )
            self.assertEqual(
                self.assess(path),
                "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
                "REASON coverage-invalid missing-source=- stale-revision=r1\n"
                "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
                f"SUPPORT t1 modality=assertion source=t revision=1 value={val}\n",
            )

    def test_ac6_same_source_replacement_requires_supersedes(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")

        # Without supersedes -> unassessed
        path_unlinked = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2),
            ]
        )
        self.assertEqual(
            self.assess(path_unlinked),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "SUPPORT r2 modality=assertion source=s revision=2 value=B\n",
        )

        # With supersedes -> supported
        path_linked = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
            ]
        )
        self.assertEqual(
            self.assess(path_linked),
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=B\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "SUPPORT r2 modality=assertion source=s revision=2 value=B\n",
        )

        # Replacement record may itself be superseded by another valid record
        self.put_source("t", "Final source", observed="2026-03-01T00:00:00Z")
        path_sup_repl = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
                self.rec("t1", "C", "t", 1, supersedes=["r2"]),
            ]
        )
        self.assertEqual(
            self.assess(path_sup_repl),
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=C\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2 reason=superseded source=s revision=2\n"
            "SUPPORT t1 modality=assertion source=t revision=1 value=C\n",
        )

    def test_ac7_metadata_only_revision_and_other_relation_record(self):
        self.put_source("s", "Same bytes", observed="2026-01-01T00:00:00Z", author="dana")
        self.put_source("s", "Same bytes", observed="2026-02-01T00:00:00Z", author="alex")

        path = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("o1", "dana", "s", 2, relation="owner"),
            ],
            relations=("date", "owner"),
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n",
        )

    def test_ac8_transitive_replacement_chain_and_broken_chain(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")
        self.put_source("s", "Rev 3", observed="2026-03-01T00:00:00Z")

        # Complete chain r3 -> r2 -> r1
        path_full = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
                self.rec("r3", "C", "s", 3, supersedes=["r2"]),
            ]
        )
        self.assertEqual(
            self.assess(path_full),
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=C\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2 reason=stale-revision source=s revision=2\n"
            "SUPPORT r3 modality=assertion source=s revision=3 value=C\n",
        )

        # Broken chain: r3 -> r2, r2 has no supersedes -> r1 is unreplaced
        path_broken = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2),
                self.rec("r3", "C", "s", 3, supersedes=["r2"]),
            ]
        )
        self.assertEqual(
            self.assess(path_broken),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2 reason=stale-revision source=s revision=2\n"
            "SUPPORT r3 modality=assertion source=s revision=3 value=C\n",
        )

        # Equal-revision step on same source is allowed (r3 -> r2b -> r2a -> r1)
        path_eq = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2a", "B1", "s", 2, supersedes=["r1"]),
                self.rec("r2b", "B2", "s", 2, supersedes=["r2a"]),
                self.rec("r3", "C", "s", 3, supersedes=["r2b"]),
            ]
        )
        self.assertEqual(
            self.assess(path_eq),
            "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=C\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2a reason=stale-revision source=s revision=2\n"
            "EXCLUDED r2b reason=stale-revision source=s revision=2\n"
            "SUPPORT r3 modality=assertion source=s revision=3 value=C\n",
        )

        # Lower-to-higher revision link on stale path does not cover r2 (r3 -> r1 -> r2)
        path_upward = self.write_records(
            [
                self.rec("r1", "A", "s", 1, supersedes=["r2"]),
                self.rec("r2", "B", "s", 2),
                self.rec("r3", "C", "s", 3, supersedes=["r1"]),
            ]
        )
        self.assertEqual(
            self.assess(path_upward),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r2\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2 reason=stale-revision source=s revision=2\n"
            "SUPPORT r3 modality=assertion source=s revision=3 value=C\n",
        )

    def test_ac9_replacement_must_reach_current_visible_revision(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")
        self.put_source("s", "Rev 3", observed="2026-03-01T00:00:00Z")

        path = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
            ]
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=- stale-revision=r1,r2\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED r2 reason=stale-revision source=s revision=2\n",
        )
        self.assertEqual(
            self.assess(path, as_of="2026-02-15T00:00:00Z"),
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-02-15T00:00:00Z value=B\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "SUPPORT r2 modality=assertion source=s revision=2 value=B\n",
        )

    def test_ac10_deleted_source_and_missing_revision_on_deleted_source(self):
        self.put_source("prop", "Proposal")
        self.put_source("appr", "Approval")
        del_res = self.run_cli("source", "delete", "appr")
        self.assertEqual(del_res.returncode, 0, del_res.stderr)

        path_del = self.write_records(
            [
                self.rec("p1", "P", "prop", 1, modality="proposal"),
                self.rec("a1", "A", "appr", 1, modality="assertion"),
            ]
        )
        self.assertEqual(
            self.assess(path_del),
            "ASSESSMENT status=unconfirmed subject=launch relation=date as_of=latest value=-\n"
            "EXCLUDED a1 reason=deleted-source source=appr revision=1\n"
            "SUPPORT p1 modality=proposal source=prop revision=1 value=P\n",
        )

        path_with_missing = self.write_records(
            [
                self.rec("p1", "P", "prop", 1, modality="proposal"),
                self.rec("a1", "A", "appr", 1, modality="assertion"),
                self.rec("m1", "M", "appr", 9, modality="assertion"),
            ]
        )
        self.assertEqual(
            self.assess(path_with_missing),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
            "EXCLUDED a1 reason=deleted-source source=appr revision=1\n"
            "EXCLUDED m1 reason=missing-source source=appr revision=9\n"
            "SUPPORT p1 modality=proposal source=prop revision=1 value=P\n",
        )

    def test_ac11_not_visible_is_not_a_gap(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")

        path = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2),
            ]
        )
        self.assertEqual(
            self.assess(path, as_of="2026-01-15T00:00:00Z"),
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-01-15T00:00:00Z value=A\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=A\n"
            "EXCLUDED r2 reason=not-visible source=s revision=2\n",
        )

        path_with_missing = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2),
                self.rec("m1", "M", "ghost", 1),
            ]
        )
        self.assertEqual(
            self.assess(path_with_missing, as_of="2026-01-15T00:00:00Z"),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=2026-01-15T00:00:00Z value=-\n"
            "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
            "EXCLUDED m1 reason=missing-source source=ghost revision=1\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=A\n"
            "EXCLUDED r2 reason=not-visible source=s revision=2\n",
        )

    def test_ac12_supersession_and_missing_source(self):
        self.put_source("s1", "Source 1")

        # Missing-source record superseding current record
        path_missing_sup = self.write_records(
            [
                self.rec("r1", "A", "s1", 1),
                self.rec("r2", "B", "ghost", 1, supersedes=["r1"]),
            ]
        )
        self.assertEqual(
            self.assess(path_missing_sup),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=r2 stale-revision=-\n"
            "SUPPORT r1 modality=assertion source=s1 revision=1 value=A\n"
            "EXCLUDED r2 reason=missing-source source=ghost revision=1\n",
        )

        # Current record superseding missing-source record does not repair the gap
        path_sup_missing = self.write_records(
            [
                self.rec("r1", "A", "ghost", 1),
                self.rec("r2", "B", "s1", 1, supersedes=["r1"]),
            ]
        )
        self.assertEqual(
            self.assess(path_sup_missing),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=r1 stale-revision=-\n"
            "EXCLUDED r1 reason=missing-source source=ghost revision=1\n"
            "SUPPORT r2 modality=assertion source=s1 revision=1 value=B\n",
        )

    def test_ac13_sorted_reason_ids_and_scoped_filtering(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")

        path = self.write_records(
            [
                self.rec("z1", "Z", "ghost-z", 1),
                self.rec("b1", "B", "ghost-b", 1),
                self.rec("r1", "A", "s", 1),
                self.rec("o1", "dana", "ghost-o", 1, relation="owner"),
            ],
            relations=("date", "owner"),
        )
        self.assertEqual(
            self.assess(path),
            "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
            "REASON coverage-invalid missing-source=b1,z1 stale-revision=r1\n"
            "EXCLUDED b1 reason=missing-source source=ghost-b revision=1\n"
            "EXCLUDED r1 reason=stale-revision source=s revision=1\n"
            "EXCLUDED z1 reason=missing-source source=ghost-z revision=1\n",
        )

    def test_ac14_stale_cited_revision_altered_or_removed(self):
        self.put_source("s", "Rev 1", observed="2026-01-01T00:00:00Z")
        self.put_source("s", "Rev 2", observed="2026-02-01T00:00:00Z")

        rev1_path = self.store / "sources/s/1.txt"
        rev2_path = self.store / "sources/s/2.txt"
        orig_rev1 = rev1_path.read_bytes()
        orig_rev2 = rev2_path.read_bytes()

        path_with_replacement = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
            ]
        )
        path_without_replacement = self.write_records(
            [
                self.rec("r1", "A", "s", 1),
            ]
        )
        path_with_missing_and_replacement = self.write_records(
            [
                self.rec("a0", "M", "ghost", 1),
                self.rec("r1", "A", "s", 1),
                self.rec("r2", "B", "s", 2, supersedes=["r1"]),
            ]
        )
        path_with_missing_only = self.write_records(
            [
                self.rec("a0", "M", "ghost", 1),
                self.rec("r1", "A", "s", 1),
            ]
        )

        all_paths = (
            path_with_replacement,
            path_without_replacement,
            path_with_missing_and_replacement,
            path_with_missing_only,
        )

        # Altered rev 1 file -> exit 2, source corrupted: s revision 1
        rev1_path.write_bytes(orig_rev1 + b" altered")
        for path in all_paths:
            res = self.run_cli(
                "assess", "--records", path, "--subject", "launch", "--relation", "date"
            )
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
            self.assertEqual(res.stderr, "error: source corrupted: s revision 1\n")

        # Removed rev 1 file -> exit 2, source corrupted: s revision 1
        rev1_path.unlink()
        for path in all_paths:
            res = self.run_cli(
                "assess", "--records", path, "--subject", "launch", "--relation", "date"
            )
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
            self.assertEqual(res.stderr, "error: source corrupted: s revision 1\n")

        # When both rev 1 and rev 2 are corrupted, stale record's own cited rev 1 is verified first
        rev1_path.write_bytes(orig_rev1 + b" altered")
        rev2_path.write_bytes(orig_rev2 + b" altered")
        res_order = self.run_cli(
            "assess",
            "--records",
            path_without_replacement,
            "--subject",
            "launch",
            "--relation",
            "date",
        )
        self.assertEqual(res_order.returncode, 2)
        self.assertEqual(res_order.stdout, "")
        self.assertEqual(res_order.stderr, "error: source corrupted: s revision 1\n")

        # Restore rev 1 while rev 2 stays altered:
        # at --as-of before rev 2, r2 is not-visible so rev 2 is not read and r1 assesses normally
        rev1_path.write_bytes(orig_rev1)
        self.assertEqual(
            self.assess(path_with_replacement, as_of="2026-01-15T00:00:00Z"),
            "ASSESSMENT status=supported subject=launch relation=date as_of=2026-01-15T00:00:00Z value=A\n"
            "SUPPORT r1 modality=assertion source=s revision=1 value=A\n"
            "EXCLUDED r2 reason=not-visible source=s revision=2\n",
        )

        # Deleted-source record is also not read (even if its files are removed by deletion)
        self.put_source("del_src", "Will be deleted", observed="2026-01-01T00:00:00Z")
        del_res = self.run_cli("source", "delete", "del_src")
        self.assertEqual(del_res.returncode, 0, del_res.stderr)
        path_deleted = self.write_records(
            [
                self.rec("d1", "A", "del_src", 1),
            ]
        )
        self.assertEqual(
            self.assess(path_deleted),
            "ASSESSMENT status=unknown subject=launch relation=date as_of=latest value=-\n"
            "EXCLUDED d1 reason=deleted-source source=del_src revision=1\n",
        )


if __name__ == "__main__":
    unittest.main()
