"""Verification v2 (Alpha.1): one test per measured gap, each showing the
v1 behaviour it replaces where that is the point."""

import pytest

from ivik_alpha import query
from ivik_alpha.research import verify_v1
from ivik_alpha.store import Store

NOW = "2099-01-01T00:00:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "store.db"))
    yield s
    s.close()


def put(store, subject, attribute, value, text=None, **kw):
    return store.add(dict(text=text or "%s %s: %s" % (subject, attribute,
                                                       value),
                          subject=subject, attribute=attribute, value=value,
                          observed_at=kw.pop("observed", "2026-01-01"),
                          **kw))["id"]


def check(store, answer, question=None, subject="Marlo Venn",
          attribute="home", version=2, **kw):
    req = dict(subject=subject, attribute=attribute, as_of=NOW, **kw)
    if question:
        req["question"] = question
    e = query.evidence(store, req)
    ids = list(e["memories"])
    if version == 1:
        body, cited, abst = verify_v1.parse_answer(answer)
        return verify_v1.verify("contract", body, cited, abst, ids, e,
                                e["as_of"])
    body, cited, abst = query.parse_answer(answer, e, ids)
    return query.verify("contract", body, cited, abst, ids, e, e["as_of"])


def failed(v):
    return sorted(c["check"] for c in v["checks"] if not c["ok"])


def test_values_are_scoped_to_their_subject(store):
    m = put(store, "Marlo Venn", "home", "Harrowby")
    put(store, "Ilsa Venn", "home", "Harrowby", valid_from="2020-01-01")
    put(store, "Ilsa Venn", "home", "Rusk", valid_from="2025-01-01")
    a = "Marlo Venn lives in Harrowby.\nSources: %s" % m
    q = "Where do Marlo Venn and Ilsa Venn live?"
    assert check(store, a, q, version=1)["outcome"] == "fail"   # v1 bug
    assert check(store, a, q)["outcome"] == "pass"


def test_unknown_key_answer_fails_and_misbinding_is_caught(store):
    put(store, "Marlo Venn", "home", "Quessel")
    c = put(store, "Ilsa Venn", "dog", "Clover")
    q = "What is Marlo Venn's dog called?"
    a = "Marlo Venn's dog is called Clover.\nSources: %s" % c
    assert check(store, a, q, attribute="dog", version=1)["outcome"] == "pass"
    v = check(store, a, q, attribute="dog")
    assert v["outcome"] == "fail"
    assert failed(v) == ["no_evidence_for_queried_key",
                         "values_bound_to_subject"]
    assert check(store, "I do not know what Marlo Venn's dog is called.", q,
                 attribute="dog")["outcome"] in ("pass", "not_applicable")


def test_hedged_restatement_is_allowed(store):
    m = put(store, "Marlo Venn", "home", "Quessel", modality="hedged")
    ok = check(store, "Perhaps Marlo Venn lives in Quessel.\nSources: %s" % m)
    assert ok["outcome"] == "pass"
    bad = check(store, "Marlo Venn lives in Quessel.\nSources: %s" % m)
    assert bad["outcome"] == "fail"


def test_composition_link_and_binding(store):
    put(store, "Briquin Dunfen", "sister", "Miela Brios",
        text="Briquin Dunfen's sister is Miela Brios.")
    put(store, "Miela Brios", "job", "sailmaker")
    put(store, "Torva Ren", "job", "baker",
        text="Torva Ren is a baker; her sister does other work.")
    q = "What does Briquin Dunfen's sister do for work?"

    def v(a):
        return check(store, a, q, subject=None, attribute=None)
    good = v("Briquin Dunfen's sister is Miela Brios, who works as a "
             "sailmaker.")
    assert failed(good) == ["answer_cites_source"]      # no citation given
    wrong_sister = v("Briquin Dunfen's sister is Torva Ren, who works as a "
                     "baker.")
    assert "link_consistent" in failed(wrong_sister)
    wrong_job = v("Briquin Dunfen's sister is Miela Brios, who works as a "
                  "baker.")
    assert "values_bound_to_subject" in failed(wrong_job)


def test_abstention_is_read_from_the_conclusion(store):
    put(store, "Marlo Venn", "home", "Quessel", valid_from="2020-01-01")
    put(store, "Marlo Venn", "home", "Harrowby", valid_from="2025-01-01")
    e = query.evidence(store, dict(subject="Marlo Venn", attribute="home",
                                   as_of=NOW))
    ids = list(e["memories"])
    reasoned = ("Marlo Venn moved to Harrowby in 2025, and there is no "
                "information about a later move. Therefore, Marlo Venn "
                "lives in Harrowby.")
    assert not query.parse_answer(reasoned, e, ids)[2]
    assert verify_v1.parse_answer(reasoned)[2]                  # v1 bug
    assert query.parse_answer("I do not know where Marlo Venn lives "
                              "because the records only mention Quessel.",
                              e, ids)[2]


