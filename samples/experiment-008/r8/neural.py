"""Dense retrieval and cross-encoder reranking, CPU only.

Embeddings are computed once per set and cached (ingestion cost). Reranker
scores are cached per (model, question text, message text), so arms that
share candidates pay for each pair once; the time each pair took when first
scored is kept, for latency estimates.
"""
import hashlib
import os
import sqlite3
import time

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
import numpy as np  # noqa: E402

from .common import HOME  # noqa: E402

DENSE = "intfloat/multilingual-e5-small"
RERANKER = "BAAI/bge-reranker-v2-m3"
THREADS = int(os.environ.get("R8_THREADS", "12"))
_models = {}


def _torch():
    import torch
    torch.set_num_threads(THREADS)
    return torch


def _model(kind, name):
    if (kind, name) not in _models:
        _torch()
        if kind == "dense":
            from sentence_transformers import SentenceTransformer
            m = SentenceTransformer(name, device="cpu")
            m.max_seq_length = 512
        else:
            from sentence_transformers import CrossEncoder
            m = CrossEncoder(name, max_length=512, device="cpu")
        _models[kind, name] = m
    return _models[kind, name]


def _prefix(name, kind):
    if "e5" in name:
        return "query: " if kind == "query" else "passage: "
    return ""


class Dense:
    def __init__(self, corpus, name=DENSE, texts=None, tag=None):
        """Embeds corpus messages (or `texts`, e.g. extracted claims, under `tag`)."""
        self.name = name
        texts = corpus.text if texts is None else texts
        self.rows = np.array([i for i, t in enumerate(texts) if t], dtype=np.int64)
        tag = tag or "messages"
        path = HOME / "cache" / "dense" / name.replace("/", "--") / f"{corpus.name}.{tag}.npy"
        if path.exists():
            self.emb = np.load(path)
        else:
            m = _model("dense", name)
            items = [_prefix(name, "passage") + texts[i] for i in self.rows]
            order = np.argsort([len(t) for t in items])
            t0, c0 = time.time(), time.process_time()
            out = m.encode([items[i] for i in order], batch_size=32, normalize_embeddings=True,
                           convert_to_numpy=True, show_progress_bar=False)
            emb = np.empty_like(out)
            emb[order] = out
            self.emb = emb.astype(np.float16)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self.emb)
            from .costs import record
            record(corpus.name, {"step": f"dense_index:{name}:{tag}", "wall_s": round(time.time() - t0, 1),
                                 "cpu_s": round(time.process_time() - c0, 1), "rows": len(self.rows),
                                 "bytes": path.stat().st_size, "threads": THREADS})
        self.f32 = self.emb.astype(np.float32)

    def query(self, text):
        m = _model("dense", self.name)
        return m.encode([_prefix(self.name, "query") + text], normalize_embeddings=True,
                        convert_to_numpy=True, show_progress_bar=False)[0]

    def search(self, text, k, qvec=None):
        q = self.query(text) if qvec is None else qvec
        s = self.f32 @ q
        k = min(k, len(s))
        top = np.argpartition(-s, k - 1)[:k]
        top = top[np.argsort(-s[top], kind="stable")]
        return [int(self.rows[j]) for j in top]


def _cjk(t):
    """Mostly CJK text: ~1 token per char, so passages must be shorter to fit 512 tokens."""
    n = sum(1 for ch in t if "\u3040" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7af")
    return n > 0.3 * max(1, len(t))


def _h(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]


class Reranker:
    def __init__(self, name=RERANKER):
        self.name = name
        path = HOME / "cache" / "rerank" / (name.replace("/", "--") + ".sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS s (q TEXT, d TEXT, score REAL, ms REAL, PRIMARY KEY (q, d))")
        self.fresh_ms = 0.0
        self.fresh_pairs = 0
        self.cold_ms = 0.0  # what the pairs used would cost uncached (stored per-pair ms)

    def scores(self, question, texts):
        q = _h(question)
        ds = [_h(t) for t in texts]
        have = {}
        for i in range(0, len(ds), 500):
            chunk = ds[i:i + 500]
            for d, sc, ms in self.db.execute(
                    f"SELECT d, score, ms FROM s WHERE q=? AND d IN ({','.join('?' * len(chunk))})", [q, *chunk]):
                have[d] = sc
                self.cold_ms += ms
        missing = sorted({d: t for d, t in zip(ds, texts) if d not in have}.items())
        if missing:
            m = _model("rerank", self.name)
            t0 = time.time()
            out = m.predict([(question, t) for _, t in missing], batch_size=16, show_progress_bar=False)
            ms = (time.time() - t0) * 1000 / len(missing)
            self.fresh_ms += ms * len(missing)
            self.fresh_pairs += len(missing)
            self.cold_ms += ms * len(missing)
            rows = [(q, d, float(s), ms) for (d, _), s in zip(missing, out)]
            self.db.executemany("INSERT OR REPLACE INTO s VALUES (?, ?, ?, ?)", rows)
            self.db.commit()
            have.update({d: s for _, d, s, _ in rows})
        return [have[d] for d in ds]

    def rerank(self, question, rows, texts, k):
        """The k rows the model scores highest, best first; ties keep input order."""
        if not rows:
            return []
        sc = self.scores(question, texts)
        order = sorted(range(len(rows)), key=lambda i: -sc[i])
        return [rows[i] for i in order[:k]]

    def rerank_maxp(self, question, rows, texts, k, size0=1600, stride0=1400, cap=12):
        """MaxP: a long text is scored by its best passage (windows of `size` chars)."""
        if not rows:
            return []
        flat, owner = [], []
        for i, t in enumerate(texts):
            size, stride = (480, 420) if _cjk(t[:2000]) else (size0, stride0)
            starts = range(0, max(1, len(t) - size + stride), stride) if len(t) > size else [0]
            for j, a in enumerate(starts):
                if j >= cap:
                    break
                flat.append(t[a:a + size])
                owner.append(i)
        sc = self.scores(question, flat)
        best = [float("-inf")] * len(rows)
        for i, x in zip(owner, sc):
            best[i] = max(best[i], x)
        order = sorted(range(len(rows)), key=lambda i: -best[i])
        return [rows[i] for i in order[:k]]
