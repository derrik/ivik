"""Experiment 005 pre-freeze audit of the explorer retrievers.

Covers the defects found and fixed before 005A was frozen (relation
reactivation, future-dated provenance, alias collisions, nested names) and
pins documented behaviour the experiment measures rather than changes
(hop-ordered output exhausting a small evidence budget).
"""

import tempfile
import unittest
from pathlib import Path

from ivik.candidates import CANDIDATES
from ivik.candidates.lexicon import build_lexicon


def document(heading, year, lines):
    return "# %s\nYear: %d\n\n%s\n" % (heading, year, "\n".join(lines))


BASE = {
    "chr.md": ("Ann Lee", 0, ["Ann Lee is a pilot.",
                              "Ann Lee lives in Port Zed on the planet Kor.",
                              "Ann Lee is a member of the Red Guild."]),
    "bo.md": ("Bo Ray", 0, ["Bo Ray is a miner.",
                            "Bo Ray lives in Bay on the planet Kor.",
                            "Bo Ray is a member of the Red Guild."]),
    "pz.md": ("Port Zed", 0, ["Port Zed is located on Kor.",
                              "Port Zed is controlled by the Red Guild.",
                              "Residents of Port Zed: Ann Lee."]),
    "bay.md": ("Bay", 0, ["Bay is located on Kor.",
                          "Bay is controlled by the Red Guild.",
                          "Residents of Bay: Bo Ray."]),
    "kor.md": ("Kor", 0, ["The planet Kor orbits within the Vex system."]),
    "vex.md": ("Vex system", 0, ["The planets of the Vex system are Kor."]),
    "red.md": ("Red Guild", 0, ["The Red Guild is a faction.",
                                "The Red Guild is led by Ann Lee.",
                                "Settlements controlled by the Red Guild: "
                                "Port Zed and Bay."]),
    "blue.md": ("Blue Guild", 0, ["The Blue Guild is a faction."]),
}

# A -> B -> A for residence, control and leadership.
REACTIVATION = {
    "e1.md": ("Relocation of Ann Lee", 3,
              ["In year 3, Ann Lee moved from Port Zed to Bay.",
               "From year 3, Ann Lee lives in Bay on the planet Kor.",
               "Ann Lee no longer lives in Port Zed."]),
    "e2.md": ("Relocation of Ann Lee back", 6,
              ["In year 6, Ann Lee moved from Bay to Port Zed.",
               "From year 6, Ann Lee lives in Port Zed on the planet Kor.",
               "Ann Lee no longer lives in Bay."]),
    "e3.md": ("Change of control over Bay", 2,
              ["From year 2, Bay is controlled by the Blue Guild.",
               "The Red Guild no longer controls Bay."]),
    "e4.md": ("Change of control over Bay again", 5,
              ["From year 5, Bay is controlled by the Red Guild.",
               "The Blue Guild no longer controls Bay."]),
    "e5.md": ("Leadership change in the Red Guild", 4,
              ["From year 4, the Red Guild is led by Bo Ray.",
               "Ann Lee is no longer the leader of the Red Guild."]),
    "e6.md": ("Leadership change in the Red Guild again", 7,
              ["From year 7, the Red Guild is led by Ann Lee.",
               "Bo Ray is no longer the leader of the Red Guild."]),
}


class _Corpus(unittest.TestCase):
    docs = BASE

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, spec in self.docs.items():
            (self.root / name).write_text(document(*spec), encoding="utf-8")

    def candidate(self, name):
        candidate = CANDIDATES[name]()
        self.addCleanup(candidate.close)
        candidate.ingest(str(self.root), {})
        return candidate

    def current(self, as_of, subject, predicate, candidate=None):
        candidate = candidate or self.candidate("graph-h1")
        _lexicon, graph = candidate._build(as_of)
        return sorted(edge[2] for edge in graph.current
                      if edge[0] == subject and edge[1] == predicate)


