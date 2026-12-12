"""006.7 phase 2: knowledge-reuse cost simulator.

The simulator replays a query stream through five delivery arms with
bounded, tiered caches. Each operation is charged the time that the
measured cost model (``costmodel.py``, Weaver GPU) predicts for it.

    reuse.py COSTMODEL.json TRACE.json OUT.json [--grid default|validate]

**Arms.** In every arm, ``N`` is the bundle's document tokens, ``H`` the
36-token header and ``Lq`` the question tokens.

| Arm | Hit | Miss |
|---|---|---|
| ``text`` | — | prefill ``H + N + Lq`` |
| ``exact`` | the bundle's KV, keyed by its exact ordered document list | full bundle prefill |
| ``radix`` | the longest cached document-aligned prefix (a radix tree at document granularity, as vLLM APC / SGLang RadixAttention) | prefill of the remaining documents, given the prefix |
| ``radix-canon`` | as ``radix``, with each bundle reordered by a global key | as ``radix`` |
| ``modular`` | per-document artifacts | per-document compile (learned compiler); every query re-rotates and concatenates (``assemble``) |

``radix-canon`` has two keys: document name, and popularity over the
whole stream (an oracle, the strongest control).

**Every arm** finishes with the question prefill given its full
knowledge context.

**Tiers.** All caching arms share the same scheme:
- a GPU byte budget and a host byte budget, each LRU;
- GPU evictions demote to the host when the host has a budget;
- optionally a *store* holding every artifact ever built, at a given
  read bandwidth.

A miss that the store can serve costs the cheaper of the fetch and the
recompute. With ``prewarm``, the store already holds every artifact the
stream will need: a cold replica beside a warm shared store.

**Copies.**
- ``--copy paged`` (the default): exact and radix hits use their KV in
  place, as a paged-attention server would, with no copy charged.
  Modular is always charged its measured assembly.
- ``--copy hf``: also charge the copies this HF-transformers
  implementation makes on every query: the DynamicCache build (exact,
  modular), and for radix the prefix/new concatenation as well.
  Validation against ``realrun.py`` uses this. The append copy inside a
  forward pass with a past is part of the measured prefill, for every
  arm.

**Revisions** change a document's version. Every key is content
addressed, so stale artifacts simply stop hitting and age out of the
LRU.

**Decode** is the same for every arm at equal KV length, so it is not
simulated. Time to first token is the metric.
"""

import argparse
import collections
import json
import math
import random
import statistics

LAYERS, KV_HEADS, HEAD_DIM = 36, 8, 128
BPT = LAYERS * 2 * KV_HEADS * HEAD_DIM * 2      # bf16 K+V bytes per token
HEADER = 36
GB = 1e9


def _lin(xs, ys, x):
    """Piecewise-linear interpolation; linear extrapolation from the two
    end points; never below 1% of the nearest measured value."""
    if len(xs) == 1:
        return ys[0]
    i = 1
    while i < len(xs) - 1 and x > xs[i]:
        i += 1
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    floor = 0.01 * (ys[0] if x < xs[0] else ys[-1] if x > xs[-1] else 0)
    return max(y, floor, 0.0)


def _grid(raw, outer, inner):
    rows = {}
    for r in raw:
        rows.setdefault(r[outer], []).append((r[inner], r["s"]))
    return [(o, [a for a, _ in sorted(v)], [b for _, b in sorted(v)])
            for o, v in sorted(rows.items())]


def _interp2(grid, o, x):
    """Interpolate along ``inner`` within each measured ``outer`` row,
    then linearly across rows."""
    outs = [g[0] for g in grid]
    vals = [_lin(g[1], g[2], x) for g in grid]
    return _lin(outs, vals, o)


