"""Retrieval arms. Each takes (ctx, question) and returns hits: lists of corpus rows."""
import time

from . import corpus as corpus_mod
from .lexical import AlphaBm25, Bm25
from .neural import Dense, Reranker

K = 8
POOL = 30
RRF_K = 60


class Ctx:
    """A set's ingested indexes, built lazily and cached on disk."""

    def __init__(self, name):
        self.name = name
        self.c = corpus_mod.load(name)
        self._bm25 = self._dense = self._alpha = None
        self.rr = Reranker()
        self.timing = {}

    @property
    def bm25(self):
        if self._bm25 is None:
            self._bm25 = Bm25(self.c)
        return self._bm25

    @property
    def dense(self):
        if self._dense is None:
            self._dense = Dense(self.c)
        return self._dense

    @property
    def alpha(self):
        if self._alpha is None:
            self._alpha = AlphaBm25(self.c)
        return self._alpha

    def tick(self, key, t0):
        self.timing.setdefault(key, []).append((time.time() - t0) * 1000)


def rrf(*lists, k=RRF_K):
    s = {}
    for lst in lists:
        for i, r in enumerate(lst):
            s[r] = s.get(r, 0.0) + 1.0 / (k + i + 1)
    return sorted(s, key=lambda r: -s[r])


def single(rows):
    return [[r] for r in rows]


def bm25_pool(ctx, q, n):
    t0 = time.time()
    out = ctx.bm25.search(q["question"], n)
    ctx.tick("bm25", t0)
    return out


def dense_pool(ctx, q, n):
    t0 = time.time()
    out = ctx.dense.search(q["question"], n)
    ctx.tick("dense", t0)
    return out


def rerank(ctx, q, rows, k=K):
    t0 = time.time()
    out = ctx.rr.rerank(q["question"], rows, [ctx.c.text[r] for r in rows], k)
    ctx.tick("rerank", t0)
    return out


def hybrid_pool(ctx, q, n, depth=100):
    return rrf(bm25_pool(ctx, q, depth), dense_pool(ctx, q, depth))[:n]


# ------------------------------------------------------------- controls

def c0_bm25(ctx, q):
    return single(bm25_pool(ctx, q, K))


def c1_bm25_rerank(ctx, q):
    return single(rerank(ctx, q, bm25_pool(ctx, q, POOL)))


def c2_dense(ctx, q):
    return single(dense_pool(ctx, q, K))


def c3_hybrid(ctx, q):
    return single(hybrid_pool(ctx, q, K))


def c4_hybrid_rerank(ctx, q):
    return single(rerank(ctx, q, hybrid_pool(ctx, q, POOL)))


def a0_alpha(ctx, q):
    t0 = time.time()
    out = ctx.alpha.search(q["question"], K)
    ctx.tick("alpha", t0)
    return single(out)


ARMS = {
    "C0": c0_bm25, "C1": c1_bm25_rerank, "C2": c2_dense, "C3": c3_hybrid,
    "C4": c4_hybrid_rerank, "A0": a0_alpha,
}


# ------------------------------------------------------------- shared structure

def _st(ctx):
    if getattr(ctx, "_struct", None) is None:
        from . import structure
        ctx._struct = structure.load(ctx.c)
    return ctx._struct


def _prose_ok(ctx, r):
    """A candidate worth showing: prose, or a tool result that answers the user (AskUserQuestion)."""
    st = _st(ctx)
    return st.prose[r] or (ctx.c.role[r] == "tool" and ctx.c.text[r].startswith("Your questions have been answered"))


def prose_pool(ctx, q, n, depth=200):
    return [r for r in rrf(bm25_pool(ctx, q, depth), dense_pool(ctx, q, depth)) if _prose_ok(ctx, r)][:n]


def c5_prose_hybrid_rerank(ctx, q):
    return single(rerank(ctx, q, prose_pool(ctx, q, POOL)))


ARMS["C5"] = c5_prose_hybrid_rerank


def c6_hybrid_maxp(ctx, q):
    """Conventional long-document reranking: hybrid pool, each message scored by its best passage."""
    rows = hybrid_pool(ctx, q, POOL)
    t0 = time.time()
    out = ctx.rr.rerank_maxp(q["question"], rows, [ctx.c.text[r] for r in rows], K)
    ctx.tick("rerank", t0)
    return single(out)


def c7_prose_maxp(ctx, q):
    rows = prose_pool(ctx, q, POOL)
    t0 = time.time()
    out = ctx.rr.rerank_maxp(q["question"], rows, [ctx.c.text[r] for r in rows], K)
    ctx.tick("rerank", t0)
    return single(out)


ARMS["C6"] = c6_hybrid_maxp
ARMS["C7"] = c7_prose_maxp


# ------------------------------------------------------------- IVIK factors

