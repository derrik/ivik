import random

import pytest

from r8 import corpus as corpus_mod
from r8.common import Locked, questions
from r8.evaluate import found_within, rank, shown
from r8.lexical import AlphaBm25


def test_test_split_is_locked():
    with pytest.raises(Locked):
        questions("funes-memory", "test")


def test_alpha_index_matches_alpha_bm25():
    """AlphaBm25 ranks exactly as ivik_alpha.retrieval.bm25 on a corpus sample."""
    import sys
    from r8.common import HERE
    sys.path.insert(0, str(HERE.parent.parent))
    from ivik_alpha.retrieval import bm25
    sys.path.pop(0)
    full = corpus_mod.load("sharegpt-en")
    rows = [i for i, t in enumerate(full.text) if t][:600]
    sub = corpus_mod.Corpus("sample", [full.sid[i] for i in rows], [full.pos[i] for i in rows],
                            [full.role[i] for i in rows], [full.text[i] for i in rows],
                            [0] * len(rows), [0] * len(rows), {})
    idx = AlphaBm25(sub)
    rnd = random.Random(1)
    for _ in range(10):
        q = " ".join(rnd.choice(sub.text).split()[:12])
        ref = bm25(q, sub.text)
        best = sorted(((s, i) for i, s in enumerate(ref) if s > 0), key=lambda x: (-x[0], x[1]))[:8]
        assert idx.search(q, 8) == [i for _, i in best]
        got = idx.scores(q)
        for s, i in best:
            assert got[i] == pytest.approx(s, rel=1e-9)


def test_reply_dedupes_and_budget():
    c = corpus_mod.Corpus("t", ["a", "a", "a"], [0, 1, 2], ["user", "assistant", "user"],
                          ["x" * 100, "y" * 300, "z" * 50], [0, 0, 2], [2, 2, 3], {})
    hits = [[1, 0], [0, 2]]
    assert shown(c, hits) == [(0, 1), (0, 0), (1, 2)]
    q = {"gold": [{"session_id": "a", "message": 2}]}
    assert rank(c, q, hits) == 1
    assert found_within(c, q, hits, 450)
    assert not found_within(c, q, hits, 449)
