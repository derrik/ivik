"""Audit (read-only) of 006.7: recompute reliability with t-intervals; efficiency with and without the oracle control."""
from audit_paths import ROOT, OUT, WORK
import sys, json, statistics, math
from collections import defaultdict
sys.dont_write_bytecode = True
E=str(ROOT)+"/samples/experiment-006.7"; sys.path.insert(0,E); sys.path.insert(0,str(ROOT))
import analyze as A
R=E+"/runs/heldout"
ex=json.load(open(R+"/exclusions.json"))["excluded"]
T={11:2.201}
for w in (6,24,48):
    run=json.load(open(f"{R}/w{w}/evaluate.json")); keep,_=A.rows_of(run,ex,w)
    for nm,score in (("accuracy",A.right),("CF follow",A.follow)):
        rows=keep if nm=="accuracy" else [r for r in keep if r["counterfactual"]]
        per=defaultdict(list)
        for r in rows:
            a,b=score(r,"selected" if "selected" in r["arms"] else "C2"),score(r,"text")
            if a is None or b is None: continue
            per[r["seed"]].append(a-b)
        d=[sum(v)/len(v) for v in per.values()]; m=statistics.mean(d); se=statistics.stdev(d)/math.sqrt(len(d))
        est=A.paired(rows,score,"selected" if "selected" in rows[0]["arms"] else "C2","text")
        print(f"w{w} {nm:10} frozen {A.fmt(est)}  t(11) 95% [{m-2.201*se:+.3f},{m+2.201*se:+.3f}]  worlds {len(d)}")
rows=json.load(open(R+"/reuse.json"))["rows"]
for label,controls in (("all controls (as frozen)",("text","exact","radix","radix-canon-name","radix-canon-pop")),("without the popularity ORACLE",("text","exact","radix","radix-canon-name"))):
    A.CONTROLS=controls; tab,res=A.efficiency(rows)
    print("\n==",label)
    for cap in ("gpu4","gpu4+host32"):
        sub=[t for t in tab if t["capacity"]==cap]
        print(f"  {cap:12} ratio<=0.8: {sum(t['ratio']<=.8 for t in sub)}/12   p95 ok {sum(t['p95_ok'] for t in sub)}/12  | by width", {w:(sum(t['ratio']<=.8 for t in sub if t['width']==w),sum(t['p95_ok'] for t in sub if t['width']==w)) for w in (6,24,48)}, "| best control counts", {c:sum(t['best_control']==c for t in sub) for c in controls})
        if label.startswith("without"): print("       ratios", [(t['retriever'][:6],t['width'],t['mode'][:5],round(t['ratio'],2)) for t in sub])
