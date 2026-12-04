"""Unit tests for the Experiment 005 explorer candidates (T1)."""

import os
import shutil
import tempfile
import unittest

from ivik.candidates import lexicon
from ivik.candidates.explore import (AdjacencyH1Candidate, AdjacencyH2Candidate,
                                     AdjacencyH4Candidate, ExploreHashH2Candidate,
                                     GatedHashCandidate)
from ivik.retrieval import registry

AC2_DOCS = {
    "a.md": "# Alpha\nYear: 0\n\nAlpha lives in Beta.\nAlpha is tall.\n",
    "b.md": "# Beta\nYear: 0\n\nBeta is controlled by the Gamma.\nBeta is cold.\n",
    "c.md": "# Gamma\nYear: 0\n\nGamma is a faction.\nGamma is allied with Delta.\n",
    "d.md": "# Delta\nYear: 0\n\nDelta is old.\n",
}


def make_candidate(cls, docs):
    temp = tempfile.mkdtemp(prefix="ivik-explore-test-")
    corpus = os.path.join(temp, "corpus")
    os.makedirs(corpus)
    for name, text in docs.items():
        with open(os.path.join(corpus, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    candidate = cls()
    candidate.ingest(corpus, {"work_dir": os.path.join(temp, "work")})
    candidate._test_temp = temp
    return candidate


class TestRegistry(unittest.TestCase):
    def test_seventeen_explorers_in_order(self):
        self.assertEqual(len(registry.EXPLORERS), 17)
        self.assertEqual(registry.EXPLORER_NAMES[0], "gated-hash")
        self.assertEqual(registry.EXPLORER_NAMES[1], "explore-hash-h1")
        self.assertEqual(registry.EXPLORER_NAMES[5], "adjacency-h1")
        self.assertEqual(registry.EXPLORER_NAMES[9], "graph-h1")
        self.assertEqual(registry.EXPLORER_NAMES[16], "hybrid-graph-hash-h4")
        self.assertEqual(len(registry.RETRIEVERS), 10)
        self.assertNotIn("gated-hash", registry.RETRIEVER_NAMES)

    def test_is_retriever_accepts_explorers_and_availability_is_none(self):
        for spec in registry.EXPLORERS:
            self.assertTrue(registry.is_retriever(spec.name))
            self.assertIsNone(registry.unavailable_reason(spec.name, {}))
        self.assertFalse(registry.is_retriever("nope-h9"))


class TestLexicon(unittest.TestCase):
    def setUp(self):
        docs = {"sys.md": (0, "# Vex system\nYear: 0\n\nKor is dry.\n".split("\n")),
                "p.md": (1, "# Port Zed\nYear: 1\n\nAnn Lee is also known as Annie.\n".split("\n"))}
        self.lex = lexicon.build_lexicon(docs)

    def test_heading_names_and_system_stripping(self):
        self.assertIn("Vex", self.lex.names)
        self.assertNotIn("Vex system", self.lex.names)
        self.assertIn("Port Zed", self.lex.names)

    def test_alias_resolution(self):
        self.assertEqual(self.lex.aliases.get("Annie"), "Ann Lee")

    def test_mentions_boundaries_are_case_sensitive(self):
        self.assertEqual(self.lex.mentions("Annie arrived at Port Zed"),
                         ["Port Zed", "Ann Lee"])
        self.assertEqual(self.lex.mentions("port zed"), [])
        self.assertEqual(self.lex.mentions("Portzedian"), [])

    def test_frontier_rule_ordering_and_limit(self):
        visited = set()
        names = ("Beta", "Gamma", "Delta", "Eps", "Zeta", "Eta", "Theta",
                 "Iota", "Kappa")
        made = lexicon.frontier_rule(["Beta line", "Beta Gamma", "Gamma Delta"],
                                     lambda t: [n for n in names if n in t],
                                     visited)
        self.assertEqual(made[:2], ["Beta", "Gamma"])
        self.assertTrue(visited.issuperset(made))
        self.assertLessEqual(len(made), lexicon.BRANCHING_LIMIT)


class ExplorerCase(unittest.TestCase):
    def tearDown(self):
        shutil.rmtree(getattr(self, "temp", ""), ignore_errors=True)

    def ingest(self, cls, docs=None):
        candidate = make_candidate(cls, docs or AC2_DOCS)
        self.temp = candidate._test_temp
        return candidate


class TestAdjacency(ExplorerCase):
    QUERY = "Where does Alpha live?"

    def expect(self, hits, hops, steps, entities, depth=20):
        found = self.candidate.search(self.QUERY, 0, depth=depth)
        trailer = self.candidate.last_trailer()
        return found, trailer

    def test_h1(self):
        self.candidate = self.ingest(AdjacencyH1Candidate)
        found, trailer = self.expect(None, 1, 1, 1)
        self.assertEqual([(h[1], h[2], h[4]) for h in found],
                         [("a.md", 4, 1.0), ("a.md", 5, 1.0)])
        self.assertEqual(trailer, {"kind": "explore", "hops": 1, "steps": 1,
                                   "entities": 1})

    def test_h4_full_traversal_and_depth(self):
        self.candidate = self.ingest(AdjacencyH4Candidate)
        found, trailer = self.expect(None, 4, 4, 4)
        self.assertEqual([h[4] for h in found], [1.0] * 2 + [2.0] * 2 + [3.0] * 2 + [4.0])
        self.assertEqual(found[-1][3], "Delta is old.")
        self.assertEqual(trailer["hops"], 4)
        self.assertEqual(trailer["entities"], 4)
        self.assertEqual(len(self.candidate.search(self.QUERY, 0, depth=3)), 3)

    def test_empty_query_entities(self):
        self.candidate = self.ingest(AdjacencyH2Candidate)
        self.assertEqual(self.candidate.search("Where does Omega live?", 0, depth=20), [])
        self.assertEqual(self.candidate.last_trailer(),
                         {"kind": "explore", "hops": 0, "steps": 0, "entities": 0})

    def test_as_of_filters_documents(self):
        docs = dict(AC2_DOCS, **{"e.md": "# Move\nYear: 5\n\nAlpha lives in Delta.\n"})
        self.candidate = self.ingest(AdjacencyH1Candidate, docs)
        self.assertEqual(len(self.candidate.search(self.QUERY, 0, depth=20)), 2)
        found = self.candidate.search(self.QUERY, 5, depth=20)
        self.assertIn("Alpha lives in Delta.", [h[3] for h in found])

    def test_incremental_add_and_remove(self):
        self.candidate = self.ingest(AdjacencyH1Candidate)
        self.candidate.add_document("e.md", "# Move\nYear: 5\n\nAlpha lives in Delta.\n")
        found = self.candidate.search(self.QUERY, 5, depth=20)
        self.assertIn("Alpha lives in Delta.", [h[3] for h in found])
        self.candidate.remove_document("e.md")
        self.assertNotIn("Alpha lives in Delta.",
                         [h[3] for h in self.candidate.search(self.QUERY, 5, depth=20)])


class TestExploreHash(ExplorerCase):
    def test_h2_budgets_and_trailer(self):
        self.candidate = self.ingest(ExploreHashH2Candidate)
        found = self.candidate.search("Alpha", 0, depth=50)
        trailer = self.candidate.last_trailer()
        keys = [(h[1], h[2]) for h in found]
        self.assertEqual(len(keys), len(set(keys)))
        scores = [h[4] for h in found]
        self.assertEqual(scores, sorted(scores))
        self.assertTrue(set(scores) <= {0.0, 1.0, 2.0})
        self.assertLessEqual(scores.count(0.0), 4)
        self.assertIn("Gamma is a faction.", [h[3] for h in found])
        self.assertEqual(trailer["kind"], "explore")
        self.assertLessEqual(trailer["steps"], 16)
        self.assertGreaterEqual(trailer["steps"], 1)
        self.assertLessEqual(trailer["hops"], 2)


class TestGatedHash(ExplorerCase):
    DOCS = dict(AC2_DOCS, **{"b.md": "# Beta\nYear: 0\n\nBeta is controlled by the Gamma.\n"
                                     "Beta is cold.\nThe climate of Beta is cold.\n"})

    def test_supported(self):
        self.candidate = self.ingest(GatedHashCandidate, self.DOCS)
        found = self.candidate.search("What is the climate of Beta?", 0)
        trailer = self.candidate.last_trailer()
        self.assertEqual([h[3] for h in found], ["The climate of Beta is cold."])
        self.assertEqual(trailer, {"kind": "gate", "query_entities": 1,
                                   "passed": 1, "verdict": "supported"})

    def test_absent(self):
        self.candidate = self.ingest(GatedHashCandidate, self.DOCS)
        self.assertEqual(self.candidate.search(
            "What is the registration code of Beta?", 0), [])
        self.assertEqual(self.candidate.last_trailer(),
                         {"kind": "gate", "query_entities": 1, "passed": 0,
                          "verdict": "absent"})

    def test_no_entity(self):
        self.candidate = self.ingest(GatedHashCandidate, self.DOCS)
        self.assertEqual(self.candidate.search("What is the climate of Omega?", 0), [])
        self.assertEqual(self.candidate.last_trailer(),
                         {"kind": "gate", "query_entities": 0, "passed": 0,
                          "verdict": "no-entity"})


if __name__ == "__main__":
    unittest.main()
