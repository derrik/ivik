"""Verification v1, verbatim from ``query.py`` at commit 084b5af9 (the
step-4 held-out run). Kept so that archived answers can be replayed
under both versions. Do not edit."""

import re

from ivik_alpha.store import norm

_ID = re.compile(r"\bm_[0-9a-f]{12}\b")
_ABSTAIN = re.compile(
    r"\b(do not know|don't know|not (?:mentioned|stated|specified|provided|"
    r"recorded|known|contain(?:ed)?|include(?:d)?|available)|no (?:information|"
    r"record|mention|data)|cannot (?:determine|be determined|be answered|"
    r"say|tell)|unknown|unclear|not sure|(?:does|do) not (?:say|state|"
    r"mention|contain|provide|specify|include|indicate))\b", re.I)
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


def parse_answer(text):
    body, _, sources = text.rpartition("Sources:")
    if not _:
        body, sources = text, ""
    cited = list(dict.fromkeys(_ID.findall(sources) or _ID.findall(text)))
    body = body.strip() or text.strip()
    first = re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0]
    return body, cited, bool(_ABSTAIN.search(first))


def verify(level, answer, cited, abstained, delivered, ev, as_of):
    """Checks on a reader answer. Returns {level, outcome, checks}.
    outcome: pass | fail | disagrees | not_applicable | not_checked."""
    if level == "none":
        return {"level": level, "outcome": "not_checked", "checks": []}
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
        for a in ev["assessments"]:
            if not set(a["memories"]) & set(delivered):
                continue
            used = {}
            for role, ids in a["roles"].items():
                for i in ids:
                    v = mems[i].get("value")
                    if v and _mentions(answer, v):
                        used.setdefault(role, set()).add(v)
            key = "%s / %s" % (a["subject"], a["attribute"])
            if a["status"] == "conflicting" and not abstained:
                picked = used.get("conflicting", set())
                add("conflict_not_resolved_silently", len(picked) != 1,
                    key=key, candidates=a.get("candidates"))
            bad = {r: sorted(v) for r, v in used.items()
                   if r not in ("established", "conflicting")}
            if abstained:          # mentioning a weak value while abstaining
                bad = {}           # is reporting it, not asserting it
            if bad and not used.get("established"):
                add("uses_only_established_values", False, key=key,
                    values_by_role=bad)
            elif used.get("established"):
                add("uses_only_established_values", True, key=key)
            premise_false = a.get("premise", {}).get("result") == "false"
            if a.get("queried") and not abstained and a["status"] in (
                    "known", "inferred") and not premise_false and \
                    not _mentions(answer, a["value"]):
                add("states_established_value", False, key=key,
                    established=a["value"], severity="disagreement")
            if abstained and a.get("queried", True):
                consistent = premise_false or a["status"] not in (
                    "known", "inferred")
                add("abstention_consistent", consistent, key=key,
                    status=a["status"],
                    **({} if consistent else {"severity": "disagreement"}))
            if premise_false and not abstained:
                ok = rejects_premise(answer, a["premise"]["presumed"],
                                     a["value"])
                add("rejects_false_premise", ok, key=key,
                    presumed=a["premise"]["presumed"], established=a["value"])
    failed = [c for c in checks if not c["ok"] and
              c.get("severity") != "disagreement"]
    disagree = [c for c in checks if not c["ok"] and
                c.get("severity") == "disagreement"]
    contract_checks = [c for c in checks if c["check"] not in (
        "citations_delivered", "answer_cites_source", "citations_visible")]
    if failed:
        outcome = "fail"
    elif disagree:
        outcome = "disagrees"
    elif level == "contract" and not contract_checks:
        outcome = "not_applicable"   # nothing structured to check against
    else:
        outcome = "pass"
    return {"level": level, "outcome": outcome, "checks": checks}