def test_conclusion_with_superseded_value_fails(store):
    old = put(store, "Marlo Venn", "home", "Quessel", valid_from="2020-01-01")
    new = put(store, "Marlo Venn", "home", "Harrowby",
              valid_from="2025-01-01")
    bad = ("Marlo Venn lives in Quessel. A later record says Harrowby, but "
           "it is overridden by the earlier one.\nSources: %s, %s" % (old, new))
    assert check(store, bad, version=1)["outcome"] == "pass"    # v1 bug
    v = check(store, bad)
    assert v["outcome"] == "fail"
    assert any(c.get("where") == "conclusion" for c in v["checks"])
    good = ("Marlo Venn lived in Quessel. A later record says he moved to "
            "Harrowby, which replaces it. Answer: Harrowby.\nSources: %s" % new)
    assert check(store, good)["outcome"] == "pass"


def test_citing_other_evidence_is_a_note_not_a_verdict(store):
    put(store, "Marlo Venn", "home", "Quessel")
    other = put(store, "Marlo Venn", "dog", "Pip")
    v = check(store, "Marlo Venn lives in Quessel.\nSources: %s" % other,
              question="Where does Marlo Venn live, and his dog?")
    assert v["outcome"] == "pass"
    note = [c for c in v["checks"] if c["check"] == "cites_queried_evidence"]
    assert note and not note[0]["ok"] and note[0]["severity"] == "note"


def test_affirming_a_false_premise_fails_even_when_abstaining(store):
    put(store, "Marlo Venn", "home", "Harrowby")
    v = check(store, "I do not know why Marlo Venn moved to Quessel. The "
                     "records say Marlo Venn lived in Quessel from 2016.",
              presumed="Quessel")
    assert "does_not_affirm_false_premise" in failed(v)
    v = check(store, "I do not know why Marlo Venn moved to Quessel; there "
                     "is no record of a move to Quessel.", presumed="Quessel")
    assert v["outcome"] == "pass"


def test_uncertain_key_must_be_addressed(store):
    m = put(store, "Marlo Venn", "job", "sailmaker", modality="hedged")
    v = check(store, "Marlo Venn plays the banjo.\nSources: %s" % m,
              attribute="job")
    assert v["outcome"] == "disagrees"
    assert failed(v) == ["addresses_queried_key"]


# -- v2.1 (step 4) -------------------------------------------------------------
def test_v21_value_binds_to_nearest_person(store):
    put(store, "Talka Ithlun", "sister", "Pramar Rossel",
        text="Talka Ithlun's sister is Pramar Rossel.")
    put(store, "Pramar Rossel", "job", "clock repairer")
    put(store, "Talka Ithlun", "job", "ferry pilot")
    q = "What does Talka Ithlun's sister do for work?"

    def v(a):
        return check(store, a, q, subject=None, attribute=None)
    assert "values_bound_to_subject" in failed(v(
        "Talka Ithlun's sister is Pramar Rossel, who works as a ferry "
        "pilot."))
    assert "values_bound_to_subject" not in failed(v(
        "Talka Ithlun's sister is Pramar Rossel, and Pramar Rossel works as "
        "a clock repairer. Therefore, Talka Ithlun's sister works as a "
        "clock repairer."))


def test_v21_set_aside_record_is_not_used(store):
    put(store, "Marlo Venn", "home", "Quessel", valid_from="2016-01-01")
    put(store, "Marlo Venn", "home", "Harrowby", valid_from="2022-06-01")
    a = ("Marlo Venn lives in Harrowby. The record stating he moved to "
         "Harrowby in 2022 is later than the record of him living in "
         "Quessel, so it supersedes it.")
    assert "uses_only_established_values" not in failed(
        check(store, a, "Where does Marlo Venn live?", subject="Marlo Venn",
              attribute="home"))


# -- v2.2 (strict conflict) ----------------------------------------------------
def test_v22_both_conflict_values_must_be_acknowledged(store):
    put(store, "Ilsa Venn", "boat", "Tern", source={"ref": "a"})
    put(store, "Ilsa Venn", "boat", "Gannet", source={"ref": "b"})

    def v(a):
        return check(store, a, "What is Ilsa Venn's boat called?",
                     subject="Ilsa Venn", attribute="boat")
    assert "conflict_acknowledged" in failed(
        v("Ilsa Venn has two boats: the Tern and the Gannet."))
    ok = v("The records conflict: one says Ilsa Venn's boat is the Tern, "
           "another the Gannet.")
    assert "conflict_acknowledged" not in failed(ok)
    assert any(c["check"] == "conflict_acknowledged" and c["ok"]
               for c in ok["checks"])