# -- cost model -------------------------------------------------------------
class Cost:
    """Fitted cost functions from ``costmodel.py`` output (seconds)."""

    def __init__(self, d):
        self.d = d
        self.pf = d["fits"]["prefill"]          # a, b, c, e (reported only)
        self.cp = d["fits"]["compile"]          # a, b
        self.cpb = d["fits"].get("compile_batched")   # a, b (per batch)
        self.asm = d["fits"]["assemble"]        # a, b, c (reported only)
        # 006.7 dev change: prefill and assembly use piecewise-linear
        # interpolation on the measured grid. The parametric fits missed
        # by up to 52% (prefill) and 172% (assembly, negative at small k).
        self.pf_grid = _grid(d["raw"]["prefill"], "p", "n")
        self.asm_grid = _grid(d["raw"]["assemble"], "k", "N")
        self.cat = d["fits"]["copy"]            # a, b (per byte)
        self.h2d_bw = d["h2d_pinned_Bps"]
        self.h2d_lat = d["h2d_latency_s"]
        self.nvme_bw = d["nvme_read_Bps"]

    def prefill(self, n, p):
        return _interp2(self.pf_grid, p, n)

    def compile(self, n):
        a, b = self.cp
        return a + b * n

    BATCH = 16

    def compile_marginal(self, n):
        """Added cost of one more document in a compile call."""
        return self.cpb[1] * n if self.cpb else self.compile(n)

    def compile_many(self, ns):
        """Compile the missing documents, in batches of 16 if batched
        compilation is in use."""
        if not ns:
            return 0.0
        if self.cpb:
            a, b = self.cpb
            return a * math.ceil(len(ns) / self.BATCH) + b * sum(ns)
        return sum(self.compile(n) for n in ns)

    def assemble(self, k, ntok):
        return _interp2(self.asm_grid, k, ntok)

    def copy(self, nbytes):
        a, b = self.cat
        return a + b * nbytes

    def h2d(self, nbytes):
        """Bring one cached item to the GPU (per-item fit if measured)."""
        f = self.d["fits"].get("promote")
        if f:
            return f[0] + f[1] * nbytes
        return self.h2d_lat + nbytes / self.h2d_bw

    def demote(self, items, nbytes, copy):
        """GPU -> host copies of ``items`` evicted items. ``hf`` mode
        allocates pinned memory per item, as realrun.py does; ``paged``
        mode copies into a preallocated pinned pool."""
        f = self.d["fits"].get("demote_pin" if copy == "hf"
                               else "demote_prealloc")
        if f:
            return f[0] * items + f[1] * nbytes
        return self.h2d(nbytes)

    def fetch(self, nbytes, store):
        """Store → GPU."""
        if store == "nvme":
            return nbytes / self.nvme_bw + self.h2d(nbytes)
        gbit = float(store.rstrip("G"))
        return 5e-4 + nbytes * 8 / (gbit * 1e9) + self.h2d(nbytes)


# -- tiered LRU -------------------------------------------------------------
class Tiers:
    """Byte-budgeted GPU and host LRU tiers, plus an optional store.

    ``moved(key, src, dst)`` is called on every placement change, with
    tiers "gpu", "host" or None. ``realrun.py`` uses it to move real
    tensors, so the real run makes exactly the simulator's decisions.
    """

    def __init__(self, gpu, host, store=None, prewarm=(), moved=None):
        self.budget = {"gpu": gpu, "host": host}
        self.t = {"gpu": collections.OrderedDict(),
                  "host": collections.OrderedDict()}
        self.used = {"gpu": 0, "host": 0}
        self.peak = {"gpu": 0, "host": 0}
        self.store = store
        self.stored = set(prewarm) if store else set()
        self.stats = collections.Counter()
        self.moved = moved or (lambda key, src, dst: None)

    def where(self, key):
        for tier in ("gpu", "host"):
            if key in self.t[tier]:
                return tier
        if key in self.stored:
            return "store"
        return None

    def _evict(self, tier, pinned):
        t = self.t[tier]
        while self.used[tier] > self.budget[tier]:
            victim = next((k for k in t if k not in pinned), None)
            if victim is None:
                raise MemoryError("pinned set exceeds %s budget" % tier)
            size = t.pop(victim)
            self.used[tier] -= size
            if (tier == "gpu" and self.budget["host"] > 0
                    and size <= self.budget["host"]):
                self.stats["demoted_bytes"] += size
                self.stats["demoted"] += 1
                self.t["host"][victim] = size
                self.used["host"] += size
                self.moved(victim, "gpu", "host")
                self._evict("host", pinned)
                self.peak["host"] = max(self.peak["host"],
                                        self.used["host"])
            else:
                self.stats["dropped"] += 1
                self.moved(victim, tier, None)

    def put_gpu(self, key, size, pinned):
        if size > self.budget["gpu"]:
            raise MemoryError("artifact larger than GPU budget")
        src = None
        for tier in ("gpu", "host"):
            if key in self.t[tier]:
                self.used[tier] -= self.t[tier].pop(key)
                src = tier
        self.t["gpu"][key] = size
        self.used["gpu"] += size
        self.moved(key, src, "gpu")
        self._evict("gpu", pinned)
        self.peak["gpu"] = max(self.peak["gpu"], self.used["gpu"])
        if self.store:
            self.stored.add(key)

    def touch(self, key):
        for tier in ("gpu", "host"):
            if key in self.t[tier]:
                self.t[tier].move_to_end(key)


