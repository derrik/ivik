"""Audit 3 (read-only): independent recomputation of the 008 confirmatory statistics from archived hits (tarball in git),
alternative dependence structures, leave-one-corpus-out, gold-role subgroups, and C5+E vs funes."""
from audit_paths import ROOT, OUT, WORK
import sys, json, collections, math
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT)+"/samples/experiment-008")
from r8 import corpus as corpus_mod, structure
from r8.common import SETS, SRC, read_jsonl
import tarfile
with tarfile.open(ROOT / "samples/experiment-008/runs/test/hits.tar.gz") as tar: tar.extractall(WORK / "test_hits", filter="data")
HITS = Path(str(WORK)+"/test_hits/test")
split = json.loads(Path(str(ROOT)+"/samples/experiment-008/split/split.json").read_text())["split"]
B = (2000, 4000, 8000, 16000, 32000)
ARMS = ["A0","C0","C1","C4","C5","C5+Wp","C5+E","C5+K2","C5+K2Wp","C5+K2E","C5+K3","C5+L1","C5+L1E","C5+T2","X-funes"]
Q = []; O = {a: {} for a in ARMS}
for name in SETS:
    c = corpus_mod.load(name); st = structure.load(c)
    test = set(split[name]["test"]); allq = read_jsonl(SRC / SETS[name][0])
    qs = [q for q in allq if q["id"] in test]
    for q in qs:
        g0 = q["gold"][0]; r = c.row[(g0["session_id"], g0["message"])]; a = c.ex_start[r]
        roles = set()
        for g in q["gold"]:
            rr = c.row[(g["session_id"], g["message"])]; aa = c.ex_start[rr]
            if c.role[rr] == "user": roles.add("user")
            elif st.report.get((c.sid[rr], aa)) == rr: roles.add("report")
            else: roles.add("other")
        fr = "user" if c.role[r] == "user" else ("report" if st.report.get((c.sid[r], a)) == r else "other")
        Q.append(dict(set=name, id=q["id"], kind=q["kind"], first=fr, roles=roles, gold=q["gold"], sess=g0["session_id"], ex=(c.sid[r], a), glen=len(c.text[r])))
    for arm in ARMS:
        S = json.loads((HITS/name/f"{arm}.summary.json").read_text())
        for l in read_jsonl(HITS/name/f"{arm}.jsonl"):
            gold = {(g["session_id"], g["message"]) for q in qs if q["id"] == l["id"] for g in q["gold"]}
            t = 0; hit = None; f8 = None
            for i, h in enumerate(l["hits"]):
                for m in h:
                    k = (m["session_id"], m["message"]); t += len(c.text[c.row[k]])
                    if hit is None and k in gold: hit = t; f8 = i
            O[arm][(name, l["id"])] = dict(curve=np.mean([hit is not None and hit <= b for b in B]), f8=f8 is not None, h1=f8==0, chars=t, at={b: (hit is not None and hit<=b) for b in B})
keys = [(q["set"], q["id"]) for q in Q]; n = len(keys); print("questions", n)
print("\nArm curve / found@8 / found@8k (recomputed)")
for a in ARMS:
    print(f"  {a:8} {np.mean([O[a][k]['curve'] for k in keys]):.4f}  {sum(O[a][k]['f8'] for k in keys)}  {sum(O[a][k]['at'][8000] for k in keys)}")
rng = np.random.default_rng(1)
def D(arm, base, m="curve", idx=None):
    idx = range(n) if idx is None else idx
    return np.array([float(O[arm][keys[i]][m]) - float(O[base][keys[i]][m]) for i in idx])
def clus(lab):
    ids = {}; return np.array([ids.setdefault(x, len(ids)) for x in lab])
def test(d, lab, R=20000):
    lab = clus(lab); m = lab.max()+1; s = np.bincount(lab, d, m); w = np.bincount(lab, minlength=m)
    obs = s.sum()/w.sum()
    sg = rng.choice([-1., 1.], size=(R, m)); p = (np.sum(np.abs(sg @ s)/w.sum() >= abs(obs)-1e-12)+1)/(R+1)
    pick = rng.integers(0, m, size=(R, m)); bs = s[pick].sum(1)/w[pick].sum(1)
    return obs, np.quantile(bs, .025), np.quantile(bs, .975), p, m
qc = [("sharegpt", q["id"]) if q["set"].startswith("sharegpt") else (q["set"], q["id"]) for q in Q]
sc = [("sharegpt", q["sess"]) if q["set"].startswith("sharegpt") else (q["set"], q["sess"]) for q in Q]
cc = ["sharegpt" if q["set"].startswith("sharegpt") else q["set"] for q in Q]
C = [("H1","C5+K2Wp","C5+Wp"),("H2","C5+E","C5"),("H3","C5+E","C5+Wp"),("--","C5+E","X-funes"),("--","C5+K2E","X-funes"),("S11","C5+Wp","X-funes"),("S12","C5+K2Wp","X-funes"),("S5","C5+K2E","C5+E")]
print("\nContrast, clustering, diff [95% CI] p  (#clusters)")
for h, a, b in C:
    d = D(a, b)
    for nm, lab in (("as frozen", qc), ("gold session", sc)):
        o, lo, hi, p, m = test(d, lab); print(f"  {h:4}{a:8} vs {b:8} {nm:13} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f} (m={m})")
    d8 = D(a, b, "f8"); print(f"       official found@8: {sum(O[b][k]['f8'] for k in keys)} -> {sum(O[a][k]['f8'] for k in keys)}  gained {int((d8>0).sum())} lost {int((d8<0).sum())}")
print("\nCorpus-level view (5 independent corpora; sharegpt en+zh pooled)")
for h, a, b in C[:3]:
    d = D(a, b); per = {k: d[[i for i in range(n) if cc[i]==k]].mean() for k in dict.fromkeys(cc)}
    v = np.array(list(per.values())); se = v.std(ddof=1)/math.sqrt(len(v)); t = v.mean()/se
    print(f"  {h} per-corpus", {k: round(x, 4) for k, x in per.items()}, f"| unweighted mean {v.mean():+.4f}, t(4)={t:.2f}, 95% CI [{v.mean()-2.776*se:+.4f},{v.mean()+2.776*se:+.4f}]")
    for out in dict.fromkeys(cc):
        idx = [i for i in range(n) if cc[i] != out]
        o, lo, hi, p, m = test(d[idx], [qc[i] for i in idx]); print(f"      without {out:26} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f}")
print("\nBy structural role of gold (does ANY gold message have a role E can add?)")
for h, a, b in C[:3]:
    d = D(a, b)
    for lab, f in (("first gold = user turn", lambda q: q["first"]=="user"), ("first gold = exchange report", lambda q: q["first"]=="report"), ("first gold = other", lambda q: q["first"]=="other"), ("no gold msg is user/report", lambda q: q["roles"]=={"other"})):
        idx = [i for i in range(n) if f(Q[i])]
        if len(idx) < 3: print("     ", h, lab, "n=", len(idx)); continue
        o, lo, hi, p, m = test(d[idx], [qc[i] for i in idx]); print(f"  {h} {lab:30} n={len(idx):3} {o:+.4f} [{lo:+.4f},{hi:+.4f}] p={p:.4f}")
import pickle; pickle.dump((Q, O, keys), open(str(WORK)+"/a3.pkl", "wb"))
