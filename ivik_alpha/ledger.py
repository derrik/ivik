"""The contract's assessment as reader context (Alpha.1, research).

``ledger(ev, ids)`` renders the epistemic contract's assessment of the
keys a reader was given. It is a short, deterministic text placed in the
*live* part of the prompt (after the memories, before the question), so
compiled per-memory artifacts never change: status depends on sibling
memories and on ``as_of``/``at``, which an artifact cannot know.

Two forms, so that experiments can tell what the memories contribute:

* ``values=True`` names the resolved values ("established: Harrowby");
* ``values=False`` names only roles and memory ids ("established
  [m_…]; superseded [m_…]"). The reader must take the values from the
  memories themselves.

``RULES`` is a terse version of Experiment 007's L1 reader rules, for
the live part of the prompt (the header stays the alpha header).
"""

RULES = (
    "Rules: Answer only about the person asked; never use another "
    "person's records. A correction, or a record with a later date, "
    "replaces an earlier one. If records conflict, give both values and "
    "say they conflict. If a record is hedged (perhaps), say it is "
    "uncertain. If the question assumes something the records do not "
    "support, say so. If no record answers the question, say you do not "
    "know.")

FORMAT_0067 = (
    "Answer in one or two plain sentences (not a number). If the records "
    "do not answer the question, say you do not know. End with a line "
    "'Sources: ' followed by the ids of the records you used.")

_ORDER = ("established", "conflicting", "weak", "denied", "superseded",
          "expired", "not_yet_valid", "open_questions")


def _ids(xs):
    return " ".join("[%s]" % i for i in xs)


def _vals(ev, xs):
    return ", ".join("%s [%s]" % (ev["memories"][i]["value"], i) for i in xs
                     if ev["memories"][i].get("value"))


def ledger(ev, ids, values=True):
    """Assessment lines for every key with a delivered memory, plus the
    queried key when it has no memories. Returns text, or None."""
    ids = set(ids)
    lines = []
    for a in ev["assessments"]:
        if not set(a["memories"]) & ids:
            continue
        roles = {r: [i for i in a["roles"].get(r, []) if i in ids]
                 for r in _ORDER}
        key = "%s / %s" % (a["subject"], a["attribute"])
        st = a["status"]
        if values:
            if st in ("known", "inferred"):
                s = "%s: %s, %s" % (key, st, a["value"])
            elif st == "conflicting":
                s = "%s: CONFLICTING (%s). Report both; do not choose." % (
                    key, _vals(ev, roles["conflicting"]))
            elif st == "uncertain":
                s = "%s: UNCERTAIN; only hedged records (%s)." % (
                    key, _vals(ev, roles["weak"]))
            else:
                s = "%s: %s" % (key, st)
            rest = ["%s: %s" % (r.replace("_", " "), _vals(ev, roles[r]))
                    for r in _ORDER[4:] if roles[r]]
        else:
            s = "%s: %s" % (key, st.upper() if st in (
                "conflicting", "uncertain") else st)
            rest = ["%s %s" % (r.replace("_", " "), _ids(roles[r]))
                    for r in _ORDER if roles[r]]
        if rest:
            s += "; " + "; ".join(rest)
        if a.get("assumption"):
            s += " (the later statement is taken to replace the earlier)"
        p = a.get("premise") or {}
        if p.get("result") == "false":
            s += ". The question assumes %s, which the records do not " \
                 "support" % p["presumed"]
        lines.append("- " + s.rstrip(".") + ".")
    q = ev.get("query") or {}
    if q.get("subject") and q.get("attribute") and not any(
            a.get("queried") for a in ev["assessments"]):
        lines.append("- %s / %s: no records." % (q["subject"],
                                                 q["attribute"]))
    if not lines:
        return None
    return ("Assessment of these records for %s (computed from their dates "
            "and wording):\n" % ev["at"][:10]) + "\n".join(lines)


# -- evidence-mode summary (Alpha.1) -----------------------------------------
_ANSWERS = ("known", "inferred")
_SAYS = {
    "known": "established",
    "inferred": "established by inference",
    "conflicting": "conflicting; do not choose between the values",
    "uncertain": "uncertain; only hedged records",
    "unknown": "no usable record",
}


def summary(ev):
    """The contract's assessment as a structured summary: one entry per
    assessed key, with the answer the contract supports (or none), every
    competing value with its role and provenance, and the assumption or
    premise result behind it. Deterministic: no reader is involved, and
    nothing here is generated text about the memories.

    ``text`` is a short rendering of the same entries (the value ledger
    of research/ablate.py), for callers that want one string."""
    mems = ev["memories"]
    keys = []
    for a in ev["assessments"]:
        cands = []
        for role in _ORDER:
            for i in a["roles"].get(role, []):
                m = mems.get(i)
                if not m:
                    continue
                cands.append({
                    "value": m.get("value"), "role": role, "memory": i,
                    "observed_at": m["observed_at"],
                    "last_observed_at": m.get("last_observed_at"),
                    "valid_from": m.get("valid_from"),
                    "valid_to": m.get("valid_to"),
                    "basis": m["basis"], "modality": m["modality"]})
        k = {"subject": a["subject"], "attribute": a["attribute"],
             "queried": bool(a.get("queried")), "status": a["status"],
             "answer": a["value"] if a["status"] in _ANSWERS else None,
             "says": _SAYS.get(a["status"], a["status"]),
             "candidates": cands}
        if a["status"] == "conflicting":
            k["conflicting_values"] = list(a.get("candidates") or [])
        if a.get("assumption"):
            k["assumption"] = a["assumption"]
        p = a.get("premise") or {}
        if p.get("result"):
            k["premise"] = {"presumed": p.get("presumed"),
                            "result": p["result"]}
        keys.append(k)
    q = ev.get("query") or {}
    missing = bool(q.get("subject") and q.get("attribute") and not any(
        k["queried"] for k in keys))
    return {"status": ev["status"], "as_of": ev["as_of"], "at": ev["at"],
            "keys": keys, "queried_key_without_records": missing,
            "text": ledger(ev, list(mems), values=True),
            "note": "the contract's own assessment; no reader was used"}
