"""The eight application arms over one seeded world corpus.

Each arm ingests the world's documents and delivers evidence for a question:
``none`` delivers nothing; ``bm25``, ``dense-hash``, ``hybrid`` (reciprocal
rank fusion of bm25 and dense-hash, k=60), ``iterative`` (up to three bm25
rounds expanding the query with terms of already selected lines) and ``pack``
(whole documents in bm25 rank order) deliver at most 256 whitespace words;
``full-context`` delivers all lines in document order truncated at 4096
words; ``gold-evidence`` delivers exactly the gold lines.  The lexical and
dense machinery is the one reused from ``ivik.candidates`` and the base arm
classes from the 006.2 ``ivik.workloads`` suite (imported, never modified).
"""

from ivik.candidates.bm25 import SqliteBm25Candidate
from ivik.candidates.hybrid import HybridHashCandidate
from ivik.workloads.arms import (FULL_CONTEXT_BUDGET, RETRIEVAL_BUDGET, Arm,
                                 Bm25Arm, DenseHashArm, FullContextArm,
                                 GoldEvidenceArm, within_budget, words)

ALL = 10 ** 9          #: search depth: rank everything, then apply the budget
ROUNDS = 3             #: iterative arm: bm25 rounds
ROUND_DEPTH = 100      #: hits each iterative round considers


def _hit_lines(hits, budget=RETRIEVAL_BUDGET):
    return within_budget([hit[:4] for hit in hits], budget)


class HybridArm(Arm):
    """Reciprocal rank fusion of sqlite-bm25 and dense-hash."""

    def __init__(self, corpus_dir, work_dir):
        super().__init__(corpus_dir, work_dir)
        self.retriever = HybridHashCandidate()
        self.retriever.ingest(corpus_dir, {"work_dir": work_dir})

    def deliver(self, question, as_of, gold=None):
        return _hit_lines(self.retriever.search(question, as_of, depth=ALL))

    def close(self):
        self.retriever.close()


class _Bm25Backed(Arm):
    """Arm whose ranking comes from a sqlite-bm25 index."""

    def __init__(self, corpus_dir, work_dir):
        super().__init__(corpus_dir, work_dir)
        self.retriever = SqliteBm25Candidate()
        self.retriever.ingest(corpus_dir, {"work_dir": work_dir})

    def close(self):
        self.retriever.close()


class IterativeArm(_Bm25Backed):
    """Up to three bm25 rounds, each expanding the query with the terms of
    the lines selected so far."""

    def deliver(self, question, as_of, gold=None):
        chosen, used, seen = [], 0, set()
        query = question
        for _ in range(ROUNDS):
            added = False
            for year, doc, number, text, _score in self.retriever.search(
                    query, as_of, depth=ROUND_DEPTH):
                key = (doc, number)
                if key in seen:
                    continue
                count = words(text)
                if used + count > RETRIEVAL_BUDGET:
                    break
                seen.add(key)
                used += count
                added = True
                chosen.append((year, doc, number, text))
            if not added:
                break
            query = " ".join([question] + [line[3] for line in chosen])
        return chosen


class PackArm(_Bm25Backed):
    """The whole document of the best bm25 hit, in line order."""

    def deliver(self, question, as_of, gold=None):
        hits = self.retriever.search(question, as_of, depth=1)
        if not hits:
            return []
        document = hits[0][1]
        lines = [self.lines[key] for key in
                 sorted(key for key in self.lines if key[0] == document)]
        return within_budget(lines, RETRIEVAL_BUDGET)


ARM_CLASSES = {"none": Arm, "bm25": Bm25Arm, "dense-hash": DenseHashArm,
               "hybrid": HybridArm, "iterative": IterativeArm, "pack": PackArm,
               "full-context": FullContextArm, "gold-evidence": GoldEvidenceArm}