# -- arms -------------------------------------------------------------------
def arm_text(cost, q, state, opts):
    n = HEADER + sum(q["tok"]) + q["q_tokens"]
    return cost.prefill(n, 0)


def _obtain(cost, tiers, key, size, recompute, pinned):
    """Make ``key`` GPU-resident; returns (seconds, how)."""
    where = tiers.where(key)
    if where == "gpu":
        tiers.touch(key)
        return 0.0, "gpu"
    if where == "host":
        tiers.stats["h2d_bytes"] += size
        t = cost.h2d(size)
        tiers.put_gpu(key, size, pinned)
        return t, "host"
    if where == "store":
        fetch = cost.fetch(size, tiers.store)
        if fetch < recompute:
            tiers.stats["store_bytes"] += size
            tiers.put_gpu(key, size, pinned)
            return fetch, "store"
    tiers.put_gpu(key, size, pinned)
    return recompute, "miss"


def arm_exact(cost, q, tiers, opts):
    ntok = sum(q["tok"])
    key = ("exact",) + tuple(q["keys"])
    size = (HEADER + ntok) * BPT
    t, how = _obtain(cost, tiers, key, size,
                     cost.prefill(HEADER + ntok, 0), {key})
    tiers.stats[how] += 1
    if how == "miss":
        tiers.stats["computed_tokens"] += ntok
        if opts["copy"] == "paged":
            # A serving engine fills its prefix cache during the one
            # forward pass over the whole prompt (the header is shared).
            return cost.prefill(ntok + q["q_tokens"], HEADER)
    if opts["copy"] == "hf":
        t += cost.copy(size)            # DynamicCache build, hit or miss
    return t + cost.prefill(q["q_tokens"], HEADER + ntok)


def arm_radix(cost, q, tiers, opts, order=None):
    keys, tok = list(q["keys"]), list(q["tok"])
    if order is not None:
        idx = sorted(range(len(keys)), key=lambda i: order(keys[i]))
        keys, tok = [keys[i] for i in idx], [tok[i] for i in idx]
    path = [("radix",) + tuple(keys[:i + 1]) for i in range(len(keys))]
    pinned = set(path)
    # The cached prefix, node by node, with each node's cost to bring it
    # to the GPU.
    avail = []
    for i, node in enumerate(path):
        where = tiers.where(node)
        if where is None:
            break
        size = tok[i] * BPT
        avail.append((where, 0.0 if where == "gpu" else
                      cost.h2d(size) if where == "host" else
                      cost.fetch(size, tiers.store)))
    # Optimal policy: reuse the first r cached nodes, where r minimises
    # their transfer plus one prefill of the remaining documents.
    # Paged: the remaining documents and the question are one forward
    # pass, as in a serving engine; hf: two passes, as realrun.py does.
    merged = opts["copy"] == "paged"
    best_r, best, acc = 0, None, 0.0
    for r in range(len(avail) + 1):
        if r:
            acc += avail[r - 1][1]
        rest = sum(tok[r:])
        if merged:
            c = acc + cost.prefill(rest + q["q_tokens"],
                                   HEADER + sum(tok[:r]))
        else:
            c = acc + (cost.prefill(rest, HEADER + sum(tok[:r])) if rest
                       else 0.0)
        if best is None or c < best:
            best_r, best = r, c
    r = best_r
    for i in range(r):
        where = avail[i][0]
        if where == "host":
            tiers.stats["h2d_bytes"] += tok[i] * BPT
        elif where == "store":
            tiers.stats["store_bytes"] += tok[i] * BPT
        if where == "gpu":
            tiers.touch(path[i])
        else:
            tiers.put_gpu(path[i], tok[i] * BPT, pinned)
    tiers.stats["computed_tokens"] += sum(tok[r:])
    for i in range(r, len(path)):
        tiers.put_gpu(path[i], tok[i] * BPT, pinned)
    # Parents most recent, so LRU evicts leaves first.
    for node in reversed(path):
        tiers.touch(node)
    tiers.stats["full_hit" if r == len(path) else
                ("partial" if r else "miss")] += 1
    tiers.stats["reused_docs"] += r
    ntok = sum(tok)
    t = best
    if opts["copy"] == "hf":
        # Concatenating prefix and new KV, then the DynamicCache build.
        t += 2 * cost.copy((HEADER + ntok) * BPT)
    if merged:
        return t
    return t + cost.prefill(q["q_tokens"], HEADER + ntok)


