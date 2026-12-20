"""Audit (read-only): Alpha.1 recompute with world-cluster and t(4) intervals; the value-only control; per-cell; also the first Alpha."""
from audit_paths import ROOT, OUT, WORK
import gzip,json,collections,statistics,math,random
D=str(ROOT)+"/ivik_alpha/research/probes-alpha1/"
rows=[json.loads(l) for l in gzip.open(D+"rows.jsonl.gz","rt")]
ok={}; cell={}
for r in rows: ok[(r["arm"],r["backend"],r["item"])]=r["label"]=="correct"; cell[r["item"]]=r["cell"]
items=sorted(cell); world=lambda i:i.split("-")[0]
worlds=sorted({world(i) for i in items}); print("items",len(items),"worlds",worlds,[sum(world(i)==w for i in items) for w in worlds])
def con(a,b,idx=items):
    d={i:ok[(*a,i)]-ok[(*b,i)] for i in idx}; v=list(d.values()); m=sum(v)/len(v); r=random.Random(5); n=len(v)
    bs=sorted(sum(v[r.randrange(n)] for _ in range(n))/n for _ in range(4000))
    per=[statistics.mean([d[i] for i in idx if world(i)==w]) for w in worlds]; se=statistics.stdev(per)/math.sqrt(len(per)); mm=statistics.mean(per)
    return f"{100*m:+.1f} item-boot [{100*bs[100]:+.1f},{100*bs[3899]:+.1f}]  world t(4) [{100*(mm-2.776*se):+.1f},{100*(mm+2.776*se):+.1f}]  per world {[round(100*x) for x in per]}"
P=[(("base","c2"),("base","text")),(("base","c2"),("base","untrained")),(("ledger_r","text"),("base","text")),(("ledger_r","c2"),("base","c2")),(("ledger_v+rules","c2"),("base","c2")),(("ledger_v+rules","c2"),("ledger_v+rules","untrained")),(("ledger_v+rules","text"),("base","text"))]
for a,b in P: print(f"{'/'.join(a):24} - {'/'.join(b):24}",con(a,b))
print("\nper cell (correct of n): base text | roles text | values text | base c2 | values c2 | values untrained")
cs=sorted(set(cell.values()))
for c in cs:
    ii=[i for i in items if cell[i]==c]
    print(f"  {c:22} n={len(ii):3}",[sum(ok[(a,b,i)] for i in ii) for a,b in (("base","text"),("ledger_r","text"),("ledger_v+rules","text"),("base","c2"),("ledger_v+rules","c2"),("ledger_v+rules","untrained"))])
