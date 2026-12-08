import unittest

from ivik.workloads import WORKLOADS
from ivik.workloads.arms import read
from ivik.workloads.generator import DISTRACTOR_LEVELS, build_world
from ivik.workloads.study import attribute


def _lines(world, refs):
    out = []
    for name, number in refs:
        lines = world["documents"][name].split("\n")
        out.append((int(lines[1][6:]), name, number, lines[number - 1]))
    return out


class WorkloadGeneratorTests(unittest.TestCase):
    def test_gold_lines_suffice_for_both_template_sets(self):
        for seed in range(40):
            for heldout in (False, True):
                world = build_world(seed, heldout)
                for q in world["questions"]:
                    with self.subTest(seed=seed, heldout=heldout,
                                      question=q["question"]):
                        self.assertEqual(
                            read(q["question"], q["as_of"],
                                 _lines(world, q["gold"])), q["expected"])

    def test_shape_priors_and_distractor_levels(self):
        world = build_world(3)
        self.assertEqual([q["workload"] for q in world["questions"]],
                         [w for w in WORKLOADS for _ in range(6)])
        for q in world["questions"]:
            self.assertEqual(q["prior_answer"] is not None,
                             q["workload"] == "counter-parametric")
            self.assertNotEqual(q["prior_answer"], q["expected"])
        self.assertEqual([q["distractors"] for q in world["questions"][-6:]],
                         list(DISTRACTOR_LEVELS))

    def test_template_sets_are_disjoint(self):
        dev, held = build_world(5), build_world(5, True)
        self.assertEqual(dev["corpus_hash"], held["corpus_hash"])
        self.assertFalse({q["question"] for q in dev["questions"]}
                         & {q["question"] for q in held["questions"]})


class AttributionTests(unittest.TestCase):
    def test_first_applicable_stage(self):
        gold, full, none = {1}, {1}, set()
        self.assertEqual(attribute(gold, none, none, none, None),
                         "acquisition")
        self.assertEqual(attribute(gold, full, none, none, None), "storage")
        self.assertEqual(attribute(gold, full, full, none, "x"), "retrieval")
        self.assertEqual(attribute(gold, full, full, full, None),
                         "consumption")
        self.assertEqual(attribute(gold, full, full, full, "x"), "reasoning")


if __name__ == "__main__":
    unittest.main()
