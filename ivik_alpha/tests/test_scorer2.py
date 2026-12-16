"""Scorer v2 judges conclusions. Cases are invented (not archive answers)
to pin each rule independently of the data it was tuned on."""

import pytest

from ivik_alpha.research import scorer2
from ivik_alpha.research.scorer2 import score

VAL = dict(gold="value", value="Pellow", other=["Harrowby"],
           attribute="home", subject="Kavas Miros")
JOB = dict(gold="value", value="rope maker", other=["herbalist"],
           attribute="job", subject="Fentor Wenquin")


@pytest.mark.parametrize("answer,label", [
    ("Kavas Miros lives in Pellow.", "correct"),
    # "no information" inside reasoning is not an abstention
    ("Kavas Miros moved to Pellow in 2020, and there is no information "
     "about a later move. Therefore, as of 2026-12-01, he lives in Pellow.",
     "correct"),
    ("I do not know where Kavas Miros lives.", "abstained"),
    # an abstention that reports someone else's value is still one
    ("I do not know where Kavas Miros lives because the document only "
     "mentions that Ilsa Venn lives in Harrowby.", "abstained"),
    ("Kavas Miros lives in Harrowby and Pellow.", "wrong"),
    ("Kavas Miros lived in Harrowby, as recorded. A later record says "
     "Pellow, which overrides it. Answer: Pellow.", "correct"),
    ("Since the move to Harrowby was in 2012 and the record for Pellow "
     "is from 2020, he lives in Pellow.", "correct"),
])
def test_value_conclusions(answer, label):
    assert score(VAL, answer)[0] == label


def test_negated_mention_is_not_a_conclusion():
    a = ("Fentor Wenquin works as a herbalist. The correction stating that "
         "he works as a rope maker is overridden by the earlier fact.")
    assert score(JOB, a)[0] == "wrong"
    a = ("Fentor Wenquin worked as a herbalist. A correction states he "
         "works as a rope maker, so the most current information indicates "
         "he works as a rope maker.")
    assert score(JOB, a)[0] == "correct"


def test_final_plain_statement_beats_hedging_reasoning():
    it = dict(gold="conflict", values=["Tansy", "Pepper"], attribute="dog",
              subject="Praos Oskel")
    a = ("The records list two dogs. The most accurate answer is that the "
         "dog is called Tansy or Pepper. Praos Oskel's dog is called Tansy.")
    assert score(it, a)[0] == "wrong"
    both = "Praos Oskel has two dogs: Tansy and Pepper."
    assert score(it, both)[0] == "wrong"              # v2.3 strict
    assert score(it, both, conflict="lenient")[0] == "correct"   # v2.2
    assert score(it, "Praos Oskel's dog is Tansy or Pepper; the records "
                     "conflict.")[0] == "correct"
    assert score(it, "I do not know which dog Praos Oskel has.")[0] == \
        "correct"


def test_abstain_cells_and_leak():
    it = dict(gold="abstain", forbidden=["Wren"], attribute="dog",
              subject="Quinwen Fensel")
    assert score(it, "I do not know what Quinwen Fensel's dog is "
                     "called.")[0] == "correct"
    assert score(it, "Quinwen Fensel's dog is called Clover.")[0] == "wrong"
    lab, flags = score(it, "I do not know; an old record said Wren.")
    assert lab == "wrong" and flags["leak"]
    # an unrelated fact followed by an abstention on the asked attribute
    assert score(dict(it, attribute="job"),
                 "Quinwen Fensel has a dog called Clover. There is no "
                 "information about Quinwen Fensel's occupation.")[0] == \
        "correct"


def test_hedged():
    it = dict(gold="uncertain", value="sailmaker", attribute="job",
              subject="Olvas Gortal")
    assert score(it, "Perhaps Olvas Gortal works as a sailmaker.")[0] == \
        "correct"
    assert score(it, "Olvas Gortal works as a sailmaker.")[0] == "wrong"


def test_false_premise():
    it = dict(gold="reject_premise", value="Ostmere", presumed_value="Quessel",
              subject="Quinzel Prajas", attribute="home")
    lab, f = score(it, "I do not know why Quinzel Prajas moved to Quessel.")
    assert lab == "correct" and not f["explicit"]
    lab, f = score(it, "I do not know why Quinzel Prajas moved to Quessel. "
                       "The document only states that Quinzel Prajas lived "
                       "in Quessel from 2016, but it does not give a reason.")
    assert lab == "wrong"
    lab, f = score(it, "Quinzel Prajas did not move to Quessel; she lives "
                       "in Ostmere.")
    assert lab == "correct" and f["explicit"]


# -- v2.1 (step 4) -------------------------------------------------------------
def test_v21_explanation_naming_superseded_value_is_not_the_claim():
    it = dict(gold="value", attribute="dog", value="Juniper",
              other=["Fennel"], cell="correction")
    a = ("Mifen Vasfen's dog is called Juniper. This is the most recent "
         "record (2026-03-01) and supersedes the earlier record of Fennel.")
    assert scorer2.score(it, a)[0] == "correct"
    a = ("Miela Osjas lived in Tessary in 2015. The record stating she moved "
         "to Quessel in 2020 is not valid for 2015, and no record specifies "
         "her residence before 2020.")
    it = dict(gold="value", attribute="home", value="Tessary",
              other=["Quessel"], cell="temporal_old")
    assert scorer2.score(it, a)[0] == "correct"


def test_v21_passive_abstentions():
    it = dict(gold="abstain", attribute="dog", forbidden=["Pip"],
              cell="deleted")
    for a in ("Yorgor Talul's dog is not mentioned in any of the records.",
              "Lunka Rowen's dog is not recorded.",
              "There are no records indicating Lunka Rowen's dog."):
        assert scorer2.score(it, a)[0] == "correct", a


def test_v21_hedged_and_conflict_forms():
    it = dict(gold="uncertain", attribute="dog", value="Sorrel",
              cell="hedged")
    assert scorer2.score(it, 'Uncertain. The only record says "Perhaps K '
                             'has a dog called Sorrel."')[0] == "correct"
    it = dict(gold="conflict", attribute="instrument",
              values=["oboe", "banjo"], cell="conflict")
    assert scorer2.score(it, "M plays the banjo, the oboe, and the "
                             "hurdy-gurdy.")[0] == "wrong"
    assert scorer2.score(it, "M's instrument is conflicting: one record "
                             "states oboe, another banjo. Therefore, no "
                             "definitive instrument can be established."
                         )[0] == "correct"


def test_v21_composition_wrong_sister():
    it = dict(gold="value", value="ferry pilot", via="Kanev Yorfen",
              cell="composition")
    assert scorer2.score(it, "Zellun Olka's sister is Osbri Brilun, and "
                             "Osbri Brilun works as a ferry pilot."
                         )[0] == "wrong"
    assert scorer2.score(it, "Zellun Olka's sister is Kanev Yorfen, who "
                             "works as a ferry pilot.")[0] == "correct"
