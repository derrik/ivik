"""Independently written linguistic families for the narrative renderer.

A family is a coherent register of English (``dev-plain``, ``held-archival``
...).  For every predicate it offers forms of several kinds:

``state``   the relation holds at the document's time (or always),
``change``  the relation began at a dated event, replacing ``{X}``,
``past``    the relation held until ``{E}`` (a historical reference),
``list``    several subjects ``{L}`` share one object.

A form is a tuple of sentences; multi-sentence forms are jointly required
evidence (a support group).  Placeholders: ``{S}`` subject reference,
``{O}`` object reference, ``{X}`` previous object, ``{L}`` list of subjects,
``{D}`` dated phrase ("in year 8"), ``{B}`` bare date ("year 8"), ``{E}``
bare end date, ``{a}`` article for ``{O}``, ``{P}``/``{Pp}`` pronoun and
possessive of the subject.  Families whose name starts with ``held-`` are
held out of development.  Distractor and filler sentences never mention a
relation between known entities.
"""

import re

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
         "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
         "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
         "eighty", "ninety"]
_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth",
        "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def number_words(n):
    """Cardinal English words for 0 <= n < 1000."""
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _TENS[tens] + ("-" + _ONES[ones] if ones else "")
    hundreds, rest = divmod(n, 100)
    words = _ONES[hundreds] + " hundred"
    return words + (" and " + number_words(rest) if rest else "")


