"""Deletion during an in-flight query (Alpha.1): the answer that used a
forgotten memory is withheld explicitly, generation stops early, and the
evidence is read again."""

import contextlib
import threading

import pytest

from ivik_alpha import config, query
from ivik_alpha.store import Store

NOW = "2099-01-01T00:00:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "store.db"))
    yield s
    s.close()


class SlowReader:
    """Generates until cancelled (or released), like a token loop."""
    state = "ready"
    waiting = 0

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.saw_cancel = False

    @contextlib.contextmanager
    def turn(self):
        yield

    def answer_text(self, docs, q, deadline=None, cancel=None):
        self.started.set()
        while not self.release.is_set():
            if cancel is not None and cancel.wait(0.01):
                self.saw_cancel = True
                break
        return {"text": "Marlo Venn lives in Quessel.", "ttft_s": 0.1,
                "total_s": 0.2, "new_tokens": 6, "prompt_tokens": 40,
                "tok_per_s": 30.0, "timed_out": False, "truncated": False,
                "cancelled": self.saw_cancel}


def cfg(tmp_path):
    return config.load({"data_dir": str(tmp_path), "load_reader": False,
                        "token_file": str(tmp_path / "token")})


def add(store, subject, attribute, value):
    return store.add(dict(text="%s %s: %s" % (subject, attribute, value),
                          subject=subject, attribute=attribute, value=value,
                          observed_at="2026-01-01"))["id"]


def run_with_delete(store, tmp_path, delete_id, cancel_expected):
    reader = SlowReader()
    req = dict(mode="text", subject="Marlo Venn", attribute="home",
               question="Where does Marlo Venn live?", as_of=NOW)
    box = {}
    t = threading.Thread(target=lambda: box.setdefault(
        "out", query.run(store, reader, cfg(tmp_path), req)))
    t.start()
    assert reader.started.wait(5)
    store.delete(ids=[delete_id])
    if not cancel_expected:
        reader.release.set()
    t.join(10)
    assert not t.is_alive()
    return box["out"], reader


def test_deleting_a_delivered_memory_withholds_the_answer(store, tmp_path):
    m = add(store, "Marlo Venn", "home", "Quessel")
    out, reader = run_with_delete(store, tmp_path, m, cancel_expected=True)
    assert reader.saw_cancel                       # generation stopped
    assert out["reader"]["answer"] is None and out["reader"]["raw"] is None
    assert out["reader"]["answer_withheld"] == "memory_deleted_during_query"
    assert out["verification"]["outcome"] == "invalidated_by_deletion"
    assert out["invalidated"]["deleted"] == [m]
    assert m not in out["evidence"]["memories"]    # evidence read again
    assert out["status"] == "unknown"


def test_deleting_an_undelivered_memory_keeps_the_answer(store, tmp_path):
    add(store, "Marlo Venn", "home", "Quessel")
    other = add(store, "Torva Ren", "boat", "Gannet")    # not retrieved
    out, reader = run_with_delete(store, tmp_path, other,
                                  cancel_expected=False)
    assert not reader.saw_cancel
    assert out["reader"]["answer"] == "Marlo Venn lives in Quessel."
    assert "invalidated" not in out


def test_evidence_is_reread_if_a_memory_goes_while_reading(store, tmp_path,
                                                           monkeypatch):
    a = add(store, "Marlo Venn", "home", "Quessel")
    real, calls = query.evidence, []

    def racing(*args, **kw):
        e = real(*args, **kw)
        calls.append(1)
        if len(calls) == 1:                # a delete lands right after
            store.delete(ids=[a])          # the first read
        return e
    monkeypatch.setattr(query, "evidence", racing)
    out = query.run(store, None, cfg(tmp_path),
                    dict(subject="Marlo Venn", attribute="home", as_of=NOW))
    assert len(calls) == 2
    assert a not in out["evidence"]["memories"] and out["status"] == "unknown"


def test_watch_sees_only_deletions_while_registered(store):
    a = add(store, "Marlo Venn", "home", "Quessel")
    b = add(store, "Marlo Venn", "dog", "Pip")
    store.delete(ids=[a])
    with store.watch() as w:
        w.watch_ids([a, b])
        assert not w.event.is_set()
        store.delete(ids=[b])
        assert w.event.is_set() and w.hit([a, b]) == [b]
    assert not store._watches
