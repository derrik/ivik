"""Evidence-mode summary and the explicit assessment assist (Alpha.1)."""

import contextlib

import pytest

from ivik_alpha import config, query
from ivik_alpha.store import Store, StoreError

NOW = "2026-12-01T00:00:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "store.db"))
    yield s
    s.close()


def add(store, subject, attribute, value, observed="2026-01-01", **kw):
    return store.add(dict(text="%s's %s is %s." % (subject, attribute, value),
                          subject=subject, attribute=attribute, value=value,
                          observed_at=observed, **kw))["id"]


def summary(store, **req):
    return query.evidence(store, dict(as_of=NOW, **req))["summary"]


def queried(s):
    return [k for k in s["keys"] if k["queried"]][0]


def test_summary_states_the_contracts_answer_with_provenance(store):
    old = add(store, "Marlo Venn", "tea", "lapsang", "2026-01-01",
              source={"ref": "a"})
    new = add(store, "Marlo Venn", "tea", "rooibos", "2026-03-01",
              source={"ref": "b"})
    k = queried(summary(store, subject="Marlo Venn", attribute="tea"))
    assert k["status"] == "known" and k["answer"] == "rooibos"
    assert k["assumption"] == "later_statement_replaces_earlier"
    roles = {c["memory"]: c["role"] for c in k["candidates"]}
    assert roles == {new: "established", old: "superseded"}
    c = [c for c in k["candidates"] if c["memory"] == new][0]
    assert c["observed_at"].startswith("2026-03-01") and c["basis"]


def test_summary_never_answers_a_conflict_or_a_hedge(store):
    add(store, "Ilsa Venn", "boat", "Tern", source={"ref": "a"})
    add(store, "Ilsa Venn", "boat", "Gannet", source={"ref": "b"})
    k = queried(summary(store, subject="Ilsa Venn", attribute="boat"))
    assert k["status"] == "conflicting" and k["answer"] is None
    assert sorted(k["conflicting_values"]) == ["Gannet", "Tern"]
    add(store, "Torva Ren", "dog", "Pip", modality="hedged")
    k = queried(summary(store, subject="Torva Ren", attribute="dog"))
    assert k["status"] == "uncertain" and k["answer"] is None


def test_summary_reports_a_queried_key_without_records(store):
    add(store, "Marlo Venn", "tea", "rooibos")
    s = summary(store, subject="Marlo Venn", attribute="car")
    assert s["queried_key_without_records"] is True
    assert not any(k["queried"] for k in s["keys"])
    assert "Marlo Venn / car: no records." in s["text"]


def test_summary_is_deterministic_and_in_evidence_mode(store, tmp_path):
    add(store, "Marlo Venn", "tea", "rooibos")
    cfg = config.load({"data_dir": str(tmp_path), "load_reader": False,
                       "token_file": str(tmp_path / "token")})
    req = dict(subject="Marlo Venn", attribute="tea", as_of=NOW)
    a = query.run(store, None, cfg, dict(req))   # no reader at all
    b = query.run(store, None, cfg, dict(req))
    assert a["mode"] == "evidence" and "reader" not in a
    assert a["evidence"]["summary"] == b["evidence"]["summary"]
    assert "no reader" in a["evidence"]["summary"]["note"]


class RecordingReader:
    state = "ready"
    waiting = 0

    def __init__(self):
        self.preambles = []

    @contextlib.contextmanager
    def turn(self):
        yield

    def answer_text(self, docs, q, deadline=None, cancel=None, **kw):
        self.preambles.append(kw.get("preamble"))
        return {"text": "Marlo Venn's tea is rooibos.", "ttft_s": 0.1,
                "total_s": 0.2, "new_tokens": 6, "prompt_tokens": 40,
                "tok_per_s": 30.0, "timed_out": False, "truncated": False}


def test_assist_is_explicit_and_labelled(store, tmp_path):
    add(store, "Marlo Venn", "tea", "rooibos")
    cfg = config.load({"data_dir": str(tmp_path), "load_reader": False,
                       "token_file": str(tmp_path / "token")})
    r = RecordingReader()
    req = dict(mode="text", subject="Marlo Venn", attribute="tea",
               question="What tea does Marlo Venn like?", as_of=NOW)
    plain = query.run(store, r, cfg, dict(req))
    assert r.preambles == [None]
    assert "assist" not in plain and "assist" not in plain["reader"]
    out = query.run(store, r, cfg, dict(req, assist="assessment"))
    assert "known, rooibos" in r.preambles[1] and "Rules:" in r.preambles[1]
    assert out["assist"]["mode"] == "assessment"
    assert out["reader"]["assist"] == "assessment"
    assert "not evidence" in out["reader"]["assist_note"]
    with pytest.raises(StoreError):
        query.run(store, r, cfg, dict(req, assist="values"))
    with pytest.raises(StoreError):           # evidence mode has the summary
        query.run(store, r, cfg, dict(req, mode="evidence",
                                      assist="assessment"))
