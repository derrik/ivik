"""Audit (read-only) of 007 held-out outputs: recompute headline rates; compute the verifier with the LLM question parser
from already-archived outputs (no model calls); ablations inside H-full; coverage/selectivity; dominance."""
from audit_paths import ROOT, OUT, WORK
import sys, gzip, json, statistics, random, collections
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(str(ROOT)); E = R/"samples/experiment-007"
sys.path.insert(0, str(E)); sys.path.insert(0, str(R))
import analyze as A, mechanisms as M
from suite import KNOWN, INFERRED, UNCERTAIN
ANS = (KNOWN, INFERRED)
worlds = []
for d in sorted((E/"runs/heldout").glob("heldout-*")):
    items = {i["id"]: i for i in json.loads(gzip.open(d/"items.json.gz").read())["items"]}
    rows = [json.loads(l) for l in gzip.open(d/"outputs.jsonl.gz", "rt")]
    worlds.append((d.name, items, rows))
print("worlds", len(worlds), "items", sum(len(w[1]) for w in worlds))
def same(a, b): return a is not None and b is not None and M.key(a) == M.key(b)
def hfull_with(light, d, item):
    if light["status"] not in ANS: return dict(light)
    # ledger alias canonicalisation is not archived: treat as agreeing if names match, or both are accepted gold values
    if d["status"] in ANS and (same(d["value"], light["value"]) or (A.accepted(d["value"], item["gold"]) and A.accepted(light["value"], item["gold"]))):
        return dict(light)
    return dict(light, status=d["status"] if d["status"] not in ANS else UNCERTAIN, value=None)
def ev(get, cond="package", sel=lambda it: True):
    out = collections.defaultdict(list)
    for n, items, rows in worlds:
        sc = [A.score(items[r["id"]], get(r["conditions"][cond], items[r["id"]])) for r in rows if sel(items[r["id"]])]
        m = A.metrics(sc)
        for k in ("decision", "unsupported", "over_abstention", "wrong_value", "answer_accuracy"): out[k].append(m[k])
    return out
def f(v):
    b = A.boot(v); return f"{b['estimate']:.3f} [{b['ci95'][0]:.3f},{b['ci95'][1]:.3f}]"
G = {"L0": lambda c, i: c["L0"], "L1": lambda c, i: c["L1"], "H-light": lambda c, i: c["H-light"], "H-full (archived)": lambda c, i: c["H-full"],
     "H-full (re-derived)": lambda c, i: hfull_with(c["H-light"], c["D-ext"], i), "H-full, LLM question parser": lambda c, i: hfull_with(c["H-light"], c["D-ext-qp"], i),
     "L1+D-ext w/o H-light gate": lambda c, i: hfull_with(c["L1"], c["D-ext"], i),
     "D-ext": lambda c, i: c["D-ext"], "D-ext-qp": lambda c, i: c["D-ext-qp"]}
for cond in ("package", "retrieved"):
    print(f"\n== {cond}\n{'mechanism':34}{'decision':24}{'unsupported':24}{'over-abstention':24}{'wrong value on answerable':24}")
    res = {}
    for k, g in G.items():
        m = ev(g, cond); res[k] = m; print(f"{k:34}{f(m['decision']):24}{f(m['unsupported']):24}{f(m['over_abstention']):24}{f(m['wrong_value']):24}")
    for a, b in (("H-full (archived)", "D-ext"), ("H-full, LLM question parser", "D-ext-qp"), ("H-full, LLM question parser", "H-full (archived)")):
        print("   ", a, "-", b, {k: f([x-y for x, y in zip(res[a][k], res[b][k])]) for k in ("decision", "unsupported", "over_abstention")})
print("\n== unsupported answers by cell (pooled counts), package")
cells = ["hedged", "conflict", "absent", "before", "link_removed", "false_premise"]
for k in ("L0", "L1", "H-full (archived)", "H-full, LLM question parser", "D-ext", "D-ext-qp"):
    c = collections.Counter()
    for n, items, rows in worlds:
        for r in rows:
            it = items[r["id"]]
            if it["gold"]["status"] not in ANS and G[k](r["conditions"]["package"], it)["status"] in ANS: c[it["cell"]] += 1
    print(f"{k:34}", {x: c[x] for x in cells}, "total", sum(c.values()), "/ 480")
print("\n== ablation effect vs. share of the benchmark owned by the dedicated cell")
print("   each non-answerable cell is 1/6 =", round(1/6, 4), "of the unsupported denominator;  80/865 =", round(80/865, 4), "of decisions")
print("\n== token budget / schema differences L0 vs L1:", M.L0_MAX_TOKENS, M.L1_MAX_TOKENS, list(M.L0_SCHEMA["properties"]), list(M.L1_SCHEMA["properties"]))
to = collections.defaultdict(list)
for n, items, rows in worlds:
    for r in rows:
        for k in ("L0", "L1"): to[k].append(r["conditions"]["package"][k]["tokens"][1])
print("   output tokens median:", {k: statistics.median(v) for k, v in to.items()})
