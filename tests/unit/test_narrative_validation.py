"""Hand-written fixture for the independent V4-narrative validator.

The corpus, annotations and answers below are written by hand (not produced
by the renderer or generator) so the validator is checked independently.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

from ivik.validation import narrative

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DOC1 = ("# Harbour notes\nYear: 2\n\n"
        "Ana Vo lives in Port Kel. The Kel Guild controls Port Kel.\n")
DOC2 = ("# A letter home\nYear: 5\n\n"
        "Since year 5, Ana Vo has made her home in Dunmar.\n"
        "Some say the Iron Pact now holds Port Kel.\n")
DOCUMENTS = {"doc-0001.md": DOC1, "doc-0002.md": DOC2}

ENTITIES = [
    {"id": "chr-001", "type": "character", "name": "Ana Vo", "aliases": ["Vo"]},
    {"id": "set-001", "type": "settlement", "name": "Port Kel", "aliases": []},
    {"id": "set-002", "type": "settlement", "name": "Dunmar", "aliases": []},
    {"id": "fac-001", "type": "faction", "name": "Kel Guild", "aliases": []},
    {"id": "fac-002", "type": "faction", "name": "Iron Pact", "aliases": []},
]


def _claim(cid, subject, predicate, obj, start, truth=True):
    return {"claim_id": cid, "subject": subject, "predicate": predicate,
            "object": obj, "valid_from": start, "valid_to": None,
            "truth": truth, "documented": True}


CLAIMS = [
    _claim("clm-0001", "chr-001", "lives_in", "set-001", 0),
    _claim("clm-0002", "set-001", "controlled_by", "fac-001", 0),
    _claim("clm-0003", "chr-001", "lives_in", "set-002", 5),
    _claim("clm-0004", "set-001", "controlled_by", "fac-002", 4, truth=False),
]


def _evidence(cid, doc, line, text, start_year, modality="asserted"):
    body = {"doc-0001.md": DOC1, "doc-0002.md": DOC2}[doc].split("\n")[line - 1]
    start = body.index(text)
    return {"claim_id": cid, "document": doc, "line": line, "start": start,
            "end": start + len(text), "text": text,
            "polarity": "negative" if modality == "denied" else "positive",
            "modality": modality, "source": None, "effective_from": start_year,
            "effective_to": None, "published": int(doc == "doc-0002.md") * 3 + 2,
            "support_group": 1, "family": "dev-test"}


EVIDENCE = [
    _evidence("clm-0001", "doc-0001.md", 4, "Ana Vo lives in Port Kel.", 0),
    _evidence("clm-0002", "doc-0001.md", 4, "The Kel Guild controls Port Kel.", 0),
    _evidence("clm-0003", "doc-0002.md", 4,
              "Since year 5, Ana Vo has made her home in Dunmar.", 5),
    _evidence("clm-0004", "doc-0002.md", 5,
              "Some say the Iron Pact now holds Port Kel.", 4, "disputed"),
]

QUESTIONS = [
    {"id": "q001", "category": "direct", "question": "Where does Ana Vo live?",
     "as_of": 3},
    {"id": "q002", "category": "correction", "question": "Where does Ana Vo live?",
     "as_of": 6},
    {"id": "q003", "category": "multihop",
     "question": "Which faction controls the home settlement of Ana Vo?", "as_of": 3},
    {"id": "q004", "category": "contradiction",
     "question": "Which faction controls Port Kel?", "as_of": 6},
    {"id": "q005", "category": "unanswerable",
     "question": "Which faction does Ana Vo belong to?", "as_of": 6},
    {"id": "q006", "category": "reverse",
     "question": "Which character lives in Dunmar?", "as_of": 6},
]


def _answer(qid, category, value, epistemic, hops, proof):
    if value is None:
        return {"id": qid, "category": category, "expected": "unknown",
                "accepted": [], "available": False, "epistemic": epistemic,
                "hops": hops, "proof": proof}
    entity = {e["id"]: e for e in ENTITIES}[value]
    return {"id": qid, "category": category, "expected": entity["name"],
            "accepted": [entity["name"]] + entity["aliases"], "available": True,
            "epistemic": epistemic, "hops": hops, "proof": proof}


ANSWERS = [
    _answer("q001", "direct", "set-001", "supported", 1, ["clm-0001"]),
    _answer("q002", "correction", "set-002", "superseded", 1, ["clm-0003"]),
    _answer("q003", "multihop", "fac-001", "supported", 2, ["clm-0001", "clm-0002"]),
    _answer("q004", "contradiction", "fac-001", "supported", 1, ["clm-0002"]),
    _answer("q005", "unanswerable", None, "unknown", 1, []),
    _answer("q006", "reverse", "chr-001", "supported", 1, ["clm-0003"]),
]


class NarrativeValidationFixtureTests(unittest.TestCase):
    def run_validation(self, questions=None, answers=None, documents=None,
                       evidence=None):
        annotations = {"entities": copy.deepcopy(ENTITIES),
                       "claims": copy.deepcopy(CLAIMS),
                       "evidence": copy.deepcopy(evidence or EVIDENCE)}
        return narrative.validate_v4(questions or copy.deepcopy(QUESTIONS),
                                     answers or copy.deepcopy(ANSWERS),
                                     documents or dict(DOCUMENTS), annotations)

    def test_intact_fixture_is_valid(self):
        lines, ok = self.run_validation()
        self.assertTrue(ok, lines)
        self.assertEqual(lines, ["VALIDATION narrative-v1 checked=6 issues=0", "VALID"])

    def test_edited_passage_is_a_span_mismatch(self):
        docs = dict(DOCUMENTS, **{"doc-0001.md": DOC1.replace("lives in", "dwells in")})
        lines, ok = self.run_validation(documents=docs)
        self.assertFalse(ok)
        self.assertIn("ISSUE span_mismatch doc-0001.md", lines)
        self.assertEqual(lines[-1], "INVALID")

    def test_missing_document_is_a_span_mismatch(self):
        lines, _ = self.run_validation(documents={"doc-0001.md": DOC1})
        self.assertIn("ISSUE span_mismatch doc-0002.md", lines)

    def test_inserted_id_is_leaked(self):
        docs = dict(DOCUMENTS, **{"doc-0002.md": DOC2 + "See set-002.\n"})
        lines, _ = self.run_validation(documents=docs)
        self.assertIn("ISSUE leaked_id doc-0002.md", lines)

    def test_changed_expected_value_is_an_answer_mismatch(self):
        answers = copy.deepcopy(ANSWERS)
        answers[0]["expected"] = "Dunmar"
        lines, _ = self.run_validation(answers=answers)
        self.assertIn("ISSUE answer_mismatch q001", lines)

    def test_superseded_value_is_an_answer_mismatch(self):
        answers = copy.deepcopy(ANSWERS)
        answers[1] = _answer("q002", "correction", "set-001", "superseded", 1,
                             ["clm-0001"])
        lines, _ = self.run_validation(answers=answers)
        self.assertIn("ISSUE answer_mismatch q002", lines)

    def test_available_flag_must_match_expected(self):
        answers = copy.deepcopy(ANSWERS)
        answers[4]["available"] = True
        lines, _ = self.run_validation(answers=answers)
        self.assertIn("ISSUE answer_mismatch q005", lines)

    def test_proof_not_yet_visible_is_unsupported(self):
        questions = copy.deepcopy(QUESTIONS)
        questions[5]["as_of"] = 4
        lines, _ = self.run_validation(questions=questions)
        self.assertIn("ISSUE proof_unsupported q006", lines)

    def test_hedged_evidence_alone_does_not_support(self):
        answers = copy.deepcopy(ANSWERS)
        answers[3] = _answer("q004", "contradiction", "fac-002", "supported", 1,
                             ["clm-0004"])
        lines, _ = self.run_validation(answers=answers)
        self.assertIn("ISSUE proof_unsupported q004", lines)

    def test_group_not_naming_object_is_entity_missing(self):
        evidence = copy.deepcopy(EVIDENCE)
        evidence[0]["text"] = "Ana Vo lives in"
        evidence[0]["end"] = evidence[0]["start"] + len("Ana Vo lives in")
        lines, _ = self.run_validation(evidence=evidence)
        self.assertIn("ISSUE entity_missing clm-0001", lines)

    def test_module_is_independent_of_renderer_and_generator(self):
        with open(narrative.__file__, encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("ivik.narrative", source)
        self.assertNotIn("from ..narrative", source)

    def test_cli_validates_fixture_and_requires_annotations(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {k: os.path.join(tmp, k) for k in ("world", "bench", "corpus", "ann")}
            subprocess.run([sys.executable, "ivik.py", "generate-world", "--seed", "1",
                            "--out", paths["world"]], cwd=ROOT, check=True,
                           capture_output=True)
            for key in ("bench", "corpus", "ann"):
                os.makedirs(paths[key])
            for name, text in DOCUMENTS.items():
                with open(os.path.join(paths["corpus"], name), "w") as handle:
                    handle.write(text)
            for name, data in (("questions", QUESTIONS), ("answers", ANSWERS),
                               ("manifest", {"benchmark_version": 4,
                                             "track": "V4-narrative"})):
                with open(os.path.join(paths["bench"], name + ".json"), "w") as handle:
                    json.dump(data, handle)
            for name, data in (("entities", ENTITIES), ("claims", CLAIMS),
                               ("evidence", EVIDENCE)):
                with open(os.path.join(paths["ann"], name + ".json"), "w") as handle:
                    json.dump(data, handle)
            base = [sys.executable, "ivik.py", "validate-benchmark", "--world",
                    paths["world"], "--benchmark", paths["bench"], "--corpus",
                    paths["corpus"]]
            result = subprocess.run(base + ["--annotations", paths["ann"]], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], "VALID")
            result = subprocess.run(base, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr.strip(),
                             "error: --annotations is required for benchmark version 4")


if __name__ == "__main__":
    unittest.main()
