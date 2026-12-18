"""Hits files, official scoring, budget-matched scoring and paired statistics.

A hit is a list of corpus rows: the message it points at first, then any
shown beside it. A message is shown once per reply: a later hit does not
repeat a message an earlier hit already showed. `chars` is the length of all
messages shown, as recall-eval asks.

Budget-matched found: messages are read in reply order (hit by hit, each hit's
messages in order) and their characters added up; a question is found within
budget B when a gold message is reached before the running total exceeds B.
"""
import json
import random
import subprocess

from .common import HOME, SRC, scoring_files, write_jsonl

K = 8
BUDGETS = (2000, 4000, 8000, 16000, 32000)


def shown(corpus, hits):
    """The reply: [(hit index, row)] in reading order, each row once."""
    seen, out = set(), []
    for h, hit in enumerate(hits[:K]):
        for r in hit:
            if r not in seen:
                seen.add(r)
                out.append((h, r))
    return out


def hit_lines(corpus, questions, hits_by_q):
    lines = []
    for q in questions:
        hits = hits_by_q[q["id"]][:K]
        reply = shown(corpus, hits)
        by_hit = [[] for _ in hits]
        for h, r in reply:
            by_hit[h].append({"session_id": corpus.sid[r], "message": corpus.pos[r]})
        lines.append({"id": q["id"], "hits": [b for b in by_hit if b],
                      "chars": sum(len(corpus.text[r]) for _, r in reply)})
    return lines


def rank(corpus, q, hits):
    gold = {(g["session_id"], g["message"]) for g in q["gold"]}
    reply = shown(corpus, hits)
    nonempty = []
    for h, r in reply:
        if not nonempty or nonempty[-1] != h:
            nonempty.append(h)
        if (corpus.sid[r], corpus.pos[r]) in gold:
            return len(nonempty) - 1
    return None


def found_within(corpus, q, hits, budget):
    gold = {(g["session_id"], g["message"]) for g in q["gold"]}
    total = 0
    for _, r in shown(corpus, hits):
        total += len(corpus.text[r])
        if total > budget:
            return False
        if (corpus.sid[r], corpus.pos[r]) in gold:
            return True
    return False


def official(name, lines, tag, split="dev"):
    """Write the hits file and score it with recall-eval's own score.py."""
    qpath = scoring_files(name, split)
    out = HOME / "runs" / split / name / f"{tag}.jsonl"
    write_jsonl(out, lines)
    r = subprocess.run(["python3", "-I", str(SRC / "score.py"), str(qpath), str(out), "--ranks"],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr or r.stdout)
    (out.with_suffix(".score.txt")).write_text(r.stdout)
    ranks = {}
    for line in r.stdout.split("rank of each question")[1].splitlines()[1:]:
        qid, v = line.split()
        ranks[qid] = None if v == "-" else int(v) - 1
    return ranks, r.stdout


def summary(corpus, questions, hits_by_q, ranks):
    n = len(questions)
    rs = [ranks[q["id"]] for q in questions]
    chars = sorted(len_reply(corpus, hits_by_q[q["id"]]) for q in questions)
    out = {"n": n, "hit1": sum(r is not None and r < 1 for r in rs),
           "hit5": sum(r is not None and r < 5 for r in rs),
           "found8": sum(r is not None for r in rs),
           "mrr": round(sum(1 / (r + 1) for r in rs if r is not None) / n, 4),
           "chars_p50": chars[n // 2] if n % 2 else (chars[n // 2 - 1] + chars[n // 2]) // 2,
           "chars_p90": chars[min(n - 1, int(0.9 * n))]}
    for b in BUDGETS:
        out[f"found@{b // 1000}k"] = sum(found_within(corpus, q, hits_by_q[q["id"]], b) for q in questions)
    return out


def len_reply(corpus, hits):
    return sum(len(corpus.text[r]) for _, r in shown(corpus, hits))


# ------------------------------------------------------------- statistics

def mcnemar(a, b):
    """Exact two-sided McNemar on paired booleans: (a only, b only, p)."""
    from math import comb
    x = sum(1 for i, j in zip(a, b) if i and not j)
    y = sum(1 for i, j in zip(a, b) if j and not i)
    n = x + y
    if n == 0:
        return x, y, 1.0
    k = min(x, y)
    p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
    return x, y, p


def boot_diff(a, b, reps=10000, seed=8008):
    """Paired bootstrap 95% CI of mean(b) - mean(a)."""
    rnd = random.Random(seed)
    n = len(a)
    d = [y - x for x, y in zip(a, b)]
    means = sorted(sum(d[rnd.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return sum(d) / n, means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def save(name, tag, data, split="dev"):
    p = HOME / "runs" / split / name / f"{tag}.summary.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1))
