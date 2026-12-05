"""Deterministic narrative renderer (V4-narrative track).

``render_narrative(world, settings)`` returns the corpus (``doc-NNNN.md`` ->
text) and evaluator-private annotations (entities, claims, evidence,
config).  Documents belong to seven genres, contain several facts each,
and record every fact-bearing sentence as evidence with exact offsets
(``line[start:end] == text``, lines numbered from 1).
"""

import json
import os
import random

from ivik.render.base import RenderError, Renderer

from . import families as fam
from .overlay import MUTABLE, OBJECT_KIND, Overlay

RENDERER_VERSION = "narrative-v1"
LEVELS = ("variation", "distractors", "ambiguity", "coreference", "history",
          "conflicts")
GENRES = ("chronicle", "biography", "letter", "record", "travel-log", "report",
          "journalism")
LIMITS = {"standard": (200, 600), "long": (601, 1500)}
# Publication timing (005D pre-freeze audit). "delayed" is the original
# narrative-v1 behaviour: travel logs are dated to a seeded year and
# biographies after the last event, so some timeless facts are published
# later than in the template corpus. "matched" dates travel logs and
# biographies at year 0 and describes the state at year 0 there, so every
# fact the template corpus makes visible at year 0 is visible at year 0 in
# the narrative corpus too (the paired factorial needs equal available
# knowledge at each as_of).
PUBLICATIONS = ("delayed", "matched")
# (target low, target high, maximum words of fact sentences per document)
TARGETS = {"standard": (215, 340, 380), "long": (680, 1100, 950)}
_THE_TYPES = ("faction", "institution", "expedition")


class NarrativeSettings:
    def __init__(self, families="dev", doc_length="standard",
                 publication="delayed", **levels):
        if families not in ("dev", "heldout", "all"):
            raise RenderError("--families must be dev, heldout or all")
        if doc_length not in LIMITS:
            raise RenderError("--doc-length must be standard or long")
        if publication not in PUBLICATIONS:
            raise RenderError("--publication must be delayed or matched")
        self.families = families
        self.doc_length = doc_length
        self.publication = publication
        self.levels = {}
        for level in LEVELS:
            value = levels.get(level, 1)
            if value not in (0, 1, 2):
                raise RenderError("--%s must be 0, 1 or 2" % level)
            self.levels[level] = value

    def __getattr__(self, name):
        levels = self.__dict__.get("levels", {})
        if name in levels:
            return levels[name]
        raise AttributeError(name)

    def config(self, seed):
        out = {"track": "V4-narrative", "renderer_version": RENDERER_VERSION,
               "seed": seed, "families": self.families,
               "variation": self.levels["variation"], "doc_length": self.doc_length}
        for level in ("distractors", "ambiguity", "coreference", "history", "conflicts"):
            out[level] = self.levels[level]
        if self.publication != "delayed":
            # Recorded only when it differs from narrative-v1's behaviour, so
            # delayed (original) annotations stay byte-identical.
            out["publication"] = self.publication
        return out


class _Unit:
    """Consecutive sentences plus the evidence they carry."""

    def __init__(self, sentences, evidence):
        self.sentences = sentences
        self.evidence = evidence   # dicts: claim_id, sentences, modality, ...

    def words(self):
        return sum(len(s.split()) for s in self.sentences)


class _Doc:
    def __init__(self, genre, title, year, units, intro=(), outro=()):
        self.genre, self.title, self.year = genre, title, year
        self.units = list(units)
        self.intro, self.outro = list(intro), list(outro)


# --------------------------------------------------------------------------
# Filler and distractors: sentences asserting nothing about known entities.

_OPENERS = ["That season,", "As usual,", "For a while,", "By most accounts,",
            "In those days,", "On most mornings,", "Later that month,",
            "Without much fuss,", "Some weeks,", "Before long,", "At dusk,",
            "Once the rains ended,"]
_SUBJECTS = ["the harbour lamps", "the market stalls", "the old storerooms",
             "the night watch", "the river barges", "the supply clerks",
             "the cargo cranes", "the tea houses", "the signal towers",
             "the school bells", "the long corridors", "the courtyard fountains",
             "the copper roofs", "the ferry crews", "the bakeries", "the stairwells"]
