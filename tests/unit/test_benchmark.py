import json, os, subprocess, sys, tempfile, unittest
from ivik.benchmark import generate_benchmark
from ivik.render import get_renderer
from ivik.world import generate_world, state_at

class T(unittest.TestCase):
    def test_all(self):
        for seed, size, mut, per in ((1, 5, 4, 5), (7, 2, 1, 20), (3, 10, 9, 20), (2, 4, 3, 3)):
            w = generate_world(seed, size, mut)
            qs, ans = generate_benchmark(w, per)
            self.assertEqual((qs, ans), generate_benchmark(w, per))
            corpus = "\n".join(get_renderer("template").render(w).values())
            self.assertEqual(len(qs), 6 * per)
            for q, a in zip(qs, ans):
                self.assertEqual(set(q), {"id", "category", "question", "as_of"})
                self.assertEqual(set(a), {"id", "category", "expected", "true_answer", "available"})
                if a["category"] == "unanswerable":
                    self.assertFalse(a["available"]); self.assertEqual(a["expected"], "unknown")
                    self.assertNotEqual(a["true_answer"], "unknown")
                    self.assertNotIn(a["true_answer"], corpus)
                else:
                    self.assertTrue(a["available"]); self.assertIn(a["expected"], corpus)
                self.assertLessEqual(q["as_of"], w["events"][-1]["year"])
