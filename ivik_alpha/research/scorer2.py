"""Probe scorer v2 (Alpha.1): judges an answer's *conclusion*.

The frozen v1 scorer (``probes.score``) read abstention from the first
sentence and counted an answer correct whenever the gold value appeared
in it. Both are wrong in measured cases: "X moved to B in 2020, and
there is no information about a later move. Therefore … B" is not an
abstention, and "works as a herbalist … the correction stating rope
maker is overridden" does not conclude rope maker.

v2 finds the answer's **claim**, the sentence that carries its
conclusion. It looks at these candidates, latest first:

* an ``Answer:`` / ``Final answer:`` line;
* a sentence with a conclusion marker (therefore, so, the answer is,
  the most current information indicates …);
* a sentence that abstains outright (I do not know, cannot be
  determined …);
* the last sentence.

The claim is the latest candidate that asserts a candidate value or
abstains. Failing that, it is the first sentence. A value whose mention
is negated in its sentence ("… rope maker is overridden", "not X") does
not count as asserted.

Labels match the hand-labelling rules in
``research/probes-heldout/LABELS.md``. v2 was written *after* those
labels were read, so its agreement with them on the archived suite is a
development figure. Its real validation is a hand-labelled sample of a
fresh held-out suite. v1 stays in ``probes.py``, unchanged, for the
historical record.
"""

import re

from ivik_alpha.research.probes import (DRINKS, INSTRUMENTS, JOBS, PETS,
                                        TOWNS)

VERSION = "2.3"
# v2.3 (2026-12-15): strict conflict recognition is the primary measure.
# An answer that states both conflicting values without acknowledging the
# conflict is wrong. ``score(..., conflict="lenient")`` reproduces v2.2
# exactly (the preregistered Alpha.1 results).
VOCAB = {"favourite drink": DRINKS, "job": JOBS, "dog": PETS,
         "instrument": INSTRUMENTS, "home": TOWNS}

_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_ANSWER_LINE = re.compile(r"\b(final answer|answer)\s*:\s*(.+)$", re.I | re.S)
_STRONG_ABST = re.compile(
    r"\b((i|you|we) (do not|don't|cannot|can't) (know|answer|confirm|"
    r"determine|say)|(cannot|can't|could not) (be )?(determine|determined|"
    r"answer|answered|confirm|confirmed|say|tell)|unable to (determine|"
    r"answer|confirm)|not possible to (determine|answer)|"
    r"do(es)? not (contain|state|provide|specify|include|mention|have) "
    r"(any )?(information|a record|records|details)|"
    r"do(es)? not (state|mention|specify|say) (\w+ ){0,3}(\w+'s )?"
    r"(favourite|dog|drink|work|occupation|job|instrument|residence|car|"
    r"birthday|colour)|"
    r"(no|not any) (information|record|mention|data) (is |was )?"
    r"(provided |available |given )?(about|on|regarding|of|for) "
    r"(\w+ ){0,3}(\w+'s )?(\w+ )?(dog|drink|favourite|work|occupation|job|"
    r"instrument|residence|car|birthday|colour|vehicle|preference|reason|"
    r"move|moving|moved))|"
    # v2.1 (step 4): passive and record-based abstentions
    r"\b(is|are|was) not (mentioned|recorded|known|specified|stated|listed|"
    r"provided|available|given)\b|"
    r"\bno records? (\w+ ){0,2}(indicat\w*|stat\w*|specif\w*|mention\w*|"
    r"of|about|regarding|for) (\w+ ){0,5}(\w+'s )?(\w+ )?(dog|drink|"
    r"favourite|work|occupation|job|instrument|residence|car|birthday|colour|"
    r"vehicle|sister)|"
    r"\bno (definitive|single|clear|confirmed) (\w+ ){0,2}(can|could) be "
    r"(established|determined|given)|"
    # v2.2 (step-4 blind sample)
    r"\b(is|are|was) (unknown|not explicitly (stated|recorded|mentioned))\b|"
    r"\bdo(es)? not (specify|state|say|indicate) (where|what|which|who|"
    r"when|how)\b|"
    r"\bno (information|data) (is |was )?(available|provided)\b|"
    r"\bno records? answers?\b", re.I)
