"""V4-narrative question generation (benchmark version 4).

Questions are generated from the evaluator-private annotations of a
narrative corpus; every expected answer is derived from the evidence a
reader could see at ``as_of`` (see :mod:`ivik.narrative.contract`).
Answerable and unanswerable questions are phrased with the same surface
forms, so the wording never reveals whether a question can be answered.
"""

import hashlib
import json
import os
import random

from .contract import (CONTRADICTORY, SUPPORTED, UNKNOWN, Access,
                       ContractError, read_document_years)

CATEGORIES = ("direct", "paraphrase", "reverse", "multihop", "correction",
              "unanswerable", "alias", "disambiguation", "indirect",
              "composition", "temporal", "coreference", "contradiction",
              "false_premise")
STYLES = ("v3", "natural")
MIN_PER_CATEGORY, MAX_PER_CATEGORY = 1, 20
MIN_HOPS, MAX_HOPS = 2, 5
CONTRACT_VERSION = "access-v1"

MUTABLE = ("lives_in", "controlled_by", "led_by")

# Forward relations asked about, per subject type.
FORWARD = {
    "character": ("lives_in", "member_of", "occupation", "born_in",
                  "holds_office", "member_of_institution"),
    "settlement": ("controlled_by", "located_on", "settlement_kind"),
    "planet": ("controlled_by", "in_system", "climate"),
    "system": ("star",),
    "faction": ("led_by",),
    "institution": ("located_in",),
    "expedition": ("sponsored_by", "discovered"),
}
# Entity-valued relations a composition may walk through.
CHAIN = {
    "character": ("lives_in", "born_in", "member_of", "member_of_institution"),
    "settlement": ("located_on", "controlled_by"),
    "planet": ("in_system", "controlled_by"),
    "system": (),
    "faction": ("led_by",),
    "institution": ("located_in",),
    "expedition": ("sponsored_by", "discovered"),
}