_VERBS = ["stayed quiet", "needed repair", "drew small crowds", "ran late",
          "were repainted", "smelled of rain", "went unnoticed",
          "kept their usual hours", "were half empty", "echoed in the evenings",
          "gathered dust", "hummed with talk"]
_CLOSERS = ["", " and nobody complained", " for reasons no one recorded",
            " while the weather held", " despite the cold", " as the ledgers show",
            " much as they had the year before", " to the mild surprise of visitors"]
_GENRE_LINES = {
    "chronicle": ["The chronicler set these matters down in order.",
                  "Much else happened that year that is not recorded here.",
                  "Later historians would argue over the details of the period."],
    "biography": ["What follows is a short account of one life.",
                  "Few lives fit neatly into a page or two.",
                  "Friends remembered a patient and curious temperament."],
    "letter": ["I hope this finds you well.", "Forgive the hurried hand.",
               "Write back when you can."],
    "record": ["This extract is copied from the official register.",
               "Entries are given as the clerks recorded them.",
               "Corrections, where made, are noted in the margin."],
    "travel-log": ["The crossing was long and mostly uneventful.",
                   "I write these notes by lamplight.",
                   "The charts we carried proved mostly reliable."],
    "report": ["This report summarises the findings available at the time of writing.",
               "Observations are reported without further interpretation.",
               "Questions about method may be addressed to the authors."],
    "journalism": ["Our correspondent filed the following.",
                   "Readers have written in with questions about these events.",
                   "This account draws on several conversations."],
}
_DISTRACTORS = ["The name {N} is written in a different hand at this point.",
                "A later reader underlined the name {N} in this copy.",
                "The copyist paused over the spelling of {N}.",
                "Someone has pencilled a question mark beside the name {N}.",
                "The index of this volume lists {N} twice.",
                "An old catalogue card refers to {N} without further detail."]
_TITLES = {
    "chronicle": ["A turning point", "Chronicle of the changing years",
                  "What the year brought", "Annals of a quiet upheaval",
                  "Notes toward a history"],
    "biography": ["A life in brief", "Recollections", "A modest life",
                  "Portrait of a {occupation}", "The years of a {occupation}"],
    "letter": ["A letter", "Correspondence", "Letter, kept in a drawer",
               "A note between friends"],
    "record": ["Settlement register", "Census roll", "Registry extract",
               "Membership roll", "Administrative return", "Clerk's ledger"],
    "travel-log": ["A traveller's log", "Notes from the long road",
                   "Log of a slow crossing", "Charts and impressions"],
    "report": ["Expedition report", "Survey findings", "Field notes of a survey",
               "Findings of the voyage"],
    "institution": ["Report to the fellows", "Institutional review",
                    "Annual statement of the fellowship", "Notes for the governing board"],
    "journalism": ["Dispatch", "Late edition", "Our correspondent writes",
                   "News from the settlements", "Rumours and corrections"],
}


