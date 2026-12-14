import json
import sqlite3

import pytest

from ivik_alpha.store import NotFound, Store, StoreError


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "store.db"))
    yield s
    s.close()


def ice(observed, ref="conv1/msg1", origin="automatic", **kw):
    return dict(text="My favourite ice cream is chocolate.", kind="preference",
                subject="user", attribute="favourite ice cream",
                value="chocolate", observed_at=observed, origin=origin,
                source={"system": "lisa", "ref": ref}, **kw)


def test_add_is_durable_across_reopen(tmp_path):
    p = str(tmp_path / "s.db")
    s = Store(p)
    r = s.add({"text": "Ilsa keeps the lighthouse."})
    s.close()
    s2 = Store(p)
    assert s2.get(r["id"])["text"] == "Ilsa keeps the lighthouse."
    assert s2.integrity() == "ok"


def test_idempotent_replay_returns_first_outcome(store):
    a = store.add(dict(text="Tea is lapsang.", idempotency_key="k1"))
    b = store.add(dict(text="Tea is lapsang.", idempotency_key="k1"))
    assert a["outcome"] == "added" and b["replayed"] and b["id"] == a["id"]
    assert store.stats()["memories"] == 1


def test_duplicate_merges_as_provenance(store):
    a = store.add(ice("2026-01-01", ref="c1/m1"))
    b = store.add(ice("2026-01-02", ref="c2/m9"))
    assert b["outcome"] == "merged" and b["id"] == a["id"]
    prov = store.inspect(a["id"])["provenance"]
    assert [p["ref"] for p in prov] == ["c1/m1", "c2/m9"]


def test_text_duplicate_ignores_case_and_final_punctuation(store):
    a = store.add({"text": "Marlo lives in Quessel."})
    b = store.add({"text": "marlo lives in quessel", "source": {"ref": "x"}})
    assert b["outcome"] == "merged" and b["id"] == a["id"]


def test_different_modality_is_not_a_duplicate(store):
    store.add(ice("2026-01-01"))
    b = store.add(ice("2026-01-01", ref="c9", modality="hedged"))
    assert b["outcome"] == "added"


def test_revision_keeps_history_and_requeues_compile(store):
    a = store.add({"text": "Marlo drinks coffee."})
    r = store.add({"id": a["id"], "text": "Marlo drinks tea."})
    assert r["outcome"] == "revised" and r["version"] == 2
    i = store.inspect(a["id"])
    assert [v["snapshot"]["text"] for v in i["revisions"]] == [
        "Marlo drinks coffee.", "Marlo drinks tea."]
    assert [c["version"] for c in i["compile"]] == [2]


def test_validation(store):
    with pytest.raises(StoreError):
        store.add({"text": ""})
    with pytest.raises(StoreError):
        store.add({"text": "x", "kind": "rumour"})
    with pytest.raises(StoreError):
        store.add({"text": "x", "attribute": "colour"})
    with pytest.raises(StoreError):
        store.add({"text": "x", "observed_at": "last tuesday"})
    with pytest.raises(NotFound):
        store.add({"text": "x", "supersedes": "m_000000000000"})


# -- forgetting (the agreed deletion policy) -----------------------------------
def test_delete_removes_content_everywhere(store):
    a = store.add(ice("2026-01-01"))
    store.delete(ids=[a["id"]])
    assert store.get(a["id"]) is None
    for table in ("memories", "revisions", "sources", "compile_queue"):
        col = "id" if table == "memories" else "memory_id"
        assert store.db.execute("SELECT COUNT(*) FROM %s WHERE %s=?" % (
            table, col), (a["id"],)).fetchone()[0] == 0
    dump = "\n".join(store.db.iterdump()).lower()
    assert "chocolate" not in dump and "ice cream" not in dump


def test_delete_is_durable_on_disk(tmp_path):
    p = str(tmp_path / "s.db")
    s = Store(p)
    a = s.add(ice("2026-01-01"))
    s.delete(ids=[a["id"]])
    s.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    s.db.execute("VACUUM")
    s.close()
    raw = open(p, "rb").read().lower()
    assert b"chocolate" not in raw


def test_replay_of_deleted_submission_is_suppressed(store):
    a = store.add(ice("2026-01-01", idempotency_key="dream-42"))
    store.delete(ids=[a["id"]])
    r = store.add(ice("2026-01-01", idempotency_key="dream-42"))
    assert r["outcome"] == "suppressed" and r["reason"] == "source_deleted"
    assert store.stats()["memories"] == 0


def test_reextraction_from_deleted_source_is_suppressed(store):
    a = store.add(ice("2026-01-01", ref="conv1/msg1"))
    store.delete(ids=[a["id"]])
    r = store.add(dict(ice("2026-01-01", ref="conv1/msg1"),
                       text="User loves chocolate ice cream best."))
    assert r["outcome"] == "suppressed" and r["reason"] == "source_deleted"


def test_old_observation_of_deleted_claim_is_suppressed(store):
    a = store.add(ice("2026-01-01", ref="conv1/msg1"))
    store.delete(ids=[a["id"]])
    # a dream pass over an older conversation that said the same thing
    r = store.add(ice("2025-12-20", ref="conv0/msg7"))
    assert r["outcome"] == "suppressed"
    assert r["reason"] == "observed_before_deletion"


