"""005D corrected study layout: publication-matched factorial + delayed realism."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from ivik import cli
from ivik.narrative.contract import Access, read_document_years
from ivik.narrative.paired import build_paired
from ivik.narrative.render import NarrativeSettings, RenderError, render_narrative
from ivik.narrative.study import CONDITIONS, build_study, contract_answer
from ivik.world import generate_world


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class PublicationSettingTest(unittest.TestCase):
    def test_delayed_is_the_original_output(self):
        world = generate_world(3, 5, 4)
        original = render_narrative(world, NarrativeSettings())
        delayed = render_narrative(world, NarrativeSettings(publication="delayed"))
        self.assertEqual(original, delayed)
        self.assertNotIn("publication", NarrativeSettings().config(3))

    def test_matched_dates_travel_logs_and_biographies_at_zero(self):
        world = generate_world(3, 5, 4)
        documents, notes = render_narrative(world, NarrativeSettings(publication="matched"))
        self.assertEqual(NarrativeSettings(publication="matched").config(3)["publication"],
                         "matched")
        claims = {c["claim_id"]: c for c in notes["claims.json"]}
        years = {}
        for name, text in documents.items():
            years[name] = int(text.split("\n")[1].split(":")[1])
        for item in notes["evidence.json"]:
            claim = claims[item["claim_id"]]
            if claim["predicate"] in ("occupation", "in_system", "star") and claim["truth"]:
                self.assertTrue(any(years[i["document"]] == 0 for i in notes["evidence.json"]
                                    if i["claim_id"] == claim["claim_id"]), claim)
            # nothing describes an ended state before it ended
            if claim["valid_to"] is not None and "until" in item["text"].lower():
                self.assertGreaterEqual(years[item["document"]], claim["valid_to"])

    def test_unknown_publication_rejected(self):
        with self.assertRaises(RenderError):
            NarrativeSettings(publication="soon")


class StudyTest(unittest.TestCase):
    def build(self, seed=2, families="dev"):
        out = tempfile.mkdtemp()
        build_study(out, seed, 5, 4, 5, NarrativeSettings(families=families))
        return out

    def test_layout_and_matched_answers_equal_control(self):
        out = self.build()
        for condition in CONDITIONS:
            self.assertTrue(os.path.isfile(os.path.join(out, "public", condition, "questions.json")))
            self.assertTrue(os.path.isfile(os.path.join(out, "private", condition, "answers.json")))
        self.assertEqual(sorted(os.listdir(os.path.join(out, "public"))), sorted(CONDITIONS))
        control = _load(os.path.join(out, "private", "control", "answers.json"))
        for condition in ("A", "B", "C"):
            self.assertEqual(_load(os.path.join(out, "private", condition, "answers.json")), control)
        study = _load(os.path.join(out, "study.json"))
        self.assertEqual(study["factorial"], ["control", "A", "B", "C"])
        self.assertEqual(study["conditions"]["B"]["corpus"], study["conditions"]["C"]["corpus"])
        self.assertNotEqual(study["conditions"]["B"]["corpus"],
                            study["conditions"]["B-delayed"]["corpus"])

    def test_delayed_keys_follow_the_contract(self):
        out = self.build(seed=1)
        world = _load(os.path.join(out, "private", "world.json"))
        questions = _load(os.path.join(out, "public", "B-delayed", "questions.json"))
        keys = _load(os.path.join(out, "private", "B-delayed", "answers.json"))
        notes = {n: _load(os.path.join(out, "private", "annotations-delayed", n + ".json"))
                 for n in ("entities", "claims", "evidence")}
        access = Access(notes["entities"], notes["claims"], notes["evidence"],
                        read_document_years(os.path.join(out, "public", "B-delayed", "corpus")))
        effects = set()
        for question, key in zip(questions, keys):
            expected, _, _ = contract_answer(question, access, world)
            self.assertEqual(key["expected"], expected)
            self.assertEqual(key["available"], expected != "unknown")
            effects.add(key["publication_effect"])
        self.assertIn("not_yet_published", effects)
        self.assertNotIn("different", effects)

    def test_public_files_carry_no_private_keys(self):
        out = self.build()
        for condition in CONDITIONS:
            for question in _load(os.path.join(out, "public", condition, "questions.json")):
                self.assertLessEqual(set(question), {"id", "category", "question", "as_of"})

    def test_original_layout_unchanged(self):
        out = tempfile.mkdtemp()
        build_paired(out, 1, 5, 4, 5, NarrativeSettings())
        self.assertEqual(sorted(os.listdir(os.path.join(out, "public"))),
                         ["A", "B", "C", "control", "v4"])

    def test_cli(self):
        out = os.path.join(tempfile.mkdtemp(), "s")
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = cli.main(["generate-benchmark", "--paired", "--publication", "matched",
                             "--seed", "4", "--families", "heldout", "--out", out])
        self.assertEqual(code, 0)
        self.assertIn("CONDITION B-delayed", buffer.getvalue())
        self.assertEqual(_load(os.path.join(out, "study.json"))["settings"]["matched"]["families"],
                         "heldout")
        with redirect_stdout(io.StringIO()):
            bad = cli.main(["generate-benchmark", "--paired", "--publication", "delayed",
                            "--seed", "4", "--out", os.path.join(tempfile.mkdtemp(), "x")])
        self.assertNotEqual(bad, 0)


if __name__ == "__main__":
    unittest.main()
