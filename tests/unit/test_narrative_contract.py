import unittest

from ivik.narrative.contract import Access


def ev(claim, doc, modality="asserted", group=1, eff=0, polarity="positive"):
    return {"claim_id": claim, "document": doc, "line": 4, "start": 0, "end": 1,
            "text": "x", "polarity": polarity, "modality": modality, "source": None,
            "effective_from": eff, "effective_to": None, "published": 0,
            "support_group": group, "family": "dev-plain"}


def claim(cid, subject, predicate, obj, truth=True):
    return {"claim_id": cid, "subject": subject, "predicate": predicate,
            "object": obj, "valid_from": 0, "valid_to": None, "truth": truth,
            "documented": True}


ENTITIES = [{"id": i, "type": t, "name": n, "aliases": []} for i, t, n in (
    ("chr-1", "character", "Ana Vo"), ("set-1", "settlement", "Port Kel"),
    ("set-2", "settlement", "Dun Ro"))]
YEARS = {"a.md": 0, "b.md": 5, "c.md": 9}


class AccessContractTests(unittest.TestCase):
    def access(self, claims, evidence):
        return Access(ENTITIES, claims, evidence, YEARS)

    def test_later_effective_value_wins_only_once_visible(self):
        acc = self.access([claim("c1", "chr-1", "lives_in", "set-1"),
                           claim("c2", "chr-1", "lives_in", "set-2")],
                          [ev("c1", "a.md"), ev("c2", "c.md", eff=7)])
        self.assertEqual(acc.resolve("chr-1", "lives_in", 5).value, "set-1")
        self.assertEqual(acc.resolve("chr-1", "lives_in", 9).value, "set-2")
        self.assertEqual(acc.resolve("chr-1", "lives_in", 9).claims, ["c2"])

    def test_hedged_alone_is_unknown_and_incomplete_group_does_not_count(self):
        acc = self.access([claim("c1", "chr-1", "born_in", "set-1")],
                          [ev("c1", "a.md", "hedged"), ev("c1", "a.md", group=2),
                           ev("c1", "c.md", group=2)])
        self.assertEqual(acc.resolve("chr-1", "born_in", 5).status, "unknown")
        self.assertEqual(acc.resolve("chr-1", "born_in", 9).status, "supported")

    def test_equal_dates_with_different_values_are_contradictory(self):
        acc = self.access([claim("c1", "chr-1", "born_in", "set-1"),
                           claim("c2", "chr-1", "born_in", "set-2", truth=False)],
                          [ev("c1", "a.md"), ev("c2", "b.md")])
        self.assertEqual(acc.resolve("chr-1", "born_in", 0).value, "set-1")
        self.assertEqual(acc.resolve("chr-1", "born_in", 5).status, "contradictory")

    def test_denied_claim_is_refuted(self):
        acc = self.access([claim("c1", "chr-1", "born_in", "set-1")],
                          [ev("c1", "a.md"), ev("c1", "b.md", "denied", 2,
                                                polarity="negative")])
        self.assertEqual(acc.resolve("chr-1", "born_in", 0).status, "supported")
        self.assertEqual(acc.resolve("chr-1", "born_in", 5).status, "unknown")


if __name__ == "__main__":
    unittest.main()
