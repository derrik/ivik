"""Retrieval measurement for Experiment 005D (corrected study layout).

Usage (from the repository root, with the embeddings venv python so the
pinned tokenizer and the neural candidates are available):

    $PY samples/experiment-005/005d/scripts/measure.py --role ROLE \
        --out OUTDIR --candidates c1,c2,... STUDY_DIR [STUDY_DIR ...]

One isolated worker per (candidate, corpus): the template corpus serves
control and A, the matched narrative corpus B and C, the delayed corpus
B-delayed, C-delayed and v4. The worker receives only the public corpus
(*.md files) and, per question, the question text and as_of.

Per question it archives the candidate's deep ranked list (non-pathfinders:
``search(depth=DEEP)``; pathfinders: the line-budget-DEEP selection, plus
the exploration pool) and every budget-specific selection:

* token budgets (primary): the delivered selection at budget b is
  - non-pathfinders: the longest prefix of the deep ranked list whose
    serialized cost (chronicle.Corpus.cost, pinned Qwen3 tokenizer, titles
    and Year lines included) is <= b;
  - pathfinders: the pathfinder's own token-budget selections are requested
    on a fixed ladder of native (whitespace-word) budgets; the delivered
    selection is the one from the largest native budget whose serialized
    cost is <= b (if none fits, the longest fitting prefix of the smallest).
    This packages the unmodified selector under the evaluator's token
    accounting; it uses no private information.
* line depths (diagnostic): non-pathfinders the first k lines,
  pathfinders their own line-budget-k selection.

Coverage, oracle ceilings and failure classes are computed here, in the
evaluator (chronicle.py). Writes OUTDIR/<study>/<candidate>.json.gz and a
run manifest.
"""

import argparse
import gzip
import json
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chronicle as ch  # noqa: E402
from ivik.retrieval.registry import parse_pathfinder  # noqa: E402
from ivik.runner.process import CandidateProcess  # noqa: E402

TOKEN_BUDGETS = (64, 128, 256, 512, 1024, 2048)
LINE_DEPTHS = (1, 3, 5, 8, 16)
DEEP = 300
NATIVE_LADDER = (4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384,
                 512, 768, 1024, 1536, 2048)
GROUPS = {"template": ("control", "A"), "matched": ("B", "C"),
          "delayed": ("B-delayed", "C-delayed", "v4")}
# Diagnostic perfect-extraction projections (project.py; evaluator-private
# annotations, NOT competitive): label -> (projection, source condition).
ORACLE_GROUPS = {"matched-lex": ("B-lex", "C-lex"),
                 "matched-full": ("B-full", "C-full")}
ORACLE_SOURCE = {"B-lex": "B", "C-lex": "C", "B-full": "B", "C-full": "C"}


def rss_kib(pid):
    try:
        with open("/proc/%d/status" % pid) as handle:
            for line in handle:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1])
    except OSError:
        return None
    return None


def classify(corpus, hops, pool, selected, budget, corpus_oracle):
    """Coverage and failure class of one answerable question at one budget."""
    cov = ch.complete(hops, selected)
    if cov == "complete":
        return cov, "success"
    if corpus_oracle is None or corpus_oracle[0] > budget:
        return cov, "infeasible"
    reach = ch.complete(hops, pool)
    if reach == "none":
        return cov, "retrieval"
    if reach == "partial":
        return cov, "traversal"
    within = ch.min_cost(corpus, hops, set(pool))
    if within is None or within[0] > budget:
        return cov, "budget"
    return cov, "selection"


