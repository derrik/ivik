"""Regression coverage for exact rollback in a shared temporal matrix."""

import unittest

from ivik.candidates.neural_memory import Encoder, MutableWeights


def claim(subject, value, year):
    return {"subject": subject, "predicate": "lives_in", "object": value,
            "effective_from": year, "published": year}


class MutableWeightsTests(unittest.TestCase):
    def test_replacing_document_does_not_leave_old_contributions(self):
        memory = MutableWeights(Encoder(seed=66, dim=64), confidence=0.55, margin=0.25)
        memory.edit("a", [claim("Ada", "Morrow", 0)])
        memory.edit("a", [claim("Ada", "West", 0)])
        self.assertEqual(memory.lookup("Ada", "lives_in", 0, 256)[0], "West")
        self.assertNotIn((0, "Morrow"), memory.vocabulary)
        memory.edit("a")
        self.assertEqual(memory.matrices, {})

    def test_write_and_delete_restore_shared_matrix_and_decoding(self):
        memory = MutableWeights(Encoder(seed=66, dim=64), confidence=0.55, margin=0.25)
        memory.edit("initial.md", [claim("Ada", "Morrow", 0)])
        initial = memory.state()["matrices"][0][-1].copy()
        fingerprint = memory.encoder.fingerprint

        memory.edit("update.md", [claim("Ada", "Westmere", 4), claim("Bea", "Eastmere", 0)])
        self.assertEqual(memory.lookup("Ada", "lives_in", 0, 256)[0], "Morrow")
        self.assertEqual(memory.lookup("Ada", "lives_in", 4, 256)[0], "Westmere")

        memory.edit("update.md")
        self.assertEqual(memory.state()["matrices"], [["lives_in", 0, 0, initial]])
        self.assertEqual(memory.state()["vocabulary"], [[0, "Morrow", 1]])
        self.assertEqual(memory.lookup("Ada", "lives_in", 4, 256)[0], "Morrow")
        self.assertEqual(memory.encoder.fingerprint, fingerprint)