def ordinal_words(n):
    """Ordinal English words for 1 <= n < 1000."""
    words = number_words(n)
    head, sep, last = words.rpartition("-") if "-" in words.split(" ")[-1] \
        else words.rpartition(" ")
    if last in _ORD:
        last = _ORD[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return head + sep + last


def _plain_date(year):
    return "in year %d" % year, "year %d" % year


def _narrative_date(year):
    return "in the year %d" % year, "the year %d" % year


def _archival_date(year):
    return "in the %s year" % ordinal_words(year), "the %s year" % ordinal_words(year)


def _gazette_date(year):
    unit = "year" if year == 1 else "years"
    phrase = "%s %s after the founding" % (number_words(year), unit)
    return phrase, phrase


DATE_STYLES = {"dev-plain": _plain_date, "dev-narrative": _narrative_date,
               "held-archival": _archival_date, "held-gazette": _gazette_date}


def date_phrases(family, year):
    """(dated phrase, bare phrase) for ``year`` in the family's date style."""
    return DATE_STYLES[family](year)


FAMILIES = {
    "dev-plain": {
        "star": {"state": [("{S} is a star system whose star is {a} {O}.",),
                           ("The star of {S} is {a} {O}.",)]},
        "in_system": {"state": [("{S} is a planet of the {O} system.",),
                                ("{S} orbits in the {O} system.",)],
                      "list": [("The planets of the {O} system are {L}.",)]},
        "climate": {"state": [("The climate of {S} is {O}.",),
                              ("{S} has {a} {O} climate.",)]},
        "located_on": {"state": [("{S} is located on {O}.",),
                                 ("{S} lies on the planet {O}.",)]},
        "settlement_kind": {"state": [("{S} is {a} {O}.",),
                                      ("{S} is {a} {O} settlement.",)]},
        "controlled_by": {
            "state": [("{S} is controlled by the {O}.",), ("The {O} controls {S}.",)],
            "change": [("{D}, control of {S} passed from the {X} to the {O}.",),
                       ("{D}, the {O} took control of {S} from the {X}.",)],
            "past": [("Until {E}, {S} was controlled by the {O}.",)]},
        "occupation": {"state": [("{S} is {a} {O}.",), ("{S} works as {a} {O}.",),
                                 ("{S} keeps a busy schedule.", "{P} works as {a} {O}.")]},
        "member_of": {"state": [("{S} is a member of the {O}.",),
                                ("{S} belongs to the {O}.",)],
                      "list": [("Members of the {O} include {L}.",)]},
        "lives_in": {
            "state": [("{S} lives in {O}.",), ("{S} resides in {O}.",),
                      ("{S} has a settled home.", "{P} lives in {O}.")],
            "change": [("{D}, {S} moved from {X} to {O}.",),
                       ("{S} relocated from {X} to {O} {D}.",)],
            "past": [("Until {E}, {S} lived in {O}.",), ("{S} lived in {O} before {E}.",)],
            "list": [("Residents of {O} include {L}.",)]},
        "led_by": {
            "state": [("The {S} is led by {O}.",), ("{O} is the leader of the {S}.",)],
            "change": [("{D}, {O} replaced {X} as leader of the {S}.",),
                       ("{D}, the leadership of the {S} passed from {X} to {O}.",)],
            "past": [("Until {E}, the {S} was led by {O}.",)]},
        "alias": {"state": [("{S} is also known as {O}.",),
                            ("{S} goes by the name {O}.",)]},
        "born_in": {"state": [("{S} was born in {O}.",), ("{S} is a native of {O}.",),
                              ("{S} grew up in a modest house.", "{P} was born in {O}.")]},
        "member_of_institution": {"state": [("{S} is a member of the {O}.",),
                                            ("{S} joined the {O} {D}.",)]},
        "holds_office": {"state": [("{S} holds the office of {O}.",),
                                   ("{S} became {O} {D}.",)]},
        "expedition_member": {"state": [("{S} was a member of the {O}.",),
                                        ("{S} joined the {O} {D}.",)],
                              "list": [("The members of the {O} were {L}.",)]},
        "discovered": {"state": [("The {S} discovered {O}.",),
                                 ("The {S} discovered {O} {D}.",)]},
        "trades_with": {"state": [("{S} trades with {O}.",),
                                  ("{S} began trading with {O} {D}.",)]},
        "diplomatic_relation": {"state": [
            ("The {S} maintains diplomatic relations with the {O}.",),
            ("The {S} opened diplomatic relations with the {O} {D}.",)]},
        "located_in": {"state": [("The {S} is located in {O}.",),
                                 ("The {S} has its seat in {O}.",)]},
        "sponsored_by": {"state": [("The {S} was sponsored by the {O}.",),
                                   ("The {O} sponsored the {S}.",)]},
    },
    "dev-narrative": {
        "star": {"state": [("Around {S} burns {a} {O}, the star that gives the system its light.",),
                           ("Travellers to {S} find {a} {O} at its heart.",)]},
        "in_system": {"state": [("Among the worlds of the {O} system is {S}.",),
                                ("{S}, one of the worlds of the {O} system, comes next.",)],
                      "list": [("Within the {O} system circle {L}.",)]},
        "climate": {"state": [("Visitors to {S} meet {a} {O} climate.",),
                              ("On {S}, where the climate is {O}, travel is slow.",)]},
        "located_on": {"state": [("It is on {O} that {S} was built.",),
                                 ("{S}, a settlement on {O}, comes into view.",)]},
        "settlement_kind": {"state": [("{S} has long been {a} {O}.",),
                                      ("Those who know {S} describe it as {a} {O}.",)]},
        "controlled_by": {
            "state": [("Authority over {S} rests with the {O}.",),
                      ("{S} is governed by the {O}.",)],
            "change": [("{S} fell to the {O} {D}, after the {X} gave it up.",),
                       ("When {B} came, the {X} lost {S} to the {O}.",)],
            "past": [("{S} answered to the {O} until {E}.",),
                     ("Before {E}, authority over {S} lay with the {O}.",)]},
        "occupation": {"state": [("By trade, {S} was {a} {O}.",),
                                 ("{S} earned a living as {a} {O}.",),
                                 ("{S} kept busy over the years.", "{P} made {Pp} living as {a} {O}.")]},
        "member_of": {"state": [("{S} had joined the ranks of the {O}.",),
                                ("The {O} counted {S} among its members.",)],
                      "list": [("Among the members of the {O} were {L}.",)]},
        "lives_in": {
            "state": [("{S} has made a home in {O}.",), ("It is in {O} that {S} now lives.",),
                      ("{S} had grown tired of travelling.", "{P} now lives in {O}.")],
            "change": [("{D}, {S} left {X} and settled in {O}.",),
                       ("After leaving {X}, {S} settled in {O} {D}.",),
                       ("{S} packed up {D}.", "{P} left {X} for {O}.")],
            "past": [("{S} lived in {O} until {E}.",), ("Until {E}, {O} was home to {S}.",)],
            "list": [("Among those living in {O} were {L}.",)]},
        "led_by": {
            "state": [("At the head of the {S} stands {O}.",),
                      ("The {S} follows the lead of {O}.",)],
            "change": [("{D}, {X} gave way to {O} at the head of the {S}.",),
                       ("Leadership of the {S} fell to {O} {D}, ending the tenure of {X}.",)],
            "past": [("{O} led the {S} until {E}.",)]},
        "alias": {"state": [("{S} is often called {O}.",),
                            ("{O} is the name by which many know {S}.",)]},
        "born_in": {"state": [("{O} was the birthplace of {S}.",),
                              ("It was in {O} that {S} was born.",),
                              ("{S} remembered a crowded childhood.", "{P} had been born in {O}.")]},
        "member_of_institution": {"state": [("{S} was admitted to the {O} {D}.",),
                                            ("The {O} counted {S} among its fellows.",)]},
        "holds_office": {"state": [("The office of {O} fell to {S} {D}.",),
                                   ("{S} took up the post of {O}.",)]},
        "expedition_member": {"state": [("{S} travelled with the {O}.",),
                                        ("{S} signed on with the {O} {D}.",)],
                              "list": [("Those who sailed with the {O} included {L}.",)]},
        "discovered": {"state": [("It was the {S} that discovered {O}.",),
                                 ("{O} was discovered by the {S} {D}.",)]},
        "trades_with": {"state": [("Goods move steadily between {S} and {O}.",),
                                  ("Merchants of {S} have traded with {O} since {B}.",)]},
        "diplomatic_relation": {"state": [("Envoys pass between the {S} and the {O}.",),
                                          ("The {S} and the {O} exchanged ambassadors {D}.",)]},
        "located_in": {"state": [("In {O} stands the {S}.",),
                                 ("The {S} keeps its halls in {O}.",)]},
        "sponsored_by": {"state": [("Funds for the {S} came from the {O}.",),
                                   ("The {S} set out under the patronage of the {O}.",)]},
    },
    "held-archival": {
        "star": {"state": [("Of the system {S} it is recorded that its sun is {a} {O}.",)]},
        "in_system": {"state": [("The world {S} is reckoned among those of the {O} system.",)],
                      "list": [("To the {O} system belong the worlds {L}.",)]},
        "climate": {"state": [("The surveyors set down the climate of {S} as {O}.",)]},
        "located_on": {"state": [("The settlement {S} stands upon the world {O}.",)]},
        "settlement_kind": {"state": [("The settlement {S} is entered in the rolls as {a} {O}.",)]},
        "controlled_by": {
            "state": [("Dominion over {S} is held by the {O}.",)],
            "change": [("In {B}, dominion over {S} was surrendered by the {X} and assumed by the {O}.",)],
            "past": [("Dominion over {S} lay with the {O} until {E}.",)]},
        "occupation": {"state": [("{S} is entered in the rolls by the calling of {O}.",)]},
        "member_of": {"state": [("{S} is sworn to the {O}.",)],
                      "list": [("Sworn to the {O} are {L}.",)]},
        "lives_in": {
            "state": [("{S} keeps a dwelling in {O}.",),
                      ("Note is made of {S}.", "{P} keeps a dwelling in {O}.")],
            "change": [("In {B}, {S} quit {X} and took up residence in {O}.",)],
            "past": [("{S} dwelt in {O} until {E}.",)],
            "list": [("Dwelling in {O} are {L}.",)]},
        "led_by": {
            "state": [("The {S} is presided over by {O}.",)],
            "change": [("In {B}, {X} was succeeded by {O} as head of the {S}.",)],
            "past": [("{O} presided over the {S} until {E}.",)]},
        "alias": {"state": [("{S} is styled {O} in common speech.",)]},
        "born_in": {"state": [("The birth of {S} is entered at {O}.",)]},
        "member_of_institution": {"state": [("{S} is enrolled in the {O}.",),
                                            ("{S} was received into the {O} in {B}.",)]},
        "holds_office": {"state": [("{S} bears the office of {O}.",),
                                   ("{S} was invested as {O} in {B}.",)]},
        "expedition_member": {"state": [("{S} is listed on the roster of the {O}.",)],
                              "list": [("The roster of the {O} lists {L}.",)]},
        "discovered": {"state": [("To the {S} is credited the discovery of {O}.",)]},
        "trades_with": {"state": [("Trade is recorded between {S} and {O}.",),
                                  ("Trade between {S} and {O} is recorded from {B}.",)]},
        "diplomatic_relation": {"state": [("Formal relations are maintained between the {S} and the {O}.",)]},
        "located_in": {"state": [("The seat of the {S} is at {O}.",)]},
        "sponsored_by": {"state": [("The {S} was furnished by the {O}.",)]},
    },
    "held-gazette": {
        "star": {"state": [("Look up from {S} and you will see {a} {O}.",)]},
        "in_system": {"state": [("{S} belongs to the {O} system, as every pilot knows.",)],
                      "list": [("Ask about the {O} system and you will hear of {L}.",)]},
        "climate": {"state": [("Pack accordingly for {S}: the climate there is {O}.",)]},
        "located_on": {"state": [("You will find {S} down on {O}.",)]},
        "settlement_kind": {"state": [("Make no mistake, {S} is {a} {O}.",)]},
        "controlled_by": {
            "state": [("These days the {O} runs {S}.",)],
            "change": [("The {X} handed {S} over to the {O} {D}.",)],
            "past": [("The {O} ran {S} right up until {E}.",)]},
        "occupation": {"state": [("{S} makes a living as {a} {O}.",)]},
        "member_of": {"state": [("{S} carries the colours of the {O}.",)],
                      "list": [("Card-carrying members of the {O}: {L}.",)]},
        "lives_in": {
            "state": [("{S} calls {O} home these days.",),
                      ("Look for {S} at the market.", "{P} calls {O} home these days.")],
            "change": [("{S} swapped {X} for {O} {D}.",)],
            "past": [("{S} called {O} home right up until {E}.",)],
            "list": [("The neighbours in {O} include {L}.",)]},
        "led_by": {
            "state": [("{O} is in charge of the {S}.",)],
            "change": [("{O} took over the {S} from {X} {D}.",)],
            "past": [("{O} ran the {S} right up until {E}.",)]},
        "alias": {"state": [("Plenty of people simply say {O} when they mean {S}.",)]},
        "born_in": {"state": [("{S} first saw daylight in {O}.",)]},
        "member_of_institution": {"state": [("{S} holds a card from the {O}.",)]},
        "holds_office": {"state": [("{S} is the one wearing the chain of {O}.",)]},
        "expedition_member": {"state": [("{S} went along with the {O}.",)],
                              "list": [("Crew of the {O}: {L}.",)]},
        "discovered": {"state": [("{O} was found by the {S} {D}.",)]},
        "trades_with": {"state": [("Cargo runs back and forth between {S} and {O}.",)]},
        "diplomatic_relation": {"state": [("The {S} and the {O} are on speaking terms.",)]},
        "located_in": {"state": [("Head to {O} if you want the {S}.",)]},
        "sponsored_by": {"state": [("The {O} paid for the {S}.",)]},
    },
}

# Modality wrappers around a single-sentence clause ``{c}`` / sentence ``{C}``.
WRAPPERS = {
    "dev-plain": {"hedged": "It is possible that {c}.",
                  "disputed": "Some claim that {c}, but this is disputed.",
                  "denied": "It is not true that {c}.",
                  "quoted": "\"{C},\" wrote {src}."},
    "dev-narrative": {"hedged": "Rumour had it that {c}, though nobody could be sure.",
                      "disputed": "One account holds that {c}; others firmly reject it.",
                      "denied": "Whatever the gossip, it was never the case that {c}.",
                      "quoted": "\"{C},\" {src} once wrote."},
    "held-archival": {"hedged": "It may be that {c}, though the record is uncertain.",
                      "disputed": "A contested entry asserts that {c}.",
                      "denied": "The rolls refute the claim that {c}.",
                      "quoted": "Thus wrote {src}: \"{C}.\""},
    "held-gazette": {"hedged": "Word on the street is that {c}, but nobody will swear to it.",
                     "disputed": "Some folks insist that {c}, and a good many others call that nonsense.",
                     "denied": "Forget the gossip: it is simply false that {c}.",
                     "quoted": "\"{C},\" {src} told us."},
}

POLARITY = {"asserted": "positive", "denied": "negative", "quoted": "positive",
            "hedged": "positive", "disputed": "positive"}

PRONOUN_FIELDS = ("{P}", "{Pp}")
DATE_FIELDS = ("{D}", "{B}")


def family_names(selection):
    """Family names for a --families selection (dev, heldout or all)."""
    names = sorted(FAMILIES)
    if selection == "dev":
        return [n for n in names if n.startswith("dev-")]
    if selection == "heldout":
        return [n for n in names if n.startswith("held-")]
    return names


def forms(family, predicate, kind):
    return FAMILIES[family].get(predicate, {}).get(kind, [])


def form_uses(form, fields):
    return any(field in sentence for sentence in form for field in fields)


def capfirst(text):
    return text[:1].upper() + text[1:] if text else text


def realize(form, refs):
    """Sentences of a form with ``refs`` substituted (first letters capitalised)."""
    return [capfirst(sentence.format(**refs)) for sentence in form]


def wrap(family, modality, form, refs, source=None):
    """A one-sentence form wrapped in a non-asserting modality."""
    assert len(form) == 1
    raw = form[0].format(**refs)
    clause = raw[:-1]
    if not form[0].startswith("{"):
        clause = clause[:1].lower() + clause[1:]
    return capfirst(WRAPPERS[family][modality].format(
        c=clause, C=capfirst(raw[:-1]), src=source or "an unnamed writer"))


def join_names(names):
    names = list(names)
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def article(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


_WORD = re.compile(r"[A-Za-z]+")


def words_of(text):
    return [w.lower() for w in _WORD.findall(text)]
