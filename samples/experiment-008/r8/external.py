"""Score published per-question hits of other systems on our split, with our measures.

usage: python -m r8.external [--split dev]

funes 1.14.0 (dacorvo/funes-recall-eval) is saved as arm X-funes. Hits are
read as published (frames included), deduplicated as for our arms, scored by
the official score.py on the split's questions, and budget-scored with the
full text of every message shown (funes's own `chars` may count differently).
"""
import argparse
import time

from . import corpus as corpus_mod
from .common import DEV_SETS, SETS, SRC, read_jsonl, questions
from .evaluate import hit_lines, official, save, summary

FUNES = SRC.parent / "dacorvo_funes-recall-eval" / "results"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    a = ap.parse_args()
    sets = DEV_SETS if a.split == "dev" else list(SETS)
    for name in sets:
        c = corpus_mod.load(name)
        qs = questions(name, a.split)
        ids = {q["id"] for q in qs}
        pub = {l["id"]: l for l in read_jsonl(FUNES / name / "steps" / "1.14.0" / "recall.jsonl") if l["id"] in ids}
        hits, unknown = {}, 0
        for q in qs:
            hs = []
            for h in pub.get(q["id"], {"hits": []})["hits"]:
                rows = []
                for m in h:
                    r = c.row.get((m["session_id"], m["message"]))
                    if r is None:
                        unknown += 1
                    else:
                        rows.append(r)
                if rows:
                    hs.append(rows)
            hits[q["id"]] = hs
        lines = hit_lines(c, qs, hits)
        ranks, _ = official(name, lines, "X-funes", a.split)
        s = summary(c, qs, hits, ranks)
        s.update({"ranks": ranks, "latency_ms_p50": 0, "source": "dacorvo/funes-recall-eval 1.14.0",
                  "unknown_messages": unknown})
        save(name, "X-funes", s, a.split)
        print(f"{name:26} X-funes found8 {s['found8']}/{s['n']} hit1 {s['hit1']} found@8k {s['found@8k']} "
              f"chars p50 {s['chars_p50']} unknown {unknown}", flush=True)


if __name__ == "__main__":
    main()