def arm_modular(cost, q, tiers, opts):
    pinned = {("doc", k) for k in q["keys"]}
    t, misses = 0.0, []
    for k, n in zip(q["keys"], q["tok"]):
        key, size = ("doc", k), n * BPT
        dt, how = _obtain(cost, tiers, key, size,
                          cost.compile_marginal(n), pinned)
        tiers.stats[how] += 1
        if how == "miss":
            misses.append(n)
        else:
            t += dt
    t += cost.compile_many(misses)
    tiers.stats["computed_tokens"] += sum(misses)
    ntok = sum(q["tok"])
    t += cost.assemble(len(q["keys"]), ntok)
    if opts["copy"] == "hf":
        t += cost.copy((HEADER + ntok) * BPT)   # DynamicCache build
    return t + cost.prefill(q["q_tokens"], HEADER + ntok)


# -- streams ----------------------------------------------------------------
def ivik_stream(trace, retriever, width, mode, seed, repeat=0.0,
                revise=0.0, limit=None):
    rng = random.Random(seed)
    version = collections.Counter()
    worlds = {w["seed"]: w for w in trace["worlds"]}
    items = [(w["seed"], q) for w in trace["worlds"] for q in w["questions"]]
    if mode == "sessions":
        by = collections.defaultdict(list)
        for s, q in items:
            by[s].append((s, q))
        items = []
        for s in sorted(by):
            rng.shuffle(by[s])
            items += by[s]
    else:
        rng.shuffle(items)
    out, recent = [], []
    for s, q in items:
        if revise and out and len(out) % 100 == 0:
            names = sorted(worlds[s]["documents"])
            for name in rng.sample(names, max(1, round(revise *
                                                       len(names)))):
                version[(s, name)] += 1
        if limit and len(out) >= limit:
            break
        if repeat and recent and rng.random() < repeat:
            out.append(dict(rng.choice(recent)))
            continue
        docs = q["bundles"][retriever][:width]
        item = {"keys": ["%d/%s@%d" % (s, d, version[(s, d)])
                         for d in docs],
                "names": ["%d/%s" % (s, d) for d in docs],
                "tok": [worlds[s]["documents"][d]["tokens"] for d in docs],
                "q_tokens": q["q_tokens"], "question": q.get("question")}
        out.append(item)
        recent = (recent + [item])[-20:]
    return out


def synthetic_stream(trace, kind, width, n, seed, library=400, s=1.1):
    rng = random.Random(seed)
    lengths = [d["tokens"] for w in trace["worlds"]
               for d in w["documents"].values()]
    tok = [rng.choice(lengths) for _ in range(library)]
    weights = [1.0 / (i + 1) ** s for i in range(library)] \
        if kind == "zipf" else [1.0] * library
    out = []
    for _ in range(n):
        chosen = set()
        while len(chosen) < width:
            chosen.add(rng.choices(range(library), weights)[0])
        docs = list(chosen)
        rng.shuffle(docs)
        out.append({"keys": ["s%d@0" % d for d in docs],
                    "names": ["s%d" % d for d in docs],
                    "tok": [tok[d] for d in docs], "q_tokens": 24})
    return out


# -- driver -----------------------------------------------------------------
ARMS = ("text", "exact", "radix", "radix-canon-name", "radix-canon-pop",
        "modular")


def make_order(arm, stream):
    if arm == "radix-canon-name":
        return lambda k: k.rsplit("@", 1)[0]
    if arm == "radix-canon-pop":
        freq = collections.Counter(n for q in stream for n in q["names"])
        rank = {n: (-c, n) for n, c in freq.items()}
        return lambda k: rank[k.rsplit("@", 1)[0]]
    return None