class _Composer:
    def __init__(self, overlay, settings, rng):
        self.ov = overlay
        self.st = settings
        self.rng = rng
        self.families = fam.family_names(settings.families)
        self.name_words = set()
        for entity in overlay.entities:
            self.name_words.update(fam.words_of(entity["name"]))
            for alias in entity["aliases"]:
                self.name_words.update(fam.words_of(alias))

    # -- references ---------------------------------------------------
    def _p(self, level, low, high):
        return (0.0, low, high)[level]

    def ref(self, entity_id, allow_alias=True):
        entity = self.ov.by_id[entity_id]
        if (allow_alias and entity["aliases"]
                and self.rng.random() < self._p(self.st.variation, 0.2, 0.4)):
            return entity["aliases"][0]
        return entity["name"]

    def _choose_family(self, predicate, kind):
        usable = [f for f in self.families if fam.forms(f, predicate, kind)]
        if not usable:
            raise RenderError("no family renders %s/%s" % (predicate, kind))
        if self.st.variation == 0:
            return usable[0]
        return self.rng.choice(usable)

    def _choose_form(self, family, predicate, kind, dated, pronoun, single):
        options = [f for f in fam.forms(family, predicate, kind)
                   if (dated or not fam.form_uses(f, fam.DATE_FIELDS))
                   and (not single or len(f) == 1)]
        with_pronoun = [f for f in options if fam.form_uses(f, fam.PRONOUN_FIELDS)]
        without = [f for f in options if not fam.form_uses(f, fam.PRONOUN_FIELDS)]
        pool = with_pronoun if pronoun and with_pronoun else without
        if not pool:
            return None
        if self.st.variation == 0:
            return pool[0]
        return self.rng.choice(pool)

    # -- units --------------------------------------------------------
    def fact(self, claim, kind, year, modality="asserted", source=None, old=None):
        """One claim rendered as a unit valid for a document of ``year``."""
        ov = self.ov
        predicate = claim["predicate"]
        subject = ov.by_id[claim["subject"]]
        is_char = subject["type"] == "character"
        asserted = modality == "asserted"
        dated = kind != "state" or claim["valid_from"] > 0
        coref = self.st.coreference
        pronoun = (asserted and is_char
                   and self.rng.random() < self._p(coref, 0.35, 0.7))
        order = [self._choose_family(predicate, kind)]
        order += [f for f in self.families if f not in order]
        form = None
        for family in order:
            form = self._choose_form(family, predicate, kind, dated, pronoun,
                                     single=not asserted)
            if form is not None:
                break
        if form is None:
            raise RenderError("no form renders %s/%s" % (predicate, kind))
        alias_ok = predicate != "alias"
        refs = {"S": self.ref(subject["id"], alias_ok), "L": ""}
        if predicate == "alias" and subject["type"] in _THE_TYPES:
            refs["S"] = "the " + refs["S"]
        if OBJECT_KIND[predicate] == "entity":
            refs["O"] = self.ref(claim["object"], alias_ok)
        else:
            refs["O"] = claim["object"]
        refs["a"] = fam.article(refs["O"])
        refs["X"] = ov.name(old["object"]) if old else ""
        refs["D"], refs["B"] = fam.date_phrases(family, max(1, claim["valid_from"]))
        refs["E"] = fam.date_phrases(family, claim["valid_to"])[1] \
            if claim["valid_to"] is not None else ""
        refs["P"], refs["Pp"] = ov.pronouns.get(subject["id"], ("it", "its"))
        effective = (claim["valid_from"], claim["valid_to"] if kind == "past" else None)
        prefix = []
        extra = []
        if (asserted and kind == "state" and is_char and len(form) == 1
                and predicate not in ("holds_office", "alias")
                and self.rng.random() < self._p(coref, 0.25, 0.5)):
            office = ov.office_of(subject["id"], year)
            title_form = office and self._choose_form(
                family, "holds_office", "state", office["valid_from"] > 0, False, True)
            if office and title_form:
                orefs = dict(refs, S=subject["name"], O=office["object"],
                             a=fam.article(office["object"]))
                orefs["D"], orefs["B"] = fam.date_phrases(
                    family, max(1, office["valid_from"]))
                prefix = fam.realize(title_form, orefs)
                extra.append(self._ev(office, [0], "asserted", source, family,
                                      (office["valid_from"], None)))
                refs["S"] = "the " + office["object"]
        if asserted:
            sentences = prefix + fam.realize(form, refs)
        else:
            sentences = [fam.wrap(family, modality, form, refs, source)]
        evidence = extra + [self._ev(claim, list(range(len(sentences))), modality,
                                     source, family, effective)]
        return _Unit(sentences, evidence)

    def listing(self, claims, year, source=None):
        """Several claims sharing predicate and object, in one sentence."""
        predicate = claims[0]["predicate"]
        family = self._choose_family(predicate, "list")
        form = self._choose_form(family, predicate, "list", False, False, True)
        refs = {"S": "", "X": "", "D": "", "B": "", "E": "", "P": "", "Pp": "",
                "O": self.ref(claims[0]["object"]), "a": "",
                "L": fam.join_names(self.ov.name(c["subject"]) for c in claims)}
        sentences = fam.realize(form, refs)
        return _Unit(sentences, [self._ev(c, [0], "asserted", source, family,
                                          (c["valid_from"], None)) for c in claims])

    @staticmethod
    def _ev(claim, sentences, modality, source, family, effective):
        return {"claim_id": claim["claim_id"], "sentences": sentences,
                "modality": modality, "source": source, "family": family,
                "effective_from": effective[0], "effective_to": effective[1]}

    # -- filler -------------------------------------------------------
    def filler(self, genre, used):
        lines = [s for s in _GENRE_LINES[genre] if s not in used]
        for _ in range(200):
            if lines and self.rng.random() < 0.3:
                sentence = self.rng.choice(lines)
            else:
                sentence = "%s %s %s%s." % (
                    self.rng.choice(_OPENERS), self.rng.choice(_SUBJECTS),
                    self.rng.choice(_VERBS), self.rng.choice(_CLOSERS))
            if sentence in used or set(fam.words_of(sentence)) & self.name_words:
                continue
            used.add(sentence)
            return sentence
        raise RenderError("filler exhausted")

    def distractor(self):
        entity = self.rng.choice(self.ov.entities)
        return self.rng.choice(_DISTRACTORS).format(N=entity["name"])


