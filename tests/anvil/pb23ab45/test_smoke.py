import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class AssessmentSmoke(unittest.TestCase):
    def test_ac1_missing_source_invalidates_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ, IVIK_V0_STORE=str(root / "store"),
                       IVIK_HOME=str(root / "home"), IVIK_MODEL_DIR=str(root / "models"))

            def cli(*args):
                result = subprocess.run([sys.executable, "ivik.py", *args], cwd=os.getcwd(),
                                        env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                return result.stdout

            source = root / "release.txt"
            source.write_text("Launch date A", encoding="utf-8")
            cli("source", "put", "rel", "--file", source, "--author", "Dana",
                "--observed", "2026-01-01T00:00:00Z")
            bundle = root / "records.json"
            common = dict(subject="launch", relation="date", modality="assertion", revision=1)
            bundle.write_text(json.dumps({
                "scope": {"subjects": ["launch"], "relations": ["date"]},
                "coverage": {"complete": True, "missing": []},
                "records": [dict(common, id="a1", source="rel", value="A"),
                            dict(common, id="m1", source="ghost", value="B")],
            }), encoding="utf-8")
            self.assertEqual(
                cli("assess", "--records", bundle, "--subject", "launch", "--relation", "date"),
                "ASSESSMENT status=unassessed subject=launch relation=date as_of=latest value=-\n"
                "REASON coverage-invalid missing-source=m1 stale-revision=-\n"
                "SUPPORT a1 modality=assertion source=rel revision=1 value=A\n"
                "EXCLUDED m1 reason=missing-source source=ghost revision=1\n",
            )
