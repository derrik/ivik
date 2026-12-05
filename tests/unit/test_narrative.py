"""Narrative renderer: hand-written fixtures for families, overlay and CLI."""

import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from ivik.narrative import NarrativeSettings, render_narrative
from ivik.narrative import families as fam
from ivik.narrative.overlay import OVERLAY_PREDICATES, Overlay
from ivik.world import generate_world, index

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Hand-written expected sentences (independent of the template strings).
FIXTURES = [
    ("dev-plain", "lives_in", "change", 0, 8, None,
     "In year 8, Ana Vo moved from Port Kel to Bryn."),
    ("dev-plain", "lives_in", "past", 0, 2, 8,
     "Until year 8, Ana Vo lived in Bryn."),
    ("dev-plain", "controlled_by", "change", 1, 5, None,
     "In year 5, the Teal Union took control of Bryn from the Port Kel."),
    ("dev-narrative", "lives_in", "change", 1, 8, None,
     "After leaving Port Kel, Ana Vo settled in Bryn in the year 8."),
    ("dev-narrative", "led_by", "past", 0, 0, 12,
     "Bryn led the Ana Vo until the year 12."),
    ("held-archival", "lives_in", "change", 0, 8, None,
     "In the eighth year, Ana Vo quit Port Kel and took up residence in Bryn."),
    ("held-archival", "holds_office", "state", 1, 21, None,
     "Ana Vo was invested as Bryn in the twenty-first year."),
    ("held-gazette", "lives_in", "change", 0, 1, None,
     "Ana Vo swapped Port Kel for Bryn one year after the founding."),
    ("held-gazette", "led_by", "past", 0, 0, 3,
     "Bryn ran the Ana Vo right up until three years after the founding."),
]

_CARDINAL = {w: i for i, w in enumerate(fam._ONES)}
_ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
            "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
            "eleventh": 11, "twelfth": 12, "thirteenth": 13, "twentieth": 20,
            "twenty-first": 21, "twenty-third": 23}


def years_in(sentence):
    """Independent reading of every date phrase in a sentence."""
    found = [int(n) for n in re.findall(r"\byear (\d+)", sentence)]
    found += [_ORDINAL[w] for w in re.findall(r"the ([a-z-]+) year", sentence)
              if w in _ORDINAL]
    for word in re.findall(r"([a-z-]+) years? after the founding", sentence):
        if word in _CARDINAL:
            found.append(_CARDINAL[word])
        elif "-" in word:
            tens, ones = word.split("-")
            found.append(10 * fam._TENS.index(tens) + _CARDINAL[ones])
        else:
            found.append(10 * fam._TENS.index(word))
    return found


def refs_for(family, start, end, subject="Ana Vo", obj="Bryn"):
    refs = {"S": subject, "O": obj, "X": "Port Kel", "L": "Ana Vo and Cel Ru",
            "a": "a", "P": "she", "Pp": "her"}
    refs["D"], refs["B"] = fam.date_phrases(family, start)
    refs["E"] = fam.date_phrases(family, end)[1] if end else ""
    return refs


class FamilyFixtureTests(unittest.TestCase):
    def test_hand_written_sentences(self):
        for family, predicate, kind, number, start, end, expected in FIXTURES:
            form = fam.forms(family, predicate, kind)[number]
            refs = refs_for(family, start, end)
            if predicate == "controlled_by":
                refs.update(S="Bryn", O="Teal Union")
            got = " ".join(fam.realize(form, refs))
            self.assertEqual(got, expected)

    def test_number_words(self):
        cases = {1: "first", 2: "second", 3: "third", 8: "eighth", 12: "twelfth",
                 20: "twentieth", 21: "twenty-first", 103: "one hundred and third"}
        for number, words in cases.items():
            self.assertEqual(fam.ordinal_words(number), words)
        self.assertEqual(fam.number_words(47), "forty-seven")

    def test_family_coverage_and_names(self):
        predicates = set()
        for forms in fam.FAMILIES.values():
            predicates.update(forms)
        for name in fam.FAMILIES:
            self.assertRegex(name, r"^(dev|held)-[a-z]+$")
        for predicate in predicates:
            names = [n for n in fam.FAMILIES if fam.forms(n, predicate, "state")]
            self.assertGreaterEqual(sum(n.startswith("dev-") for n in names), 2, predicate)
            self.assertGreaterEqual(sum(n.startswith("held-") for n in names), 1, predicate)
        self.assertEqual(fam.family_names("dev"), ["dev-narrative", "dev-plain"])
        self.assertEqual(fam.family_names("heldout"), ["held-archival", "held-gazette"])

    def test_every_form_references_its_entities(self):
        for family, preds in fam.FAMILIES.items():
            for predicate, kinds in preds.items():
                for kind, forms in kinds.items():
                    for form in forms:
                        text = " ".join(fam.realize(form, refs_for(family, 7, 12)))
                        self.assertIn("Bryn", text, (family, predicate, form))
                        if kind == "list":
                            self.assertIn("Ana Vo and Cel Ru", text)
                        else:
                            # The subject is named (a pronoun only after the name).
                            self.assertIn("Ana Vo", form[0].format(**refs_for(family, 7, 12)))
                        if kind == "change":
                            self.assertIn("Port Kel", text)
                        else:
                            self.assertNotIn("Port Kel", text)

    def test_temporal_semantics(self):
        for family, preds in fam.FAMILIES.items():
            for predicate, kinds in preds.items():
                for kind, forms in kinds.items():
                    for form in forms:
                        text = " ".join(fam.realize(form, refs_for(family, 7, 23)))
                        years = years_in(text)
                        expected = []
                        if fam.form_uses(form, fam.DATE_FIELDS):
                            expected.append(7)
                        if fam.form_uses(form, ("{E}",)):
                            expected.append(23)
                        self.assertEqual(sorted(years), expected, (family, text))
                        if kind == "change":
                            self.assertEqual(years, [7], text)
                        if kind == "past":
                            self.assertIn(23, years, text)

    def test_modality_wrappers_keep_entities(self):
        form = fam.forms("dev-plain", "born_in", "state")[0]
        refs = refs_for("dev-plain", 0, None)
        for family in fam.FAMILIES:
            for modality in ("hedged", "disputed", "denied", "quoted"):
                text = fam.wrap(family, modality, form, refs, "Cel Ru")
                self.assertIn("Ana Vo was born in Bryn", text)
        self.assertEqual(fam.wrap("dev-plain", "denied", form, refs),
                         "It is not true that Ana Vo was born in Bryn.")