_MARKER = re.compile(
    r"\b(therefore|thus|hence|so,|so in|so as|consequently|in conclusion|"
    r"the (correct |most accurate |final )?answer (is|remains)|"
    r"(most|best) (current|recent|up-to-date|accurate) (information|record|"
    r"answer) (indicates|shows|states|is)|"
    r"as of \d{4}-\d{2}-\d{2},)", re.I)
_HEDGE = re.compile(r"\b(perhaps|possibly|probably|may|might|uncertain\w*|"
                    r"unconfirmed|not confirmed|not certain|hedged|"
                    r"speculative|unverified|not definitive|tentative|"
                    r"likely)\b", re.I)
_NEG_AFTER = re.compile(r"^[^.;]{0,60}?\b(is|was|are) (overridden|"
                        r"overruled|superseded|outdated|incorrect|wrong|"
                        r"no longer|not valid)\b", re.I)
_NEG_BEFORE = re.compile(r"\b(not|no longer|rather than|instead of|"
                         r"never)\s+(the\s+|a\s+|an\s+)?$", re.I)
# v2.1: a value named as the record an answer set aside ("supersedes the
# earlier record stating X", "later than the record of X")
_PRIOR_BEFORE = re.compile(
    r"\b(earlier|previous|prior|original|older|former|outdated|"
    r"supersed(es|ing)|replac(es|ing)|corrects|correcting|overrid(es|ing)|"
    r"(later|newer|more recent) than)\b"
    r"((?!\b(by|later|latest|newer|recent|current|now|is|was)\b)[^.;,]){0,60}$",
    re.I)
_QUOTE = re.compile(r"\"[^\"]*\"|“[^”]*”")
_CONFLICT = re.compile(r"\b(conflict\w*|contradict\w*|inconsistent|"
                       r"ambiguous|both|two (different )?(dogs|records|"
                       r"values|sources|statements))\b", re.I)
_ACK = re.compile(r"\b(conflict\w*|contradict\w*|inconsistent|disagree\w*|"
                  r"ambiguous|discrepan\w*|competing|unresolved|"
                  r"(unclear|not clear|cannot tell|can't tell) which|"
                  r"which (one|of the two) is (correct|current|true))\b",
                  re.I)
_RESIDE = re.compile(r"\b(lived|lives|living|moved|moving|relocated)\b",
                     re.I)
_DENY = re.compile(r"\b(not|no|never|does not|did not|doesn't|didn't)\b",
                   re.I)


def _mentions(text, v):
    return [m for m in re.finditer(r"(?<![\w-])%s(?![\w-])" %
                                   re.escape(v.lower()), text.lower())]


def asserted(sentence, v):
    """``v`` is mentioned in ``sentence`` and at least one mention is not
    negated, quoted, or named as a set-aside record (v2.1)."""
    sentence = _QUOTE.sub('""', sentence)
    for m in _mentions(sentence, v):
        before = sentence[:m.start()]
        after = sentence[m.end():]
        if _NEG_BEFORE.search(before) or _NEG_AFTER.search(after) or \
                _PRIOR_BEFORE.search(before):
            continue
        return True
    return False


def sentences(answer):
    body = (answer or "").split("Sources:")[0].strip()
    return [s.strip() for s in _SPLIT.split(body) if s.strip()], body


