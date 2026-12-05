import contextlib
import io
import json
import os
import tempfile
import unittest

from ivik.cli import main
from ivik.narrative.llm_render import check

CLAIM = {"id": "c1", "subject": "Ana Vo", "predicate": "lives_in",
         "object": "Port Kel", "year": 2}
KNOWN = ["Ana Vo", "Port Kel", "Port", "Bo Ren"]
GOOD = "In year 2 Ana Vo lived in Port Kel."


class FidelityTests(unittest.TestCase):
    def test_reasons(self):
        cases = {
            GOOD: None,
            "In year 2 Ana Vo travelled. She lived in Port Kel.": "omitted_claim",
            "Ana Vo lived in Port Kel.": "wrong_date",
            GOOD + " Year 3 came.": "wrong_date",
            GOOD + " Bo Ren waved.": "added_entity",
            "In year 2 Ana Vo may have lived in Port Kel.": "ambiguous",
        }
        for text, reason in cases.items():
            self.assertEqual(check(text, [CLAIM], KNOWN), reason, text)

    def test_period_inside_a_name_does_not_split(self):
        claim = dict(CLAIM, object="St. Kel")
        self.assertIsNone(check("In year 2 Ana Vo lived in St. Kel.", [claim], []))


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name

    def path(self, name, value=None):
        path = os.path.join(self.root, name)
        if value is not None:
            with open(path, "w") as handle:
                json.dump(value, handle)
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["render-corpus", "--renderer", "llm", *args])
        return code, out.getvalue().splitlines(), err.getvalue().strip()

    def test_retry_replay_tamper_and_errors(self):
        claims = self.path("claims.json", {"known_entities": KNOWN, "documents": [
            {"id": "d1", "genre": "letter", "year": 3, "claims": [CLAIM]}]})
        script = self.path("script.json", ["Nothing.", GOOD])
        archive = self.path("archive")
        code, lines, _ = self.run_cli("--claims", claims, "--mock-script", script,
                                      "--out", archive)
        self.assertEqual((code, lines[0]), (0, "DOCUMENT d1 admitted attempts=2"))
        self.assertIn("rejection_rate=0.500", lines[1])
        self.assertTrue(lines[1].endswith("cost_usd=n/a"))
        code, lines, _ = self.run_cli("--replay", archive, "--out", self.path("again"))
        self.assertRegex(lines[0], r"^REPLAY documents=1 corpus=[0-9a-f]{64}$")
        with open(os.path.join(archive, "corpus", "d1.md"), "a") as handle:
            handle.write("x")
        code, _, err = self.run_cli("--replay", archive, "--out", self.path("bad"))
        self.assertEqual((code, err), (
            2, "error: archive does not match manifest: corpus/d1.md"))
        out = self.path("live")
        code, _, err = self.run_cli("--provider", "openai-chat", "--out", out)
        self.assertEqual((code, err), (2, "error: live provider requires --live"))
        code, _, err = self.run_cli(
            "--claims", claims, "--out", out, "--mock-script",
            self.path("short.json", ["Nothing."]))
        self.assertEqual((code, err), (2, "error: mock script exhausted"))
        self.assertFalse(os.path.exists(out))