def test_ice_cream_restated_after_forgetting_is_new(store):
    """'my favourite is chocolate' -> 'forget that' -> a week later the
    user says it again: a new memory that notes the earlier forgetting."""
    a = store.add(ice("2026-01-01", ref="conv1/msg1"))
    store.delete(ids=[a["id"]])
    r = store.add(ice("2099-01-08", ref="conv9/msg2"))
    assert r["outcome"] == "added" and r["id"] != a["id"]
    assert r["restates_forgotten"]["reason"] == "user_request"
    assert store.inspect(r["id"])["restates_forgotten"] is not None
    assert store.get(a["id"]) is None          # the old one stays deleted


def test_block_future_suppresses_automatic_until_lifted(store):
    a = store.add(ice("2026-01-01"))
    t = store.delete(ids=[a["id"]], block_future=True)["tombstones"][0]
    r = store.add(dict(ice("2099-01-08", ref="c9"), value="vanilla",
                       text="Favourite ice cream: vanilla."))
    assert r["outcome"] == "suppressed" and r["reason"] == "blocked"
    explicit = store.add(ice("2099-01-09", ref="c10", origin="explicit"))
    assert explicit["outcome"] == "added"      # the user said it directly
    store.lift_block(t)
    r2 = store.add(dict(ice("2099-01-10", ref="c11"), value="mango",
                        text="Favourite ice cream: mango."))
    assert r2["outcome"] == "added"


def test_block_without_memories(store):
    out = store.delete(subject="user", attribute="health", block_future=True)
    assert out["deleted"] == [] and len(out["tombstones"]) == 1
    r = store.add({"text": "User has a cold.", "subject": "user",
                   "attribute": "health", "value": "cold",
                   "source": {"ref": "c1"}})
    assert r["outcome"] == "suppressed"


def test_delete_by_subject(store):
    store.add({"text": "a", "subject": "Ilsa", "attribute": "job",
               "value": "keeper"})
    store.add({"text": "b", "subject": "Ilsa", "attribute": "home",
               "value": "Dravik"})
    store.add({"text": "c", "subject": "Marlo", "attribute": "job",
               "value": "baker"})
    out = store.delete(subject="ilsa")
    assert len(out["deleted"]) == 2 and store.stats()["memories"] == 1


def test_delete_unknown_and_empty(store):
    with pytest.raises(NotFound):
        store.delete(ids=["m_000000000000"])
    with pytest.raises(StoreError):
        store.delete()


def test_delete_notifies_derived_caches(store):
    seen = []
    store.on_forget.append(seen.append)
    a = store.add({"text": "x"})
    store.delete(ids=[a["id"]])
    assert seen == [a["id"]]


def test_delete_clears_supersedes_links(store):
    a = store.add({"text": "old", "subject": "s", "attribute": "a",
                   "value": "1"})
    b = store.add({"text": "new", "subject": "s", "attribute": "a",
                   "value": "2", "supersedes": a["id"]})
    store.delete(ids=[a["id"]])
    assert store.get(b["id"])["supersedes"] is None


def test_deleted_content_leaves_no_bytes_on_disk(tmp_path):
    """Hard delete: no copy of the text in the database or its WAL while
    the store stays open (secure_delete + checkpoint after forgetting)."""
    import glob
    p = str(tmp_path / "s.db")
    s = Store(p)
    r = s.add({"text": "Zorblax secretly loves quuxberry pie.",
               "subject": "Zorblax", "attribute": "pie",
               "value": "quuxberry", "source": {"system": "t",
                                                "ref": "quuxberry-ref"}})
    for i in range(30):
        s.add({"text": "filler memory %d" % i})
    s.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")   # as if long-lived
    s.delete(ids=[r["id"]])

    def residue():
        return {f: open(f, "rb").read().count(b"quuxberry")
                for f in glob.glob(p + "*")}
    assert not any(residue().values()), residue()
    s.close()
    assert not any(residue().values()), residue()


def test_export_has_no_tombstone_content(store):
    a = store.add(ice("2026-01-01"))
    store.add({"text": "Ilsa keeps the lighthouse."})
    store.delete(ids=[a["id"]])
    recs = store.export()
    assert [r["record"] for r in recs] == ["memory", "tombstone"]
    assert "chocolate" not in json.dumps(recs)


def test_generation_changes_on_every_mutation(store):
    g0 = store.generation()
    a = store.add({"text": "x"})
    g1 = store.generation()
    store.delete(ids=[a["id"]])
    assert g0 < g1 < store.generation()


def test_failed_transaction_rolls_back(store, monkeypatch):
    def boom(*a, **k):
        raise sqlite3.OperationalError("disk gone")
    monkeypatch.setattr(store, "_enqueue", boom)
    with pytest.raises(sqlite3.OperationalError):
        store.add({"text": "x"})
    assert store.stats()["memories"] == 0
    assert store.db.execute("SELECT COUNT(*) FROM ingest_log").fetchone()[0] == 0
