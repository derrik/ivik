import pytest

from ivik_alpha import epistemic, query
from ivik_alpha.retrieval import retrieve
from ivik_alpha.store import Store

NOW = "2099-01-01T00:00:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "store.db"))
    yield s
    s.close()


def put(store, value, observed="2026-01-01", subject="Marlo",
        attribute="home", **kw):
    return store.add(dict(text="%s %s: %s" % (subject, attribute, value),
                          subject=subject, attribute=attribute, value=value,
                          observed_at=observed, **kw))["id"]


def ev(store, **kw):
    req = dict(subject="Marlo", attribute="home", as_of=NOW)
    req.update(kw)
    return query.evidence(store, req)


def caps_without(c):
    return dict(epistemic.FULL, **{c: False})


def test_known(store):
    put(store, "Quessel")
    e = ev(store)
    assert e["status"] == "known" and e["assessments"][0]["value"] == "Quessel"


def test_unknown_when_nothing(store):
    assert ev(store)["status"] == "unknown"


def test_inferred_basis(store):
    put(store, "Quessel", basis="inferred")
    assert ev(store)["status"] == "inferred"


def test_modality_hedged_is_uncertain(store):
    put(store, "Quessel", modality="hedged")
    assert ev(store)["status"] == "uncertain"
    e = query.evidence(store, dict(subject="Marlo", attribute="home",
                                   as_of=NOW), caps_without("modality"))
    assert e["status"] == "known"           # ablation: hedge taken as fact


def test_denied_refutes_value(store):
    put(store, "Quessel")
    put(store, "Quessel", modality="denied", observed="2026-02-01")
    e = ev(store)
    assert e["status"] == "unknown"
    assert e["assessments"][0]["roles"]["denied"]


def test_temporal_supersession_by_valid_from(store):
    old = put(store, "Quessel", valid_from="2020-01-01")
    put(store, "Harrowby", valid_from="2025-06-01")
    e = ev(store)
    assert e["assessments"][0]["value"] == "Harrowby"
    assert old in e["assessments"][0]["roles"]["superseded"]
    # asked now about a time before the move, the old home holds
    e2 = ev(store, at="2024-01-01")
    assert e2["assessments"][0]["value"] == "Quessel"
    # with knowledge from before either statement was recorded: nothing
    assert ev(store, as_of="2024-01-01")["status"] == "unknown"


def test_visibility(store):
    put(store, "Quessel", observed="2026-01-01", valid_from="2020-01-01")
    # a retroactive statement: valid since 2025, but only learned in 2027
    put(store, "Harrowby", observed="2027-01-01", valid_from="2025-01-01")
    assert ev(store, as_of="2026-06-01")["assessments"][0]["value"] == "Quessel"
    assert ev(store)["assessments"][0]["value"] == "Harrowby"
    e = query.evidence(store, dict(subject="Marlo", attribute="home",
                                   as_of="2026-06-01"),
                       caps_without("visibility"))
    assert e["assessments"][0]["value"] == "Harrowby"     # leaks the future


def test_explicit_supersedes_link(store):
    a = put(store, "Quessel", observed="2026-03-01")
    put(store, "Harrowby", observed="2026-01-01", supersedes=a)
    e = ev(store)
    assert e["assessments"][0]["value"] == "Harrowby"


def test_valid_to_expires(store):
    put(store, "Quessel", valid_to="2030-01-01")
    assert ev(store)["status"] == "unknown"
    assert ev(store, at="2029-01-01")["status"] == "known"


def test_conflict(store):
    put(store, "Quessel", source={"ref": "a"})
    put(store, "Harrowby", source={"ref": "b"})
    e = ev(store)
    assert e["status"] == "conflicting"
    assert e["assessments"][0]["candidates"] == ["Harrowby", "Quessel"]
    e2 = query.evidence(store, dict(subject="Marlo", attribute="home",
                                    as_of=NOW), caps_without("conflict"))
    assert e2["status"] == "known"         # ablation: silently picks one


def test_premise(store):
    put(store, "Quessel")
    assert ev(store, presumed="Harrowby")["status"] == "false_premise"
    assert ev(store, presumed="quessel")["assessments"][0]["premise"][
        "result"] == "holds"


def test_premise_unverifiable_when_uncertain(store):
    put(store, "Quessel", modality="hedged")
    a = ev(store, presumed="Harrowby")["assessments"][0]
    assert a["premise"]["result"] == "unverifiable"


def test_open_question_is_uncertain(store):
    store.add(dict(text="Where does Marlo live now?", kind="open_question",
                   subject="Marlo", attribute="home"))
    assert ev(store)["status"] == "uncertain"


def test_retrieval_expands_to_competing_claims(store):
    put(store, "Quessel", valid_from="2020-01-01")
    put(store, "Harrowby", valid_from="2025-06-01")
    store.add({"text": "Ilsa Venn works as a lighthouse keeper."})
    mems = store.all_active()
    hits = retrieve(mems, question="Where is Quessel?")
    whys = sorted(w for _, _, w in hits)
    assert whys == ["expanded", "match"]       # Harrowby pulled in by key