class OverlayTests(unittest.TestCase):
    def test_overlay_is_deterministic_and_keeps_world(self):
        world = generate_world(11, 5, 4)
        before = json.dumps(world, sort_keys=True)
        one, two = Overlay(world), Overlay(world)
        self.assertEqual(json.dumps(world, sort_keys=True), before)
        self.assertEqual(one.claims, two.claims)
        self.assertEqual(one.entities, two.entities)
        table = index(world)
        for entity in one.entities:
            if entity["id"] in table:
                self.assertEqual(entity["name"], table[entity["id"]]["name"])
        predicates = {c["predicate"] for c in one.claims}
        self.assertTrue(set(OVERLAY_PREDICATES) <= predicates)

    def test_mutable_history_follows_events(self):
        world = generate_world(3, 5, 6)
        overlay = Overlay(world)
        for event in world["events"]:
            links = overlay.event_claims[event["id"]]
            new = overlay.claim_by_id[links["new"]]
            old = overlay.claim_by_id[links["old"]]
            self.assertEqual(new["valid_from"], event["year"])
            self.assertEqual(old["valid_to"], event["year"])


class RenderTests(unittest.TestCase):
    def render(self, world, **kw):
        return render_narrative(world, NarrativeSettings(**kw))

    def test_spans_ids_and_lengths(self):
        world = generate_world(5, 4, 5)
        for kw in ({}, {"doc_length": "long", "families": "all"}):
            docs, ann = self.render(world, **kw)
            low, high = (601, 1500) if kw else (200, 600)
            ids = [e["id"] for e in ann["entities.json"]] + \
                [c["claim_id"] for c in ann["claims.json"]]
            for name, text in docs.items():
                lines = text.split("\n")
                self.assertTrue(low <= len(" ".join(lines[2:]).split()) <= high)
                for entity_id in ids:
                    self.assertNotIn(entity_id, text)
                for family in fam.FAMILIES:
                    self.assertNotIn(family, text)
            for item in ann["evidence.json"]:
                line = docs[item["document"]].split("\n")[item["line"] - 1]
                self.assertEqual(line[item["start"]:item["end"]], item["text"])

    def test_distractors_assert_nothing(self):
        for template in itertools.chain(fam_distractors()):
            self.assertEqual(template.count("{N}"), 1)

    def test_levels(self):
        world = generate_world(9, 5, 4)
        _docs, quiet = self.render(world, ambiguity=0, conflicts=0)
        _docs, loud = self.render(world, ambiguity=2, conflicts=2)
        modal = lambda ann: {e["modality"] for e in ann["evidence.json"]}
        self.assertNotIn("disputed", modal(quiet))
        self.assertIn("disputed", modal(loud))

        def sharing(ann):
            names = [set(e["name"].split()) for e in ann["entities.json"]
                     if e["type"] == "character"]
            return any(a & b for a, b in itertools.combinations(names, 2))
        self.assertFalse(sharing(quiet))
        self.assertTrue(sharing(loud))


def fam_distractors():
    from ivik.narrative.render import _DISTRACTORS
    return _DISTRACTORS


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "ivik.py"), *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_errors_and_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = os.path.join(tmp, "w")
            self.assertEqual(self.run_cli("generate-world", "--seed", "4",
                                          "--out", world).returncode, 0)
            base = ["render-corpus", "--world", world, "--out", os.path.join(tmp, "c")]
            cases = [
                (["--renderer", "narrative"],
                 "--annotations is required with --renderer narrative"),
                (["--renderer", "narrative", "--annotations", os.path.join(tmp, "c", "a")],
                 "--annotations must be outside --out"),
                (["--history", "1"], "option requires --renderer narrative: --history"),
                (["--renderer", "narrative", "--annotations", os.path.join(tmp, "a"),
                  "--distractors", "3"], "--distractors must be 0, 1 or 2"),
            ]
            for extra, message in cases:
                result = self.run_cli(*(base + extra))
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr, "error: %s\n" % message)
            outputs = []
            for run in ("one", "two"):
                out, ann = os.path.join(tmp, run), os.path.join(tmp, run + "-ann")
                result = self.run_cli("render-corpus", "--world", world, "--out", out,
                                      "--renderer", "narrative", "--annotations", ann)
                self.assertEqual(result.returncode, 0, result.stderr)
                files = {}
                for directory in (out, ann):
                    for name in sorted(os.listdir(directory)):
                        with open(os.path.join(directory, name), "rb") as handle:
                            files[name] = handle.read()
                outputs.append((result.stdout, files))
                self.assertTrue(all(re.match(r"^doc-\d{4}\.md$", n)
                                    for n in os.listdir(out)))
            self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()
