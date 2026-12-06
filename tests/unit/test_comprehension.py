import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ComprehensionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.env = dict(os.environ, IVIK_HOME=str(self.home))

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "ivik.py", *map(str, args)],
                              cwd=ROOT, env=self.env, capture_output=True,
                              text=True, timeout=120)

    def ok(self, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def error(self, message, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "error: %s\n" % message)
        self.assertEqual(result.stdout, "")

    def test_ac19_full_study(self):
        lines = self.ok("run-retrieval", "--comprehension", "--seeds", 1,
                        "--bootstrap-replicates", 200)
        self.assertEqual(lines[0], "COMPREHENSION cg-0001 families=dev worlds=1 "
                                   "budget=256 protocol=development")
        self.assertEqual(len([l for l in lines if l.startswith("WORLD ")]), 1)
        extract = [l.split()[1] for l in lines if l.startswith("EXTRACT ")]
        self.assertEqual(extract, ["deterministic", "deterministic-noid", "oracle"])
        self.assertTrue(any(l.startswith("EXTRACT oracle precision=1.000 recall=1.000")
                            for l in lines))
        arms = [l.split()[1] for l in lines if l.startswith("ARM ")]
        self.assertEqual(arms, [
            "raw-bm25", "oracle-evidence", "normalized-deterministic",
            "normalized-deterministic-noid", "normalized-oracle",
            "connected-deterministic", "connected-deterministic-noid",
            "connected-oracle"])
        self.assertTrue(any(re.match(r"ARM oracle-evidence questions=\d+ complete=1\.000 ", l)
                            for l in lines))
        contrasts = [l.split()[1] for l in lines if l.startswith("CONTRAST ")]
        self.assertEqual(contrasts, ["acquisition", "extraction_gap", "resolution",
                                     "connection", "interpretability"])
        for line in lines:
            if line.startswith("CONTRAST "):
                self.assertRegex(line, r"^CONTRAST \w+ delta=[+-]\d\.\d{3} "
                                       r"ci=[+-]\d\.\d{3},[+-]\d\.\d{3}$")
        self.assertEqual(len([l for l in lines if l.startswith("COST ")]), 8)
        self.assertEqual(lines[-2], "STATUS complete")
        path = Path(lines[-1].split(" ", 1)[1])
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.home / "comprehension" / "cg-0001")
        for name in ("config.json", "state.json", "worlds"):
            self.assertTrue((path.parent / name).exists())

    def test_ac20_selected_arms_and_errors(self):
        lines = self.ok("run-retrieval", "--comprehension", "--seeds", 1,
                        "--arms", "raw-bm25,connected-deterministic",
                        "--token-budget", 64, "--bootstrap-replicates", 100)
        arms = [l for l in lines if l.startswith("ARM ")]
        self.assertEqual(len(arms), 2)
        self.assertEqual([l.split()[1] for l in lines if l.startswith("EXTRACT ")],
                         ["deterministic"])
        self.assertFalse(any(l.startswith("CONTRAST ") for l in lines))
        for line in arms:
            self.assertLessEqual(float(line.split("mean_tokens=")[1]), 64.0)
        self.error("unknown arm: bogus", "run-retrieval", "--comprehension",
                   "--seeds", 1, "--arms", "raw-bm25,bogus")
        self.error("--token-budget must be between 16 and 4096", "run-retrieval",
                   "--comprehension", "--seeds", 1, "--token-budget", 8)
        self.assertFalse((self.home / "comprehension" / "cg-0002").exists())

    def test_ac21_frozen_heldout_and_resume(self):
        self.error("held-out worlds require --config and --fresh-worlds",
                   "run-retrieval", "--comprehension", "--seeds", 1,
                   "--families", "heldout")
        frozen = self.root / "frozen.json"
        lines = self.ok("run-retrieval", "--comprehension", "--freeze", frozen,
                        "--families", "heldout", "--arms", "raw-bm25,oracle-evidence")
        digest = hashlib.sha256(frozen.read_bytes()).hexdigest()
        self.assertEqual(lines, ["FROZEN %s sha256=%s" % (frozen, digest)])
        lines = self.ok("run-retrieval", "--comprehension", "--config", frozen,
                        "--fresh-worlds", 2, "--stop-after", 1)
        self.assertIn("families=heldout worlds=2", lines[0])
        self.assertIn("protocol=frozen", lines[0])
        self.assertEqual(len([l for l in lines if l.startswith("WORLD ")]), 1)
        self.assertEqual(lines[-1], "STATUS partial")
        lines = self.ok("run-retrieval", "--comprehension", "--resume", "cg-0001")
        self.assertEqual(len([l for l in lines if l.startswith("WORLD ")]), 1)
        self.assertIn("STATUS complete", lines)
        self.error("run not found: cg-0099", "run-retrieval", "--comprehension",
                   "--resume", "cg-0099")
        self.error("settings are fixed by --resume", "run-retrieval",
                   "--comprehension", "--resume", "cg-0001", "--token-budget", 32)
        self.error("settings are fixed by --config", "run-retrieval",
                   "--comprehension", "--config", frozen, "--fresh-worlds", 1,
                   "--arms", "raw-bm25")
        self.error("--fresh-worlds must be between 1 and 50", "run-retrieval",
                   "--comprehension", "--config", frozen, "--fresh-worlds", 51)
        self.error("--fresh-worlds requires --config", "run-retrieval",
                   "--comprehension", "--fresh-worlds", 2)
        self.error("--stop-after must be at least 1", "run-retrieval",
                   "--comprehension", "--seeds", 1, "--stop-after", 0)
        self.error("option not allowed with --comprehension: --depths",
                   "run-retrieval", "--comprehension", "--seeds", 1,
                   "--depths", 3)


if __name__ == "__main__":
    unittest.main()
