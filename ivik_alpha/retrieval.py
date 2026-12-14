"""Lexical retrieval with key expansion.

BM25 ranks memories against the question. Experiment 007 (H6) showed
that a correct reasoner over an incomplete evidence set still answers
unsupported when the competing or superseding statement is missing.
So every hit that has a structured key pulls in *all* memories sharing
that key (older values, rivals, hedged and denied statements), and a
structured query (subject and attribute) selects its key directly.

Lexical matching only: a question that shares no words with a memory
will not find it (documented limitation of the alpha).
"""

import math
import re

_STOP = set("""a an and are as at be by did do does for from had has have he
her his how i in is it its me my of on or our she so that the their them
they this to was we were what when where which who whom why will with you
your""".split())


def _stem(t):
    """Light plural/verb-s stripping (works -> work, notes -> note)."""
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def tokens(text):
    return [_stem(t) for t in re.findall(r"[a-z0-9]+",
                                         (text or "").casefold())
            if t not in _STOP]


def doc_text(m):
    return " ".join(x for x in (m["text"], m.get("subject"),
                                m.get("attribute"), m.get("value")) if x)


def bm25(query, docs, k1=1.2, b=0.75):
    toks = [tokens(d) for d in docs]
    n = len(toks)
    if not n:
        return []
    avg = sum(len(t) for t in toks) / n or 1.0
    terms = set(tokens(query))
    df = {t: sum(1 for d in toks if t in d) for t in terms}
    scores = []
    for d in toks:
        s = 0.0
        for t in terms:
            tf = d.count(t)
            if tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / avg))
        scores.append(s)
    return scores


def retrieve(memories, question=None, subject=None, attribute=None,
             top_k=8):
    """Ranked selection: ``[(memory, score, why)]``.

    ``why`` is ``match`` (lexical hit), ``key`` (selected by the
    structured query), ``linked`` (its subject is a hit's value) or
    ``expanded`` (shares a key with a hit or link).
    """
    from ivik_alpha.epistemic import key_of
    from ivik_alpha.store import norm
    picked = {}
    if subject:
        for m in memories:
            if norm(m.get("subject")) == norm(subject) and (
                    not attribute or norm(m.get("attribute")) == norm(attribute)):
                picked[m["id"]] = (m, float("inf"), "key")
    if question:
        scores = bm25(question, [doc_text(m) for m in memories])
        ranked = sorted(zip(memories, scores), key=lambda p: (-p[1],
                                                              p[0]["id"]))
        for m, s in ranked[:top_k]:
            if s > 0 and m["id"] not in picked:
                picked[m["id"]] = (m, s, "match")
    # One-hop links: a picked memory whose value names another subject
    # brings that subject's memories (``P's sister is Q`` -> Q's job),
    # ranked just below the memory that linked them.
    linked = {}
    for m, s, _ in list(picked.values()):
        v = norm(m.get("value"))
        if not v:
            continue
        for o in memories:
            if norm(o.get("subject")) == v and o["id"] != m["id"]:
                rank = s / 2 if s != float("inf") else 1e6
                own = picked.get(o["id"], (None, -1))[1]
                if rank > own and rank > linked.get(o["id"],
                                                    (None, -1))[1]:
                    linked[o["id"]] = (o, rank, "linked")
    picked.update(linked)
    keys = {key_of(m) for m, _, _ in picked.values() if key_of(m)}
    for m in memories:
        if m["id"] not in picked and key_of(m) in keys:
            picked[m["id"]] = (m, 0.0, "expanded")
    return sorted(picked.values(), key=lambda p: (-p[1], p[0]["id"]))
