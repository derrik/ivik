"""Audit (read-only, post hoc) of 007 held-out archive: t(9) intervals for headline contrasts; what the 43 rejected answers cited; mix sensitivity."""
from audit_paths import ROOT, OUT, WORK
import sys, gzip, json, collections, statistics, math
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(str(ROOT)); E = R/"samples/experiment-007"
sys.path.insert(0, str(E)); sys.path.insert(0, str(R))
import analyze as A, mechanisms as M
from suite import KNOWN, INFERRED, UNCERTAIN
ANS=(KNOWN,INFERRED); T9=2.262157
W=[]
for d in sorted((E/"runs/heldout").glob("heldout-*")):
    blob=json.loads(gzip.open(d/"items.json.gz").read())
    items={i["id"]:i for i in blob["items"]}
    W.append((d.name,blob,items,[json.loads(l) for l in gzip.open(d/"outputs.jsonl.gz","rt")]))
print("top-level keys of items file:", list(W[0][1].keys()))
it0=next(iter(W[0][2].values())); print("item keys:", list(it0.keys()))
r0=W[0][3][0]; print("row keys:", list(r0.keys())); print("cond keys:", list(r0["conditions"]["package"].keys())); print("L1 keys:", list(r0["conditions"]["package"]["L1"].keys()))
def met(k,cond,sel=lambda i:True):
    return [A.metrics([A.score(items[r["id"]], r["conditions"][cond][k]) for r in rows if sel(items[r["id"]])]) for _,_,items,rows in W]
def t(v):
    m=statistics.mean(v); s=statistics.stdev(v)/math.sqrt(len(v)); return f"{m:+.3f} [{m-T9*s:+.3f},{m+T9*s:+.3f}]"
def b(v):
    x=A.boot(v); return f"[{x['ci95'][0]:+.3f},{x['ci95'][1]:+.3f}]"
for cond in ("package","retrieved"):
    for a,c in (("L1","L0"),("H-full","L1"),("D-ext","L1"),("H-full","D-ext")):
        x,y=met(a,cond),met(c,cond)
        print(cond,f"{a}-{c}", {m:(t([p[m]-q[m] for p,q in zip(x,y)]), b([p[m]-q[m] for p,q in zip(x,y)])) for m in ("decision","unsupported","over_abstention")})
# mix sensitivity: per-cell unsupported rate over non-answerable cells (pooled of 80)
cells=["hedged","conflict","absent","before","link_removed","false_premise"]
for k in ("L0","L1","H-light","H-full","D-ext"):
    n=collections.Counter(); u=collections.Counter()
    for _,_,items,rows in W:
        for r in rows:
            i=items[r["id"]]
            if i["gold"]["status"] in ANS: continue
            n[i["cell"]]+=1; u[i["cell"]]+= r["conditions"]["package"][k]["status"] in ANS
    print(f"{k:8}", {c:f"{u[c]}/{n[c]}" for c in cells})