class ReactivationTest(_Corpus):
    docs = dict(BASE, **REACTIVATION)

    def test_residence_returns_to_earlier_settlement(self):
        self.assertEqual(self.current(0, "Ann Lee", "lives_in"), ["Port Zed"])
        self.assertEqual(self.current(3, "Ann Lee", "lives_in"), ["Bay"])
        self.assertEqual(self.current(5, "Ann Lee", "lives_in"), ["Bay"])
        self.assertEqual(self.current(6, "Ann Lee", "lives_in"), ["Port Zed"])

    def test_control_returns_to_earlier_faction(self):
        self.assertEqual(self.current(1, "Bay", "controlled_by"), ["Red Guild"])
        self.assertEqual(self.current(2, "Bay", "controlled_by"), ["Blue Guild"])
        self.assertEqual(self.current(5, "Bay", "controlled_by"), ["Red Guild"])

    def test_leadership_returns_to_earlier_leader(self):
        self.assertEqual(self.current(3, "Red Guild", "led_by"), ["Ann Lee"])
        self.assertEqual(self.current(4, "Red Guild", "led_by"), ["Bo Ray"])
        self.assertEqual(self.current(7, "Red Guild", "led_by"), ["Ann Lee"])

    def test_reactivated_edge_is_traversed_with_its_provenance(self):
        hits = self.candidate("graph-h1").search(
            "Where does Ann Lee live?", 6, depth=50)
        texts = [hit[3] for hit in hits]
        self.assertIn("From year 6, Ann Lee lives in Port Zed on the planet Kor.",
                      texts)
        self.assertNotIn("From year 3, Ann Lee lives in Bay on the planet Kor.",
                         texts)

    def test_incremental_reactivation_and_its_removal(self):
        base = {name: spec for name, spec in self.docs.items()
                if name != "e2.md"}
        for name in self.docs:
            (self.root / name).unlink()
        for name, spec in base.items():
            (self.root / name).write_text(document(*spec), encoding="utf-8")
        candidate = self.candidate("graph-h1")
        self.assertEqual(self.current(6, "Ann Lee", "lives_in", candidate), ["Bay"])
        candidate.add_document("e2.md", document(*REACTIVATION["e2.md"]))
        self.assertEqual(self.current(6, "Ann Lee", "lives_in", candidate),
                         ["Port Zed"])
        candidate.remove_document("e2.md")
        self.assertEqual(self.current(6, "Ann Lee", "lives_in", candidate), ["Bay"])


class FutureDatedEvidenceTest(_Corpus):
    docs = dict(BASE, **{"chr.md": ("Ann Lee", 0, [
        "Ann Lee is a pilot.",
        "Ann Lee lives in Port Zed on the planet Kor.",
        "From year 9, Ann Lee lives in Bay on the planet Kor."]),
        "late.md": ("Late record", 8, ["Bay is controlled by the Blue Guild."])})

    def test_future_statement_is_not_current_and_not_provenance(self):
        self.assertEqual(self.current(3, "Ann Lee", "lives_in"), ["Port Zed"])
        self.assertEqual(self.current(9, "Ann Lee", "lives_in"), ["Bay"])
        # (Bay, located_on, Kor) is also asserted by the year-9 line; at
        # as_of 3 that line must not be returned as the edge's provenance.
        # (hybrid hop-0 entry lines are plain dense-hash line retrieval over
        # permitted documents, like every line retriever, so only traversal
        # hops are checked.)
        for name in ("graph-h2", "graph-h4", "hybrid-graph-hash-h4"):
            hits = self.candidate(name).search("Bay", 3, depth=500)
            traversed = [hit[3] for hit in hits if hit[4] >= 1.0]
            self.assertIn("Bay is located on Kor.", [hit[3] for hit in hits],
                          name)
            self.assertNotIn(
                "From year 9, Ann Lee lives in Bay on the planet Kor.",
                traversed, name)

    def test_future_document_is_invisible_to_every_explorer(self):
        for name in ("gated-hash", "explore-hash-h4", "adjacency-h4",
                     "graph-h4", "hybrid-graph-hash-h4"):
            texts = [hit[3] for hit in self.candidate(name).search(
                "Which faction controls Bay?", 7, depth=500)]
            self.assertNotIn("Bay is controlled by the Blue Guild.", texts,
                             name)
        self.assertEqual(self.current(7, "Bay", "controlled_by"), ["Red Guild"])
        # A later statement supersedes the year-0 one without an ending.
        self.assertEqual(self.current(8, "Bay", "controlled_by"), ["Blue Guild"])