# --------------------------------------------------------------------------

class NarrativeRenderer(Renderer):
    """Registered as ``narrative``; ``render`` returns the documents only."""

    name = "narrative"

    def __init__(self, settings=None):
        self.settings = settings or NarrativeSettings()
        self.annotations = None

    def render(self, world):
        documents, self.annotations = render_narrative(world, self.settings)
        return documents


def _chunks(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def _plan(ov, comp, settings, rng):
    """Documents (genre, title, year, units) covering the claims."""
    docs = []
    final = ov.max_year + 1
    hist = settings.history
    matched = settings.publication == "matched"
    world = ov.world
    claims = [c for c in ov.claims if c["truth"]]

    def title(genre, **values):
        return rng.choice(_TITLES[genre]).format(**values)

    def of(subject, predicate, year=None):
        found = [c for c in ov.claims_of(subject, predicate)
                 if ov.notes.get(c["claim_id"]) not in ("undocumented", "hedged")]
        if year is not None:
            found = [c for c in found if ov.valid_at(c, year)]
        return found

    def with_object(predicate, obj, year):
        return [c for c in claims if c["predicate"] == predicate and c["object"] == obj
                and ov.valid_at(c, year) and ov.notes.get(c["claim_id"]) is None]

    # Administrative records (year 0): settlements and faction rolls.
    for group in _chunks(world["settlements"], 2):
        units = []
        for settlement in group:
            sid = settlement["id"]
            for predicate in ("settlement_kind", "located_on", "controlled_by"):
                units += [comp.fact(c, "state", 0) for c in of(sid, predicate, 0)]
            residents = with_object("lives_in", sid, 0)
            if residents and (settings.variation == 0 or rng.random() < 0.7):
                units += [comp.listing(part, 0) for part in _chunks(residents, 6)]
            else:
                units += [comp.fact(c, "state", 0) for c in residents]
        docs.append(_Doc("record", title("record"), 0, units))
    for faction in world["factions"]:
        units = [comp.fact(c, "state", 0) for c in of(faction["id"], "led_by", 0)]
        members = with_object("member_of", faction["id"], 0)
        units += [comp.listing(part, 0) for part in _chunks(members, 6)]
        docs.append(_Doc("record", "Membership roll", 0, units))

    # Travel logs, one per system, at a seeded year.
    for system in world["systems"]:
        year = rng.randint(0, ov.max_year)
        if matched:
            year = 0
        units = [comp.fact(c, "state", year) for c in of(system["id"], "star")]
        planets = with_object("in_system", system["id"], year)
        if planets and rng.random() < 0.5:
            units.append(comp.listing(planets, year))
        else:
            units += [comp.fact(c, "state", year) for c in planets]
        for planet in [p for p in world["planets"] if p["system"] == system["id"]]:
            for predicate in ("climate", "controlled_by"):
                units += [comp.fact(c, "state", year) for c in of(planet["id"], predicate, year)]
            for settlement in [s for s in world["settlements"] if s["planet"] == planet["id"]]:
                units += [comp.fact(c, "state", year)
                          for c in of(settlement["id"], "located_on")]
        docs.append(_Doc("travel-log", title("travel-log"), year, units))

    # Chronicles and journalism, one each per event.
    characters = [c["id"] for c in world["characters"]]
    for event in world["events"]:
        year = event["year"]
        links = ov.event_claims[event["id"]]
        new, old = ov.claim_by_id[links["new"]], ov.claim_by_id[links["old"]]
        units = [comp.fact(new, "change", year, old=old)]
        if "planet_new" in links:
            units.append(comp.fact(ov.claim_by_id[links["planet_new"]], "change", year,
                                   old=ov.claim_by_id[links["planet_old"]]))
        if hist >= 1:
            units.append(comp.fact(old, "past", year))
        if hist >= 2 and "planet_old" in links:
            units.append(comp.fact(ov.claim_by_id[links["planet_old"]], "past", year))
        docs.append(_Doc("chronicle", title("chronicle"), year, units))
        news = [comp.fact(new, "state", year)]
        if settings.variation >= 1 and rng.random() < 0.6:
            witness = ov.name(rng.choice(characters))
            news.append(comp.fact(new, "state", year, modality="quoted", source=witness))
        later = year + 1 if ov.valid_at(new, year + 1) else year
        docs.append(_Doc("journalism", title("journalism"), later, news))

    # Biographies (every character, including similar-name ones).
    every = [c["id"] for c in world["characters"]] + ov.similar
    # Matched publication: a biography written at year 0 states only what
    # holds at year 0; later claims reach the corpus through their own
    # documents or the registry supplement.
    bio = 0 if matched else final

    def early(found):
        return [c for c in found if c["valid_from"] <= bio] if matched else found
    for index, cid in enumerate(every):
        units = []
        for predicate in ("occupation", "member_of", "born_in", "alias"):
            units += [comp.fact(c, "state", bio) for c in early(of(cid, predicate))]
        units += [comp.fact(c, "state", bio) for c in of(cid, "lives_in", bio)]
        if hist >= 1 and not matched:
            ended = [c for c in of(cid, "lives_in") if c["valid_to"] is not None]
            units += [comp.fact(c, "past", final) for c in ended]
        for predicate in ("holds_office", "member_of_institution", "expedition_member"):
            units += [comp.fact(c, "state", bio) for c in early(of(cid, predicate))]
        for claim in early(ov.claims_of(cid, "expedition_member")):
            if ov.notes.get(claim["claim_id"]) == "hedged":
                units.append(comp.fact(claim, "state", bio, modality="hedged"))
        occupation = of(cid, "occupation")[0]["object"]
        if index < len(world["characters"]) and index % 3 == 0 and index != len(characters) - 1:
            heading = "The life of %s" % ov.name(cid)
        else:
            heading = title("biography", occupation=occupation)
        docs.append(_Doc("biography", heading, bio, units))

    # Scientific and institutional reports.
    for entity in [e for e in ov.entities if e["type"] == "expedition"]:
        sponsor = of(entity["id"], "sponsored_by")
        year = sponsor[0]["valid_from"]
        units = [comp.fact(c, "state", year) for c in sponsor]
        crew = [c for c in claims if c["predicate"] == "expedition_member"
                and c["object"] == entity["id"] and c["claim_id"] not in ov.notes]
        if crew:
            units.append(comp.listing(crew, year))
        units += [comp.fact(c, "state", year) for c in of(entity["id"], "discovered")]
        docs.append(_Doc("report", title("report"), year, units))
    for entity in [e for e in ov.entities if e["type"] == "institution"]:
        units = [comp.fact(c, "state", final) for c in of(entity["id"], "located_in")]
        units += [comp.fact(c, "state", final) for c in claims
                  if c["predicate"] == "member_of_institution"
                  and c["object"] == entity["id"] and c["claim_id"] not in ov.notes]
        docs.append(_Doc("report", title("institution"), final, units))
    offices = [c for c in claims if c["predicate"] == "holds_office"]
    for part in _chunks(offices, 6):
        docs.append(_Doc("report", "Register of offices", final,
                         [comp.fact(c, "state", final) for c in part]))

    # Letters: trade, diplomacy, aliases and (incorrect) asserted births.
    def letter(units, year):
        writer, recipient = rng.sample(characters, 2)
        for unit in units:
            for item in unit.evidence:
                item["source"] = ov.name(writer)
        docs.append(_Doc("letter", title("letter"), year, units,
                         intro=["Dear %s," % ov.name(recipient)],
                         outro=["Yours, %s" % ov.name(writer)]))

    trades = [c for c in claims if c["predicate"] == "trades_with"]
    for part in _chunks(trades, 2):
        year = max(c["valid_from"] for c in part)
        letter([comp.fact(c, "state", year) for c in part], year)
    diplomacy = [c for c in claims if c["predicate"] == "diplomatic_relation"]
    for claim in diplomacy:
        year = claim["valid_from"]
        letter([comp.fact(claim, "state", year)], year)
        docs.append(_Doc("journalism", title("journalism"), min(final, year + 1),
                         [comp.fact(claim, "state", year)]))
    for claim in ov.claims:
        if ov.notes.get(claim["claim_id"]) == "contradiction":
            letter([comp.fact(claim, "state", final)], final)

    # Gossip column: disputed and denied (incorrect) claims.
    gossip = []
    for claim in ov.claims:
        note = ov.notes.get(claim["claim_id"])
        if note in ("disputed", "denied"):
            gossip.append(comp.fact(claim, "state", final, modality=note))
    for part in _chunks(gossip, 4):
        docs.append(_Doc("journalism", "Rumours and corrections", final, part))
    return docs


def _supplement(ov, comp, docs, final):
    """Registry supplements for true claims that still lack asserted evidence."""
    asserted = set()
    for doc in docs:
        for unit in doc.units:
            for item in unit.evidence:
                if item["modality"] == "asserted":
                    asserted.add(item["claim_id"])
    missing = []
    for claim in ov.claims:
        if (claim["truth"] and claim["claim_id"] not in asserted
                and ov.notes.get(claim["claim_id"]) is None):
            kind = "past" if claim["valid_to"] is not None else "state"
            missing.append(comp.fact(claim, kind, final))
    for part in _chunks(missing, 8):
        docs.append(_Doc("record", "Registry supplement", final, part))


def _pack(docs, cap):
    """Split documents whose fact sentences exceed ``cap`` words."""
    out = []
    for doc in docs:
        current, words = [], 0
        for unit in doc.units:
            if current and words + unit.words() > cap:
                out.append(_Doc(doc.genre, doc.title, doc.year, current,
                                doc.intro, doc.outro))
                current, words = [], 0
            current.append(unit)
            words += unit.words()
        out.append(_Doc(doc.genre, doc.title, doc.year, current, doc.intro, doc.outro))
    return out


def _compose(doc, comp, settings, rng):
    """Lay out a document; returns (text, [(evidence, line, start, end, text)])."""
    low, high, _cap = TARGETS[settings.doc_length]
    target = rng.randint(low, high)
    used = set()
    paragraphs = []   # list of lists of (sentence, unit, index)
    if doc.intro:
        paragraphs.append([(s, None, 0) for s in doc.intro])
    units = list(doc.units)
    n_distract = (0, 2, 5)[settings.distractors]
    distract_at = set(rng.sample(range(len(units)), min(n_distract, len(units)))) \
        if units else set()
    fact_paragraphs = []
    position = 0
    while position < len(units):
        take = rng.randint(1, 3)
        para = []
        for offset in range(take):
            if position + offset >= len(units):
                break
            unit = units[position + offset]
            para += [(s, unit, i) for i, s in enumerate(unit.sentences)]
            if position + offset in distract_at:
                para.append((comp.distractor(), None, 0))
        position += take
        fact_paragraphs.append(para)
    extra = max(0, n_distract - len(units))
    for _ in range(extra):
        fact_paragraphs.append([(comp.distractor(), None, 0)])

    def count(paras):
        return sum(len(s.split()) for p in paras for s, _u, _i in p) + \
            sum(len(s.split()) for s in doc.outro)

    words = count(paragraphs + fact_paragraphs)
    fillers = []
    while words < target:
        sentence = comp.filler(doc.genre, used)
        fillers.append(sentence)
        words += len(sentence.split())
    filler_paras = []
    while fillers:
        take = rng.randint(2, 5)
        filler_paras.append([(s, None, 0) for s in fillers[:take]])
        fillers = fillers[take:]
    # Interleave: a framing filler paragraph first, then alternate.
    ordered = []
    if filler_paras:
        ordered.append(filler_paras.pop(0))
    while fact_paragraphs or filler_paras:
        if fact_paragraphs:
            ordered.append(fact_paragraphs.pop(0))
        if filler_paras and (not fact_paragraphs or rng.random() < 0.6):
            ordered.append(filler_paras.pop(0))
    paragraphs += ordered
    if doc.outro:
        paragraphs.append([(s, None, 0) for s in doc.outro])

    lines = ["# %s" % doc.title, "Year: %d" % doc.year, ""]
    spans = {}   # (id(unit), index) -> (line, start, end)
    for k, para in enumerate(paragraphs):
        if k:
            lines.append("")
        text = ""
        for sentence, unit, index in para:
            if text:
                text += " "
            start = len(text)
            text += sentence
            if unit is not None:
                spans[(id(unit), index)] = (len(lines) + 1, start, len(text))
        lines.append(text)
    evidence = []
    for unit in doc.units:
        for item in unit.evidence:
            for index in item["sentences"]:
                line, start, end = spans[(id(unit), index)]
                evidence.append((item, line, start, end, unit.sentences[index]))
    return "\n".join(lines) + "\n", evidence


def render_narrative(world, settings=None):
    """Render ``world``; returns (documents, annotations dict)."""
    settings = settings or NarrativeSettings()
    overlay = Overlay(world, settings.ambiguity, settings.conflicts)
    key = "%s:%s:%s:%s" % (world.get("seed", 0), settings.families, settings.doc_length,
                           ",".join(str(settings.levels[l]) for l in LEVELS))
    if settings.publication != "delayed":
        key += ":" + settings.publication
    rng = random.Random("ivik-narrative-render:" + key)
    comp = _Composer(overlay, settings, rng)
    final = overlay.max_year + 1
    docs = _plan(overlay, comp, settings, rng)
    _supplement(overlay, comp, docs, final)
    docs = _pack(docs, TARGETS[settings.doc_length][2])
    order = sorted(range(len(docs)), key=lambda i: (docs[i].year, rng.random()))
    documents = {}
    evidence = []
    groups = {}
    for number, index in enumerate(order, 1):
        doc = docs[index]
        name = "doc-%04d.md" % number
        text, spans = _compose(doc, comp, settings, rng)
        documents[name] = text
        seen = {}
        for item, line, start, end, sentence in spans:
            group = seen.get(id(item))
            if group is None:
                group = groups.get(item["claim_id"], 0) + 1
                groups[item["claim_id"]] = group
                seen[id(item)] = group
            evidence.append({
                "claim_id": item["claim_id"], "document": name, "line": line,
                "start": start, "end": end, "text": sentence,
                "polarity": fam.POLARITY[item["modality"]],
                "modality": item["modality"], "source": item["source"],
                "effective_from": item["effective_from"],
                "effective_to": item["effective_to"], "published": doc.year,
                "support_group": group, "family": item["family"]})
    documented = {e["claim_id"] for e in evidence}
    claims = []
    for claim in overlay.claims:
        claim = dict(claim)
        claim["documented"] = claim["claim_id"] in documented
        claims.append(claim)
    entities = [dict(e, aliases=list(e["aliases"])) for e in overlay.entities]
    annotations = {"entities.json": entities, "claims.json": claims,
                   "evidence.json": evidence,
                   "config.json": settings.config(world.get("seed", 0))}
    return documents, annotations


def dump_json(data):
    return (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("utf-8")


def write_annotations(annotations, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(annotations):
        with open(os.path.join(out_dir, name), "wb") as handle:
            handle.write(dump_json(annotations[name]))