def run_candidate(name, study, out_path, projection=False):
    pathfinder = parse_pathfinder(name) is not None
    records = []
    resources = {}
    groups = dict(ORACLE_GROUPS) if projection else dict(GROUPS)
    for kind, conditions in groups.items():
        source = ORACLE_SOURCE.get(conditions[0], conditions[0])
        corpus = study.corpus[source]
        corpus_dir = corpus.dir
        back = None
        if projection:
            root = os.path.join(study.path, "oracle", kind)
            corpus_dir = os.path.join(root, "corpus")
            with open(os.path.join(root, "mapping.json")) as handle:
                back = json.load(handle)

        def refs_of(hits, back=back):
            out, seen = [], set()
            for h in hits:
                ref = (h["document"], h["line"]) if isinstance(h, dict) else (h[1], h[2])
                if back is not None:
                    lines = back.get(ref[0])
                    original = lines[ref[1] - 1] if lines and 0 < ref[1] <= len(lines) else None
                    if original is None:
                        continue
                    ref = (ref[0], original)
                if ref not in seen:
                    seen.add(ref)
                    out.append(ref)
            return out
        started = time.perf_counter()
        with CandidateProcess(name, timeout=600) as worker:
            worker.ingest(corpus_dir, {})
            ingest_ms = (time.perf_counter() - started) * 1000.0
            query_ms = []
            for condition in conditions:
                source = ORACLE_SOURCE.get(condition, condition)
                hops_of = study.hops[source]
                for question in study.questions[source]:
                    qid = question["id"]
                    begun = time.perf_counter()
                    if pathfinder:
                        result = worker.search_multi(
                            question["question"], question["as_of"],
                            line_budgets=list(LINE_DEPTHS) + [DEEP],
                            token_budgets=list(NATIVE_LADDER))
                        elapsed = (time.perf_counter() - begun) * 1000.0
                        sel = {k: refs_of(v) for k, v in result["selections"].items()}
                        deep = sel["d%d" % DEEP]
                        pool = refs_of(result["pool"])
                        depth_sel = {k: sel["d%d" % k][:k] for k in LINE_DEPTHS}
                        budget_sel = {}
                        for b in TOKEN_BUDGETS:
                            chosen = None
                            for native in NATIVE_LADDER:
                                cand = sel["b%d" % native]
                                if corpus.cost(cand) <= b:
                                    chosen = (native, cand)
                            if chosen is None:
                                fitted, _ = corpus.fit(sel["b%d" % NATIVE_LADDER[0]], b)
                                chosen = (None, fitted)
                            budget_sel[b] = chosen
                        native_latency = result.get("latency_ms")
                        stops = result.get("stops")
                    else:
                        hits = worker.search(question["question"], question["as_of"],
                                             depth=DEEP)
                        elapsed = (time.perf_counter() - begun) * 1000.0
                        deep = refs_of(hits)
                        pool = deep
                        depth_sel = {k: deep[:k] for k in LINE_DEPTHS}
                        budget_sel = {b: (None, corpus.fit(deep, b)[0])
                                      for b in TOKEN_BUDGETS}
                        native_latency = None
                        stops = None
                    query_ms.append(elapsed)
                    hops = hops_of.get(qid)
                    rec = {"condition": condition, "id": qid,
                           "category": question.get("category"),
                           "answerable": hops is not None,
                           "hops": None if hops is None else len(hops),
                           "deep": deep, "pool_size": len(pool),
                           "latency_ms": round(elapsed, 3),
                           "native_latency_ms": native_latency, "stops": stops,
                           "budgets": {}, "depths": {}}
                    if pathfinder:
                        rec["pool"] = pool
                    oracle = None
                    if hops is not None:
                        oracle = ch.min_cost(corpus, hops)
                        rec["oracle"] = oracle
                        rec["reach"] = ch.complete(hops, pool)
                        rec["reach_oracle"] = ch.min_cost(corpus, hops, set(pool))
                    for b, (native, refs) in budget_sel.items():
                        entry = {"n": len(refs), "tokens": corpus.cost(refs)}
                        if pathfinder:
                            entry["refs"] = refs
                            entry["native"] = native
                        if hops is not None:
                            entry["cov"], entry["class"] = classify(
                                corpus, hops, pool, refs, b, oracle)
                        rec["budgets"][str(b)] = entry
                    for k, refs in depth_sel.items():
                        entry = {"n": len(refs), "tokens": corpus.cost(refs)}
                        if pathfinder:
                            entry["refs"] = refs
                        if hops is not None:
                            entry["cov"] = ch.complete(hops, refs)
                        rec["depths"][str(k)] = entry
                    records.append(rec)
            peak = rss_kib(worker.process.pid) if worker.process else None
        resources[kind] = {"ingest_ms": round(ingest_ms, 3),
                           "query_ms_total": round(sum(query_ms), 3),
                           "queries": len(query_ms), "peak_rss_kib": peak,
                           "corpus_tokens": corpus.total_tokens,
                           "corpus_words": corpus.words,
                           "documents": len(corpus.docs)}
    payload = {"candidate": name, "pathfinder": pathfinder,
               "study": os.path.basename(study.path.rstrip("/")),
               "seed": study.meta["seed"], "families": study.meta["settings"]["matched"]["families"],
               "resources": resources, "records": records}
    with gzip.open(out_path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=("development", "evaluation"))
    parser.add_argument("--out", required=True)
    parser.add_argument("--candidates", required=True)
    parser.add_argument("--oracle", action="store_true",
                        help="diagnostic perfect-extraction projections only")
    parser.add_argument("studies", nargs="+")
    args = parser.parse_args(argv)
    names = [n for n in args.candidates.split(",") if n]
    os.makedirs(args.out, exist_ok=True)
    tokens = ch.Tokens()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ch.ROOT,
                            capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "ivik"], cwd=ch.ROOT,
                           capture_output=True, text=True).stdout.strip()
    manifest = {"role": args.role, "candidates": names, "studies": args.studies,
                "token_budgets": TOKEN_BUDGETS, "line_depths": LINE_DEPTHS,
                "deep": DEEP, "native_ladder": NATIVE_LADDER,
                "oracle": args.oracle, "tokenizer": ch.TOKENIZER_ID, "tokenizer_sha256": ch.TOKENIZER_SHA256,
                "commit": commit, "ivik_dirty": dirty.splitlines(),
                "embed_device": os.environ.get("IVIK_EMBED_DEVICE"),
                "python": sys.version.split()[0], "platform": platform.platform(),
                "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(os.path.join(args.out, "manifest-%s.json" % time.strftime("%Y%m%dT%H%M%S")),
              "w") as handle:
        json.dump(manifest, handle, indent=2)
    for path in args.studies:
        study = ch.Study(path, tokens)
        target = os.path.join(args.out, os.path.basename(path.rstrip("/")))
        os.makedirs(target, exist_ok=True)
        for name in names:
            out_path = os.path.join(target, name + (".oracle" if args.oracle else "")
                                    + ".json.gz")
            if os.path.exists(out_path):
                continue
            begun = time.perf_counter()
            run_candidate(name, study, out_path + ".tmp", args.oracle)
            os.replace(out_path + ".tmp", out_path)
            print("DONE %s %s %.1fs" % (os.path.basename(path.rstrip("/")), name,
                                        time.perf_counter() - begun), flush=True)


if __name__ == "__main__":
    main()
