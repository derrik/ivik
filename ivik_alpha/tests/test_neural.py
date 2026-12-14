"""Compile queue and artifact lifecycle, with a stand-in compiler (fast),
plus an opt-in integration test with the real 006.7 C2 compiler
(IVIK_ALPHA_SLOW=1)."""
import contextlib
import os
import threading

import pytest
import torch

from ivik_alpha.neural import Neural
from ivik_alpha.store import Store


class FakeReader:
    waiting = 0

    def __init__(self):
        self.lock = threading.RLock()

    @contextlib.contextmanager
    def turn(self):
        with self.lock:
            yield


class FakeIface:
    def __init__(self):
        self.calls = 0

    def compile_doc(self, doc):
        self.calls += 1
        n = len(doc.split())
        return [(torch.zeros(1, 2, n, 4), torch.ones(1, 2, n, 4))
                for _ in range(3)], 10


@pytest.fixture
def setup(tmp_path):
    store = Store(str(tmp_path / "store.db"))
    n = Neural(FakeReader(), store, "unused", str(tmp_path / "art"),
               cache_mib=1)
    n.iface = FakeIface()
    n.key_suffix = "a" * 12 + "." + "b" * 12
    os.makedirs(n.cache_dir)
    n.state = "ready"
    yield store, n
    store.close()


def files(n):
    return sorted(os.listdir(n.cache_dir))


def test_queue_claim_finish_and_recovery(setup):
    store, n = setup
    a = store.add({"text": "one"})["id"]
    b = store.add({"text": "two"})["id"]
    job = store.claim_compile()
    assert job["memory"]["id"] == a and job["attempts"] == 1
    # interrupted: the running job is recovered as pending
    assert store.recover_compile_queue() == 1
    assert store.claim_compile()["memory"]["id"] == a
    assert store.finish_compile(a, 1, True) == "done"
    assert store.claim_compile()["memory"]["id"] == b
    assert store.finish_compile(b, 1, False, "boom", 2) == "pending"
    assert store.claim_compile()["attempts"] == 2
    assert store.finish_compile(b, 1, False, "boom", 2) == "failed"
    assert store.claim_compile() is None


def test_queue_survives_restart(tmp_path):
    p = str(tmp_path / "s.db")
    s = Store(p)
    s.add({"text": "one"})
    s.claim_compile()
    s.close()
    s2 = Store(p)
    assert s2.recover_compile_queue() == 1
    assert s2.claim_compile()["memory"]["text"] == "one"


def test_compile_cache_and_hits(setup):
    store, n = setup
    m = store.get(store.add({"text": "Ilsa keeps the lighthouse."})["id"])
    n.compile(m)
    assert len(files(n)) == 1
    assert n.get(m)[2] == "ram"
    n.ram.clear()
    n.ram_bytes = 0
    kv, start, how = n.get(m)
    assert how == "disk" and start == 10 and len(kv) == 3
    assert n.iface.calls == 1


def test_delete_removes_artifacts(setup):
    store, n = setup
    mid = store.add({"text": "secret ice cream"})["id"]
    n.compile(store.get(mid))
    assert files(n)
    store.delete(ids=[mid])
    assert files(n) == [] and not n.ram


def test_revision_invalidates_artifacts(setup):
    store, n = setup
    mid = store.add({"text": "Marlo drinks coffee."})["id"]
    n.compile(store.get(mid))
    store.add({"id": mid, "text": "Marlo drinks tea."})
    assert files(n) == []
    m2 = store.get(mid)
    assert n.get(m2, compile_missing=False) is None
    n.compile(m2)
    assert files(n)[0].startswith(mid + ".v2.")


def test_memory_deleted_during_compile_leaves_nothing(setup):
    store, n = setup
    mid = store.add({"text": "short lived"})["id"]
    m = store.get(mid)
    real = n.iface.compile_doc

    def compile_then_delete(doc):
        out = real(doc)
        store.delete(ids=[mid])          # lands mid-compilation
        return out
    n.iface.compile_doc = compile_then_delete
    with pytest.raises(RuntimeError):
        n.compile(m)
    assert files(n) == [] and not n.ram


def test_sweep_removes_orphans_and_foreign_artifacts(setup):
    store, n = setup
    keep = store.add({"text": "keep"})["id"]
    n.compile(store.get(keep))
    for name in ("m_000000000000.v1.x.%s.pt" % n.key_suffix,
                 "%s.v1.abc.%s.pt" % (keep, "c" * 12 + "." + "d" * 12),
                 "junk.tmp"):
        open(os.path.join(n.cache_dir, name), "w").close()
    assert n.sweep() == 3
    assert len(files(n)) == 1 and files(n)[0].startswith(keep)


def test_disk_budget_evicts_oldest(setup):
    store, n = setup
    n.cache_bytes = 3000
    ids = [store.add({"text": "word " * 20 + str(i)})["id"] for i in range(4)]
    for i in ids:
        n.compile(store.get(i))
    assert sum(os.path.getsize(os.path.join(n.cache_dir, f))
               for f in files(n)) <= 3000
    assert n.counts["evicted"] >= 1


def test_worker_drains_queue(setup):
    store, n = setup
    for t in ("a b", "c d e", "f"):
        store.add({"text": t})
    n.start_worker()
    n.wake.set()
    deadline = __import__("time").time() + 10
    while store.stats()["compile_queue"].get("done", 0) < 3:
        assert __import__("time").time() < deadline
        __import__("time").sleep(0.05)
    n.shutdown()
    assert len(files(n)) == 3


# -- real compiler (opt-in) ------------------------------------------------
@pytest.mark.skipif(os.environ.get("IVIK_ALPHA_SLOW") != "1",
                    reason="needs the model; set IVIK_ALPHA_SLOW=1")
def test_real_c2_neural_answer_and_forgetting(tmp_path):
    from ivik_alpha import config, query
    from ivik_alpha.reader import Reader
    cfg = config.load({"data_dir": str(tmp_path / "data")})
    store = Store(cfg["db_path"])
    r = Reader(cfg["model_dir"], cfg["threads"], 48)
    r.load()
    assert r.state == "ready", r.error
    n = Neural(r, store, cfg["c2_path"], str(tmp_path / "art"))
    n.load()
    assert n.state == "ready", n.error
    mid = store.add({"text": "Marlo Venn's favourite tea is smoked lapsang.",
                     "subject": "Marlo Venn", "attribute": "favourite tea",
                     "value": "smoked lapsang"})["id"]
    out = query.run(store, r, cfg, {"question": "What tea does Marlo Venn "
                                    "like?", "mode": "compare"}, n)
    assert out["readers"]["neural"]["artifacts"] == {"compiled": 1}
    assert out["comparison"]["matched"]["delivered"] == [mid]
    store.delete(ids=[mid])
    assert os.listdir(n.cache_dir) == []
