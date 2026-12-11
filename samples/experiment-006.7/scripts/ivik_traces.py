"""006.7 phase 2: knowledge-reuse traces from IVIK's own retrieval.

For each IVIK world (``generate-world``, ``render-corpus``,
``generate-benchmark``), every benchmark question is retrieved with an
IVIK retriever (``search-corpus``). The ranked evidence lines are mapped
to their documents in rank order, giving that question's knowledge
bundle at widths k = 6, 24 and 48. A bundle holds fewer documents
when retrieval finds fewer.

Token lengths come from the backbone tokenizer and ``screen.Layout``,
the document and question rendering that ``engine.py`` uses.

    ivik_traces.py OUT.json --worlds 101-110 --size 50 --mutations 20 \
        --retrievers sqlite-bm25,hybrid-hash [--model-dir DIR]

The output stores, per world, the document token lengths and sha256s,
and per (retriever, question), the ranked document list. How queries
are ordered into a stream (sessions, interleaving, repeats) is decided
by ``reuse.py``, not here. Runs on the CPU only.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
IVIK = [sys.executable, os.path.join(ROOT, "ivik.py")]
HIT = re.compile(r"^HIT \d+ (\S+?):\d+ ")


def run(*args):
    out = subprocess.run(IVIK + list(args), capture_output=True, text=True,
                         check=True)
    return out.stdout


def parse_range(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--worlds", default="101-110")
    ap.add_argument("--size", type=int, default=50)
    ap.add_argument("--mutations", type=int, default=20)
    ap.add_argument("--per-category", type=int, default=20)
    ap.add_argument("--retrievers", default="sqlite-bm25,hybrid-hash")
    ap.add_argument("--depth", type=int, default=200)
    ap.add_argument("--widths", default="6,24,48")
    ap.add_argument("--model-dir", default=None)
    args = ap.parse_args()
    widths = [int(w) for w in args.widths.split(",")]
    layout = None
    if args.model_dir:
        from transformers import AutoTokenizer
        sys.path.insert(0, os.path.dirname(HERE))
        from screen import Layout
        layout = Layout(AutoTokenizer.from_pretrained(args.model_dir))
    result = {"worlds": [], "retrievers": args.retrievers.split(","),
              "widths": widths, "size": args.size,
              "mutations": args.mutations, "depth": args.depth}
    with tempfile.TemporaryDirectory() as tmp:
        for seed in parse_range(args.worlds):
            wdir = os.path.join(tmp, "w%d" % seed)
            cdir = os.path.join(tmp, "c%d" % seed)
            bdir = os.path.join(tmp, "b%d" % seed)
            run("generate-world", "--seed", str(seed), "--size",
                str(args.size), "--mutations", str(args.mutations),
                "--out", wdir)
            run("render-corpus", "--world", wdir, "--out", cdir)
            run("generate-benchmark", "--world", wdir, "--out", bdir,
                "--per-category", str(args.per_category),
                "--benchmark-version", "3")
            docs = {}
            for name in sorted(os.listdir(cdir)):
                with open(os.path.join(cdir, name)) as handle:
                    text = handle.read()
                docs[name] = {
                    "sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "text": text,
                    "tokens": (len(layout.doc_ids(text)) if layout else
                               len(text) // 4)}
            with open(os.path.join(bdir, "questions.json")) as handle:
                questions = json.load(handle)
            world = {"seed": seed, "documents": docs, "questions": []}
            for q in questions:
                entry = {"id": q["id"], "category": q["category"],
                         "as_of": q["as_of"],
                         "question": q["question"],
                         "q_tokens": (len(layout.question_ids(q["question"]))
                                      if layout else
                                      len(q["question"]) // 4),
                         "bundles": {}}
                for r in result["retrievers"]:
                    text = run("search-corpus", "--corpus", cdir,
                               "--retriever", r, "--query", q["question"],
                               "--as-of", str(q["as_of"]),
                               "--depth", str(args.depth))
                    ranked = []
                    for line in text.splitlines():
                        m = HIT.match(line)
                        if m and m.group(1) not in ranked:
                            ranked.append(m.group(1))
                    entry["bundles"][r] = ranked[:max(widths)]
                world["questions"].append(entry)
            result["worlds"].append(world)
            sizes = [len(q["bundles"][result["retrievers"][0]])
                     for q in world["questions"]]
            print("world %d docs=%d questions=%d bundle<48: %d" % (
                seed, len(docs), len(world["questions"]),
                sum(s < 48 for s in sizes)), flush=True)
    with open(args.out, "w") as handle:
        json.dump(result, handle)


if __name__ == "__main__":
    main()