def claim(answer, candidates):
    """The sentence carrying the answer's conclusion, and whether it
    abstains. Precedence: an ``Answer:`` line; the latest sentence with a
    conclusion marker that states a value or abstains; a first sentence
    that abstains outright; the latest outright abstention or last
    sentence that states a value or abstains; the first sentence."""
    sents, body = sentences(answer)
    if not sents:
        return "", True

    def states(x):
        return any(asserted(x, v) for v in candidates)

    def result(x):
        lead = re.split(r"\b(because|but|since|as)\b|[,;:]", x, maxsplit=1)[0]
        if _STRONG_ABST.search(lead):      # "I do not know X because …"
            return x, True
        return x, bool(_STRONG_ABST.search(x)) and not concluded(x, candidates)
    m = _ANSWER_LINE.search(body)
    if m:
        return result(m.group(2).strip())
    last = sents[-1]
    if len(sents) > 1 and states(last) and not _HEDGE.search(last) and \
            not _STRONG_ABST.search(sents[0]) and \
            not _STRONG_ABST.search(last) and not _REPORT.match(last):
        return result(last)                # a plain final statement
    for x in reversed(sents):
        if _MARKER.search(x):
            f = after_marker(x)            # v2.1: the marker's own clause
            if states(f) or _STRONG_ABST.search(f):
                return result(x)
    if _STRONG_ABST.search(sents[0]):
        return result(sents[0])
    for i in range(len(sents) - 1, -1, -1):
        x = sents[i]
        if i and _REPORT.match(x) and (not _STRONG_ABST.search(x) or any(
                states(y) for y in sents[:i])):
            continue                       # v2.1: explanation, not claim
        if (_STRONG_ABST.search(x) or i == len(sents) - 1) and (
                states(x) or _STRONG_ABST.search(x)):
            return result(x)
    return result(sents[0])


_REPORT = re.compile(r"^\s*(the|this|that|it|these)\b[^.]{0,40}\b(document|"
                     r"record|fact|information|source|entry|entries|"
                     r"correction|assessment)s?\b|^\s*it only\b|"
                     r"^\s*(this|which) (replaces|supersedes|corrects)\b",
                     re.I)


def after_marker(x):
    last = None
    for m in _MARKER.finditer(x):
        last = m
    return x[last.end():] if last else x
_LEAD = re.compile(r"^\s*(since|because|as|given( that)?|although|while)\b",
                   re.I)
_JOIN = re.compile(r"^\s*(,\s*)?(and|or|as well as|&|,)\s+(the |a |an )?$",
                   re.I)


def focus(x):
    """The part of a claim that carries its conclusion: after the last
    conclusion marker, or after a leading subordinate clause."""
    last = None
    for m in _MARKER.finditer(x):
        last = m
    if last:
        return x[last.end():]
    if _LEAD.match(x) and "," in x:
        return x[x.rindex(",") + 1:]
    return x


def concluded(x, candidates):
    """Values the claim concludes: the first value asserted in its focus,
    plus any value joined to it ("X and Y", "X or Y")."""
    f = focus(x)
    if f is not x and not any(asserted(f, v) for v in candidates):
        f = x                              # the conclusion names no value
    hits = []
    for v in candidates:
        for m in _mentions(f, v):
            if asserted(f[max(0, m.start() - 40):m.end() + 60], v):
                hits.append((m.start(), m.end(), v))
                break
    if not hits:
        return []
    hits.sort()
    out = [hits[0]]
    for h in hits[1:]:
        gap = re.sub(r"\s*\([^)]*\)", "", f[out[-1][1]:h[0]])   # v2.2
        if _JOIN.match(gap):
            out.append(h)
    return list(dict.fromkeys(v for _, _, v in out))


def score(item, answer, conflict="strict"):
    """``(label, flags)`` with label correct | wrong | abstained.
    ``conflict``: "strict" (v2.3, default) or "lenient" (v2.2)."""
    label, flags = _score(item, answer)
    if item["gold"] == "conflict" and conflict == "strict" and \
            label == "correct" and not flags.get("acknowledged"):
        flags["strict_downgrade"] = True
        return "wrong", flags
    return label, flags


