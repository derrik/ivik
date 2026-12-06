"""Deterministic clause grammar (constraints G2-G6, S1)."""

import re
import unicodedata

from ivik.knowledge.corpus import sentence_spans

LITERAL_PREDICATES = ("occupation", "star", "climate", "settlement_kind",
                      "holds_office", "alias")
GRAMMAR_PREDICATES = ("lives_in", "born_in", "located_on", "controlled_by",
                      "member_of", "led_by", "occupation", "alias")
_PRONOUNS = ("he", "she", "they")
_BANNED = ("He", "She", "They", "It", "The")
_NOT_NAMES = {"In", "On", "At", "Among", "Residents", "Members", "Authority",
              "Some", "One", "Perhaps", "Possibly", "Reportedly", "Rumour",
              "Once", "But", "And", "A", "An"}


def nfc(text):
    return unicodedata.normalize("NFC", text)


def key(name):
    return nfc(nfc(name).casefold())


def _token_ok(token):
    if not token or token in _BANNED:
        return False
    if unicodedata.category(token[0]) not in ("Lu", "Lt", "Lo"):
        return False
    for ch in token[1:]:
        cat = unicodedata.category(ch)
        if not (cat[0] in "LM" or cat == "Nd" or ch in "'’-"):
            return False
    return True


def parse_name(text):
    """Return the NFC name for NAME text (leading 'the ' dropped) or None."""
    text = nfc(text)
    if text.startswith(("the ", "The ")):
        text = text[4:]
    tokens = text.split(" ")
    if not tokens or not all(_token_ok(t) for t in tokens):
        return None
    return " ".join(tokens)


def _parse_list(text):
    parts = text.replace(" and ", ", ").split(", ")
    names = [parse_name(p) for p in parts]
    if not names or any(n is None for n in names):
        return None
    return names


def _slot(name):
    if name == "V":
        return r"(?P<V>\S+(?: \S+)*?)"
    if name == "N":
        return r"(?P<N>\d+)"
    return r"(?P<%s>.+?)" % name


def _compile(template):
    out = []
    for part in re.split(r"(\{\w\})", template):
        if re.fullmatch(r"\{\w\}", part):
            out.append(_slot(part[1]))
        else:
            out.append(re.escape(part))
    return re.compile("".join(out))


_RAW = []
for _p, _ts in (
        ("lives_in", ("{S} lives in {O}", "{S} resides in {O}",
                      "{S} has made a home in {O}", "{S} now lives in {O}",
                      "It is in {O} that {S} now lives",
                      "Residents of {O} include {L}",
                      "Among those living in {O} were {L}")),
        ("born_in", ("{S} was born in {O}", "{S} is a native of {O}",
                     "{S} had been born in {O}",
                     "{O} was the birthplace of {S}",
                     "It was in {O} that {S} was born")),
        ("located_on", ("{S} is located on {O}", "{S} lies on the planet {O}",
                        "It is on {O} that {S} was built",
                        "{S}, a settlement on {O}, comes into view")),
        ("controlled_by", ("{S} is controlled by {O}", "{O} controls {S}",
                           "{S} is governed by {O}",
                           "Authority over {S} rests with {O}")),
        ("member_of", ("{S} is a member of {O}", "{S} belongs to {O}",
                       "Members of {O} include {L}")),
        ("led_by", ("{S} is led by {O}", "{O} is the leader of {S}")),
        ("occupation", ("{S} works as a {V}", "{S} works as an {V}",
                        "{S} earned a living as a {V}",
                        "{S} earned a living as an {V}")),
        ("alias", ("{S} is also known as {O}", "{S} goes by the name {O}",
                   "{S} is often called {O}")),
):
    for _t in _ts:
        _RAW.append((_p, _compile(_t), False))
_RAW.append(("lives_in", _compile("In year {N}, {S} moved from {X} to {O}"), True))
_RAW.append(("controlled_by",
             _compile("In year {N}, control of {S} passed from {X} to {O}"), True))

_HEDGE = ("It is possible that ", "Rumour had it that ", "It is said that ",
          "Reportedly, ", "Perhaps ", "Possibly, ")
_DISPUTE = ("Some claim that ", "One account holds that ")
_DENY = ("It is not true that ",)
_CUTS = (", though ", ", but ", "; ")
_ADVERBS = ("reportedly", "allegedly", "possibly")


