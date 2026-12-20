"""Audit (read-only, post hoc). Uses the study's own archived worlds. For answers rejected by the cites-invisible gate:
does a cited sentence that WAS visible at the time already contain the (accepted) answer? Would dropping the later citation have passed H-light?"""
from audit_paths import ROOT, OUT, WORK
import sys, os, gzip, json, collections
from pathlib import Path
sys.dont_write_bytecode = True
R = Path(str(ROOT)); E = R/"samples/experiment-007"
sys.path.insert(0, str(E)); sys.path.insert(0, str(R))
import analyze as A, mechanisms as M, suite
from suite import KNOWN, INFERRED
ANS=(KNOWN,INFERRED)
for cond in ("package","retrieved"):
    C=collections.Counter(); ex=[]
    for d in sorted((E/"runs/heldout").glob("heldout-*")):
        seed=int(d.name.split("-")[1])
        assert os.path.isfile(os.path.join(suite.world_dir("heldout",seed),"study.json")), "world missing; not regenerating"
        w=suite.World("heldout",seed)
        items={i["id"]:i for i in json.loads(gzip.open(d/"items.json.gz").read())["items"]}
        for l in gzip.open(d/"outputs.jsonl.gz","rt"):
            r=json.loads(l); c=r["conditions"][cond]
            if c["H-full"].get("gate")!="cites-invisible": continue
            it=items[r["id"]]; view=suite.View(w,it["edits"]); answerable=it["gold"]["status"] in ANS
            docs=suite.package(w, it if cond=="package" else dict(it,docs=c["docs"])) 
            _,index=suite.render_package(docs)
            cited=[index[s] for s in c["L1"]["citations"] if s in index]
            vis=[x for x in cited if view.years[x[0]]<=it["as_of"]]; late=[x for x in cited if view.years[x[0]]>it["as_of"]]
            k=M.key(c["L1"]["value"]); good=any(k and k in M.key(x[4]) for x in vis)
            C["rejected"]+=1; C["answerable" if answerable else "non-answerable"]+=1
            if answerable:
                C["answerable: value correct"]+=A.accepted(c["L1"]["value"],it["gold"])
                C["answerable: a visible cited sentence contains the answer"]+=good
                C["answerable: number of late citations among cited = %d of %s"%(len(late),"several" if len(cited)>1 else "one")]+=1
                if good and len(ex)<3: ex.append((it["id"],it["cell"],it["question"],it["as_of"],c["L1"]["value"],[(x[0],view.years[x[0]],x[4]) for x in cited]))
            else:
                C["non-answerable, ledger would also withhold"]+= c["D-ext"]["status"] not in ANS or M.key(c["D-ext"]["value"])!=k
    print("==",cond); [print("   ",a,b) for a,b in C.items()]; [print("   EX",json.dumps(e,ensure_ascii=False)[:900]) for e in ex]
