"""Integrity checks for shared-knowledge comparisons (no model download)."""

import unittest

from ivik.candidates.neural_memory import Encoder, MutableWeights
from ivik.runner.memory_isolation import claim, public_query

try:
    import numpy  # noqa: F401
except ImportError:
    numpy = None


@unittest.skipIf(numpy is None, "optional NumPy experiment dependency")
class SharedMemoryTests(unittest.TestCase):
    def test_matrix_matches_historical_integer_algorithm(self):
        from ivik.memory.associative import ArrayWeights
        fast = ArrayWeights()
        old = MutableWeights(Encoder(66, 64), .55, .25)
        for i in range(20):
            records = [claim(f"Person {i}", "lives_in", f"Place {i % 5}", i % 3, str(i))]
            fast.edit(str(i), records)
            old.edit(str(i), records)
        for i in range(25):
            for year in (0, 2, 10):
                self.assertEqual(fast.lookup(f"Person {i}", "lives_in", year),
                                 old.lookup(f"Person {i}", "lives_in", year, 256)[0])
        for i in (0, 2, 19):
            fast.edit(str(i))
            old.edit(str(i))
        for bucket, matrix in fast.matrices.items():
            self.assertEqual(matrix.reshape(-1).tolist(), old.matrices[bucket])

    def test_replacement_rollback_and_inference_do_not_read_ledger(self):
        from ivik.memory.associative import ArrayWeights
        memory = ArrayWeights()
        record = claim("Ada", "lives_in", "Morrow", 0, "a")
        memory.edit("a", [record])
        before = {k: v.copy() for k, v in memory.matrices.items()}
        memory.edit("a", [record])
        for k, v in before.items():
            self.assertTrue((v == memory.matrices[k]).all())
        class Poison(dict):
            def __getitem__(self, _):
                raise AssertionError("inference used rollback metadata")
            def items(self):
                raise AssertionError("inference used rollback metadata")
        memory.ledger = Poison(memory.ledger)
        self.assertEqual(memory.lookup("Ada", "lives_in", 0), "Morrow")

    def test_all_arms_share_budget_temporal_input_and_delete(self):
        from ivik.memory.associative import ARMS, SharedMemory
        for arm in ARMS:
            m = SharedMemory(arm)
            m.edit("a", [claim("Ada", "lives_in", "Morrow", 0, "a")])
            m.edit("b", [claim("Morrow", "controlled_by", "Guild", 0, "b")])
            count = lambda text: len(text.encode())
            value, text = m.query("Ada", ["lives_in", "controlled_by"], 0, count)
            self.assertEqual(value, "Guild")
            self.assertLessEqual(count(text), 256)
            self.assertIsNone(m.query("Ada", ["lives_in"], 0, count, budget=1)[0])
            m.edit("new", [claim("Ada", "lives_in", "West", 10, "new")])
            self.assertEqual(m.query("Ada", ["lives_in"], 0, count)[0], "Morrow")
            self.assertEqual(m.query("Ada", ["lives_in"], 10, count)[0], "West")
            m.edit("new")
            self.assertEqual(m.query("Ada", ["lives_in"], 10, count)[0], "Morrow")
            m.edit("a")
            self.assertIsNone(m.query("Ada", ["lives_in"], 10, count)[0])

    def test_public_projection_drops_evaluator_data(self):
        self.assertEqual(public_query({"subject": "Ada", "chain": ["lives_in"], "as_of": 0,
                                       "expected": "Secret", "proof": ["Secret"], "stratum": "x"}),
                         {"subject": "Ada", "chain": ["lives_in"], "as_of": 0})


if __name__ == "__main__":
    unittest.main()
