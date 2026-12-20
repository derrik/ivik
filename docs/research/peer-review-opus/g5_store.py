"""Audit (read-only, post hoc): 007 arms across delivery conditions from the archived outputs, incl. D-ext over the whole store."""
from audit_paths import ROOT, OUT, WORK
import sys, gzip, json, statistics, math
from pathlib import Path
sys.dont_write_bytecode=True
R=Path(str(ROOT)); E=R/"samples/experiment-007"; sys.path.insert(0,str(E)); sys.path.insert(0,str(R))
import analyze as A
T9=2.262157; W=[]
for d in sorted((E/"runs/heldout").glob("heldout-*")):
    items={i["id"]:i for i in json.loads(gzip.open(d/"items.json.gz").read())["items"]}
    W.append((items,[json.loads(l) for l in gzip.open(d/"outputs.jsonl.gz","rt")]))
def met(k,cond): return [A.metrics([A.score(items[r["id"]], r["conditions"][cond][k]) for r in rows]) for items,rows in W]
def t(v):
    m=statistics.mean(v); s=statistics.stdev(v)/math.sqrt(len(v)); return f"{m:+.3f} [{m-T9*s:+.3f},{m+T9*s:+.3f}]"
def b(v): x=A.boot(v); return f"{x['estimate']:.3f} [{x['ci95'][0]:.3f},{x['ci95'][1]:.3f}]"
for cond,arms in (("package",("L1","H-full","D-ext","D-ext-qp")),("retrieved",("L1","H-full","D-ext","D-ext-qp")),("store",("D-ext","D-ext-qp"))):
    for k in arms:
        m=met(k,cond); print(f"{cond:10}{k:10}",{x:b([y[x] for y in m]) for x in ("decision","unsupported","over_abstention")})
s=met("D-ext","store")
for k,c in (("H-full","retrieved"),("L1","retrieved"),("L1","package"),("H-full","package")):
    m=met(k,c); print("store D-ext minus",c,k,{x:t([p[x]-q[x] for p,q in zip(s,m)]) for x in ("decision","unsupported","over_abstention")})
s=met("D-ext-qp","store")
for k,c in (("H-full","retrieved"),("L1","retrieved"),("L1","package")):
    m=met(k,c); print("store D-ext-qp minus",c,k,{x:t([p[x]-q[x] for p,q in zip(s,m)]) for x in ("decision","unsupported","over_abstention")})