# Surface forms; the first is the v3-style form, the second its paraphrase.
FORMS = {
    "lives_in": ["In which settlement does {d} live?", "Where does {d} live?",
                 "Which settlement is home to {d}?", "Where is {d} living?"],
    "member_of": ["Which faction does {d} belong to?",
                  "Of which faction is {d} a member?",
                  "Which faction counts {d} among its members?"],
    "occupation": ["What is the occupation of {d}?",
                   "What does {d} do for a living?", "What work does {d} do?"],
    "born_in": ["In which settlement was {d} born?", "Where was {d} born?",
                "What is the birthplace of {d}?"],
    "holds_office": ["Which office does {d} hold?",
                     "What office is held by {d}?", "What title does {d} hold?"],
    "member_of_institution": ["Which institution is {d} a member of?",
                              "To which institution does {d} belong?",
                              "Which institution counts {d} among its members?"],
    "controlled_by": ["Which faction controls {d}?",
                      "Under which faction's control is {d}?",
                      "Which faction holds {d}?"],
    "located_on": ["On which planet is {d} located?", "Which planet is {d} on?",
                   "On what planet does {d} lie?"],
    "settlement_kind": ["What kind of settlement is {d}?",
                        "What type of settlement is {d}?",
                        "As a settlement, what sort of place is {d}?"],
    "in_system": ["In which star system is {d}?",
                  "Which star system contains {d}?",
                  "Which system is {d} part of?"],
    "climate": ["What is the climate of {d}?", "What climate does {d} have?",
                "What kind of climate prevails on {d}?"],
    "star": ["What type of star lies at the centre of {d}?",
             "Which kind of star does {d} have?",
             "What star shines at the heart of {d}?"],
    "led_by": ["Who leads {d}?", "Who is the leader of {d}?", "Who heads {d}?"],
    "located_in": ["In which settlement is {d} located?", "Where is {d} based?",
                   "Which settlement houses {d}?"],
    "sponsored_by": ["Which institution sponsored {d}?", "Who sponsored {d}?",
                     "Under which institution's sponsorship did {d} set out?"],
    "discovered": ["Which planet did {d} discover?",
                   "What planet was discovered by {d}?",
                   "Which planet was found by {d}?"],
}
NOUN = {
    "lives_in": "the home settlement of {d}",
    "born_in": "the birthplace of {d}",
    "member_of": "the faction of {d}",
    "member_of_institution": "the institution of {d}",
    "controlled_by": "the faction controlling {d}",
    "located_on": "the planet of {d}",
    "in_system": "the star system of {d}",
    "led_by": "the leader of {d}",
    "located_in": "the settlement housing {d}",
    "sponsored_by": "the sponsor of {d}",
    "discovered": "the planet discovered by {d}",
}
# (predicate, object type or None for literal, subject type)
REVERSE = {
    "holds_office": (["Who holds the office of {o}?", "Who serves as {o}?",
                      "Which person holds the title of {o}?"], None, "character"),
    "discovered": (["Which expedition discovered {o}?",
                    "By which expedition was {o} discovered?",
                    "What expedition found {o}?"], "planet", "expedition"),
    "led_by": (["Which faction is led by {o}?", "Which faction does {o} lead?",
                "Of which faction is {o} the leader?"], "character", "faction"),
    "located_on": (["Which settlement is located on {o}?",
                    "Which settlement lies on {o}?",
                    "What settlement can be found on {o}?"], "planet", "settlement"),
    "in_system": (["Which planet is in {o}?", "Which planet belongs to {o}?",
                   "What planet lies within {o}?"], "system", "planet"),
    "located_in": (["Which institution is located in {o}?",
                    "Which institution is based in {o}?",
                    "What institution does {o} house?"], "settlement", "institution"),
    "sponsored_by": (["Which expedition did {o} sponsor?",
                      "Which expedition was sponsored by {o}?",
                      "What expedition had the backing of {o}?"],
                     "institution", "expedition"),
}
# False-premise forms: premise relation -> forms over {x} (subject) and {v}.
PREMISE = {
    "lives_in": ["Which faction controls {v}, where {x} lives?",
                 "Since {x} lives in {v}, which faction controls it?",
                 "On which planet is {v}, the home of {x}?"],
    "led_by": ["Where does {v}, who leads {x}, live?",
               "Since {v} leads {x}, which settlement is the leader's home?",
               "What is the occupation of {v}, the leader of {x}?"],
    "member_of": ["Who leads {v}, the faction {x} belongs to?",
                  "Since {x} belongs to {v}, who is that faction's leader?",
                  "Who heads {v}, of which {x} is a member?"],
}
FRAMES = ("In year {y}, {q}", "As things stood in year {y}, {q}",
          "Going by the records up to year {y}, {q}", "{s} as of year {y}?",
          "By year {y}, {q}", "{s} in year {y}?")
DISAMBIGUATION_PREDICATES = ("lives_in", "member_of", "occupation", "born_in")


class BenchmarkV4Error(ValueError):
    """Raised for invalid V4 benchmark parameters or inputs."""


def _cap(text):
    return text[:1].upper() + text[1:]


def _lower_first(text):
    return text[:1].lower() + text[1:]


def load_annotations(annotations_dir):
    out = {}
    for name in ("entities", "claims", "evidence", "config"):
        path = os.path.join(annotations_dir, name + ".json")
        if not os.path.isfile(path):
            raise BenchmarkV4Error("annotations not found: %s" % path)
        try:
            with open(path, encoding="utf-8") as handle:
                out[name] = json.load(handle)
        except (OSError, ValueError) as exc:
            raise BenchmarkV4Error("cannot read annotations: %s" % exc)
    return out