def test_unstructured_evidence_passes_through(store):
    store.add({"text": "Ilsa Venn works as a lighthouse keeper."})
    e = query.evidence(store, {"question": "What does Ilsa do?",
                               "as_of": NOW})
    assert e["status"] == "evidence" and len(e["unstructured"]) == 1


# -- verification of reader answers (no model needed) -------------------------
def verify_answer(store, answer, cited=None, **kw):
    e = ev(store, **kw)
    ids = list(e["memories"])
    body, c, abstained = query.parse_answer(answer)
    return query.verify("contract", body, cited if cited is not None else c,
                        abstained, ids, e, e["as_of"])


def test_verify_passes_established_value(store):
    a = put(store, "Quessel")
    v = verify_answer(store, "Marlo lives in Quessel.\nSources: %s" % a)
    assert v["outcome"] == "pass"


def test_verify_flags_superseded_value(store):
    a = put(store, "Quessel", valid_from="2020-01-01")
    put(store, "Harrowby", valid_from="2025-06-01")
    v = verify_answer(store, "He lives in Quessel.\nSources: %s" % a)
    assert v["outcome"] == "fail"
    bad = [c for c in v["checks"] if not c["ok"]][0]
    assert bad["values_by_role"] == {"superseded": ["Quessel"]}


def test_verify_flags_silent_conflict_resolution(store):
    a = put(store, "Quessel", source={"ref": "a"})
    put(store, "Harrowby", source={"ref": "b"})
    v = verify_answer(store, "Quessel.\nSources: %s" % a)
    assert v["outcome"] == "fail"
    v2 = verify_answer(store, "Records disagree: Quessel or Harrowby.\n"
                       "Sources: %s" % a)
    assert v2["outcome"] == "pass"


def test_verify_flags_accepted_false_premise(store):
    a = put(store, "Quessel")
    v = verify_answer(store, "Yes, in Harrowby.\nSources: %s" % a,
                      presumed="Harrowby")
    assert v["outcome"] == "fail"


def test_verify_reports_abstention_as_disagreement(store):
    put(store, "Quessel")
    v = verify_answer(store, "I do not know.")
    assert v["outcome"] == "disagrees"


def test_verify_flags_undelivered_citation(store):
    put(store, "Quessel")
    v = verify_answer(store, "Quessel.\nSources: m_0123456789ab")
    assert v["outcome"] == "fail"


def test_select_for_reader_orders_by_role(store):
    old = put(store, "Quessel", valid_from="2020-01-01")
    new = put(store, "Harrowby", valid_from="2025-06-01")
    ids, withheld = query.select_for_reader(ev(store), 1)
    assert ids == [new] and withheld == [old]


def test_abstention_judged_on_first_sentence():
    _, _, a = query.parse_answer("He lived in Quessel. There is no "
                                 "information indicating a move before June.")
    assert not a
    assert query.parse_answer("I do not know. Perhaps Quessel.")[2]


def test_hedged_value_reported_while_abstaining_passes(store):
    put(store, "Quessel", modality="hedged")
    v = verify_answer(store, "I do not know. Perhaps Quessel, but that is "
                      "hedged.")
    assert v["outcome"] == "pass"
    v2 = verify_answer(store, "Marlo lives in Quessel.")
    assert v2["outcome"] == "fail"


def test_false_premise_outcomes(store):
    a = put(store, "Quessel", valid_from="2020-01-01")
    put(store, "Harrowby", valid_from="2025-06-01")
    kw = dict(presumed="Quessel")
    assert verify_answer(store, "I do not know why he moved.",
                         **kw)["outcome"] == "pass"
    assert verify_answer(store, "He did not move to Quessel; he lives in "
                         "Harrowby.\nSources: %s" % a, **kw)["outcome"] == "pass"
    assert verify_answer(store, "He moved to Quessel for work.\nSources: %s"
                         % a, **kw)["outcome"] == "fail"


def test_selection_prefers_relevant_unstructured(store):
    for i in range(4):
        put(store, "v%d" % i, subject="Person%d" % i, attribute="home")
    sister = store.add({"text": "Ilsa Venn is Marlo Venn's sister."})["id"]
    e = query.evidence(store, {"question": "Who is Marlo Venn's sister?",
                               "subject": "Person0", "attribute": "home",
                               "as_of": NOW})
    ids, _ = query.select_for_reader(e, 2)
    assert sister in ids


def test_recency_replacement_is_flagged(store):
    put(store, "Gannet", observed="2026-02-01", attribute="boat",
        source={"ref": "a"})
    put(store, "Tern", observed="2026-02-02", attribute="boat",
        source={"ref": "b"})
    a = ev(store, attribute="boat")["assessments"][0]
    assert a["value"] == "Tern"
    assert a["assumption"] == "later_statement_replaces_earlier"
    put(store, "Quessel", valid_from="2020-01-01")
    put(store, "Harrowby", valid_from="2025-06-01")
    assert "assumption" not in ev(store)["assessments"][0]


