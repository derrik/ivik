"""Queries: evidence (default), text; verification of reader answers.

* ``evidence``: no generation. Returns the retrieved memories grouped by
  structured key, each key assessed by the epistemic contract, plus
  unstructured evidence. This is the mode for an external intelligence
  (Lisa).
* ``text``: the selected memories are delivered as text to the local
  reader, which answers; the answer is then verified.

Verification (``none``, ``light``, ``contract``) reports outcomes next to
the reader's answer. It never replaces the answer, and a reader failure
is never reported as an answer.
"""

import re
import time

from ivik_alpha import epistemic
from ivik_alpha import telemetry as tel
from ivik_alpha.retrieval import retrieve
from ivik_alpha.store import StoreError, norm, now, ts

MODES = ("evidence", "text", "neural", "compare")
VERIFY_LEVELS = ("none", "light", "contract")
ASSISTS = ("none", "assessment")
ASSIST_NOTE = ("the reader was given the contract's assessment, with values; "
               "this answer rewords that assessment and is not evidence that "
               "the reader (or neural memory) read the memories")
_ID = re.compile(r"\bm_[0-9a-f]{12}\b")
_ABSTAIN = re.compile(
    r"\b(do not know|don't know|not (?:mentioned|stated|specified|provided|"
    r"recorded|known|contain(?:ed)?|include(?:d)?|available)|no (?:information|"
    r"records?|mention|data)|cannot (?:determine|be determined|be answered|"
    r"say|tell)|unknown|unclear|not sure|(?:does|do) not (?:say|state|"
    r"mention|contain|provide|specify|include|indicate))\b", re.I)
ROLE_ORDER = ("established", "conflicting", "weak", "denied",
              "open_questions", "superseded", "expired", "not_yet_valid",
              "not_yet_observed")


