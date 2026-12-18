"""Question-independent structure built at ingestion, for factors L, E and T.

Per message: whether it carries prose (an assistant or user message with text
content, not only tool calls), and the identifiers it mentions (PR/issue
numbers, file paths, commit hashes). Per exchange: its user turn, its last
prose reply (the agent's report) and the next user turn (the ruling).
"""
import collections
import json
import pickle
import re
import time

from . import corpus as corpus_mod
from .common import HOME, session_list

IDENT = re.compile(r"(?:PR|pr|pull|issue|#)\s*#?(\d{2,6})\b|"
                   r"\b((?:[\w.-]+/)+[\w.-]+\.(?:rs|py|ts|tsx|js|go|md|toml|json|yaml|yml|svelte|swift|java|kt|c|h|cpp|sh))\b|"
                   r"\b([0-9a-f]{7,12})\b")


def idents(text):
    out = set()
    for pr, path, sha in IDENT.findall(text[:20000]):
        if pr:
            out.add("#" + pr)
        elif path:
            out.add(path.split("/")[-1] if path.count("/") > 3 else path)
        elif sha and re.search(r"[a-f]", sha) and re.search(r"\d", sha):
            out.add(sha[:7])
    return out


class Structure:
    def __init__(self, prose, report, idents_by_row, ident_rows):
        self.prose, self.report = prose, report
        self.idents, self.ident_rows = idents_by_row, ident_rows


def build(c):
    t0 = time.time()
    prose = [False] * len(c)
    for _, row, _ in corpus_mod._sessions(session_list(c.name)):
        s = row["session_id"]
        for p, m in enumerate(json.loads(x) for x in row["messages"]):
            content = m.get("content")
            has = isinstance(content, str) and bool(content.strip()) or (
                isinstance(content, list) and any(isinstance(b, dict) and b.get("text") for b in content))
            if has and m.get("role") in ("user", "assistant"):
                prose[c.row[(s, p)]] = True
    report = {}
    for i in range(len(c)):
        if prose[i] and c.role[i] == "assistant" and c.ex_start[i] >= 0:
            report[(c.sid[i], c.ex_start[i])] = i  # the last one wins
    by_row, rows = {}, collections.defaultdict(list)
    for i in range(len(c)):
        if prose[i]:
            ids = idents(c.text[i])
            if ids:
                by_row[i] = ids
                for x in ids:
                    rows[x].append(i)
    st = Structure(prose, report, by_row, dict(rows))
    from .costs import record
    record(c.name, {"step": "structure", "wall_s": round(time.time() - t0, 1),
                    "identifiers": len(rows), "prose_rows": sum(prose)})
    return st


def load(c):
    path = HOME / "cache" / "structure" / f"{c.name}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    st = build(c)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(st, protocol=pickle.HIGHEST_PROTOCOL))
    return st


def exchange_frame(c, st, r):
    """The exchange around row r: its user turn, its report, the next user turn."""
    s, a, b = c.sid[r], c.ex_start[r], c.ex_end[r]
    out = []
    if a >= 0:
        u = c.row.get((s, a))
        if u is not None:
            out.append(u)
        rep = st.report.get((s, a))
        if rep is not None:
            out.append(rep)
    nxt = c.row.get((s, b))
    if nxt is not None and c.role[nxt] == "user":
        out.append(nxt)
    return [x for x in out if x != r]


# ------------------------------------------------------------- supersession

def _grams(t, n=5):
    t = " ".join(t.split())[:4000]
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))}


def successors(c, st, min_chars=200, thresh=0.5):
    """For each prose message, the latest later message of the same session
    that restates it (5-gram containment >= thresh): the final version."""
    path = HOME / "cache" / "structure" / f"{c.name}.succ.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    t0 = time.time()
    by_s = collections.defaultdict(list)
    for i in range(len(c)):
        if st.prose[i] and c.role[i] == "assistant" and len(c.text[i]) >= min_chars:
            by_s[c.sid[i]].append(i)
    succ = {}
    for rows in by_s.values():
        g = {i: _grams(c.text[i]) for i in rows}
        for a_i, a in enumerate(rows):
            for b in rows[a_i + 1:]:
                inter = len(g[a] & g[b])
                if inter / max(1, min(len(g[a]), len(g[b]))) >= thresh:
                    succ[a] = b  # rows are in order, so the last match is the latest
    path.write_bytes(pickle.dumps(succ, protocol=pickle.HIGHEST_PROTOCOL))
    from .costs import record
    record(c.name, {"step": "successors", "wall_s": round(time.time() - t0, 1), "links": len(succ)})
    return succ


def latest(succ, r):
    seen = set()
    while r in succ and r not in seen:
        seen.add(r)
        r = succ[r]
    return r