def simulate(cost, stream, arm, gpu, host, store=None, prewarm=False,
             copy="paged"):
    opts = {"copy": copy}
    pre = ()
    if prewarm and store:
        pre = set()
        for q in stream:
            pre |= {("doc", k) for k in q["keys"]}
            pre.add(("exact",) + tuple(q["keys"]))
    tiers = Tiers(gpu, host, store, pre)
    order = make_order(arm, stream)
    if prewarm and store and arm.startswith("radix"):
        for q in stream:
            keys = list(q["keys"])
            if order:
                keys = sorted(keys, key=order)
            for i in range(len(keys)):
                tiers.stored.add(("radix",) + tuple(keys[:i + 1]))
    times = []
    for q in stream:
        demoted = tiers.stats["demoted_bytes"]
        demoted_n = tiers.stats["demoted"]
        if arm == "text":
            t = arm_text(cost, q, tiers, opts)
        elif arm == "exact":
            t = arm_exact(cost, q, tiers, opts)
        elif arm.startswith("radix"):
            t = arm_radix(cost, q, tiers, opts, order)
        else:
            t = arm_modular(cost, q, tiers, opts)
        if tiers.stats["demoted_bytes"] > demoted:   # GPU -> host copies
            t += cost.demote(tiers.stats["demoted"] - demoted_n,
                             tiers.stats["demoted_bytes"] - demoted,
                             opts["copy"])
        times.append(t)
    times_sorted = sorted(times)
    return {"arm": arm, "queries": len(times), "total_s": sum(times),
            "mean_ms": 1e3 * statistics.mean(times),
            "p50_ms": 1e3 * times_sorted[len(times) // 2],
            "p95_ms": 1e3 * times_sorted[min(len(times) - 1,
                                             math.ceil(0.95 * len(times))
                                             - 1)],
            "peak_gpu_GB": tiers.peak["gpu"] / GB,
            "peak_host_GB": tiers.peak["host"] / GB,
            "stats": dict(tiers.stats), "times": times}


def default_grid(trace):
    """The scenarios reported in RESULTS (fixed before held-out)."""
    grid = []
    for retr in trace["retrievers"]:
        for width in (6, 24, 48):
            for mode in ("sessions", "interleaved"):
                for repeat in (0.0, 0.3):
                    for revise in (0.0, 0.05):
                        grid.append({"stream": "ivik", "retriever": retr,
                                     "width": width, "mode": mode,
                                     "repeat": repeat, "revise": revise})
    for kind in ("zipf", "uniform"):
        for width in (6, 24, 48):
            grid.append({"stream": kind, "width": width})
    return grid


def build(trace, sc, seed=20261211):
    if sc["stream"] == "ivik":
        return ivik_stream(trace, sc["retriever"], sc["width"], sc["mode"],
                           seed, sc.get("repeat", 0.0),
                           sc.get("revise", 0.0), sc.get("limit"))
    return synthetic_stream(trace, sc["stream"], sc["width"],
                            sc.get("n", 1000), seed)


CAPACITY = [  # (label, gpu bytes, host bytes, store, prewarm)
    ("gpu1", 1 * GB, 0, None, False),
    ("gpu4", 4 * GB, 0, None, False),
    ("gpu8", 8 * GB, 0, None, False),
    ("gpu4+host32", 4 * GB, 32 * GB, None, False),
    ("cold+nvme", 4 * GB, 0, "nvme", True),
    ("cold+10G", 4 * GB, 0, "10G", True),
    ("cold+1G", 4 * GB, 0, "1G", True),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("costmodel")
    ap.add_argument("trace")
    ap.add_argument("out")
    ap.add_argument("--copy", default="paged", choices=("paged", "hf"))
    ap.add_argument("--scenarios", default=None,
                    help="JSON list of scenarios (default: default_grid)")
    ap.add_argument("--capacity", default=None,
                    help="comma list of CAPACITY labels (default: all)")
    ap.add_argument("--keep-times", action="store_true")
    args = ap.parse_args()
    cost = Cost(json.load(open(args.costmodel)))
    trace = json.load(open(args.trace))
    grid = (json.load(open(args.scenarios)) if args.scenarios
            else default_grid(trace))
    caps = [c for c in CAPACITY if not args.capacity
            or c[0] in args.capacity.split(",")]
    rows = []
    for sc in grid:
        stream = build(trace, sc)
        for label, gpu, host, store, prewarm in caps:
            for arm in ARMS:
                if arm == "text" and label != caps[0][0]:
                    continue        # text has no cache
                try:
                    r = simulate(cost, stream, arm, gpu, host, store,
                                 prewarm, args.copy)
                except MemoryError as exc:
                    r = {"arm": arm, "error": str(exc)}
                if not args.keep_times:
                    r.pop("times", None)
                r.update({"scenario": sc, "capacity": label})
                rows.append(r)
        best = {}
        for r in rows:
            if r["scenario"] is sc and "total_s" in r:
                best.setdefault(r["capacity"], {})[r["arm"]] = r["total_s"]
        print(json.dumps(sc), {c: {a: round(v, 2) for a, v in d.items()}
                               for c, d in best.items()}, flush=True)
    with open(args.out, "w") as handle:
        json.dump({"copy": args.copy, "rows": rows}, handle)


if __name__ == "__main__":
    main()