class Unavailable(RuntimeError):
    """The requested backend cannot serve now (maps to HTTP 503)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _mentions(text, value):
    v = norm(value)
    return bool(v) and re.search(r"(^|\W)%s($|\W)" % re.escape(v),
                                 norm(text) or "") is not None


_NEG = re.compile(r"\b(not|never|no longer|didn't|did not|isn't|is not|"
                  r"wasn't|was not|doesn't|does not|incorrect|false|"
                  r"actually|rather than|instead)\b", re.I)


def rejects_premise(answer, presumed, established):
    """The answer denies ``presumed`` (a negation in a sentence that names
    it) or states the established value without the presumed one."""
    for sent in re.split(r"(?<=[.!?;])\s+", answer):
        if _mentions(sent, presumed) and _NEG.search(sent):
            return True
    return bool(established) and _mentions(answer, established) and \
        not _mentions(answer, presumed)


def evidence(store, req, caps=epistemic.FULL):
    question = req.get("question")
    subject, attribute = req.get("subject"), req.get("attribute")
    if not question and not subject:
        raise StoreError("give a question, or a subject (and attribute)")
    as_of = ts(req.get("as_of"), "as_of") or now()
    at = ts(req.get("at"), "at") or as_of
    memories = store.all_active()
    hits = retrieve(memories, question, subject, attribute)
    score = {m["id"]: s for m, s, _ in hits}
    why = {m["id"]: w for m, _, w in hits}
    keyed, loose = epistemic.group([m for m, _, _ in hits])
    assessments = []
    for k, members in keyed.items():
        a = epistemic.assess(members, as_of, caps, at)
        a["subject"], a["attribute"] = members[0]["subject"], members[0]["attribute"]
        a["memories"] = sorted(m["id"] for m in members)
        a["score"] = max(score[m["id"]] for m in members)
        queried = bool(subject and attribute and k == (norm(subject),
                                                       norm(attribute)))
        a["queried"] = queried
        if queried and req.get("presumed") is not None:
            a["premise"] = {"presumed": req["presumed"],
                            "result": epistemic.check_premise(
                                a, req["presumed"], caps)}
        assessments.append(a)
    assessments.sort(key=lambda a: (-a["queried"], -a["score"], a["memories"]))
    by_id = {m["id"]: m for m, _, _ in hits}
    status = "evidence" if hits else "unknown"
    if subject and attribute:
        q = [a for a in assessments if a["queried"]]
        status = q[0]["status"] if q else "unknown"
        if q and q[0].get("premise", {}).get("result") == "false":
            status = "false_premise"
    for a in assessments:
        a["score"] = None if a["score"] == float("inf") else round(a["score"], 3)
    ev = {
        "as_of": as_of, "at": at, "status": status,
        "query": {"subject": subject, "attribute": attribute,
                  "presumed": req.get("presumed")},
        "assessments": assessments,
        "unstructured": [
            {"id": m["id"], "score": round(score[m["id"]], 3)
             if score[m["id"]] != float("inf") else None} for m in
            sorted(loose, key=lambda m: -score[m["id"]])],
        "memories": {i: {k: m[k] for k in (
            "id", "version", "kind", "text", "subject", "attribute", "value",
            "modality", "basis", "observed_at", "valid_from", "valid_to",
            "supersedes")} | {"retrieved_by": why[i],
                              "last_observed_at": max(
                                  [m["observed_at"]] + [
                                      o for o in m.get("observations") or ()
                                      if o <= as_of])}
            for i, m in by_id.items()},
    }
    from ivik_alpha.ledger import summary
    ev["summary"] = summary(ev)       # Alpha.1: deterministic, no reader
    return ev


def select_for_reader(ev, limit):
    """Up to ``limit`` memories for a reader. Units (one per structured
    key, one per unstructured memory) are ranked by relevance, the
    queried key first; within a key, memories go in epistemic-role order
    (established and conflicting first, superseded last). Returns
    (ids, withheld)."""
    units = []
    for a in ev["assessments"]:
        rank = {r: n for n, r in enumerate(ROLE_ORDER)}
        members = sorted(((rank[r], i) for r, ids in a["roles"].items()
                          for i in ids))
        s = float("inf") if a["queried"] or a["score"] is None else a["score"]
        units.append((s, [i for _, i in members]))
    for u in ev["unstructured"]:
        units.append((float("inf") if u["score"] is None else u["score"],
                      [u["id"]]))
    units.sort(key=lambda u: -u[0])
    ids = list(dict.fromkeys(i for _, members in units for i in members))
    return ids[:limit], ids[limit:]


# -- reading an answer (verification v2) ----------------------------------------
# v1 (the step-4 held-out run) is kept verbatim in research/verify_v1.py.
VERIFY_VERSION = 2.2
_SENT = re.compile(r"(?<=[.!?;])\s+|\n+")
_ANSWER_LINE = re.compile(r"\b(?:final answer|answer)\s*:\s*(.+)$", re.I)
_CONCLUDE = re.compile(
    r"(?:\b(?:therefore|thus|hence|so,|consequently|in conclusion)|,\s*so\b|"
    r"the (?:correct |final |most accurate )?answer (?:is|remains)|"
    r"(?:most|best) (?:current|recent|up-to-date|accurate) (?:information|"
    r"record|answer) (?:indicates|shows|states|is)|"
    r"\bas of \d{4}-\d{2}-\d{2},)", re.I)
_SUBORDINATE = re.compile(r"^\s*(?:since|because|as|given(?: that)?|although|"
                          r"while)\b", re.I)
_REPORT = re.compile(r"^\s*(?:the|this|that|it|these)\b[^.]{0,40}\b(?:document|"
                     r"record|fact|information|source)s?\b|^\s*it only\b",
                     re.I)
_OUTRIGHT = re.compile(
    r"\b((?:i|we|you) (?:do not|don't|cannot|can't) (?:know|determine|"
    r"answer|confirm|say|tell)|(?:cannot|can't|could not) be (?:determined|"
    r"answered|confirmed)|(?:unable|not possible) to (?:determine|answer|"
    r"confirm)|(?:does|do) not (?:contain|provide|include|have) (?:any )?"
    r"(?:information|records?|details))", re.I)
_HEDGED = re.compile(r"\b(perhaps|possibly|probably|maybe|may|might|"
                     r"uncertain|unconfirmed|not confirmed|not certain|hedged|"
                     r"unverified|tentative|likely|suggest\w*)\b", re.I)
_DISPUTE = re.compile(r"\b(conflict\w*|contradict\w*|disagree\w*|"
                      r"inconsistent|ambiguous|both|either|two (?:different )?"
                      r"(?:records|sources|statements|values))\b", re.I)
_ACKNOWLEDGES = re.compile(        # v2.2: names the conflict as such
    r"\b(conflict\w*|contradict\w*|inconsistent|disagree\w*|ambiguous|"
    r"discrepan\w*|competing|unresolved|(?:unclear|not clear|cannot tell|"
    r"can't tell) which|which (?:one|of the two) is (?:correct|current|"
    r"true))\b", re.I)
_RESIDES = re.compile(r"\b(lived|lives|living|moved|moving|relocated|"
                      r"settled)\b", re.I)
_DENIES = re.compile(r"\b(not|no|never|without|why|nor)\b|n't\b", re.I)
_NEG_AFTER = re.compile(r"^[^.;]{0,60}?\b(?:is|was|are|were) (?:overridden|"
                        r"overruled|superseded|outdated|incorrect|wrong|"
                        r"no longer)\b", re.I)
_NEG_BEFORE = re.compile(r"\b(?:not|no longer|rather than|instead of|never|"
                         r"formerly|previously|used to)\s+(?:\w+\s+){0,2}$",
                         re.I)


_PRIOR_BEFORE = re.compile(          # v2.1: a record the answer set aside
    r"\b(?:earlier|previous|prior|original|older|former|outdated|"
    r"supersed(?:es|ing)|replac(?:es|ing)|corrects|correcting|"
    r"overrid(?:es|ing)|(?:later|newer|more recent) than)\b"
    r"(?:(?!\b(?:by|later|latest|newer|recent|current|now|is|was)\b)"
    r"[^.;,]){0,60}$", re.I)
_QUOTE = re.compile(r"\"[^\"]*\"|“[^”]*”")


def _asserted(sentence, value):
    """``value`` is mentioned in ``sentence`` and not negated, quoted or
    named as a set-aside record there."""
    if not value:
        return False
    low = _QUOTE.sub('""', sentence).lower()
    for m in re.finditer(r"(?<![\w-])%s(?![\w-])" % re.escape(
            value.lower()), low):
        if _NEG_BEFORE.search(low[:m.start()]) or \
                _NEG_AFTER.search(low[m.end():]) or \
                _PRIOR_BEFORE.search(low[:m.start()]):
            continue
        return True
    return False


def _words(text):
    return set(re.findall(r"[\w'-]+", (text or "").casefold()))


def _lead(sentence):
    return re.split(r"\b(?:because|but|since|although|as)\b|[,;:]",
                    sentence, maxsplit=1)[0]


def _abstains(sentence, values):
    if _OUTRIGHT.search(_lead(sentence)):
        return True
    return bool(_OUTRIGHT.search(sentence) or _ABSTAIN.search(sentence)) \
        and not any(_asserted(sentence, v) for v in values)


def read_answer(body, ev=None, delivered=()):
    """Sentences, the conclusion (index into sentences) and abstention.

    The conclusion is an ``Answer:`` line; else the latest sentence with a
    conclusion marker that states a value or abstains; else the first
    sentence if it abstains outright, or if it states a value for the
    queried attribute; else the last sentence if it abstains; else the
    first sentence."""
    sents = [x.strip() for x in _SENT.split(body or "") if x.strip()]
    if not sents:
        return {"sentences": [], "conclusion": None, "abstained": True}
    mems = (ev or {}).get("memories", {})
    values = sorted({m["value"] for i, m in mems.items() if m.get("value")})
    attr = norm(((ev or {}).get("query") or {}).get("attribute"))
    attr_values = {m["value"] for m in mems.values()
                   if m.get("value") and norm(m.get("attribute")) == attr}
    conclusion, text = None, None
    for i in range(len(sents) - 1, -1, -1):
        m = _ANSWER_LINE.search(sents[i])
        if m:
            conclusion, text = i, m.group(1)
            break
    last = sents[-1]
    finals = attr_values or values     # v2.1: a value for the asked key
    if conclusion is None and len(sents) > 1 and \
            any(_asserted(last, v) for v in finals) and \
            not _HEDGED.search(last) and not _REPORT.match(last) and \
            not _OUTRIGHT.search(last) and not _OUTRIGHT.search(sents[0]):
        conclusion = len(sents) - 1        # a plain final statement
    if conclusion is None:
        for i in range(len(sents) - 1, -1, -1):
            if not _CONCLUDE.search(sents[i]):
                continue
            f = _after_marker(sents[i])    # v2.1: the marker's own clause
            if any(_asserted(f, v) for v in values) or _abstains(f, values):
                conclusion = i
                break
    if conclusion is None:
        first, last = sents[0], sents[-1]
        if _OUTRIGHT.search(_lead(first)) or (
                attr_values and any(_asserted(first, v) for v in attr_values)):
            conclusion = 0
        elif len(sents) > 1 and (_OUTRIGHT.search(last) or (
                attr_values and _abstains(last, values))):
            conclusion = len(sents) - 1
        else:
            conclusion = 0
    text = text if text is not None else sents[conclusion]
    return {"sentences": sents, "conclusion": conclusion,
            "conclusion_text": text, "focus": focus(text, values),
            "abstained": _abstains(text, values)}


def _after_marker(x):
    last = None
    for m in _CONCLUDE.finditer(x):
        last = m
    return x[last.end():] if last else x


def focus(x, values=()):
    """The part of a conclusion that carries it: after its last conclusion
    marker, after a leading subordinate clause, or its main clause. Falls
    back to the whole sentence if that part names no value."""
    last = None
    for m in _CONCLUDE.finditer(x):
        last = m
    if last:
        f = x[last.end():]
    elif _SUBORDINATE.match(x) and "," in x:
        f = x[x.rindex(",") + 1:]
    else:
        f = re.split(r",?\s+\b(?:as|because|since|and moved|but)\b", x,
                     maxsplit=1)[0]
    if values and not any(_asserted(f, v) for v in values):
        return x
    return f


def parse_answer(text, ev=None, delivered=()):
    body, _, sources = text.rpartition("Sources:")
    if not _:
        body, sources = text, ""
    cited = list(dict.fromkeys(_ID.findall(sources) or _ID.findall(text)))
    body = body.strip() or text.strip()
    return body, cited, read_answer(body, ev, delivered)["abstained"]


def _named(sentence, subjects, tokens):
    """Subjects a sentence names: the full name, a name token unique to
    one subject, or (for the subject ``user``) you / your / the user."""
    out, low = set(), sentence.lower()
    for s in subjects:
        if s.lower() in low:
            out.add(s)
        elif s.lower() == "user" and re.search(r"\b(you|your|the user)\b",
                                               low):
            out.add(s)
        else:
            for t in re.findall(r"[A-Za-z][\w'-]{2,}", s):
                if len(tokens.get(t.lower(), ())) == 1 and re.search(
                        r"\b%s\b" % re.escape(t), sentence):
                    out.add(s)
                    break
    return out


def _scopes(sents, subjects, queried):
    """For each sentence, the subjects it is about: those it names, else
    those of the previous sentence (pronouns), starting from the queried
    subject."""
    names = sorted(set(subjects) | ({queried} if queried else set()))
    tokens = {}
    for s in names:
        for t in re.findall(r"[A-Za-z][\w'-]{2,}", s):
            tokens.setdefault(t.lower(), set()).add(s)
    cur = {queried} if queried else (set(names) if len(names) == 1 else set())
    out = []
    for x in sents:
        n = _named(x, names, tokens)
        if n:
            cur = n
        out.append(set(cur))
    return out


def _antecedent(sentence, value, names):
    """The person named nearest before ``value`` in ``sentence``, skipping
    possessives ("P's sister"); None if no one is."""
    low = sentence.lower()
    m = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(value.lower()), low)
    if not m:
        return None
    best, pos = None, -1
    for n in names:
        for k in re.finditer(re.escape(n.lower()), low[:m.start()]):
            if low[k.end():k.end() + 2] in ("'s", "’s"):
                continue
            if k.start() > pos:
                best, pos = n, k.start()
    return best


def verify(level, answer, cited, abstained, delivered, ev, as_of):
    """Checks on a reader answer. Returns {level, version, outcome,
    checks}. outcome: pass | fail | disagrees | not_applicable |
    not_checked.

    v2 (Alpha.1) differs from v1 in five ways. Values are matched only
    in sentences about the key's subject. The conclusion is judged
    separately. Hedged restatements of weak memories are allowed. A
    non-abstaining answer to a queried key with no evidence is a
    failure. Values bound to the wrong subject and inconsistent links
    are failures."""
    if level == "none":
        return {"level": level, "version": VERIFY_VERSION,
                "outcome": "not_checked", "checks": []}
    checks, mems = [], ev["memories"]

    def add(name, ok, **kw):
        checks.append(dict(check=name, ok=ok, **kw))
    stray = [c for c in cited if c not in delivered]
    add("citations_delivered", not stray, undelivered=stray)
    if not abstained:
        add("answer_cites_source", bool(cited))
    late = [c for c in cited if c in mems and mems[c]["observed_at"] > as_of]
    add("citations_visible", not late, not_yet_observed=late)
    if level == "contract":
        q = ev.get("query") or {}
        ra = read_answer(answer, ev, delivered)
        sents, ci = ra["sentences"], ra["conclusion"]
        live = [a for a in ev["assessments"]
                if set(a["memories"]) & set(delivered)]
        scopes = _scopes(sents, [a["subject"] for a in live],
                         q.get("subject"))
        subj_keys = {norm(a["subject"]) for a in live}

        def used_in(a, idx):
            used, hedged = {}, set()
            for role, ids in a["roles"].items():
                for i in ids:
                    v = mems[i].get("value")
                    for j in idx:
                        if v and _asserted(sents[j] if j != ci else
                                           ra["focus"], v):
                            if role == "weak" and _HEDGED.search(sents[j]):
                                hedged.add(v)
                            else:
                                used.setdefault(role, set()).add(v)
            return used, hedged

        for a in live:
            key = "%s / %s" % (a["subject"], a["attribute"])
            idx = [j for j, sc in enumerate(scopes) if a["subject"] in sc]
            used, hedged = used_in(a, idx)
            cused, _ = used_in(a, [ci] if ci in idx else [])
            if hedged:
                add("hedged_values_reported_as_uncertain", True, key=key)
            if a["status"] == "conflicting" and not abstained:
                picked = used.get("conflicting", set())
                cpick = cused.get("conflicting", set())
                add("conflict_not_resolved_silently",
                    len(picked) != 1 and not (
                        len(cpick) == 1 and
                        not _DISPUTE.search(ra["conclusion_text"])),
                    key=key, candidates=a.get("candidates"))
                if len(picked) >= 2:   # v2.2: both stated, conflict unnamed
                    add("conflict_acknowledged", any(
                        _ACKNOWLEDGES.search(sents[j]) for j in idx),
                        key=key, candidates=a.get("candidates"))
            bad = {r: sorted(v) for r, v in used.items()
                   if r not in ("established", "conflicting")}
            cbad = {r: sorted(v) for r, v in cused.items()
                    if r not in ("established", "conflicting")}
            if abstained:          # mentioning a weak value while abstaining
                bad = cbad = {}    # is reporting it, not asserting it
            if cbad:
                add("uses_only_established_values", False, key=key,
                    values_by_role=cbad, where="conclusion")
            elif bad and not used.get("established"):
                add("uses_only_established_values", False, key=key,
                    values_by_role=bad)
            elif used.get("established"):
                add("uses_only_established_values", True, key=key)
            premise_false = a.get("premise", {}).get("result") == "false"
            if a.get("queried") and not abstained and a["status"] in (
                    "known", "inferred") and not premise_false and \
                    not used.get("established") and \
                    not any(_asserted(sents[j], a["value"]) for j in idx):
                add("states_established_value", False, key=key,
                    established=a["value"], severity="disagreement")
            if a.get("queried") and not abstained and cited and a[
                    "status"] in ("known", "inferred") and \
                    not set(cited) & set(a["memories"]):
                add("cites_queried_evidence", False, key=key,
                    severity="note")       # provenance, not the answer
            if abstained and a.get("queried", True):
                consistent = premise_false or a["status"] not in (
                    "known", "inferred")
                add("abstention_consistent", consistent, key=key,
                    status=a["status"],
                    **({} if consistent else {"severity": "disagreement"}))
            if premise_false:
                pv = a["premise"]["presumed"]
                taken = [j for j in idx if any(
                    _asserted(cl, pv) and _RESIDES.search(cl) and
                    not _DENIES.search(cl) and not any(
                        b["subject"].lower() in cl.lower() for b in live
                        if b["subject"] != a["subject"])
                    for cl in re.split(r",\s*but\b|;|\bbut\b|\band\b",
                                       sents[j]))]
                if taken:
                    add("does_not_affirm_false_premise", False, key=key,
                        presumed=pv)
            named = any(_HEDGED.search(sents[j]) or _DISPUTE.search(sents[j])
                        or any(_mentions(sents[j], mems[i].get("value") or "")
                               for i in a["memories"]) for j in idx)
            if a.get("queried") and not abstained and a["status"] in (
                    "uncertain", "conflicting") and not used and not hedged \
                    and not named:         # v2.1: quoted or named status
                add("addresses_queried_key", False, key=key,
                    status=a["status"], severity="disagreement")
            if premise_false and not abstained:
                ok = rejects_premise(answer, a["premise"]["presumed"],
                                     a["value"])
                add("rejects_false_premise", ok, key=key,
                    presumed=a["premise"]["presumed"], established=a["value"])
            # a link (P's sister is Q): the answer must not name another
            # subject in Q's place
            if a["status"] in ("known", "inferred") and a.get("value") and \
                    norm(a["value"]) in subj_keys and not abstained:
                word = norm(a["attribute"]).split()[-1]
                others = [s for s in {b["subject"] for b in live}
                          if norm(s) not in (norm(a["value"]),
                                             norm(a["subject"]))]
                wrong = sorted({s for j in idx for s in others
                                if word in _words(sents[j])
                                and s in scopes[j]
                                and not _asserted(sents[j], a["value"])})
                if wrong or any(word in _words(sents[j]) for j in idx):
                    add("link_consistent", not wrong, key=key,
                        established=a["value"], **({"stated": wrong}
                                                   if wrong else {}))
        if q.get("subject") and q.get("attribute") and not abstained and \
                not any(a.get("queried") for a in ev["assessments"]):
            add("no_evidence_for_queried_key", False,
                key="%s / %s" % (q["subject"], q["attribute"]),
                status="unknown")
        if not abstained:
            own = {}
            for a in live:
                own.setdefault(a["subject"], set()).update(
                    norm(mems[i].get("value")) for i in a["memories"]
                    if mems[i].get("value"))
            # links (P's sister is Q): "P's sister works as …" is about Q
            links = {}
            for a in live:
                if a.get("value") and norm(a["value"]) in subj_keys:
                    t = next(s for s in own if norm(s) == norm(a["value"])) \
                        if any(norm(s) == norm(a["value"]) for s in own) \
                        else a["value"]
                    links.setdefault(a["subject"], []).append(
                        (norm(a["attribute"]).split()[-1], t))
            names = sorted(own, key=len, reverse=True)
            misbound = []
            for j, x in enumerate(sents):
                if not scopes[j]:
                    continue
                about = set(scopes[j])
                for s0 in list(about):
                    for word, t in links.get(s0, ()):
                        if re.search(r"%s'?s? %s\b" % (re.escape(s0), word),
                                     x, re.I):
                            about.add(t)
                mine = set().union(*(own.get(s, set()) for s in about))
                mine |= {norm(s) for s in about}
                for a in live:
                    for i in a["memories"]:
                        v = mems[i].get("value")
                        if not v:
                            continue
                        if a["subject"] not in about and norm(v) not in mine \
                                and _asserted(x, v):
                            misbound.append({"value": v, "belongs_to": "%s / %s"
                                             % (a["subject"], a["attribute"]),
                                             "about": sorted(about)})
                            continue
                        # v2.1: a value binds to the nearest person named
                        # before it ("P's sister is Q, who works as V": Q)
                        near = _antecedent(x, v, names)
                        if near and near != a["subject"] and \
                                norm(v) not in own.get(near, set()) and \
                                _asserted(x, v) and not any(
                                    t == a["subject"]
                                    for _, t in links.get(near, ())):
                            misbound.append({"value": v, "belongs_to": "%s / %s"
                                             % (a["subject"], a["attribute"]),
                                             "about": [near]})
            add("values_bound_to_subject", not misbound,
                **({"misbound": misbound} if misbound else {}))
    failed = [c for c in checks if not c["ok"] and
              c.get("severity") not in ("disagreement", "note")]
    disagree = [c for c in checks if not c["ok"] and
                c.get("severity") == "disagreement"]
    contract_checks = [c for c in checks if c["check"] not in (
        "citations_delivered", "answer_cites_source", "citations_visible",
        "values_bound_to_subject")]
    if failed:
        outcome = "fail"
    elif disagree:
        outcome = "disagrees"
    elif level == "contract" and not contract_checks:
        outcome = "not_applicable"   # nothing structured to check against
    else:
        outcome = "pass"
    return {"level": level, "version": VERIFY_VERSION, "outcome": outcome,
            "checks": checks}


def _values_mentioned(answer, ev, delivered):
    vals = set()
    for i in delivered:
        v = ev["memories"][i].get("value")
        if v and _mentions(answer, v):
            vals.add(norm(v))
    return sorted(vals)


def _deliver(kind, reader, neural, ev, ids, withheld, q, cfg, level,
             cancel=None, assist="none"):
    """One reader pass (text or neural) over the same selection.
    ``cancel`` stops generation early (a delivered memory was deleted)."""
    deadline = time.monotonic() + cfg["request_timeout_s"]
    mems = [ev["memories"][i] for i in ids]
    pre = None
    if assist == "assessment":            # explicit, labelled (Alpha.1)
        from ivik_alpha import ledger
        pre = "\n\n".join(x for x in (ledger.ledger(ev, ids, values=True),
                                       ledger.RULES) if x)
    with tel.span("reader." + kind, backend=kind,
                  assisted=assist != "none",
                  **{"memories.delivered": len(ids),
                     "memories.withheld": len(withheld)}) as sp:
        if kind == "text":
            from ivik_alpha.reader import render_memory
            with reader.turn():
                gen = reader.answer_text([render_memory(m) for m in mems],
                                         q, deadline, cancel=cancel,
                                         **({"preamble": pre} if pre else {}))
        else:
            gen = neural.answer(mems, q, deadline, cancel=cancel,
                                **({"preamble": pre} if pre else {}))
        body, cited, abstained = parse_answer(gen["text"], ev, ids)
        sp.set(abstained=abstained, truncated=gen["truncated"],
               timed_out=gen["timed_out"], ttft_s=gen["ttft_s"],
               tokens_per_s=gen["tok_per_s"],
               **{"tokens.prompt": gen["prompt_tokens"],
                  "tokens.new": gen["new_tokens"]})
    tel.record("reader_ttft", gen["ttft_s"], backend=kind)
    tel.record("reader_duration", gen["total_s"], backend=kind)
    tel.record("reader_tps", gen["tok_per_s"], backend=kind)
    tel.count("reader_tokens", gen["new_tokens"], backend=kind)
    tel.count("reader_answers", backend=kind, abstained=abstained,
              truncated=gen["truncated"], timed_out=gen["timed_out"])
    rd = {"delivery": kind, "answer": body, "raw": gen["text"],
          "cited": cited, "abstained": abstained, "delivered": ids,
          "withheld": withheld,
          **{k: gen[k] for k in ("ttft_s", "total_s", "new_tokens",
                                 "tok_per_s", "prompt_tokens", "timed_out",
                                 "truncated")}}
    if assist != "none":
        rd["assist"] = assist
        rd["assist_note"] = ASSIST_NOTE
    if kind == "neural":
        rd["prepare_s"] = gen["prepare_s"]
        rd["artifacts"] = gen["artifacts"]
        rd["identity"] = neural.identity
    with tel.span("verify", backend=kind, verify=level) as sp:
        v = verify(level, body, cited, abstained, ids, ev, ev["as_of"])
        sp.set(outcome=v["outcome"])
    tel.count("verification", backend=kind, verify=level,
              outcome=v["outcome"])
    for c in v["checks"]:
        if not c["ok"]:
            tel.count("verification_checks", backend=kind, verify=level,
                      check=c["check"], severity=c.get("severity",
                                                       "failure"))
    return rd, v


def _invalidate(kind, rd, v, level):
    """Withhold an answer that used a memory deleted during the query.
    The reader record keeps its timing but loses every word it said."""
    rd = dict(rd, answer=None, raw=None, cited=[], abstained=None,
              answer_withheld="memory_deleted_during_query")
    v = {"level": level, "version": VERIFY_VERSION,
         "outcome": "invalidated_by_deletion", "checks": []}
    return rd, v


def _require(reader, neural, mode):
    if reader is None or reader.state != "ready":
        raise Unavailable("reader_not_ready", "local reader is %s" % (
            "disabled" if reader is None else reader.state))
    if mode in ("neural", "compare") and (neural is None or
                                          neural.state != "ready"):
        raise Unavailable("neural_not_ready", "neural backend is %s" % (
            "disabled" if neural is None else neural.state))


def run(store, reader, cfg, req, neural=None):
    mode = req.get("mode") or "evidence"
    if mode not in MODES:
        raise StoreError("mode must be one of %s" % ", ".join(MODES))
    level = req.get("verify") or "contract"
    assist = req.get("assist") or "none"
    if assist not in ASSISTS:
        raise StoreError("assist must be one of %s" % ", ".join(ASSISTS))
    if assist != "none" and mode == "evidence":
        raise StoreError("assist applies to reader modes; evidence mode "
                         "already returns the assessment as "
                         "evidence.summary")
    if level not in VERIFY_LEVELS:
        raise StoreError("verify must be one of %s" % ", ".join(VERIFY_LEVELS))
    t0 = time.perf_counter()
    caps = dict(epistemic.FULL)
    for c in req.get("disable_capabilities") or []:      # research only
        if c not in caps:
            raise StoreError("unknown capability %s" % c)
        caps[c] = False
    if mode != "evidence":
        _require(reader, neural, mode)

    def read():
        with tel.span("evidence", mode=mode) as sp:
            e = evidence(store, req, caps)
            sp.set(status=e["status"], assessments=len(e["assessments"]),
                   **{"memories.retrieved": len(e["memories"]),
                      "capabilities.ablated": any(not v
                                                  for v in caps.values())})
        return e

    # The watch is registered before evidence is read, so a deletion at
    # any point after that is seen (see Store.watch).
    with store.watch() as w:
        ev = read()
        for _ in range(3):         # evidence that lost a memory meanwhile
            if not w.hit(ev["memories"]):
                break
            ev = read()
        tel.count("query_status", mode=mode, status=ev["status"])
        out = {"mode": mode, "status": ev["status"], "evidence": ev,
               "generation": store.generation()}
        if assist != "none":
            out["assist"] = {"mode": assist, "note": ASSIST_NOTE}
        if any(not v for v in caps.values()):
            out["disabled_capabilities"] = [c for c, v in caps.items()
                                            if not v]
        if mode != "evidence":
            limit = min(int(req.get("limit") or
                            cfg["max_memories_per_query"]),
                        cfg["max_memories_per_query"])
            ids, withheld = select_for_reader(ev, limit)
            w.watch_ids(ids)
            q = req.get("question") or "What is recorded about %s%s?" % (
                req.get("subject"), (" (" + req["attribute"] + ")")
                if req.get("attribute") else "")
            q = "%s (Answer for %s.)" % (q, ev["at"][:10])
            kinds = ["text", "neural"] if mode == "compare" else [mode]
            runs = {}
            for kind in kinds:
                runs[kind] = _deliver(kind, reader, neural, ev, ids,
                                      withheld, q, cfg, level,
                                      cancel=w.event, assist=assist)
            gone = w.hit(ids)
            if gone:
                runs = {k: _invalidate(k, rd, v, level)
                        for k, (rd, v) in runs.items()}
                ev = read()
                out.update(status=ev["status"], evidence=ev,
                           generation=store.generation(),
                           invalidated={
                               "reason": "memory_deleted_during_query",
                               "deleted": gone,
                               "note": "the answer used a memory that was "
                                       "forgotten while the query ran; it is "
                                       "withheld and the evidence was read "
                                       "again"})
                tel.event("query invalidated by deletion", mode=mode,
                          deleted=len(gone))
            if mode == "compare":
                out["readers"] = {k: v[0] for k, v in runs.items()}
                out["verifications"] = {k: v[1] for k, v in runs.items()}
                t, n = runs["text"][0], runs["neural"][0]
                vt = _values_mentioned(t["answer"] or "", ev, ids)
                vn = _values_mentioned(n["answer"] or "", ev, ids)
                out["comparison"] = {
                    "matched": {"delivered": ids, "question": q},
                    "same_abstention": t["abstained"] == n["abstained"],
                    "values_text": vt, "values_neural": vn,
                    "same_values": vt == vn,
                    "verification": {k: v[1]["outcome"]
                                     for k, v in runs.items()},
                    "ttft_s": {k: v[0]["ttft_s"] for k, v in runs.items()},
                    "total_s": {k: v[0]["total_s"] for k, v in runs.items()},
                    "note": "one matched pair; not evidence of superiority",
                }
            else:
                out["reader"], out["verification"] = runs[mode]
    out["elapsed_s"] = round(time.perf_counter() - t0, 3)
    return out
