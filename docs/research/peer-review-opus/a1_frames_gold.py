"""Audit 1 (read-only): (a) does IVIK's exchange_frame reproduce funes 1.14.0's published frame?
(b) what structural role do recall-eval gold messages have, relative to what E displays?"""
from audit_paths import ROOT, OUT, WORK
import sys, json, collections, pickle
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT)+"/samples/experiment-008")
from r8 import corpus as corpus_mod, structure
from r8.common import SETS, SRC, read_jsonl, HOME
split = json.loads(Path(str(ROOT)+"/samples/experiment-008/split/split.json").read_text())["split"]
FUNES = SRC.parent / "dacorvo_funes-recall-eval" / "results"

tot = collections.Counter()
print("set | hits | frame identical | funes frame == E minus non-text | hits with empty funes frame")
gold_rows = []
for name in SETS:
    c = corpus_mod.load(name); st = structure.load(c)
    pub = read_jsonl(FUNES / name / "steps" / "1.14.0" / "recall.jsonl")
    n = same = sameset = empt = sub = 0
    for l in pub:
        for h in l["hits"]:
            rows = [c.row.get((m["session_id"], m["message"])) for m in h]
            if rows[0] is None: continue
            e = structure.exchange_frame(c, st, rows[0])
            e = list(dict.fromkeys(e))
            f = [r for r in rows[1:] if r is not None]
            n += 1
            same += (set(e) == set(f))
            sub += set(f) <= set(e)
            empt += (not f)
    tot.update(n=n, same=same, sub=sub, empt=empt)
    print(f"{name:26} {n:6} {same:6} ({same/n:.1%})  funes⊆E {sub} ({sub/n:.1%})  empty {empt}")
    qs = read_jsonl(SRC / SETS[name][0])
    for q in qs:
        half = "test" if q["id"] in set(split[name]["test"]) else "dev"
        for gi, g in enumerate(q["gold"]):
            r = c.row[(g["session_id"], g["message"])]
            a = c.ex_start[r]
            rep = st.report.get((c.sid[r], a)) if a >= 0 else None
            role = c.role[r]
            if role == "user": cat = "user turn"
            elif rep == r: cat = "exchange report (last prose assistant)"
            elif role == "assistant" and st.prose[r]: cat = "other assistant prose"
            else: cat = f"other ({role})"
            gold_rows.append((name, half, q["kind"], gi == 0, cat))
    # base rates over prose messages
    base = collections.Counter()
    for r in range(len(c)):
        if not st.prose[r]: continue
        a = c.ex_start[r]
        rep = st.report.get((c.sid[r], a)) if a >= 0 else None
        base["user turn" if c.role[r] == "user" else ("exchange report (last prose assistant)" if rep == r else "other assistant prose")] += 1
    s = sum(base.values())
    print("   prose base rates:", {k: f"{v} ({v/s:.1%})" for k, v in base.items()})
print("TOTAL", dict(tot), f"identical {tot['same']/tot['n']:.1%} subset {tot['sub']/tot['n']:.1%}")
print()
for scope, f in (("ALL test, first gold", lambda x: x[1]=="test" and x[3]), ("ALL test, any gold msg", lambda x: x[1]=="test"),
                 ("thomasmustier first gold", lambda x: x[0].startswith("thomas") and x[3]),
                 ("funes-memory test first gold", lambda x: x[0]=="funes-memory" and x[1]=="test" and x[3])):
    k = collections.Counter(x[4] for x in gold_rows if f(x)); s = sum(k.values())
    print(scope, s, {a: f"{b} ({b/s:.1%})" for a, b in k.most_common()})
print()
for kind in ("decision", "investigation", "verdict", "opening", "follow-up", "correction"):
    k = collections.Counter(x[4] for x in gold_rows if x[1]=="test" and x[3] and x[2]==kind); s = sum(k.values())
    if s: print(kind, s, {a: f"{b} ({b/s:.1%})" for a, b in k.most_common()})
