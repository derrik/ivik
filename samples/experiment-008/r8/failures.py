"""Failure diagnostics on dev questions for one arm's hits.

For every dev question the arm misses (or finds below rank 5), record
mechanical facts: is gold reachable in BM25's first 30, did a hit land in
the gold's exchange / session / project, gold role and length, a time phrase
in the question, a terse user ruling, script mismatch.
"""
import collections
import json
import re
import sys

from . import corpus as corpus_mod
from . import structure
from .common import DEV_SETS, HOME, questions, read_jsonl
from .lexical import Bm25

TIME = re.compile(r"\b(19|20)\d{2}\b|\b(january|february|march|april|may|june|july|august|september|october|"
                  r"november|december|janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|"
                  r"novembro|dezembro)\b|\d{1,2}\s*月|\d{4}\s*年", re.I)
CJK = re.compile("[一-鿿]")


def diagnose(name, hits_file):
    c = corpus_mod.load(name)
    st = structure.load(c)
    bm = Bm25(c)
    lines = {l["id"]: l for l in read_jsonl(hits_file)}
    rows = []
    for q in questions(name):
        hits = [[c.row[(x["session_id"], x["message"])] for x in h] for h in lines[q["id"]]["hits"]]
        gold = [c.row.get((g["session_id"], g["message"])) for g in q["gold"]]
        gold = [g for g in gold if g is not None]
        flat = [r for h in hits[:8] for r in h]
        rank = next((i for i, h in enumerate(hits[:8]) if any(r in gold for r in h)), None)
        g0 = gold[0]
        pool = set(bm.search(q["question"], 30))
        gex = {(c.sid[g], c.ex_start[g]) for g in gold}
        frames = {x for g in gold for x in structure.exchange_frame(c, st, g)}
        d = {
            "id": q["id"], "kind": q["kind"], "rank": rank,
            "gold_in_bm25_30": any(g in pool for g in gold),
            "hit_in_gold_exchange": any((c.sid[r], c.ex_start[r]) in gex for r in flat),
            "hit_is_gold_frame": any(r in frames for r in flat),
            "hit_in_gold_session": any(c.sid[r] in {c.sid[g] for g in gold} for r in flat),
            "hit_in_gold_project": any(c.sessions[c.sid[r]]["project"] in
                                       {c.sessions[c.sid[g]]["project"] for g in gold} for r in flat),
            "gold_role": c.role[g0], "gold_chars": len(c.text[g0]),
            "gold_long": len(c.text[g0]) > 2000,
            "terse_ruling": c.role[g0] == "user" and len(c.text[g0]) < 200,
            "time_phrase": bool(TIME.search(q["question"])),
            "script_mismatch": bool(CJK.search(q["question"])) != (len(CJK.findall(c.text[g0])) > 20),
            "n_gold": len(gold), "gold_sessions": len({c.sid[g] for g in gold}),
        }
        rows.append(d)
    return rows


def main():
    arm = sys.argv[1]
    src = sys.argv[2] if len(sys.argv) > 2 else None
    allrows = {}
    for name in DEV_SETS:
        f = (HOME / "runs" / "official-baseline" / "hits" / name / src) if src else \
            (HOME / "runs" / "dev" / name / f"{arm}.jsonl")
        allrows[name] = diagnose(name, f)
    out = HOME / "analysis" / f"failures-{arm}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(allrows, indent=1))
    keys = ["gold_in_bm25_30", "hit_in_gold_exchange", "hit_is_gold_frame", "hit_in_gold_session",
            "hit_in_gold_project", "gold_long", "terse_ruling", "time_phrase", "script_mismatch"]
    print(f"{'set':14} {'n':>4} {'miss':>5} {'low':>4} | " + " ".join(f"{k[:14]:>14}" for k in keys))
    for name, rows in allrows.items():
        miss = [r for r in rows if r["rank"] is None]
        low = [r for r in rows if r["rank"] is not None and r["rank"] >= 5]
        print(f"{name[:14]:14} {len(rows):4} {len(miss):5} {len(low):4} | " +
              " ".join(f"{sum(r[k] for r in miss):>14}" for k in keys))
        found = [r for r in rows if r["rank"] is not None]
        print(f"{'  (found)':14} {'':4} {len(found):5} {'':4} | " +
              " ".join(f"{sum(r[k] for r in found):>14}" for k in keys))


if __name__ == "__main__":
    main()
