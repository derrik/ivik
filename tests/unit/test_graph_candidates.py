"""Graph explorers over the example corpus G of the specification."""

import tempfile
import unittest
from pathlib import Path

from ivik.candidates import CANDIDATES

CORPUS = {
    "chr.md": ("Ann Lee", 0, ["Ann Lee is a pilot.",
                              "Ann Lee lives in Port Zed on the planet Kor.",
                              "Ann Lee is a member of the Red Guild."]),
    "set.md": ("Port Zed", 0, ["Port Zed is located on Kor.",
                               "Port Zed is controlled by the Red Guild.",
                               "Residents of Port Zed: Ann Lee and Bo Ray."]),
    "pla.md": ("Kor", 0, ["The climate of Kor is arid.",
                          "The planet Kor orbits within the Vex system."]),
    "sys.md": ("Vex system", 0, ["The planets of the Vex system are Kor."]),
    "fr.md": ("Red Guild", 0, ["The Red Guild is a faction.",
                               "Settlements controlled by the Red Guild: "
                               "Port Zed."]),
    "fb.md": ("Blue Guild", 0, ["The Blue Guild is a faction."]),
    "evt.md": ("Change of control over Port Zed", 3,
               ["From year 3, Port Zed is controlled by the Blue Guild.",
                "The Red Guild no longer controls Port Zed."]),
}


def document(heading, year, lines):
    return "# %s\nYear: %d\n\n%s\n" % (heading, year, "\n".join(lines))


class GraphCandidateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, spec in CORPUS.items():
            (self.root / name).write_text(document(*spec), encoding="utf-8")

    def candidate(self, name):
        candidate = CANDIDATES[name]()
        self.addCleanup(candidate.close)
        candidate.ingest(str(self.root), {})
        return candidate

    def summary(self, candidate, as_of):
        candidate.search("Ann Lee", as_of)
        graph = candidate.last_trailer()["graph"]
        return tuple(graph[key] for key in
                     ("entities", "edges", "current", "conflicts"))

    def test_summary_follows_as_of(self):
        candidate = self.candidate("graph-h1")
        self.assertEqual(self.summary(candidate, 0), (6, 5, 5, 0))
        self.assertEqual(self.summary(candidate, 3), (7, 6, 5, 0))

    def test_superseded_control_is_not_traversed(self):
        candidate = self.candidate("graph-h2")
        query = "Which faction controls the settlement where Ann Lee lives?"
        texts = [hit[3] for hit in candidate.search(query, 3, depth=50)]
        self.assertIn(CORPUS["evt.md"][2][0], texts)
        self.assertNotIn(CORPUS["set.md"][2][1], texts)

    def test_incremental_add_and_remove(self):
        candidate = self.candidate("graph-h1")
        candidate.add_document("rumor.md", document(
            "Rumor", 0, ["Port Zed is controlled by the Blue Guild."]))
        self.assertEqual(self.summary(candidate, 0), (7, 6, 6, 1))
        candidate.remove_document("rumor.md")
        self.assertEqual(self.summary(candidate, 0), (6, 5, 5, 0))

    def test_hybrid_enters_through_dense_lines(self):
        self.assertEqual(self.candidate("graph-h1").search("pilot", 0), [])
        hits = self.candidate("hybrid-graph-hash-h1").search("pilot", 0)
        self.assertEqual((hits[0][3], hits[0][4]), (CORPUS["chr.md"][2][0], 0.0))


if __name__ == "__main__":
    unittest.main()
