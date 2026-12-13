"""Independent re-derivation of 007 gold statuses (no shared resolver code).

``suite.Gold`` dates evidence by the annotated ``effective_from``. This
module dates it **from the text alone**, as a reader would:

* a sentence with an explicit ``year N`` is dated N; a sentence that
  starts with ``Until`` describes the state *before* N, so it is dated
  N - 1;
* any other sentence is dated by its document's ``Year`` line, read from
  the edited document text;
* predicates that do not change over time (everything but ``lives_in``,
  ``controlled_by`` and ``led_by``) are timeless: every visible asserted
  value counts, and two different values are a conflict.

Modality comes from the annotations, except for sentences edited by the
item, where it must also be visible in the text (a hedge prefix).
Visibility uses the ``Year`` line parsed from the edited text. An item
whose text-derived status or value differs from its gold is reported
and excluded from the suite.
"""

import re

_UNITS = ("zero one two three four five six seven eight nine ten eleven "
          "twelve thirteen fourteen fifteen sixteen seventeen eighteen "
          "nineteen").split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
        "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
        "fifteenth": 15, "sixteenth": 16, "seventeenth": 17,
        "eighteenth": 18, "nineteenth": 19, "twentieth": 20,
        "thirtieth": 30, "fortieth": 40, "fiftieth": 50, "sixtieth": 60,
        "seventieth": 70, "eightieth": 80, "ninetieth": 90}


def _word_number(word):
    """'forty-ninth' -> 49, 'sixteen' -> 16, '7' -> 7; None otherwise."""
    word = word.lower()
    if re.fullmatch(r"-?\d+", word):
        return int(word)
    total = 0
    for part in word.split("-"):
        if part in _TENS:
            total += _TENS[part]
        elif part in _ORD:
            total += _ORD[part]
        elif part in _UNITS:
            total += _UNITS.index(part)
        else:
            return None
    return total


_NUM = r"(-?\d+|[a-z]+(?:-[a-z]+)?)"
_DATES = (re.compile(r"\byear " + _NUM + r"\b", re.I),             # year 18
          re.compile(r"\bthe " + _NUM + r" year\b", re.I),         # the ninth year
          re.compile(r"\b" + _NUM + r" years? after the founding", re.I))
_ENDS = re.compile(r"\b(until|before)\b", re.I)
_MUTABLE = ("lives_in", "controlled_by", "led_by")
# the renderer's hedge openings (ivik/narrative/families.py)
_NATIVE_HEDGES = ["It is possible that", "Rumour had it that",
                  "It may be that", "Word on the street is that"]
_WEAK = ("hedged", "quoted", "disputed")


def _doc_year(doc):
    return int(doc.lines[1].split(":")[1])


def _sentence_time(text, doc_year):
    """The year a sentence's state holds at: an explicit date, one year
    earlier if the state ends then ("until"/"before"), else the document
    year."""
    for pattern in _DATES:
        m = pattern.search(text)
        if m:
            n = _word_number(m.group(1))
            if n is not None:
                return n - 1 if _ENDS.search(text) else n
    return doc_year


