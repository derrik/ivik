"""Audit (read-only, post hoc): per-corpus view of K2E vs E, E vs funes, and role mix, from archived test hits (a3.pkl)."""
from audit_paths import ROOT, OUT, WORK
import pickle, numpy as np
Q,O,keys=pickle.load(open(str(WORK)+"/a3.pkl","rb")); n=len(keys); rng=np.random.default_rng(5)
def clus(lab):
    ids={}; return np.array([ids.setdefault(x,len(ids)) for x in lab])
def test(d,lab,R=20000):
    lab=clus(lab); m=lab.max()+1; s=np.bincount(lab,d,m); w=np.bincount(lab,minlength=m); obs=s.sum()/w.sum()
    sg=rng.choice([-1.,1.],size=(R,m)); p=(np.sum(np.abs(sg@s)/w.sum()>=abs(obs)-1e-12)+1)/(R+1)
    pick=rng.integers(0,m,size=(R,m)); bs=s[pick].sum(1)/w[pick].sum(1); return obs,np.quantile(bs,.025),np.quantile(bs,.975),p
qc=[("sharegpt",q["id"]) if q["set"].startswith("sharegpt") else (q["set"],q["id"]) for q in Q]
corp=["sharegpt" if q["set"].startswith("sharegpt") else q["set"] for q in Q]
for a,b in (("C5+K2E","C5+E"),("C5+E","X-funes"),("C5+K2E","X-funes"),("C5+L1E","C5+E")):
    print("==",a,"-",b)
    for c in ["ALL"]+list(dict.fromkeys(corp)):
        ix=[i for i in range(n) if c=="ALL" or corp[i]==c]
        d=np.array([O[a][keys[i]]["curve"]-O[b][keys[i]]["curve"] for i in ix],float)
        o,lo,hi,p=test(d,[qc[i] for i in ix])
        fa=sum(O[a][keys[i]]["f8"] for i in ix); fb=sum(O[b][keys[i]]["f8"] for i in ix)
        print(f"   {c:28} n={len(ix):3} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f}  found@8 {fb}->{fa}")
    ix=[i for i in range(n) if corp[i]!="funes-memory"]
    d=np.array([O[a][keys[i]]["curve"]-O[b][keys[i]]["curve"] for i in ix],float); o,lo,hi,p=test(d,[qc[i] for i in ix])
    print(f"   {'without funes-memory':28} n={len(ix):3} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f}")
