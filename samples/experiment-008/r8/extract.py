"""Full-corpus knowledge acquisition (factor K), resumable.

usage: python -m r8.extract --sets funes-memory [...]

Every exchange of each set, in corpus order; cached windows are skipped, so a
stopped run resumes where it left off. Never reads a question file. Writes a
cost record per set when the set completes.
"""
import argparse
import time

from . import corpus as corpus_mod
from .acquire import Cache, acquire, exchanges, prompt_sha
from .costs import record


def run(name, log):
    c = corpus_mod.load(name)
    exs = exchanges(c)
    t0, done_windows, fresh_s = time.time(), 0, 0.0
    claims = parse = dropped = trunc = yielded = 0
    step = max(1, len(exs) // 200)
    for i in range(0, len(exs), step):
        recs = acquire(c, exs[i:i + step], log)
        for r in recs:
            m = r["meta"]
            done_windows += 1
            claims += len(r["claims"])
            parse += m.get("parse_error", 0)
            dropped += m.get("dropped", 0)
            trunc += m.get("finish") == "length"
            yielded += m.get("yielded_s", 0)
            fresh_s += m.get("ms", 0) / 1000
        j = min(len(exs), i + step)
        el = time.time() - t0
        log(f"{name} {j}/{len(exs)} exchanges  {done_windows} windows  {claims} claims  "
            f"elapsed {el / 3600:.2f} h")
    record(name, {"step": f"acquire:{prompt_sha()}", "exchanges": len(exs), "windows": done_windows,
                  "claims": claims, "parse_errors": parse, "dropped": dropped, "truncated": trunc,
                  "gpu_s_total": round(fresh_s, 1), "yielded_s_total": yielded,
                  "wall_s_this_run": round(time.time() - t0, 1)})
    n = Cache().db.execute("SELECT count(*) FROM r WHERE setname=?", (name,)).fetchone()[0]
    log(f"{name} complete: {n} cached windows, {claims} claims, GPU {fresh_s / 3600:.1f} h")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", required=True)
    a = ap.parse_args()
    log = lambda m: print(m, flush=True)
    for name in a.sets:
        run(name, log)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