def _base_pool(ctx, q, base):
    return prose_pool(ctx, q, 200) if base == "C5" else hybrid_pool(ctx, q, 200)


def _fill(seed, rest, n):
    out, seen = [], set()
    for r in list(seed) + list(rest):
        if r not in seen:
            seen.add(r)
            out.append(r)
        if len(out) >= n:
            break
    return out


def l1_exchange(ctx, q, base="C4", seeds=10):
    """Connected retrieval: each seed brings its exchange (ask, report, ruling) into the same-size pool."""
    from .structure import exchange_frame
    ranked = _base_pool(ctx, q, base)
    st = _st(ctx)
    linked = []
    for r in ranked[:seeds]:
        linked.append(r)
        linked += [x for x in exchange_frame(ctx.c, st, r) if base != "C5" or _prose_ok(ctx, x)]
    return _fill(linked, ranked, POOL)


IDQ = __import__("re").compile(r"#\s?(\d{2,6})\b|\b([\w.-]+\.(?:rs|py|ts|tsx|js|go|md|toml|json|yaml|yml|svelte|swift|sh))\b")


def l2_identifiers(ctx, q, base="C4", per=6):
    """Entity seeding: messages naming an identifier the question names (PR #, file)."""
    st = _st(ctx)
    ids = set()
    for pr, f in IDQ.findall(q["question"]):
        ids.add("#" + pr if pr else f)
    ranked = _base_pool(ctx, q, base)
    pos = {r: i for i, r in enumerate(ranked)}
    seeded = []
    for x in ids:
        rows = st.ident_rows.get(x, [])
        rows = sorted(rows, key=lambda r: pos.get(r, 10 ** 6))[:per]
        seeded += rows
    return seeded, ranked


def l3_project(ctx, q, base="C4"):
    """Project seeding: when the question names a project of the store, its sessions first."""
    import re as _re
    words = {w.lower() for w in _re.findall(r"[A-Za-z][\w.-]{3,}", q["question"])}
    projects = {s["project"] for s in ctx.c.sessions.values() if s["project"]}
    named = set()
    for p in projects:
        last = p.split("/")[-1].lower()
        if last in words or (len(last) >= 5 and last in q["question"].lower()):
            named.add(p)
    ranked = _base_pool(ctx, q, base)
    if not named or len(named) == len(projects):
        return ranked
    inside = [r for r in ranked if ctx.c.sessions[ctx.c.sid[r]]["project"] in named]
    return inside + [r for r in ranked if r not in set(inside)]


MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september "
                                         "october november december".split())}
MONTHS.update({m: i + 1 for i, m in enumerate("janeiro fevereiro março abril maio junho julho agosto setembro "
                                              "outubro novembro dezembro".split())})


def t1_months(question):
    import re as _re
    ms = {MONTHS[w] for w in _re.findall(r"[a-zç]+", question.lower()) if w in MONTHS}
    ms |= {int(m) for m in _re.findall(r"(\d{1,2})\s*月", question) if 1 <= int(m) <= 12}
    return ms


def t1_scope(ctx, q, ranked):
    """Time scoping: sessions started in a month the question names come first."""
    ms = t1_months(q["question"])
    if not ms:
        return ranked
    def month(r):
        s = ctx.c.sessions[ctx.c.sid[r]]["sent_at"]
        return int(s[5:7]) if s else None
    inside = [r for r in ranked if month(r) in ms]
    return inside + [r for r in ranked if r not in set(inside)]


def t2_supersede(ctx, rows):
    """Supersession: a draft is replaced by its latest restatement in the same session."""
    from .structure import latest, successors
    if getattr(ctx, "_succ", None) is None:
        ctx._succ = successors(ctx.c, _st(ctx))
    out = []
    for r in rows:
        r2 = latest(ctx._succ, r)
        if r2 not in out:
            out.append(r2)
    return out


def neighbours(ctx, r, mode):
    """Conventional context windows (no exchange structure): win1 = the adjacent message on each
    side; winp = the nearest prose message before and the two after. Message counts per hit differ
    from E's exchange frame; comparisons with E are made at matched character budgets."""
    c, st = ctx.c, _st(ctx)
    same = lambda x: 0 <= x < len(c) and c.sid[x] == c.sid[r]
    if mode == "win1":
        return [x for x in (r - 1, r + 1) if same(x)]
    out, x = [], r - 1
    while same(x) and not st.prose[x]:
        x -= 1
    if same(x):
        out.append(x)
    x, after = r + 1, 0
    while same(x) and after < 2:
        if st.prose[x]:
            out.append(x)
            after += 1
        x += 1
    return out


def frame_hits(ctx, rows, mode):
    from .structure import exchange_frame
    st = _st(ctx)
    hits = []
    for r in rows:
        if mode == "full":
            hits.append([r] + exchange_frame(ctx.c, st, r))
        elif mode in ("win1", "winp"):
            hits.append([r] + neighbours(ctx, r, mode))
        else:  # report only
            a = ctx.c.ex_start[r]
            rep = st.report.get((ctx.c.sid[r], a)) if a >= 0 else None
            hits.append([r] + ([rep] if rep is not None and rep != r else []))
    return hits


