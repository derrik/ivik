"""Audit 2 (read-only): frame equivalence with per-reply de-duplication (both systems show a message once per reply)."""
from audit_paths import ROOT, OUT, WORK
import sys, json, collections
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT)+"/samples/experiment-008")
from r8 import corpus as corpus_mod, structure
from r8.common import SETS, SRC, read_jsonl
FUNES = SRC.parent / "dacorvo_funes-recall-eval" / "results"
T = collections.Counter(); diff = collections.Counter(); ex=[]
for name in SETS:
    c = corpus_mod.load(name); st = structure.load(c)
    n = same = 0; D = collections.Counter()
    for l in read_jsonl(FUNES / name / "steps" / "1.14.0" / "recall.jsonl"):
        rows_h = [[c.row.get((m["session_id"], m["message"])) for m in h] for h in l["hits"]]
        hits_only = {h[0] for h in rows_h if h and h[0] is not None}
        seenE, seenF = set(), set()
        for h in rows_h:
            if not h or h[0] is None: continue
            n += 1
            E = [h[0]] + structure.exchange_frame(c, st, h[0])
            # turns shown for this hit which are not already shown by this or another hit's own line
            e = {r for r in E[1:] if r not in seenE and r not in hits_only}
            f = {r for r in h[1:] if r is not None and r not in seenF and r not in hits_only}
            seenE |= set(E); seenF |= {r for r in h if r is not None}
            if e == f: same += 1
            else:
                for r in e - f:
                    D["E only: " + c.role[r] + ("" if st.prose[r] else " (no text)")] += 1
                for r in f - e:
                    D["funes only: " + c.role[r]] += 1
                if len(ex) < 6 and name == "funes-memory": ex.append((l["id"], [ (c.role[x], c.pos[x], len(c.text[x])) for x in E], [(c.role[x], c.pos[x]) for x in h if x is not None]))
    T.update(n=n, same=same); print(f"{name:26} hits {n:5}  frames equal after de-dup {same:5} ({same/n:.1%})   {dict(D)}")
print("TOTAL", T["n"], T["same"], f"{T['same']/T['n']:.1%}")
for x in ex: print(x)
