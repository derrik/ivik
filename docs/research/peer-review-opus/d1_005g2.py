"""Audit (read-only): 005G.2 per-category strict accuracy with world-cluster intervals. Archived rows only."""
from audit_paths import ROOT, OUT, WORK
import gzip, json, glob, os, random, statistics, math, collections
B=str(ROOT)+"/samples/experiment-005/005g/llm/runs"
def load(run):
    out={}
    for f in sorted(glob.glob(f"{B}/{run}/worlds/*/result.json.gz")):
        d=json.load(gzip.open(f)); out[d["seed"]]=d["arms"]
    return out
local=load("heldout"); paid=load("paid-p2-read"); fr=load("paid-p1-extract")
print("worlds",len(local),len(paid),len(fr)); print("frontier-extract arms",list(next(iter(fr.values())).keys()))
def contrast(arms_a,a,arms_b,b,sel,key="strict",reps=5000,seed=20261207):
    per=[]; num=[0,0,0]
    for s in sorted(arms_a):
        A={r["id"]:r for r in arms_a[s][a]["rows"] if sel(r)}; Bb={r["id"]:r for r in arms_b[s][b]["rows"] if sel(r)}
        assert A.keys()==Bb.keys()
        if not A: continue
        x=sum(A[i][key] for i in A); y=sum(Bb[i][key] for i in A); per.append((x-y)/len(A)); num[0]+=x; num[1]+=y; num[2]+=len(A)
    m=statistics.mean(per); r=random.Random(seed); n=len(per)
    bs=sorted(sum(per[r.randrange(n)] for _ in range(n))/n for _ in range(reps))
    se=statistics.stdev(per)/math.sqrt(n); t=2.262
    return f"{num[0]}/{num[2]} vs {num[1]}/{num[2]}  diff {m:+.3f} boot95 [{bs[int(.025*reps)]:+.3f},{bs[int(.975*reps)-1]:+.3f}] t(9)95 [{m-t*se:+.3f},{m+t*se:+.3f}]"
ans=lambda r:r["answerable"]
corr=lambda r:r["category"]=="correction"
notcorr=lambda r:r["answerable"] and r["category"]!="correction"
print("\nALL answerable, local reader"); 
for a,b in (("connected-local-llm","raw-bm25"),("connected-local-llm","raw-bge"),("connected-local-llm","normalized-local-llm"),("connected-local-llm","connected-oracle"),("connected-oracle","raw-bge")):
    print(f"  {a} - {b}:",contrast(local,a,local,b,ans))
print("\nCORRECTION category, local reader")
for a,b in (("connected-local-llm","raw-bm25"),("connected-local-llm","raw-bge"),("connected-oracle","raw-bm25"),("connected-oracle","raw-bge"),("normalized-oracle","raw-bge")):
    print(f"  {a} - {b}:",contrast(local,a,local,b,corr), "| factual", contrast(local,a,local,b,corr,"factual").split("  diff")[0])
print("CORRECTION category, Sonnet reader")
for a,b in (("connected-local-llm","raw-bm25"),("connected-local-llm","raw-bge")):
    print(f"  {a} - {b}:",contrast(paid,a,paid,b,corr))
print("CORRECTION, frontier extraction (local reader) vs raw BGE (local reader)")
print("  connected-frontier:",contrast(fr,"connected-frontier",local,"raw-bge",corr))
print("\nALL except correction")
for lab,R in (("local",local),("sonnet",paid)):
    for b in ("raw-bm25","raw-bge"): print(" ",lab,"connected-local-llm -",b,contrast(R,"connected-local-llm",R,b,notcorr))
print("\nALL answerable, Sonnet reader")
for b in ("raw-bm25","raw-bge"): print("  connected-local-llm -",b,contrast(paid,"connected-local-llm",paid,b,ans))
print("\nper-category strict (n=50 each)")
cats=sorted({r["category"] for s in local for r in local[s]["raw-bm25"]["rows"]})
for c in cats:
    row=[]
    for R,arms in ((local,("raw-bm25","raw-bge","connected-local-llm","connected-oracle")),(paid,("raw-bm25","raw-bge","connected-local-llm"))):
        for a in arms: row.append(sum(r["strict"] for s in R for r in R[s][a]["rows"] if r["category"]==c))
    n=sum(1 for s in local for r in local[s]["raw-bm25"]["rows"] if r["category"]==c)
    print(f"  {c:15} n={n:3} local bm25/bge/store/gold {row[:4]}   sonnet bm25/bge/store {row[4:]}")
print("\npackage 'factual' at T=1024 (fourfold budget)")
for a in ("raw-bm25","raw-bge","connected-local-llm","connected-oracle"):
    v=[r["at"]["1024"] for s in local for r in local[s][a]["rows"] if r["answerable"]]
    print("  ",a,[round(sum(x[i] for x in v)/len(v),3) for i in range(3)])