def _modality(text):
    """Return (modality, polarity, remaining text, prefixed)."""
    for prefixes, modality, polarity in ((_HEDGE, "hedged", "positive"),
                                         (_DISPUTE, "disputed", "positive"),
                                         (_DENY, "denied", "negative")):
        for prefix in prefixes:
            if text.startswith(prefix):
                rest = text[len(prefix):]
                cut = min([rest.find(c) for c in _CUTS if c in rest]
                          or [len(rest)])
                return modality, polarity, rest[:cut], True
    return "asserted", "positive", text, False


def _match(text):
    """Match a clause; return (predicate, slots) or None."""
    for predicate, regex, dated in _RAW:
        m = regex.fullmatch(text)
        if not m:
            continue
        slots = m.groupdict()
        subj = slots.get("S")
        pronoun = subj is not None and subj.casefold() in _PRONOUNS
        if subj is not None and not pronoun and parse_name(subj) is None:
            continue
        if "L" in slots and _parse_list(slots["L"]) is None:
            continue
        if predicate == "occupation":
            words = slots["V"].split(" ")
            if not all(w and w == w.casefold() and w[0].isalpha()
                       for w in words):
                continue
            slots["O"] = slots["V"]
        else:
            if "O" in slots and parse_name(slots["O"]) is None:
                continue
            if dated and parse_name(slots["X"]) is None:
                continue
        return predicate, slots, pronoun
    return None


def parse_sentence(sentence):
    """Parse one NFC sentence; return (modality, polarity, predicate, slots,
    pronoun) or None."""
    text = sentence.rstrip(".!?")
    modality, polarity, text, _ = _modality(text)
    found = _match(text)
    if found is None:
        for adverb in _ADVERBS:
            token = " %s " % adverb
            if token in text:
                found = _match(text.replace(token, " ", 1))
                if found is not None:
                    if modality == "asserted":
                        modality = "hedged"
                    break
    if found is None:
        return None
    return (modality, polarity) + found


def leading_name(sentence):
    text = sentence.rstrip(".!?")
    _, _, text, _ = _modality(text)
    tokens = []
    for token in text.split(" "):
        if not _token_ok(token):
            break
        tokens.append(token)
    name = parse_name(" ".join(tokens)) if tokens else None
    if text.startswith(("the ", "The ")):
        name = None
    if name is None or name in _NOT_NAMES:
        return None
    return name


def extract(document, pronouns=True):
    """Return (claims, unresolved_pronouns) for one document (claims raw)."""
    claims = []
    unresolved = 0
    for number, line in document.body():
        previous = None  # (nfc sentence, provenance entry)
        for start, end in sentence_spans(line):
            raw = line[start:end]
            prov = {"document": document.name, "line": number,
                    "start": start, "end": end, "text": raw}
            sentence = nfc(raw)
            this = (sentence, prov)
            if '"' in raw:
                previous = this
                continue
            parsed = parse_sentence(sentence)
            if parsed is not None:
                modality, polarity, predicate, slots, pronoun = parsed
                provenance = [prov]
                subject = slots.get("S")
                subjects = None
                if pronoun:
                    antecedent = None
                    if pronouns and previous is not None:
                        antecedent = leading_name(previous[0])
                    if antecedent is None:
                        unresolved += 1
                        previous = this
                        continue
                    subjects = [antecedent]
                    provenance = [previous[1], prov]
                elif "L" in slots:
                    subjects = _parse_list(slots["L"])
                else:
                    subjects = [parse_name(subject)]
                literal = predicate in LITERAL_PREDICATES
                obj = slots["O"] if literal else parse_name(slots["O"])
                if literal and predicate == "alias":
                    obj = parse_name(slots["O"])
                effective = document.year
                if "N" in slots:
                    effective = int(slots["N"])
                for name in subjects:
                    if "L" in slots:
                        subj, o = name, obj
                    else:
                        subj, o = name, obj
                    claims.append({
                        "subject": subj, "predicate": predicate,
                        "object": o, "literal": literal,
                        "modality": modality, "polarity": polarity,
                        "effective_from": effective,
                        "published": document.year,
                        "provenance": [dict(p) for p in provenance]})
            previous = this
    return claims, unresolved
