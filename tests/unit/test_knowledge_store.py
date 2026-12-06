"""Incremental store maintenance (AC13/AC14): cache, UPDATE counts, errors."""

import json
import os
import tempfile
import unittest

from ivik.knowledge import KnowledgeError
from ivik.knowledge.store import acquire, search

A0 = "# A\nYear: 0\nMira Holt lives in Port Avel.\n"
B1 = "# B\nYear: 1\nRen Vale lives in Osk.\n"
A1 = "# A\nYear: 0\nMira Holt lives in Port Pell.\n"
C2 = "# C\nYear: 2\nAda Rook works as a baker.\n"


class IncrementalAcquireTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.corpus = os.path.join(self.root, "corpus")
        self.store = os.path.join(self.root, "store")
        os.makedirs(self.corpus)
        os.makedirs(self.store)
        self._write("a.md", A0)
        self._write("b.md", B1)

    def _write(self, name, text):
        with open(os.path.join(self.corpus, name), "w", encoding="utf-8") as h:
            h.write(text)

    def _remove(self, name):
        os.remove(os.path.join(self.corpus, name))

    def _read(self, path):
        with open(path, encoding="utf-8") as h:
            return h.read()

    def test_update_counts_and_byte_identical_result(self):
        _, info = acquire(self.corpus, self.store)
        self.assertEqual(info["update"],
                         {"added": 2, "changed": 0, "removed": 0,
                          "unchanged": 0})
        # edit a.md, add c.md, delete b.md
        self._write("a.md", A1)
        self._write("c.md", C2)
        self._remove("b.md")
        _, info = acquire(self.corpus, self.store)
        self.assertEqual(info["update"],
                         {"added": 1, "changed": 1, "removed": 1,
                          "unchanged": 0})
        with open(os.path.join(self.store, "knowledge.json"),
                  encoding="utf-8") as h:
            updated = h.read()
        fresh = os.path.join(self.root, "fresh")
        acquire(self.corpus, fresh)
        self.assertEqual(updated, self._read(
            os.path.join(fresh, "knowledge.json")))
        # deleted document's facts are gone
        with self.assertRaises(KnowledgeError):
            search(self.store, "Ren Vale")
        # second unchanged run
        _, info = acquire(self.corpus, self.store)
        self.assertEqual(info["update"],
                         {"added": 0, "changed": 0, "removed": 0,
                          "unchanged": 2})

    def test_cache_is_per_document_keyed_by_sha256(self):
        acquire(self.corpus, self.store)
        cache = os.path.join(self.store, "cache")
        self.assertTrue(os.path.isdir(cache))
        names = sorted(os.listdir(cache))
        self.assertEqual(len(names), 2)
        for name in names:
            self.assertRegex(name, r"^[0-9a-f]{64}\.json$")
            entry = json.loads(self._read(os.path.join(cache, name)))
            self.assertEqual(entry["extractor"], "deterministic")
            self.assertIn("claims", entry)
        # after deleting a document its cache entry is pruned
        self._remove("b.md")
        acquire(self.corpus, self.store)
        import hashlib
        sha = hashlib.sha256(A0.encode("utf-8")).hexdigest()
        self.assertEqual(os.listdir(cache), [sha + ".json"])
        self._write("c.md", C2)
        acquire(self.corpus, self.store)
        self.assertEqual(len(os.listdir(cache)), 2)

    def test_foreign_extractor_store_is_refused(self):
        acquire(self.corpus, self.store)
        with self.assertRaises(KnowledgeError) as ctx:
            acquire(self.corpus, self.store, extractor="deterministic-noid")
        self.assertEqual(str(ctx.exception),
                         "store was built by extractor deterministic")

    def test_non_empty_directory_without_store_is_refused(self):
        directory = os.path.join(self.root, "other")
        os.makedirs(directory)
        with open(os.path.join(directory, "readme.txt"), "w") as h:
            h.write("not a store\n")
        with self.assertRaises(KnowledgeError) as ctx:
            acquire(self.corpus, directory)
        self.assertEqual(
            str(ctx.exception),
            "output directory is not a knowledge store: %s" % directory)
        self.assertEqual(os.listdir(directory), ["readme.txt"])


if __name__ == "__main__":
    unittest.main()
