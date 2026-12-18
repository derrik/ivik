"""Paired comparisons of arms on saved, officially scored runs.

usage:
  python -m r8.compare table [--arms ...]                 every arm, every dev set, pooled
  python -m r8.compare pair BASE ARM [ARM ...] [--metric found8|found@8k|...]

Per-question outcomes come from the saved hits files: found8 from the official
ranks, found@B by reading each reply's messages in order (as evaluate.found_within).
"""
import argparse
import json

from . import corpus as corpus_mod
from .common import DEV_SETS, HOME, questions, read_jsonl
from .evaluate import BUDGETS, boot_diff, mcnemar

_C = {}


def _corpus(name):
    if name not in _C:
        _C[name] = corpus_mod.load(name)
    return _C[name]


def outcomes(name, arm, split="dev"):
    """{qid: {metric: bool}} for one arm on one set, or None if it was not run."""
    d = HOME / "runs" / split / name
    if not (d / f"{arm}.summary.json").exists():
        return None
    s = json.loads((d / f"{arm}.summary.json").read_text())
    c = _corpus(name)
    gold = {q["id"]: {(g["session_id"], g["message"]) for g in q["gold"]} for q in questions(name, split)}
    out = {}
    for line in read_jsonl(d / f"{arm}.jsonl"):
        q = line["id"]
        r = s["ranks"][q]
        o = {"found8": r is not None, "hit1": r is not None and r < 1, "hit5": r is not None and r < 5,
             "rr": 0.0 if r is None else 1 / (r + 1)}
        total, reached = 0, None
        for h in line["hits"]:
            for m in h:
                total += len(c.text[c.row[(m["session_id"], m["message"])]])
                if reached is None and (m["session_id"], m["message"]) in gold[q]:
                    reached = total
        for b in BUDGETS:
            o[f"found@{b // 1000}k"] = reached is not None and reached <= b
        o["chars"] = total
        out[q] = o
    return out


def table(arms, sets, split="dev"):
    metrics = ["found8", "hit1", "found@4k", "found@8k", "found@16k"]
    print(f"{'arm':10}" + "".join(f"{s[:12]:>14}" for s in sets) + f"{'pooled':>10}  " +
          "  ".join(f"{m:>9}" for m in metrics[1:]) + "   chars p50  lat-cold p50")
    for a in arms:
        row, pooled, n = [], {m: 0 for m in metrics}, 0
        chars, lat = [], []
        ok = True
        for s in sets:
            o = outcomes(s, a, split)
            if o is None:
                row.append(f"{'-':>14}")
                ok = False
                continue
            sm = json.loads((HOME / "runs" / split / s / f"{a}.summary.json").read_text())
            lat.append(sm.get("latency_cold_ms_p50", sm["latency_ms_p50"]))
            row.append(f"{sum(v['found8'] for v in o.values()):>9}/{len(o):<4}")
            for m in metrics:
                pooled[m] += sum(v[m] for v in o.values())
            chars += [v["chars"] for v in o.values()]
            n += len(o)
        chars.sort()
        tail = (f"{pooled['found8']:>6}/{n:<3}  " + "  ".join(f"{pooled[m]:>9}" for m in metrics[1:]) +
                f"   {chars[len(chars) // 2] if chars else 0:>9}  {sorted(lat)[len(lat) // 2] if lat else 0:>10.0f}"
                if n else "")
        print(f"{a:10}" + "".join(row) + ("  " if ok else " *") + tail)


def pair(base, arms, sets, metric, split="dev"):
    ob = {s: outcomes(s, base, split) for s in sets}
    for a in arms:
        xa, xb, per = [], [], []
        for s in sets:
            oa = outcomes(s, a, split)
            if oa is None or ob[s] is None:
                continue
            ids = sorted(ob[s])
            x = [ob[s][i][metric] for i in ids]
            y = [oa[i][metric] for i in ids]
            xa += x
            xb += y
            per.append(f"{s[:10]} {sum(x)}->{sum(y)}")
        if not xa:
            continue
        lose, gain, p = mcnemar(xa, xb)
        d, lo, hi = boot_diff([float(v) for v in xa], [float(v) for v in xb])
        print(f"{a:10} vs {base:6} {metric:9} n={len(xa)}  {sum(xa)}->{sum(xb)}  +{gain}/-{lose}  "
              f"p={p:.3f}  diff {d:+.3f} [{lo:+.3f}, {hi:+.3f}]   " + "; ".join(per))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["table", "pair"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--sets", nargs="+", default=DEV_SETS)
    ap.add_argument("--metric", default="found8")
    a = ap.parse_args()
    if a.mode == "table":
        arms = a.names or sorted({p.name[:-13] for s in a.sets for p in (HOME / "runs" / "dev" / s).glob("*.summary.json")})
        table(arms, a.sets)
    else:
        pair(a.names[0], a.names[1:], a.sets, a.metric)


if __name__ == "__main__":
    main()