def compose(base="C4", L=(), T=(), E=None, maxp=False):
    """Base pipeline with factors: L in {1,2,3}, T in {1,2}, E in {None, 'full', 'report'}."""
    def arm(ctx, q):
        ranked = _base_pool(ctx, q, base)
        if 3 in L:
            ranked = l3_project(ctx, q, base)
        if 1 in T:
            ranked = t1_scope(ctx, q, ranked)
        seed = []
        if 2 in L:
            s2, _ = l2_identifiers(ctx, q, base)
            seed += s2
        if 1 in L:
            from .structure import exchange_frame
            st = _st(ctx)
            for r in ranked[:10]:
                seed.append(r)
                seed += [x for x in exchange_frame(ctx.c, st, r) if base != "C5" or _prose_ok(ctx, x)]
        pool = _fill(seed, ranked, POOL)
        if maxp:
            t0 = time.time()
            rows = ctx.rr.rerank_maxp(q["question"], pool, [ctx.c.text[r] for r in pool], POOL if 2 in T else K)
            ctx.tick("rerank", t0)
        else:
            rows = rerank(ctx, q, pool, POOL if 2 in T else K)
        if 2 in T:
            rows = t2_supersede(ctx, rows)
        rows = rows[:K]
        return frame_hits(ctx, rows, E) if E else single(rows)
    return arm


for _b in ("C4", "C5"):
    for _name, _kw in {"L1": dict(L=(1,)), "L2": dict(L=(2,)), "L3": dict(L=(3,)), "L123": dict(L=(1, 2, 3)),
                       "T1": dict(T=(1,)), "T2": dict(T=(2,)), "T12": dict(T=(1, 2)),
                       "E": dict(E="full"), "Er": dict(E="report")}.items():
        ARMS[f"{_b}+{_name}"] = compose(_b, **_kw)

# combinations; C7 = C5's prose pool with MaxP reranking
ARMS["C5+W1"] = compose("C5", E="win1")
ARMS["C5+Wp"] = compose("C5", E="winp")
ARMS["C4+W1"] = compose("C4", E="win1")
ARMS["C4+Wp"] = compose("C4", E="winp")
ARMS["C5+L1E"] = compose("C5", L=(1,), E="full")
ARMS["C5+L1Er"] = compose("C5", L=(1,), E="report")
for _name, _kw in {"E": dict(E="full"), "Er": dict(E="report"), "L1": dict(L=(1,)),
                   "L1E": dict(L=(1,), E="full")}.items():
    ARMS[f"C7+{_name}"] = compose("C5", maxp=True, **_kw)


# ------------------------------------------------------------- factor K

def _claims(ctx):
    if getattr(ctx, "_claims", None) is None:
        from .claims import Claims
        ctx._claims = Claims(ctx.c)
    return ctx._claims


def k_pool(ctx, q, base):
    cl = _claims(ctx)
    t0 = time.time()
    hits = cl.search(q["question"], 100)
    ctx.tick("claims", t0)
    via = []
    for i in hits:
        r = cl.items[i][1][0]
        if r not in via:
            via.append(r)
    return rrf(_base_pool(ctx, q, base), via)


def k_arm(base="C4", mode="K1", T=(), E=None):
    def arm(ctx, q):
        cl = _claims(ctx)
        if mode == "K3":
            hits = cl.search(q["question"], POOL)
            texts = [cl.items[i][0] for i in hits]
            t0 = time.time()
            order = ctx.rr.rerank(q["question"], list(range(len(hits))), texts, POOL)
            ctx.tick("rerank", t0)
            rows = []
            for j in order:
                r = cl.items[hits[j]][1][0]
                if r not in rows:
                    rows.append(r)
        else:
            pool = k_pool(ctx, q, base)[:POOL]
            texts = [cl.expanded(r) if mode == "K2" else ctx.c.text[r] for r in pool]
            t0 = time.time()
            rows = ctx.rr.rerank(q["question"], pool, texts, POOL)
            ctx.tick("rerank", t0)
        if 2 in T:
            rows = t2_supersede(ctx, rows)
        rows = rows[:K]
        return frame_hits(ctx, rows, E) if E else single(rows)
    return arm


for _b in ("C4", "C5"):
    for _m in ("K1", "K2", "K3"):
        ARMS[f"{_b}+{_m}"] = k_arm(_b, _m)
ARMS["C5+K1E"] = k_arm("C5", "K1", E="full")
ARMS["C5+K2E"] = k_arm("C5", "K2", E="full")
ARMS["C5+K2Wp"] = k_arm("C5", "K2", E="winp")
