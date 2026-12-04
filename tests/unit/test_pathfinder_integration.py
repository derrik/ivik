"""Experiment 005E: lifecycle rebuild check and frontier pathfinder names."""

import unittest

from ivik.runner import frontier, lifecycle

NAME = 'graph-id-h2+bm25+path'


class FrontierNames(unittest.TestCase):
    def test_one_shot_pathfinder_is_a_depth_capped_retrieval_candidate(self):
        self.assertEqual(frontier.parse_candidates('llm-' + NAME), ['llm-' + NAME])
        self.assertEqual(frontier.retrieval_worker('llm-' + NAME), NAME)
        self.assertTrue(frontier._depth_capped(NAME))

    def test_iterative_and_unknown_pathfinders_are_rejected(self):
        with self.assertRaisesRegex(frontier.FrontierError,
                                    'support only one-shot mode'):
            frontier.parse_candidates('llm-' + NAME, 'iterative')
        with self.assertRaisesRegex(frontier.FrontierError, 'unknown candidate'):
            frontier.parse_candidates('llm-graph-h2+bm99+top')


class Rebuild(unittest.TestCase):
    def test_lifecycle_accepts_pathfinders_only_when_known(self):
        self.assertEqual(lifecycle.parse_lifecycle_candidates(NAME), [NAME])
        with self.assertRaisesRegex(lifecycle.LifecycleError, 'unknown candidate'):
            lifecycle.parse_lifecycle_candidates('graph-h2+bm99+top')

    def test_failed_incremental_state_is_a_mismatch(self):
        check = lifecycle.RebuildCheck(NAME, [], 'unused')
        check(None, 'after-update', {}, True)
        self.assertFalse(check.match)


if __name__ == '__main__':
    unittest.main()
