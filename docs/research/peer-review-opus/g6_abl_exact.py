"""Audit (read-only): unrounded ablation intervals inside H-full, using the study's own scorer and bootstrap, plus t(9)."""
from audit_paths import ROOT, OUT, WORK
import sys,gzip,json,statistics,math
from pathlib import Path
sys.dont_write_bytecode=True
R=Path(str(ROOT)); E=R/"samples/experiment-007"; sys.path.insert(0,str(E)); sys.path.insert(0,str(R))
import analyze as A, mechanisms as M
W=[]
for d in sorted((E/"runs/heldout").glob("heldout-*")):
    items={i["id"]:i for i in json.loads(gzip.open(d/"items.json.gz").read())["items"]}
    W.append((items,[json.loads(l) for l in gzip.open(d/"outputs.jsonl.gz","rt")]))
T=2.262157
for cond in ("package","retrieved"):
    for cap in M.CAPABILITIES:
        out=[]
        for m in ("decision","unsupported"):
            v=[]
            for items,rows in W:
                full=A.metrics([A.score(items[r["id"]],r["conditions"][cond]["H-full"]) for r in rows]); ab=A.metrics([A.score(items[r["id"]],r["conditions"][cond]["ablations"][cap]["H-full"]) for r in rows]); v.append(ab[m]-full[m])
            b=A.boot(v); mu=statistics.mean(v); s=statistics.stdev(v)/math.sqrt(len(v))
            out.append(f"{m} {b['estimate']:+.4f} [{b['ci95'][0]:+.5f},{b['ci95'][1]:+.5f}] t9[{mu-T*s:+.4f},{mu+T*s:+.4f}]")
        need=None
        print(f"{cond:9} {cap:13}"," | ".join(out))
