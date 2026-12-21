import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Smoke(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "store"
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.root / "models"), IVIK_V0_STORE=str(self.store))
        self.file = self.root / "input"
        self.time = "2026-01-01T00:00:00Z"

    def cli(self, *args):
        result = subprocess.run([sys.executable, "ivik.py", *map(str, args)],
                                cwd=os.getcwd(), env=self.env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def put(self, name, text):
        self.file.write_text(text, encoding="utf-8")
        return self.cli("source", "put", name, "--file", self.file,
                        "--author", "dana", "--observed", self.time)

    def test_ac1_store_plan(self):
        data = b"Alpha launch is proposed.\n"
        self.assertEqual(self.put("plan", data.decode()),
                         f"STORED plan revision=1 sha256={hashlib.sha256(data).hexdigest()} bytes={len(data)}\n")
        self.assertEqual((self.store / "sources/plan/1.txt").read_bytes(), data)

    def test_ac7_find_launch(self):
        self.put("a", "launch")
        self.assertEqual(self.cli("evidence", "launch"),
                         "EVIDENCE status=unassessed as_of=latest sources=1 segments=1 "
                         "matched=1 hits=1 chars=6 budget=2000 truncated=no\n"
                         f"HIT 1 source=a revision=1 observed={self.time} hit=1-1 context=1-1 score=0.2877\n"
                         "  1| launch\n")

    def test_ac16_supported_date(self):
        self.put("rel", "Launch date is March 1.")
        self.file.write_text(json.dumps({
            "scope": {"subjects": ["launch"], "relations": ["date"]},
            "coverage": {"complete": True, "missing": []},
            "records": [{"id": "r1", "subject": "launch", "relation": "date",
                         "value": "2026-03-01", "modality": "assertion",
                         "source": "rel", "revision": 1}],
        }), encoding="utf-8")
        self.assertEqual(self.cli("assess", "--records", self.file, "--subject", "launch",
                                  "--relation", "date"),
                         "ASSESSMENT status=supported subject=launch relation=date as_of=latest value=2026-03-01\n"
                         "SUPPORT r1 modality=assertion source=rel revision=1 value=2026-03-01\n")
