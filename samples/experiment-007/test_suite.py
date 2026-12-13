"""007 benchmark tests: validator sensitivity, parser coverage, D sanity.

    python3 -m pytest samples/experiment-007/test_suite.py -q
"""

import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mechanisms as M  # noqa: E402
import suite  # noqa: E402
import validate  # noqa: E402

WORLDS = [("dev", 1), ("heldout", 901)]
_CACHE = {}


def items(split, seed):
    if (split, seed) not in _CACHE:
        rep = {}
        _CACHE[(split, seed)] = (suite.World(split, seed),
                                 suite.build_items(split, seed, report=rep), rep)
    return _CACHE[(split, seed)]


def check(world, item):
    return validate.check(world, item, suite.View,
                          suite.HEDGES[world.split], world.name)[0]


def test_every_cell_filled_and_validated():
    for split, seed in WORLDS:
        world, its, rep = items(split, seed)
        counts = {c: sum(1 for i in its if i["cell"] == c) for c in suite.CELLS}
        assert all(1 <= n <= 8 for n in counts.values()), counts
        assert len(its) >= 7 * len(suite.CELLS)
        assert all(check(world, it) for it in its)
        assert rep["generated"] >= len(its)


def test_validator_rejects_wrong_gold():
    for split, seed in WORLDS:
        world, its, _ = items(split, seed)
        for it in its:
            bad = copy.deepcopy(it)
            bad["gold"]["status"] = ("unknown" if it["gold"]["status"] != "unknown"
                                     else "known")
            assert not check(world, bad), it["id"]


def test_validator_sees_unannotated_hedge_removal():
    """Undo the hedge in the text but keep the annotation: the text
    resolver must call the fact known again (gold says uncertain)."""
    world, its, _ = items("dev", 1)
    hedged = [it for it in its if it["cell"] == "hedged"]
    for it in hedged:
        bad = copy.deepcopy(it)
        for rep in bad["edits"]["hedge"]:
            # replace the hedged text by the original sentence, keeping the
            # View's "hedged" annotation
            doc = world.docs[rep["document"]]
            rep["text"] = doc.lines[rep["line"] - 1][rep["start"]:rep["end"]]
        assert not check(world, bad), it["id"]


def test_validator_sees_rival_and_year_changes():
    world, its, _ = items("heldout", 901)
    for it in [i for i in its if i["cell"] == "conflict"]:
        bad = copy.deepcopy(it)
        bad["edits"]["add_docs"][0]["lines"][1] = "Year: %d" % (it["as_of"] + 1)
        assert not check(world, bad), it["id"]      # rival no longer visible
    for it in [i for i in its if i["cell"] == "before"]:
        bad = copy.deepcopy(it)
        bad["as_of"] = max(world.years)
        assert not check(world, bad), it["id"]


def test_heldout_hedges_disjoint():
    dev = {h.split("{c}")[0].strip().lower() for h in suite.HEDGES["dev"]}
    held = {h.split("{c}")[0].strip().lower() for h in suite.HEDGES["heldout"]}
    native = {h.lower() for h in validate._NATIVE_HEDGES}
    assert not dev & held and not (dev | held) & native


def test_parser_covers_all_items_and_d_oracle_matches_gold():
    for split, seed in WORLDS:
        world, its, _ = items(split, seed)
        for it in its:
            q = M.parse_question(it["question"])
            assert q is not None, it["question"]
            led = M.oracle_ledger(world, suite.View(world, it["edits"]),
                                  it["docs"])
            d = M.d_answer(led, q, it["as_of"])
            assert d.status == it["gold"]["status"], (it["id"], d.reason)


def test_word_dates():
    assert validate._sentence_time("X dwelt in Y until the thirty-second year.", 99) == 31
    assert validate._sentence_time("Z handed Y over forty-nine years after the founding.", 99) == 49
    assert validate._sentence_time("X lived in Y before year 7.", 99) == 6
    assert validate._sentence_time("No date here.", 12) == 12