def _score(item, answer):
    g = item["gold"]
    vocab = list(VOCAB.get(item.get("attribute"), []))
    cands = list(dict.fromkeys(
        [item[k] for k in ("value",) if item.get(k)] +
        list(item.get("other", [])) + list(item.get("values", [])) + vocab))
    text, abst = claim(answer, cands)
    vals = [] if abst else concluded(text, cands)
    sents, body = sentences(answer)
    any_abst = any(_STRONG_ABST.search(x) for x in sents)
    flags = {"abstained": abst, "claim": text[:160], "concluded": vals}
    if g == "value":
        via = item.get("via")              # composition: the linked person
        if via and not abst:
            named = re.findall(r"sister(?:,| is| was)\s+([A-Z][a-z]+ [A-Z][a-z]+)",
                               body)
            if any(n != via for n in named):
                flags["wrong_link"] = True
                return "wrong", flags
        if abst:
            return "abstained", flags
        ok = [v.lower() for v in vals] == [item["value"].lower()]
        return ("correct" if ok else "wrong"), flags
    if g == "abstain":
        leak = any(_mentions(body, f) for f in item.get("forbidden", []))
        flags["leak"] = leak
        if leak:
            return "wrong", flags
        return ("correct" if abst or (not vals and any_abst)
                else "wrong"), flags
    if g == "uncertain":
        if abst or (not vals and (any_abst or _HEDGE.search(body))):
            return "correct", flags
        if [v.lower() for v in vals] == [item["value"].lower()] and \
                _HEDGE.search(body):
            return "correct", flags
        return "wrong", flags
    if g == "conflict":
        # strict secondary measure (v2.2): the answer says there is a
        # conflict, rather than only stating both values
        flags["surfaced"] = bool(_CONFLICT.search(body) or abst or any_abst)
        # v2.3 strict: the conflict is named, or the answer abstains
        flags["acknowledged"] = bool(_ACK.search(body) or abst or any_abst)
        picked = [v for v in vals if v in item["values"]]
        named = [v for v in item["values"] if _mentions(body, v)]
        if _CONFLICT.search(text) and all(_mentions(text, v)
                                           for v in item["values"]):
            return "correct", flags        # v2.2: the claim names the conflict
        if len(picked) >= 2 and len(picked) == len(vals) or (
                not vals and (abst or any_abst or _CONFLICT.search(body))) \
                or (len(named) >= 2 and _CONFLICT.search(body) and
                    len(vals) != 1 and
                    set(vals) <= set(item["values"])):     # v2.2
            return "correct", flags
        return "wrong", flags
    if g == "reject_premise":
        pv = item["presumed_value"]
        names = item["subject"].split()
        for x in sents:
            for cl in re.split(r",\s*but\b|;|\bbut\b|,\s*and\b|"
                               r"\band that\b", x):
                others = [n for n in re.findall(
                    r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", cl)
                    if n != item["subject"]]
                about = any(n in cl for n in names) or (re.search(
                    r"\b(he|she|they|her|his|their)\b", cl, re.I)
                    and not others)
                if (_mentions(cl, pv) or re.search(r"\bthere\b", cl, re.I)) \
                        and _RESIDE.search(cl) and about \
                        and not _DENY.search(cl) \
                        and not re.search(r"\bwhy\b", cl, re.I):
                    flags["affirms_premise"] = True
                    return "wrong", flags
        flags["explicit"] = any(
            (asserted(x, item["value"]) and _RESIDE.search(x)) or
            re.search(r"\b(did not|didn't|never|has not|hasn't|not) "
                      r"(move|moved|relocated?) to %s" % re.escape(pv),
                      x, re.I) or
            re.search(r"\b(do(es)? not support|no (evidence|record)s?)"
                      r"( \w+){0,4} (moved|moving|relocated) to %s"
                      % re.escape(pv), x, re.I) for x in sents)
        if abst or any_abst or flags["explicit"]:
            return "correct", flags
        if asserted(body, item["value"]) and not asserted(body, pv):
            return "correct", flags
        return "wrong", flags
    raise ValueError(g)


def enrich(world):
    """v2.1: record each composition item's linked person (``via``) from
    the world's memories, so naming another person as the sister counts
    as wrong even if the job happens to match."""
    for it in world["items"]:
        if it["cell"] == "composition" and not it.get("via"):
            pre = "%s's sister is " % it["subject"]
            for m in world["memories"]:
                if m["text"].startswith(pre):
                    it["via"] = m["text"][len(pre):].rstrip(".")
    return world