class AliasCollisionTest(_Corpus):
    docs = dict(BASE, **{
        "chr.md": ("Ann Lee", 0, ["Ann Lee is a pilot.",
                                  "Ann Lee lives in Port Zed on the planet Kor.",
                                  "Ann Lee is also known as Red.",
                                  "Ann Lee is also known as Annie."]),
        "bo.md": ("Bo Ray", 0, ["Bo Ray is a miner.",
                                "Bo Ray lives in Bay on the planet Kor.",
                                "Bo Ray is also known as Red.",
                                "Bo Ray is also known as Kor."]),
        "pzn.md": ("Port Zed North", 0, ["Port Zed North is located on Kor."]),
    })

    def lexicon(self, as_of=0):
        return self.candidate("graph-h1")._build(as_of)[0]

    def test_alias_claimed_twice_resolves_to_nothing(self):
        lexicon = self.lexicon()
        self.assertIn("Red", lexicon.ambiguous)
        self.assertNotIn("Red", lexicon.aliases)
        self.assertEqual(lexicon.mentions("Where does Red live?"), [])
        self.assertEqual(self.candidate("graph-h1").search(
            "Where does Red live?", 0, depth=50), [])
        self.assertEqual(self.candidate("adjacency-h1").search(
            "Where does Red live?", 0, depth=50), [])

    def test_unambiguous_alias_still_resolves(self):
        texts = [hit[3] for hit in self.candidate("graph-h1").search(
            "Where does Annie live?", 0, depth=50)]
        self.assertIn("Ann Lee lives in Port Zed on the planet Kor.", texts)
        self.assertNotIn("Bo Ray lives in Bay on the planet Kor.", texts)

    def test_alias_equal_to_another_entity_name_is_ignored(self):
        lexicon = self.lexicon()
        self.assertIn("Kor", lexicon.ambiguous)
        self.assertEqual(lexicon.mentions("Kor is arid."), ["Kor"])

    def test_nested_name_is_not_also_mentioned(self):
        lexicon = self.lexicon()
        self.assertEqual(lexicon.mentions("Port Zed North is cold."),
                         ["Port Zed North"])
        self.assertEqual(lexicon.mentions("Port Zed and Port Zed North."),
                         ["Port Zed North", "Port Zed"])

    def test_resolution_is_independent_of_document_order(self):
        docs = {name: (spec[1], document(*spec).split("\n"))
                for name, spec in self.docs.items()}
        renamed = {("z-" + name if name == "bo.md" else name): doc
                   for name, doc in docs.items()}
        for lexicon in (build_lexicon(docs), build_lexicon(renamed)):
            self.assertEqual(sorted(lexicon.ambiguous), ["Kor", "Red"])
            self.assertEqual(lexicon.aliases, {"Annie": "Ann Lee"})


class EvidenceBudgetTest(_Corpus):
    """Hop-ordered output: hop-1 lines fill a small budget first (measured,
    not changed, by Experiment 005A)."""

    QUESTION = "In which star system is the settlement where Ann Lee lives?"

    def test_hop_one_lines_precede_hop_two_lines(self):
        # graph needs three hops here (person -> settlement -> planet ->
        # system); V3 settlement descriptions name the system at hop two.
        for name in ("adjacency-h2", "graph-h3"):
            hits = self.candidate(name).search(self.QUESTION, 0, depth=500)
            hops = [hit[4] for hit in hits]
            self.assertEqual(hops, sorted(hops), name)
            first_hop = hops.count(1.0)
            small = self.candidate(name).search(self.QUESTION, 0,
                                                depth=first_hop)
            self.assertTrue(all(hit[4] == 1.0 for hit in small), name)
            texts = [hit[3] for hit in hits]
            self.assertIn("The planet Kor orbits within the Vex system.", texts,
                          name)

    def test_deeper_variants_share_the_shallow_prefix(self):
        h2 = self.candidate("graph-h2").search(self.QUESTION, 0, depth=500)
        h4 = self.candidate("graph-h4").search(self.QUESTION, 0, depth=500)
        self.assertEqual(h4[:len(h2)], h2)

    def test_repeated_searches_are_identical(self):
        for name in ("adjacency-h3", "graph-h3", "explore-hash-h3",
                     "hybrid-graph-hash-h3", "gated-hash"):
            candidate = self.candidate(name)
            first = candidate.search(self.QUESTION, 0, depth=500)
            self.assertEqual(candidate.search(self.QUESTION, 0, depth=500),
                             first, name)
            self.assertEqual(self.candidate(name).search(
                self.QUESTION, 0, depth=500), first, name)


class MultipleSourceDeletionTest(_Corpus):
    def test_edge_survives_deleting_one_of_two_sources(self):
        candidate = self.candidate("graph-h1")
        # (Bay, located_on, Kor) is stated by bay.md and by bo.md; deleting
        # bo.md (not a document of Bay or Kor) leaves the bay.md source.
        _lexicon, graph = candidate._build(0)
        self.assertEqual(sorted(graph.sources[("Bay", "located_on", "Kor")]),
                         [("bay.md", 4), ("bo.md", 5)])
        candidate.remove_document("bo.md")
        self.assertEqual(self.current(0, "Bay", "located_on", candidate), ["Kor"])
        _lexicon, graph = candidate._build(0)
        self.assertEqual(sorted(graph.sources[("Bay", "located_on", "Kor")]),
                         [("bay.md", 4)])
        # Unrelated knowledge is untouched.
        self.assertEqual(self.current(0, "Ann Lee", "lives_in", candidate),
                         ["Port Zed"])

    def test_deleting_an_entitys_own_document_drops_its_relations(self):
        # Characterises the heading-derived lexicon (measured in 005B): the
        # residents list still says Ann Lee lives in Port Zed, but without
        # Ann Lee's own document the name is no longer an entity.
        candidate = self.candidate("graph-h1")
        candidate.remove_document("chr.md")
        self.assertEqual(self.current(0, "Ann Lee", "lives_in", candidate), [])


if __name__ == "__main__":
    unittest.main()