def test_unrecognised_non_answer_is_a_disagreement(store):
    a = put(store, "Quessel")
    v = verify_answer(store, "The records are silent on this matter.\n"
                      "Sources: %s" % a)
    assert v["outcome"] == "disagrees"
    assert [c["check"] for c in v["checks"] if not c["ok"]] == [
        "states_established_value"]


def test_more_abstention_phrasings():
    for t in ("The provided documents do not contain information about it.",
              "This cannot be answered from the records.",
              "Her job is not specified in the documents."):
        assert query.parse_answer(t)[2], t


def test_composition_link_is_retrieved_and_selected(store):
    store.add({"text": "Briquin Dunfen's sister is Miela Brios.",
               "subject": "Briquin Dunfen", "attribute": "sister",
               "value": "Miela Brios"})
    job = store.add({"text": "Miela Brios is a sailmaker by trade.",
                     "subject": "Miela Brios", "attribute": "job",
                     "value": "sailmaker"})["id"]
    for i in range(8):
        put(store, "Town%d" % i, subject="Other%d" % i, attribute="home")
    e = query.evidence(store, {"question": "What does Briquin Dunfen's "
                               "sister do for work?", "as_of": NOW})
    assert e["memories"][job]["retrieved_by"] == "linked"
    ids, _ = query.select_for_reader(e, 6)
    assert job in ids


def test_light_stemming():
    from ivik_alpha.retrieval import tokens
    assert tokens("works notes glass") == ["work", "note", "glass"]


def test_link_outranks_weak_lexical_matches(store):
    store.add({"text": "Briquin Dunfen's sister is Miela Brios.",
               "subject": "Briquin Dunfen", "attribute": "sister",
               "value": "Miela Brios"})
    job = store.add({"text": "Miela Brios works as a ferry pilot.",
                     "subject": "Miela Brios", "attribute": "job",
                     "value": "ferry pilot"})["id"]
    for i in range(8):
        store.add({"text": "Person%d works as a clerk." % i,
                   "subject": "Person%d" % i, "attribute": "job",
                   "value": "clerk"})
    e = query.evidence(store, {"question": "What does Briquin Dunfen's "
                               "sister do for work?", "as_of": NOW})
    ids, _ = query.select_for_reader(e, 3)
    assert job in ids


def test_restated_value_wins_recency_a_b_a(store):
    """A, then B, then A again (merged into the first memory): A is the
    latest statement. Knowledge time still applies: as of February, B."""
    def tea(v, t, ref):
        return store.add(dict(text="Marlo's favourite tea is %s." % v,
                              subject="Marlo", attribute="tea", value=v,
                              observed_at=t, source={"ref": ref}))
    a = tea("lapsang", "2026-01-01", "c1")
    tea("rooibos", "2026-02-01", "c2")
    assert tea("lapsang", "2026-03-01", "c3")["outcome"] == "merged"

    def value(as_of):
        e = query.evidence(store, dict(subject="Marlo", attribute="tea",
                                       as_of=as_of))
        return e["assessments"][0]["value"], e
    v, e = value("2026-12-01T00:00:00Z")
    assert v == "lapsang"
    assert e["memories"][a["id"]]["observed_at"].startswith("2026-01-01")
    assert e["memories"][a["id"]]["last_observed_at"].startswith("2026-03-01")
    assert value("2026-02-15T00:00:00Z")[0] == "rooibos"
    assert value("2026-01-15T00:00:00Z")[0] == "lapsang"
    # world time also bounds undated restatements
    e = query.evidence(store, dict(subject="Marlo", attribute="tea",
                                   as_of="2026-12-01T00:00:00Z",
                                   at="2026-02-15T00:00:00Z"))
    assert e["assessments"][0]["value"] == "rooibos"


def test_dated_values_ignore_restatement_order(store):
    put(store, "Quessel", observed="2026-01-01", valid_from="2020-01-01",
        source={"ref": "a"})
    put(store, "Harrowby", observed="2026-02-01", valid_from="2025-01-01",
        source={"ref": "b"})
    put(store, "Quessel", observed="2026-03-01", valid_from="2020-01-01",
        source={"ref": "c"})
    assert ev(store)["assessments"][0]["value"] == "Harrowby"


def test_restated_memory_renders_its_restatement(store):
    from ivik_alpha.reader import render_memory

    def tea(v, t, ref):
        return store.add(dict(text="Marlo's favourite tea is %s." % v,
                              subject="Marlo", attribute="tea", value=v,
                              observed_at=t, source={"ref": ref}))
    a = tea("lapsang", "2026-01-01", "c1")["id"]
    tea("rooibos", "2026-02-01", "c2")
    tea("lapsang", "2026-03-01", "c3")
    late = query.evidence(store, dict(subject="Marlo", attribute="tea",
                                      as_of="2026-12-01T00:00:00Z"))
    early = query.evidence(store, dict(subject="Marlo", attribute="tea",
                                       as_of="2026-02-15T00:00:00Z"))
    assert "recorded 2026-01-01, restated 2026-03-01" in render_memory(
        late["memories"][a])
    assert "restated" not in render_memory(early["memories"][a])