class TextGold:
    def __init__(self, view, hedges, delivered=None, entities=None):
        """``delivered``: the document names the reader receives; only they
        count. ``entities``: id -> {name, aliases}, for the alias rule."""
        self.v = view
        self.delivered = set(view.docs) if delivered is None else set(delivered)
        self.entities = entities or {}
        self.hedges = [h.split("{c}")[0].strip() for h in hedges]
        self.claims_by_sp = {}
        for c in view.claims.values():
            self.claims_by_sp.setdefault((c["subject"], c["predicate"]),
                                         []).append(c["claim_id"])
        self.items_by_claim = {}
        for e in view.evidence:
            self.items_by_claim.setdefault(e["claim_id"], []).append(e)

    def _text_of(self, e):
        doc = self.v.docs[e["document"]]
        line = doc.lines[e["line"] - 1]
        return line[e["start"]:e["end"]]

    def _names_linked(self, e, t):
        """An entity that its document names only by an alias is usable only
        if a delivered document visible at ``t`` has a sentence naming both
        the entity and that alias."""
        c = self.v.claims[e["claim_id"]]
        text = "\n".join(self.v.docs[e["document"]].lines)
        for ent in (c["subject"], c["object"]):
            info = self.entities.get(ent)
            if not info or info["name"] in text:
                continue
            for alias in info["aliases"]:
                if alias in text and not self._alias_stated(
                        info["name"], alias, t):
                    return False
        return True

    def _alias_stated(self, name, alias, t):
        for n in self.delivered:
            doc = self.v.docs.get(n)
            if doc is None or _doc_year(doc) > t:
                continue
            for line in doc.lines[2:]:
                for sentence in re.split(r"(?<=[.!?]) ", line):
                    if name in sentence and alias in sentence:
                        return True
        return False

    def _modality(self, e):
        """Hedging is read from the text: a sentence is hedged iff it opens
        with a hedge (the renderer's own or the 007 edit's). Other
        modalities (quoted, disputed, denied) are never edited by 007 and
        are taken from the annotation."""
        text = self._text_of(e)
        if text != e["text"]:
            raise AssertionError("annotation span does not match text")
        hedged = any(text.startswith(h) for h in self.hedges + _NATIVE_HEDGES)
        if hedged:
            return "hedged"
        return "asserted" if e["modality"] == "hedged" else e["modality"]

    def fact(self, subject, predicate, t):
        """('known', value) / ('uncertain', None) / ('unknown', None)."""
        mutable = predicate in _MUTABLE
        dated, weak, seen = [], False, False
        for cid in self.claims_by_sp.get((subject, predicate), ()):
            groups = {}
            for e in self.items_by_claim.get(cid, ()):
                groups.setdefault(e["support_group"], []).append(e)
            denied = False
            est = []
            for items in groups.values():
                if not all(e["document"] in self.delivered for e in items):
                    continue
                years = [_doc_year(self.v.docs[e["document"]]) for e in items]
                if max(years) > t:
                    continue
                if not all(self._names_linked(e, t) for e in items):
                    continue
                seen = True
                mods = [self._modality(e) for e in items]
                if any(m == "denied" for m in mods) or any(
                        e["polarity"] == "negative" for e in items):
                    denied = True
                    continue
                if any(m in _WEAK for m in mods):
                    weak = True
                    continue
                when = max(_sentence_time(self._text_of(e), y)
                           for e, y in zip(items, years))
                if when <= t:
                    est.append(when)
            if denied or not est:
                continue
            obj = self.v.claims[cid]["object"]
            dated.append((max(est) if mutable else 0, obj))
        if dated:
            top = max(d for d, _ in dated)
            values = {o for d, o in dated if d == top}
            if len(values) == 1:
                return "known", values.pop()
            return "uncertain", None
        if weak:
            return "uncertain", None
        return "unknown", None

    def item(self, query, t):
        if query["kind"] == "chain":
            entity = query["subject"]
            for predicate in query["preds"]:
                status, value = self.fact(entity, predicate, t)
                if status != "known":
                    return status, None
                entity = value
            return ("inferred" if len(query["preds"]) > 1 else "known"), entity
        status, value = self.fact(query["subject"], query["predicate"], t)
        if status == "known" and value != query["presumed"]:
            return "false_premise", None
        if status != "known":
            return status, None
        return self.fact(query["presumed"], query["downstream"], t)


def check(world, item, view_cls, hedges, name_of):
    """True if the text-derived status and value equal the item's gold."""
    tg = TextGold(view_cls(world, item["edits"]), hedges, item["docs"],
                  world.entities)
    status, value = tg.item(item["query"], item["as_of"])
    gold = item["gold"]
    got = None if value is None else name_of(value)
    return status == gold["status"] and got == gold["value"], (status, got)