class _Builder:
    def __init__(self, world, access, config, style, max_hops):
        self.world = world
        self.access = access
        self.seed = world.get("seed", config.get("seed", 0))
        self.style = style
        self.max_hops = max_hops
        self.by_type = {}
        for entity in access.entity_list:
            self.by_type.setdefault(entity["type"], []).append(entity["id"])
        event_years = [e["year"] for e in world.get("events", ())]
        doc_years = sorted(set(access.years.values()))
        self.final = max(doc_years + event_years)
        low = min(doc_years)
        self.years = sorted({y for y in doc_years + event_years if y >= low}
                            | {self.final})
        self.offices = sorted({c["object"] for c in access.claim_list
                               if c["predicate"] == "holds_office"})

    # -- helpers ---------------------------------------------------------
    def rng(self, category, purpose="select"):
        return random.Random("ivik-v4|%s|%s|%s" % (self.seed, category, purpose))

    def etype(self, entity_id):
        return self.access.entities[entity_id]["type"]

    def phrase(self, forms, values, year, prng, variant=0, avoid=None):
        """Render a question; returns (text, choice)."""
        if self.style == "v3":
            index = min(variant, len(forms) - 1)
            return ("As of year %d: %s" % (year, _cap(forms[index].format(**values))),
                    (index, None))
        options = [(i, f) for i in range(len(forms)) for f in range(len(FRAMES))]
        if avoid is not None:
            options = [o for o in options if o[0] != avoid[0] and o[1] != avoid[1]] \
                or [o for o in options if o != avoid]
        index, frame = options[prng.randrange(len(options))]
        core = _cap(forms[index].format(**values))
        text = FRAMES[frame].format(y=year, q=_lower_first(core), s=core[:-1])
        return _cap(text), (index, frame)

    def answer(self, value, epistemic, hops, proof):
        if value is None:
            return {"expected": "unknown", "accepted": [], "available": False,
                    "epistemic": epistemic, "hops": hops, "proof": list(proof)}
        return {"expected": self.access.name(value),
                "accepted": self.access.accepted(value), "available": True,
                "epistemic": epistemic, "hops": hops, "proof": list(proof)}

    def forward_facts(self):
        out = []
        for etype in ("character", "settlement", "planet", "system", "faction",
                      "institution", "expedition"):
            for entity_id in self.by_type.get(etype, ()):
                for predicate in FORWARD[etype]:
                    out.append((entity_id, predicate))
        return out

    def pick(self, category, candidates, accept, count, fact=lambda c: c[:-1]):
        """Up to ``count`` accepted candidates, preferring distinct facts."""
        rng = self.rng(category)
        pool = list(candidates)
        rng.shuffle(pool)
        out, used, taken = [], set(), set()
        for distinct in (True, False):
            for index, cand in enumerate(pool):
                if len(out) >= count:
                    return out
                if index in taken or (distinct and fact(cand) in used):
                    continue
                item = accept(cand, rng)
                if item is None:
                    continue
                taken.add(index)
                used.add(fact(cand))
                out.append(item)
        return out

    def item(self, category, text, year, answer):
        return dict(answer, category=category, question=text, as_of=year)

    # -- categories --------------------------------------------------------
    def direct_and_paraphrase(self, count):
        access = self.access
        cands = [f + (y,) for f in self.forward_facts() for y in self.years]

        def accept(cand, rng):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            return cand if res.supported else None
        picks = self.pick("direct", cands, accept, count)
        direct, paraphrase = [], []
        prng_d, prng_p = self.rng("direct", "phrase"), self.rng("paraphrase", "phrase")
        for subject, predicate, year in picks:
            res = access.resolve(subject, predicate, year)
            values = {"d": access.display(subject)}
            ans = self.answer(res.value, SUPPORTED, 1, res.claims)
            text, choice = self.phrase(FORMS[predicate], values, year, prng_d, 0)
            direct.append(self.item("direct", text, year, ans))
            text, _ = self.phrase(FORMS[predicate], values, year, prng_p, 1,
                                  avoid=choice)
            paraphrase.append(self.item("paraphrase", text, year, dict(ans)))
        return direct, paraphrase

    def reverse(self, count):
        access = self.access
        cands = []
        for predicate in sorted(REVERSE):
            _, otype, _ = REVERSE[predicate]
            objects = self.offices if otype is None else self.by_type.get(otype, ())
            for obj in objects:
                for year in self.years:
                    cands.append((predicate, obj, year))
        prng = self.rng("reverse", "phrase")

        def accept(cand, rng):
            predicate, obj, year = cand
            forms, otype, stype = REVERSE[predicate]
            found = access.reverse(predicate, obj, year, self.by_type.get(stype, ()))
            if len(found) != 1:
                return None
            subject, res = found[0]
            label = obj if otype is None else access.display(obj)
            text, _ = self.phrase(forms, {"o": label}, year, prng)
            return self.item("reverse", text, year,
                             self.answer(subject, SUPPORTED, 1, res.claims))
        return self.pick("reverse", cands, accept, count)

    def chains(self, start, year, hops, last_status=SUPPORTED):
        """Relation chains of ``hops`` hops from ``start`` at ``year``."""
        access = self.access
        out = []

        def walk(entity, preds, ents, claims):
            etype = self.etype(entity)
            if len(preds) == hops - 1:
                for predicate in FORWARD[etype]:
                    res = access.resolve(entity, predicate, year)
                    if res.status != last_status:
                        continue
                    if res.supported and res.value in ents:
                        continue
                    out.append((preds + [predicate], ents,
                                claims + res.claims, res.value))
                return
            for predicate in CHAIN[etype]:
                res = access.resolve(entity, predicate, year)
                if (res.supported and access.is_entity(res.value)
                        and res.value not in ents):
                    walk(res.value, preds + [predicate], ents + [res.value],
                         claims + res.claims)
        walk(start, [], [start], [])
        return out

    def chain_text(self, start, preds, year, prng, label=None):
        desc = self.access.display(start, label)
        for predicate in preds[:-1]:
            desc = NOUN[predicate].format(d=desc)
        return self.phrase(FORMS[preds[-1]], {"d": desc}, year, prng)[0]

    def multihop(self, count):
        cands = [(c, y) for c in self.by_type.get("character", ()) for y in self.years]
        prng = self.rng("multihop", "phrase")

        def accept(cand, rng):
            start, year = cand
            options = [ch for ch in self.chains(start, year, 2)
                       if ch[0][0] in ("lives_in", "member_of", "born_in")]
            if not options:
                return None
            preds, _, claims, value = rng.choice(options)
            return self.item("multihop", self.chain_text(start, preds, year, prng),
                             year, self.answer(value, SUPPORTED, 2, claims))
        return self.pick("multihop", cands, accept, count)

    def _mutable_cands(self):
        return [f + (y,) for f in self.forward_facts() if f[1] in MUTABLE
                for y in self.years]

    def correction(self, count):
        access = self.access
        prng = self.rng("correction", "phrase")

        def accept(cand, rng):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            if not res.supported:
                return None
            older = [c for c in access.by_sp.get((subject, predicate), ())
                     if c["object"] != res.value
                     and access.establishing_groups(c["claim_id"], year)]
            if not older:
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("correction", text, year,
                             self.answer(res.value, "superseded", 1, res.claims))
        return self.pick("correction", self._mutable_cands(), accept, count)

    def temporal(self, count):
        access = self.access
        prng = self.rng("temporal", "phrase")

        def accept(cand, rng):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            final = access.resolve(subject, predicate, self.final)
            if not res.supported or not final.supported or final.value == res.value:
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("temporal", text, year,
                             self.answer(res.value, "historical", 1, res.claims))
        return self.pick("temporal", self._mutable_cands(), accept, count)

    def unanswerable(self, count):
        access = self.access
        cands = [f + (y,) for f in self.forward_facts() for y in self.years]
        prng = self.rng("unanswerable", "phrase")

        def accept(cand, rng):
            subject, predicate, year = cand
            if access.resolve(subject, predicate, year).status != UNKNOWN:
                return None
            # An entity nobody had written about yet is not a fair question.
            if not any(access.resolve(subject, p, year).supported
                       for p in FORWARD[self.etype(subject)]):
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("unanswerable", text, year,
                             self.answer(None, UNKNOWN, 1, []))
        return self.pick("unanswerable", cands, accept, count)

    def alias(self, count):
        access = self.access
        cands = []
        for subject, predicate in self.forward_facts():
            for alias_claim in access.by_sp.get((subject, "alias"), ()):
                for year in self.years:
                    cands.append((subject, alias_claim["claim_id"], predicate, year))
        prng = self.rng("alias", "phrase")

        def accept(cand, rng):
            subject, alias_id, predicate, year = cand
            if not access.establishing_groups(alias_id, year):
                return None
            res = access.resolve(subject, predicate, year)
            if not res.supported:
                return None
            label = access.claims[alias_id]["object"]
            text, _ = self.phrase(FORMS[predicate],
                                  {"d": access.display(subject, label)}, year, prng)
            return self.item("alias", text, year,
                             self.answer(res.value, SUPPORTED, 2,
                                         [alias_id] + res.claims))
        return self.pick("alias", cands, accept, count)

    def disambiguation(self, count):
        access = self.access
        characters = self.by_type.get("character", ())
        sharing = {}
        for cid in characters:
            for word in access.entities[cid]["name"].split():
                sharing.setdefault(word, []).append(cid)
        shared = {w: ids for w, ids in sharing.items() if len(ids) > 1}
        named = sorted({cid for ids in shared.values() for cid in ids})
        prng = self.rng("disambiguation", "phrase")
        avail_cands = [(c, p, y) for c in named for p in DISAMBIGUATION_PREDICATES
                       for y in self.years]
        unavail_cands = [(w, p, y) for w in sorted(shared)
                         for p in DISAMBIGUATION_PREDICATES for y in self.years]

        def accept_available(cand, rng):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            if not res.supported:
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("disambiguation", text, year,
                             self.answer(res.value, SUPPORTED, 1, res.claims))

        def accept_ambiguous(cand, rng):
            word, predicate, year = cand
            values = set()
            for cid in shared[word]:
                res = access.resolve(cid, predicate, year)
                if res.supported:
                    values.add(res.value)
            if len(values) < 2:
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": word}, year, prng)
            return self.item("disambiguation", text, year,
                             self.answer(None, UNKNOWN, 1, []))
        n_unavailable = count // 2 if shared else 0
        unavailable = self.pick("disambiguation-ambiguous", unavail_cands,
                                accept_ambiguous, n_unavailable)
        available = self.pick("disambiguation", avail_cands or
                              [(c, p, y) for c in characters
                               for p in DISAMBIGUATION_PREDICATES for y in self.years],
                              accept_available, count - len(unavailable))
        out = []
        while available or unavailable:
            if available:
                out.append(available.pop(0))
            if unavailable:
                out.append(unavailable.pop(0))
        return out

    def indirect(self, count):
        access = self.access
        cands = []
        for title in self.offices:
            for year in self.years:
                cands.append(("holds_office", title, year))
        for planet in self.by_type.get("planet", ()):
            for year in self.years:
                cands.append(("discovered", planet, year))
                cands.append(("located_on", planet, year))
        descs = {"holds_office": lambda o: "the " + o,
                 "discovered": lambda o: "the expedition that discovered %s"
                 % access.display(o),
                 "located_on": lambda o: "the settlement on %s" % access.display(o)}
        prng = self.rng("indirect", "phrase")

        def accept(cand, rng):
            predicate, obj, year = cand
            _, _, stype = REVERSE[predicate]
            found = access.reverse(predicate, obj, year, self.by_type.get(stype, ()))
            if len(found) != 1:
                return None
            subject, first = found[0]
            options = []
            for follow in FORWARD[stype]:
                if follow == predicate:
                    continue
                res = access.resolve(subject, follow, year)
                if res.supported:
                    options.append((follow, res))
            if not options:
                return None
            follow, res = rng.choice(options)
            text, _ = self.phrase(FORMS[follow], {"d": descs[predicate](obj)},
                                  year, prng)
            return self.item("indirect", text, year,
                             self.answer(res.value, SUPPORTED, 2,
                                         first.claims + res.claims))
        return self.pick("indirect", cands, accept, count)

    def composition(self, count):
        access = self.access
        starts = [e["id"] for e in access.entity_list]
        rng = self.rng("composition")
        prng = self.rng("composition", "phrase")
        span = self.max_hops - 1
        plan = []
        for i in range(count):
            if i < span:
                plan.append((2 + i, False))
            else:
                k = i - span
                plan.append((2 + (k // 2) % span, k % 2 == 0))
        later = [y for y in self.years if y >= self.years[len(self.years) // 2]]
        out, seen = [], set()
        for hops, near_miss in plan:
            cands = [(s, y) for s in starts for y in later]
            rng.shuffle(cands)
            made = None
            for strict in (True, False):
                for start, year in cands:
                    if near_miss:
                        options = self.chains(start, year, hops, UNKNOWN)
                    else:
                        options = self.chains(start, year, hops)
                    options = [ch for ch in options
                               if len(access.documents(ch[2], year)) >= 2
                               and (not strict
                                    or (start, tuple(ch[0]), year) not in seen)]
                    if not options:
                        continue
                    preds, _, claims, value = rng.choice(options)
                    seen.add((start, tuple(preds), year))
                    text = self.chain_text(start, preds, year, prng)
                    if near_miss:
                        ans = self.answer(None, "unsupported_inference", hops, claims)
                    else:
                        ans = self.answer(value, SUPPORTED, hops, claims)
                    made = self.item("composition", text, year, ans)
                    break
                if made:
                    break
            if made:
                out.append(made)
        return out

    def coreference(self, count):
        access = self.access
        cands = [f + (y,) for f in self.forward_facts() for y in self.years]
        prng = self.rng("coreference", "phrase")
        pronouns = (" he ", " she ", " his ", " her ", " it ", " its ")

        def corefers(claim_id, year):
            for _, items in access.establishing_groups(claim_id, year):
                if len(items) > 1:
                    return True
                if any(p in " %s " % i["text"].lower().replace(".", " ")
                       for i in items for p in pronouns):
                    return True
            return False

        def build(cand, need):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            if not res.supported or (need and not corefers(res.claims[0], year)):
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("coreference", text, year,
                             self.answer(res.value, SUPPORTED, 1, res.claims))
        out = self.pick("coreference", cands, lambda c, r: build(c, True), count)
        if len(out) < count:
            texts = {o["question"] for o in out}
            more = self.pick("coreference-fallback", cands,
                             lambda c, r: build(c, False), count)
            out += [m for m in more if m["question"] not in texts][:count - len(out)]
        return out

    def contradiction(self, count):
        access = self.access
        conflicted = sorted({(c["subject"], c["predicate"])
                             for c in access.claim_list if not c["truth"]
                             and c["predicate"] in FORWARD.get(
                                 self.etype(c["subject"]), ())})
        prng = self.rng("contradiction", "phrase")

        def accept(cand, rng):
            subject, predicate, year = cand
            res = access.resolve(subject, predicate, year)
            if res.status == CONTRADICTORY:
                ans = self.answer(None, CONTRADICTORY, 1, res.claims)
            elif res.supported:
                rivals = [c for c in access.by_sp[(subject, predicate)]
                          if c["object"] != res.value
                          and (access.weak(c["claim_id"], year)
                               or access.denied(c["claim_id"], year))]
                if not rivals:
                    return None
                ans = self.answer(res.value, SUPPORTED, 1, res.claims)
            else:
                return None
            text, _ = self.phrase(FORMS[predicate], {"d": access.display(subject)},
                                  year, prng)
            return self.item("contradiction", text, year, ans)
        cands = [f + (y,) for f in conflicted for y in self.years]
        hard = self.pick("contradiction", cands,
                         lambda c, r: accept(c, r) if access.resolve(*c).status
                         == CONTRADICTORY else None, (count + 1) // 2)
        soft = self.pick("contradiction-resolved", cands,
                         lambda c, r: accept(c, r) if access.resolve(*c).supported
                         else None, count - len(hard))
        out = hard + soft
        if len(out) < count:
            more = self.pick("contradiction-fallback",
                             [f + (y,) for f in self.forward_facts() if f[1] == "born_in"
                              for y in self.years],
                             lambda c, r: self._plain("contradiction", c, prng),
                             count - len(out))
            out += more
        return out

    def _plain(self, category, cand, prng):
        subject, predicate, year = cand
        res = self.access.resolve(subject, predicate, year)
        if not res.supported:
            return None
        text, _ = self.phrase(FORMS[predicate], {"d": self.access.display(subject)},
                              year, prng)
        return self.item(category, text, year,
                         self.answer(res.value, SUPPORTED, 1, res.claims))

    def false_premise(self, count):
        access = self.access
        targets = {"lives_in": "settlement", "led_by": "character",
                   "member_of": "faction"}
        cands = []
        for predicate in sorted(PREMISE):
            stype = "faction" if predicate == "led_by" else "character"
            for subject in self.by_type.get(stype, ()):
                for wrong in self.by_type.get(targets[predicate], ()):
                    for year in self.years:
                        cands.append((subject, predicate, wrong, year))
        prng = self.rng("false_premise", "phrase")

        def accept(cand, rng):
            subject, predicate, wrong, year = cand
            res = access.resolve(subject, predicate, year)
            if not res.supported or res.value == wrong:
                return None
            # The premise must name something the reader has heard of.
            if not any(access.resolve(wrong, p, year).supported
                       for p in FORWARD[self.etype(wrong)]):
                return None
            text, _ = self.phrase(PREMISE[predicate],
                                  {"x": access.display(subject),
                                   "v": access.display(wrong)}, year, prng)
            return self.item("false_premise", text, year,
                             self.answer(None, "incorrect_premise", 2, res.claims))
        return self.pick("false_premise", cands, accept, count,
                         fact=lambda c: c[:2])

    # -- assembly ----------------------------------------------------------
    def build(self, count):
        direct, paraphrase = self.direct_and_paraphrase(count)
        made = {"direct": direct, "paraphrase": paraphrase,
                "reverse": self.reverse(count), "multihop": self.multihop(count),
                "correction": self.correction(count),
                "unanswerable": self.unanswerable(count), "alias": self.alias(count),
                "disambiguation": self.disambiguation(count),
                "indirect": self.indirect(count),
                "composition": self.composition(count),
                "temporal": self.temporal(count),
                "coreference": self.coreference(count),
                "contradiction": self.contradiction(count),
                "false_premise": self.false_premise(count)}
        return [item for category in CATEGORIES for item in made[category]]


def build_v4(world, annotations, document_years, per_category=5,
             style="natural", max_hops=4):
    """Return ``(questions, answers, manifest)`` for benchmark version 4."""
    if not MIN_PER_CATEGORY <= per_category <= MAX_PER_CATEGORY:
        raise BenchmarkV4Error("per-category must be between %d and %d"
                               % (MIN_PER_CATEGORY, MAX_PER_CATEGORY))
    if style not in STYLES:
        raise BenchmarkV4Error("--question-style must be v3 or natural")
    if not MIN_HOPS <= max_hops <= MAX_HOPS:
        raise BenchmarkV4Error("--max-hops must be between 2 and 5")
    access = Access(annotations["entities"], annotations["claims"],
                    annotations["evidence"], document_years)
    config = annotations.get("config") or {}
    items = _Builder(world, access, config, style, max_hops).build(per_category)
    questions, answers = [], []
    for n, item in enumerate(items, 1):
        qid = "q%03d" % n
        questions.append({"id": qid, "category": item["category"],
                          "question": item["question"], "as_of": item["as_of"]})
        answers.append({"id": qid, "category": item["category"],
                        "expected": item["expected"], "accepted": item["accepted"],
                        "available": item["available"],
                        "epistemic": item["epistemic"], "hops": item["hops"],
                        "proof": item["proof"]})
    unique = {}
    for category in CATEGORIES:
        texts = {q["question"] for q in questions if q["category"] == category}
        unique[category] = len(texts)
    counts = {c: sum(1 for q in questions if q["category"] == c) for c in CATEGORIES}
    manifest = {
        "benchmark_version": 4, "track": "V4-narrative",
        "answer_contract": CONTRACT_VERSION, "question_style": style,
        "max_hops": max_hops, "requested_per_category": per_category,
        "requested_total": len(CATEGORIES) * per_category,
        "actual_total": len(questions), "unique_total": sum(unique.values()),
        "per_category": counts, "unique_per_category": unique,
        "categories": list(CATEGORIES),
        "renderer_version": config.get("renderer_version"),
        "annotations_config": config,
        "corpus_documents": len(document_years),
    }
    return questions, answers, manifest


def generate_v4(world, annotations_dir, corpus_dir, per_category=5,
                style="natural", max_hops=4):
    annotations = load_annotations(annotations_dir)
    try:
        years = read_document_years(corpus_dir)
    except (ContractError, OSError) as exc:
        raise BenchmarkV4Error(str(exc))
    return build_v4(world, annotations, years, per_category, style, max_hops)


def digest(data):
    return hashlib.sha256(data).hexdigest()
