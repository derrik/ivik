"""Audit (read-only): does dense retrieval + fusion help under the reranker (C4 vs C1)? Which step of C1 -> C5 helps?"""
from audit_paths import ROOT, OUT, WORK
import pickle, numpy as np
Q,O,keys=pickle.load(open(str(WORK)+"/a3.pkl","rb")); n=len(keys); rng=np.random.default_rng(3)
def clus(lab):
    ids={}; return np.array([ids.setdefault(x,len(ids)) for x in lab])
def test(d,lab,R=20000):
    lab=clus(lab); m=lab.max()+1; s=np.bincount(lab,d,m); w=np.bincount(lab,minlength=m); obs=s.sum()/w.sum()
    sg=rng.choice([-1.,1.],size=(R,m)); p=(np.sum(np.abs(sg@s)/w.sum()>=abs(obs)-1e-12)+1)/(R+1)
    pick=rng.integers(0,m,size=(R,m)); bs=s[pick].sum(1)/w[pick].sum(1); return obs,np.quantile(bs,.025),np.quantile(bs,.975),p
qc=[("sharegpt",q["id"]) if q["set"].startswith("sharegpt") else (q["set"],q["id"]) for q in Q]
sets=list(dict.fromkeys(q["set"] for q in Q))
for a,b,lab in (("C4","C1","add dense+RRF pool (same 30 reranked)"),("C5","C4","prose filter + deeper pool"),("C5","C1","both"),("C1","C0","rerank BM25"),("C5+Wp","C5","neighbour frame"),("C5+E","C1","E on C5 vs C1")):
    d=np.array([O[a][k]["curve"]-O[b][k]["curve"] for k in keys],float); o,lo,hi,p=test(d,qc)
    f=[int(O[a][k]["f8"])-int(O[b][k]["f8"]) for k in keys]
    print(f"{a:6} - {b:6} {lab:40} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f}  found@8 {sum(O[b][k]['f8'] for k in keys)}->{sum(O[a][k]['f8'] for k in keys)} (+{f.count(1)}/-{f.count(-1)})")
    print("       per set", {s:round(float(np.mean([d[i] for i in range(n) if Q[i]['set']==s])),3) for s in sets})
