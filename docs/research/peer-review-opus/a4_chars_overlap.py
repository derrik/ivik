from audit_paths import ROOT, OUT, WORK
import sys, json, collections, pickle
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT)+"/samples/experiment-008")
from r8 import corpus as corpus_mod, structure
from r8.common import SETS, SRC, read_jsonl
split = json.loads(Path(str(ROOT)+"/samples/experiment-008/split/split.json").read_text())["split"]
FUNES = SRC.parent / "dacorvo_funes-recall-eval" / "results"
Q, O, keys = pickle.load(open(str(WORK)+"/a3.pkl", "rb"))
print("== funes reply length: as published by funes vs as charged by IVIK's rescoring (test questions)")
allr = []
for name in SETS:
    test = set(split[name]["test"]); pub = {l["id"]: l["chars"] for l in read_jsonl(FUNES/name/"steps"/"1.14.0"/"recall.jsonl") if l["id"] in test}
    a = np.array([pub[q] for q in pub]); b = np.array([O["X-funes"][(name, q)]["chars"] for q in pub])
    allr += list(zip(a, b)); print(f"  {name:26} n={len(a):3} published p50 {np.median(a):8.0f}  charged p50 {np.median(b):8.0f}   p90 {np.quantile(a,.9):8.0f} vs {np.quantile(b,.9):8.0f}")
a, b = map(np.array, zip(*allr)); print(f"  pooled median published {np.median(a):.0f}, charged {np.median(b):.0f}; mean {a.mean():.0f} vs {b.mean():.0f}")
for th in (8000, 16000, 32000): print(f"   share of replies within {th}: published {np.mean(a<=th):.2f} charged {np.mean(b<=th):.2f}")
print("\n== dev/test dependence inside the five shared corpora")
for name in SETS:
    if name.startswith("thomas"): continue
    c = corpus_mod.load(name); qs = read_jsonl(SRC/SETS[name][0]); dev=set(split[name]["dev"]); test=set(split[name]["test"])
    ds, de, dm = set(), set(), set()
    for q in qs:
        if q["id"] in dev:
            for g in q["gold"]:
                r = c.row[(g["session_id"], g["message"])]; ds.add(c.sid[r]); de.add((c.sid[r], c.ex_start[r])); dm.add(r)
    nt = s1 = e1 = m1 = 0
    for q in qs:
        if q["id"] in test:
            nt += 1; rs = [c.row[(g["session_id"], g["message"])] for g in q["gold"]]
            s1 += any(c.sid[r] in ds for r in rs); e1 += any((c.sid[r], c.ex_start[r]) in de for r in rs); m1 += any(r in dm for r in rs)
    print(f"  {name:14} test {nt:3}: gold session also gold in dev {s1:3} ({s1/nt:.0%}); same exchange {e1:3} ({e1/nt:.0%}); same gold message {m1:3} ({m1/nt:.0%}); sessions in corpus {len(c.sessions)}")
print("\n== gold-message lengths (first gold) on test, by set: p50/p90; questions whose shortest gold > 8k chars / > 32k")
for name in SETS:
    c = corpus_mod.load(name); L=[]; S=[]
    for q in Q:
        if q["set"]!=name: continue
        g=q["gold"][0]; L.append(len(c.text[c.row[(g["session_id"],g["message"])]])); S.append(min(len(c.text[c.row[(g["session_id"],g["message"])]]) for g in q["gold"]))
    print(f"  {name:26} {np.median(L):7.0f} {np.quantile(L,.9):7.0f}   shortest gold >2k {sum(x>2000 for x in S)} >4k {sum(x>4000 for x in S)} >8k {sum(x>8000 for x in S)}")
print("\n== found by budget: gains/losses per budget for each primary contrast")
from math import comb
def mc(x,y):
    n=x+y; k=min(x,y); return min(1.0, 2*sum(comb(n,i) for i in range(k+1))/2**n) if n else 1.0
for h,a_,b_ in (("H1","C5+K2Wp","C5+Wp"),("H2","C5+E","C5"),("H3","C5+E","C5+Wp")):
    for bud in (2000,4000,8000,16000,32000):
        g=sum(O[a_][k]["at"][bud] and not O[b_][k]["at"][bud] for k in keys); l=sum(O[b_][k]["at"][bud] and not O[a_][k]["at"][bud] for k in keys)
        print(f"  {h} @{bud//1000}k +{g} -{l} net {g-l:+d} McNemar p={mc(g,l):.3f}", end=" |")
    print()
