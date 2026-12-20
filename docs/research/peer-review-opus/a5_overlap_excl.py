from audit_paths import ROOT, OUT, WORK
import sys, json, collections, pickle
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT)+"/samples/experiment-008")
from r8 import corpus as corpus_mod, structure
from r8.common import SETS, SRC, read_jsonl
split = json.loads(Path(str(ROOT)+"/samples/experiment-008/split/split.json").read_text())["split"]
Q, O, keys = pickle.load(open(str(WORK)+"/a3.pkl", "rb"))
n = len(Q); rng = np.random.default_rng(1)
flag = {}
for name in SETS:
    c = corpus_mod.load(name); qs = {q["id"]: q for q in read_jsonl(SRC/SETS[name][0])}
    dev = set(split[name]["dev"]) if name in split and "dev" in split[name] else set()
    ds, de, dm = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for i in dev:
        for g in qs[i]["gold"]:
            r = c.row[(g["session_id"], g["message"])]; ds[c.sid[r]].append(i); de[(c.sid[r], c.ex_start[r])].append(i); dm[r].append(i)
    for q in Q:
        if q["set"] != name: continue
        rs = [c.row[(g["session_id"], g["message"])] for g in q["gold"]]; r0 = rs[0]
        flag[(name, q["id"])] = dict(sess=any(c.sid[r] in ds for r in rs), ex=any((c.sid[r], c.ex_start[r]) in de for r in rs), msg=any(r in dm for r in rs), first_msg=r0 in dm)
for name in SETS:
    f = [flag[k] for k in keys if k[0]==name]; print(f"{name:26} n={len(f):3} session {sum(x['sess'] for x in f):3} exchange {sum(x['ex'] for x in f):3} any gold msg {sum(x['msg'] for x in f):3} FIRST gold msg is a dev gold msg {sum(x['first_msg'] for x in f):3}")
qc = [("sharegpt", q["id"]) if q["set"].startswith("sharegpt") else (q["set"], q["id"]) for q in Q]
def test(idx, a, b, R=20000):
    d = np.array([O[a][keys[i]]["curve"]-O[b][keys[i]]["curve"] for i in idx]); ids={}; lab=np.array([ids.setdefault(qc[i],len(ids)) for i in idx]); m=lab.max()+1
    s=np.bincount(lab,d,m); w=np.bincount(lab,minlength=m); obs=s.sum()/w.sum()
    sg=rng.choice([-1.,1.],size=(R,m)); p=(np.sum(np.abs(sg@s)/w.sum()>=abs(obs)-1e-12)+1)/(R+1)
    pk=rng.integers(0,m,size=(R,m)); bs=s[pk].sum(1)/w[pk].sum(1); return f"n={len(idx):3} {obs:+.4f} [{np.quantile(bs,.025):+.4f},{np.quantile(bs,.975):+.4f}] p={p:.4f}"
for h,a,b in (("H1","C5+K2Wp","C5+Wp"),("H2","C5+E","C5"),("H3","C5+E","C5+Wp")):
    print(h)
    print("   all                               ", test(range(n), a, b))
    print("   no dev gold message shared        ", test([i for i in range(n) if not flag[keys[i]]["msg"]], a, b))
    print("   no dev gold exchange shared       ", test([i for i in range(n) if not flag[keys[i]]["ex"]], a, b))
    print("   no dev gold session shared        ", test([i for i in range(n) if not flag[keys[i]]["sess"]], a, b))
    fm=[i for i in range(n) if keys[i][0]=="funes-memory"]
    print("   funes-memory, session shared      ", test([i for i in fm if flag[keys[i]]["sess"]], a, b))
    print("   funes-memory, session not shared  ", test([i for i in fm if not flag[keys[i]]["sess"]], a, b))
    print("   funes-memory, message shared      ", test([i for i in fm if flag[keys[i]]["msg"]], a, b))
    print("   funes-memory, message not shared  ", test([i for i in fm if not flag[keys[i]]["msg"]], a, b))
