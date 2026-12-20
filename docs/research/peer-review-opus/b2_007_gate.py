from audit_paths import ROOT, OUT, WORK
import sys, gzip, json, collections
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(str(ROOT)); E = R/"samples/experiment-007"
sys.path.insert(0, str(E)); sys.path.insert(0, str(R))
import analyze as A, mechanisms as M
from suite import KNOWN, INFERRED, UNCERTAIN
ANS = (KNOWN, INFERRED)
W = []
for d in sorted((E/"runs/heldout").glob("heldout-*")):
    items = {i["id"]: i for i in json.loads(gzip.open(d/"items.json.gz").read())["items"]}
    W.append((items, [json.loads(l) for l in gzip.open(d/"outputs.jsonl.gz", "rt")]))
def gate(reader, d, strict, item):
    if reader["status"] not in ANS: return reader
    ok = d["status"] in ANS and (M.key(d["value"]) == M.key(reader["value"]) or (not strict and A.accepted(d["value"], item["gold"]) and A.accepted(reader["value"], item["gold"])))
    return reader if ok else dict(reader, status=d["status"] if d["status"] not in ANS else UNCERTAIN, value=None)
def f(v): b = A.boot(v); return f"{b['estimate']:.3f} [{b['ci95'][0]:.3f},{b['ci95'][1]:.3f}]"
arms = {"H-full archived": lambda c, i: c["H-full"],
  "L1 gated by ledger only, STRICT name match": lambda c, i: gate(c["L1"], c["D-ext"], True, i),
  "L1 gated by ledger only, alias-tolerant": lambda c, i: gate(c["L1"], c["D-ext"], False, i),
  "same with LLM question parser, STRICT": lambda c, i: gate(c["L1"], c["D-ext-qp"], True, i)}
for cond in ("package", "retrieved"):
    print("==", cond); base = None
    for k, g in arms.items():
        ms = [A.metrics([A.score(items[r["id"]], g(r["conditions"][cond], items[r["id"]])) for r in rows]) for items, rows in W]
        base = base or ms
        print(f"  {k:46}", " ".join(f"{m}={f([x[m] for x in ms])}" for m in ("decision", "unsupported", "over_abstention")))
        if ms is not base: print(" "*10, "minus H-full:", {m: f([x[m]-y[m] for x, y in zip(ms, base)]) for m in ("decision", "unsupported", "over_abstention")})
# where do H-full's over-abstentions come from (archived gates)
c = collections.Counter(); tot = 0
for items, rows in W:
    for r in rows:
        it = items[r["id"]]
        if it["gold"]["status"] in ANS:
            tot += 1; g = r["conditions"]["package"]["H-full"].get("gate", "")
            if r["conditions"]["package"]["H-full"]["status"] not in ANS:
                c["L1 itself abstained" if g == "pass-through" else ("citation to a later-dated sentence" if g == "cites-invisible" else ("other citation gate" if not g.startswith("contract") else "ledger disagreement"))] += 1
print("answerable items", tot, "H-full abstentions by cause:", dict(c), "=", sum(c.values()))
# did the L1 answers killed by the 'cites-invisible' gate have the right value, and did D-ext agree?
n = ok = dext = 0
for items, rows in W:
    for r in rows:
        it = items[r["id"]]; p = r["conditions"]["package"]
        if it["gold"]["status"] in ANS and p["H-full"].get("gate") == "cites-invisible":
            n += 1; ok += A.accepted(p["L1"]["value"], it["gold"]); dext += (p["D-ext"]["status"] in ANS and A.accepted(p["D-ext"]["value"], it["gold"]))
print(f"answers rejected only because a citation is later-dated: {n}; value correct {ok}; ledger also gave the correct value {dext}")
cells = collections.Counter(items[r["id"]]["cell"] for items, rows in W for r in rows if r["conditions"]["package"]["H-full"].get("gate") == "cites-invisible" and items[r["id"]]["gold"]["status"] in ANS); print(dict(cells))
