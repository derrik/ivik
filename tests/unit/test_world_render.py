import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ivik.render import TemplateRenderer  # noqa: E402
from ivik.world import dump_world, generate_world, state_at  # noqa: E402

COLLECTIONS = ("systems", "planets", "settlements", "characters", "factions", "events")


def cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "ivik.py"), *args],
                          capture_output=True, text=True, timeout=60)


def check_consistency(test, world):
    ids = {}
    for key in COLLECTIONS:
        for entry in world[key]:
            test.assertNotIn(entry["id"], ids)
            ids[entry["id"]] = key
    kinds = lambda key: {e["id"] for e in world[key]}
    for p in world["planets"]:
        test.assertIn(p["system"], kinds("systems"))
        test.assertIn(p["controlled_by"], kinds("factions"))
    for s in world["settlements"]:
        test.assertIn(s["planet"], kinds("planets"))
        test.assertIn(s["controlled_by"], kinds("factions"))
    chars = {c["id"]: c for c in world["characters"]}
    for c in world["characters"]:
        test.assertIn(c["residence"], kinds("settlements"))
        test.assertIn(c["faction"], kinds("factions"))
    for f in world["factions"]:
        test.assertIn(f["leader"], chars)
        test.assertEqual(chars[f["leader"]]["faction"], f["id"])
        for m in f["members"]:
            test.assertEqual(chars[m]["faction"], f["id"])
    for e in world["events"]:
        for k, v in e.items():
            if k not in ("id", "year", "type"):
                test.assertIn(v, ids, (k, v))
    names = [e["name"] for key in COLLECTIONS for e in world[key]]
    test.assertEqual(len(names), len(set(names)))
    years = [e["year"] for e in world["events"]]
    test.assertTrue(all(y >= 1 for y in years))
    test.assertTrue(all(a < b for a, b in zip(years, years[1:])))


class WorldTests(unittest.TestCase):
    def test_consistency_many(self):
        for seed in range(25):
            for size, muts in ((2, 1), (4, 3), (5, 4), (13, 50)):
                world = generate_world(seed, size, muts)
                check_consistency(self, world)
                check_consistency(self, state_at(world, 0))
        world = generate_world(3, 100, 50)
        check_consistency(self, world)

    def test_counts_and_determinism(self):
        w = generate_world(7, 4, 3)
        self.assertEqual([len(w[k]) for k in COLLECTIONS], [4, 8, 8, 16, 2, 3])
        self.assertEqual(dump_world(w), dump_world(generate_world(7, 4, 3)))
        self.assertNotEqual(dump_world(w), dump_world(generate_world(8, 4, 3)))

    def test_corpus_has_no_ids_and_all_names(self):
        for seed in range(10):
            world = generate_world(seed, 6, 10)
            docs = TemplateRenderer().render(world)
            self.assertEqual(len(docs), sum(len(world[k]) for k in COLLECTIONS))
            text = "".join(docs.values())
            for key in COLLECTIONS:
                for e in world[key]:
                    self.assertNotIn(e["id"], text)
            for key in ("characters", "factions", "systems", "planets", "settlements"):
                for e in world[key]:
                    self.assertIn(e["name"], text)
            for name, body in docs.items():
                lines = body.splitlines()
                self.assertTrue(lines[0].startswith("# "))
                self.assertRegex(lines[1], r"^Year: \d+$")


class CLITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_generate_and_render(self):
        out = self.root / "w"
        r = cli("generate-world", "--seed", "7", "--size", "4", "--mutations", "3", "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        data = (out / "world.json").read_bytes()
        self.assertEqual(r.stdout, "WORLD %s\n" % hashlib.sha256(data).hexdigest())
        check_consistency(self, json.loads(data))
        r1 = cli("render-corpus", "--world", str(out), "--out", str(self.root / "c"))
        r2 = cli("render-corpus", "--world", str(out), "--out", str(self.root / "c"))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r1.stdout, r2.stdout)
        self.assertRegex(r1.stdout, r"^CORPUS 41 [0-9a-f]{64}\n$")
        self.assertEqual(len(os.listdir(self.root / "c")), 41)

    def test_errors(self):
        out = str(self.root / "w")
        for args in (("generate-world", "--size", "4", "--out", out),
                     ("generate-world", "--seed", "1", "--size", "1", "--out", out),
                     ("generate-world", "--seed", "1", "--size", "101", "--out", out),
                     ("generate-world", "--seed", "1", "--mutations", "0", "--out", out),
                     ("render-corpus", "--world", str(self.root / "missing"), "--out", out),
                     ("render-corpus", "--world", out, "--out", out, "--renderer", "bogus"),
                     ()):
            r = cli(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "")
            self.assertTrue(r.stderr.startswith("error:"), r.stderr)


if __name__ == "__main__":
    unittest.main()
