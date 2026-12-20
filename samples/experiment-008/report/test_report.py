"""Descriptive tables for RESULTS.md, computed after the preregistered test run.

Reporting only: it reads the frozen run's hits and summaries and changes no ranking.
It lives outside r8/ so the frozen code hashes stay as recorded in freeze.json.
Needs R8_UNLOCK_TEST. Run from the experiment directory:

    R8_UNLOCK_TEST=$(sha256sum PREREGISTRATION.md | cut -d' ' -f1) \
        .venv/bin/python -m report.test_report

Everything here beyond r8.confirm's own output is exploratory: the held-out-only
contrasts in particular are uncorrected and were not preregistered as tests.
"""
import json
import statistics

from r8 import confirm, failures
from r8.common import HOME, SETS, questions

HELD = "thomasmustier-pi-sessions"
COUNTS = ["found8", "hit1", "hit5"] + confirm.BUDGETS


def arm_row(data, arm, sets):
    keys = [k for k in data[arm] if k[0] in sets]
    o = [data[arm][k] for k in keys]
    chars = sorted(v["chars"] for v in o)
    row = {"n": len(o), "curve": sum(confirm.curve(v) for v in o) / len(o),
           "mrr": sum(v["rr"] for v in o) / len(o),
           "chars_p50": chars[len(chars) // 2], "chars_p90": chars[int(0.9 * len(chars))]}
    row.update({m: sum(v[m] for v in o) for m in COUNTS})
    lat = []
    for s in sets:
        p = HOME / "runs" / "test" / s / f"{arm}.summary.json"
        sm = json.loads(p.read_text())
        if "latency_ms_p50" in sm:
            lat.append((sm["latency_ms_p50"], sm.get("latency_cold_ms_p50", sm["latency_ms_p50"]),
                        sm.get("latency_cold_ms_p95")))
    if lat:
        row["lat_warm_p50"] = statistics.median(x[0] for x in lat)
        row["lat_cold_p50"] = statistics.median(x[1] for x in lat)
        row["lat_cold_p95_max"] = max((x[2] for x in lat if x[2] is not None), default=None)
    return row


def held_out_contrast(data, base, arm):
    only = {a: {k: v for k, v in data[a].items() if k[0] == HELD} for a in (base, arm)}
    r = confirm.contrast(only, base, arm, "curve")
    for m in ("found@8k", "found8"):
        b = sum(v[m] for v in only[base].values())
        a = sum(v[m] for v in only[arm].values())
        r[m] = [b, a]
    return r


def test_failures(arm):
    """r8.failures.diagnose on the test half (it reads dev by default)."""
    failures.questions = lambda name: questions(name, "test")
    out = {}
    for name in SETS:
        out[name] = failures.diagnose(name, HOME / "runs" / "test" / name / f"{arm}.jsonl")
    return out


def summarize_failures(rows_by_set):
    keys = ["gold_in_bm25_30", "hit_in_gold_exchange", "hit_is_gold_frame", "hit_in_gold_session",
            "hit_in_gold_project", "gold_long", "terse_ruling", "time_phrase", "script_mismatch"]
    out = {}
    for name, rows in rows_by_set.items():
        miss = [r for r in rows if r["rank"] is None]
        found = [r for r in rows if r["rank"] is not None]
        out[name] = {"n": len(rows), "miss": len(miss),
                     "low": sum(1 for r in rows if r["rank"] is not None and r["rank"] >= 5),
                     "miss_counts": {k: sum(bool(r[k]) for r in miss) for k in keys},
                     "found_counts": {k: sum(bool(r[k]) for r in found) for k in keys},
                     "gold_long_all": sum(r["gold_long"] for r in rows),
                     "terse_all": sum(r["terse_ruling"] for r in rows),
                     "time_all": sum(r["time_phrase"] for r in rows)}
    return out


def main():
    data = confirm.load("test")
    dev = json.loads((HOME / "analysis" / "confirm-dev.json").read_text())
    test = json.loads((HOME / "analysis" / "confirm-test.json").read_text())
    rep = {"pooled": {a: arm_row(data, a, SETS) for a in confirm.ARMS},
           "held_out": {a: arm_row(data, a, [HELD]) for a in confirm.ARMS},
           "shared": {a: arm_row(data, a, [s for s in SETS if s != HELD]) for a in confirm.ARMS},
           "held_out_contrasts": {}, "dev_vs_test": {}, "failures": {}}
    devc = {c["id"]: c for c in dev["primary"] + dev["secondary"]}
    for c in test["primary"] + test["secondary"]:
        rep["held_out_contrasts"][c["id"]] = held_out_contrast(data, c["base"], c["arm"])
        d = devc.get(c["id"])
        rep["dev_vs_test"][c["id"]] = {"dev": d["curve"]["diff"] if d else None, "test": c["curve"]["diff"]}
    for arm in ("C5", "C5+E", "C5+K2Wp"):
        rep["failures"][arm] = summarize_failures(test_failures(arm))
    out = HOME / "analysis" / "report-test.json"
    out.write_text(json.dumps(rep, indent=1))

    fmt = "{:9} {:>5} {:>5} {:>5} {:>5} {:>5} {:>5} {:>6} {:>6} {:>6} {:>6} {:>7} {:>7} {:>8} {:>8}"
    for part in ("pooled", "held_out", "shared"):
        print(f"\n== {part}")
        print(fmt.format("arm", "curve", "f8", "hit1", "hit5", "mrr", "2k", "4k", "8k", "16k", "32k",
                         "ch50", "ch90", "warm", "cold"))
        for a, r in sorted(rep[part].items(), key=lambda x: -x[1]["curve"]):
            print(fmt.format(a, f"{r['curve']:.3f}", r["found8"], r["hit1"], r["hit5"], f"{r['mrr']:.3f}",
                             *[r[b] for b in confirm.BUDGETS], r["chars_p50"], r["chars_p90"],
                             f"{r.get('lat_warm_p50', 0):.0f}", f"{r.get('lat_cold_p50', 0):.0f}"))
    print("\n== held-out only contrasts (exploratory, uncorrected) and dev vs test pooled curve diff")
    names = {c["id"]: (c["base"], c["arm"]) for c in test["primary"] + test["secondary"]}
    for k, r in rep["held_out_contrasts"].items():
        dv = rep["dev_vs_test"][k]
        print(f"{k:4} {names[k][1]:8} vs {names[k][0]:8} held {r['diff']:+.4f} "
              f"[{r['ci95'][0]:+.4f}, {r['ci95'][1]:+.4f}] p {r['p']:.4f} "
              f"f8k {r['found@8k'][0]}->{r['found@8k'][1]} f8 {r['found8'][0]}->{r['found8'][1]}   "
              f"dev {dv['dev']:+.4f} test {dv['test']:+.4f}" if dv["dev"] is not None else "")
    print("\n== test failures (misses at found8)")
    for arm, by in rep["failures"].items():
        for name, s in by.items():
            print(f"{arm:8} {name[:14]:14} n {s['n']:3} miss {s['miss']:3} low {s['low']:2} "
                  + " ".join(f"{k[:12]}={v}" for k, v in s["miss_counts"].items())
                  + f" | all: long {s['gold_long_all']} terse {s['terse_all']} time {s['time_all']}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
