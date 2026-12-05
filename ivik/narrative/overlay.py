"""Deterministic narrative overlay over a canonical world.

The overlay reads ``world.json`` (never modifying it) and derives, from the
world's seed alone, everything the V4-narrative track adds on top of the V3
world: aliases, institutions, expeditions, offices, births, trade and
diplomatic relations, characters with similar names (ambiguity) and
incorrect source claims (conflicts).  The result is the canonical claim set
(``claims.json``) and entity table (``entities.json``).
"""

import random

from ivik.world import state_at

# Base entity collections, in output order, with their V4 entity type.
BASE_TYPES = (("systems", "system"), ("planets", "planet"),
              ("settlements", "settlement"), ("characters", "character"),
              ("factions", "faction"))

# Predicates whose value changes over time (latest effective_from wins).
MUTABLE = ("lives_in", "controlled_by", "led_by")

OVERLAY_PREDICATES = ("alias", "born_in", "member_of_institution", "holds_office",
                      "expedition_member", "discovered", "trades_with",
                      "diplomatic_relation")

# Object kind per predicate: 'entity' (an entity id) or 'literal'.
OBJECT_KIND = {
    "star": "literal", "in_system": "entity", "climate": "literal",
    "located_on": "entity", "settlement_kind": "literal",
    "controlled_by": "entity", "occupation": "literal", "member_of": "entity",
    "lives_in": "entity", "led_by": "entity", "alias": "literal",
    "born_in": "entity", "member_of_institution": "entity",
    "holds_office": "literal", "expedition_member": "entity",
    "discovered": "entity", "trades_with": "entity",
    "diplomatic_relation": "entity", "located_in": "entity",
    "sponsored_by": "entity",
}

OFFICES = ["Keeper of Charts", "Chief Registrar", "First Surveyor",
           "Harbour Warden", "Senior Magistrate", "Master of Coin",
           "Chief Envoy", "Archive Steward", "Signal Master", "Dock Provost",
           "Grain Commissioner", "Lamp Warden"]
INSTITUTION_KINDS = ["Academy", "Archive", "Observatory", "Institute",
                     "Conservatory", "Lyceum"]
OCCUPATIONS = ["pilot", "engineer", "diplomat", "merchant", "scholar",
               "soldier", "physician", "smuggler", "archivist", "navigator"]

_ONSETS = ["c", "j", "w", "y", "ch", "ph", "sk", "sl", "sn", "pl", "gl",
           "fl", "cl", "bl", "qu", "m", "l", "r", "t", "n"]
_VOWELS = ["a", "e", "i", "o", "u", "ai", "oa", "ee", "io"]
_CODAS = ["", "", "n", "r", "l", "sk", "nd", "m", "rk"]
_RESERVED = {"system", "the", "year", "concord", "syndicate", "compact",
             "league", "directorate", "covenant", "assembly", "union",
             "collective", "dominion", "expedition", "academy", "archive",
             "observatory", "institute", "conservatory", "lyceum"}

AMBIGUITY_COUNTS = {0: lambda size: 0, 1: lambda size: max(1, size // 3),
                    2: lambda size: max(2, (2 * size) // 3)}
CONTRADICTION_COUNTS = {0: 0, 1: 1, 2: 2}
DISPUTE_COUNTS = {0: 0, 1: 2, 2: 4}


class _FreshNamer:
    """Fresh name words that never overlap (as substrings) any world word."""

    def __init__(self, rng, taken):
        self.rng = rng
        self.used = sorted({w.lower() for w in taken})

    def word(self):
        while True:
            parts = [self.rng.choice(_ONSETS) + self.rng.choice(_VOWELS)
                     for _ in range(self.rng.choice((2, 2, 3)))]
            low = "".join(parts) + self.rng.choice(_CODAS)
            if len(low) < 4 or low in _RESERVED:
                continue
            if any(low in other or other in low for other in self.used):
                continue
            self.used.append(low)
            return low.capitalize()


class Overlay:
    """Canonical V4 entities and claims derived from one world."""

    def __init__(self, world, ambiguity=1, conflicts=1):
        self.world = world
        self.seed = world.get("seed", 0)
        self.entities = []
        self.by_id = {}
        self.claims = []
        self.claim_by_id = {}
        self.notes = {}           # claim_id -> role marker
        self.pronouns = {}        # character id -> (subject, possessive)
        self.event_claims = {}    # event id -> {"new", "old", "planet_new", "planet_old"}
        self.max_year = max([e["year"] for e in world["events"]] or [0])
        self.base_ids = set()
        self._build(ambiguity, conflicts)
        self._by_subject = {}
        for claim in self.claims:
            self._by_subject.setdefault(claim["subject"], []).append(claim)

    # -- construction -------------------------------------------------
    def _entity(self, entity_id, etype, name, base=False):
        entity = {"id": entity_id, "type": etype, "name": name, "aliases": []}
        self.entities.append(entity)
        self.by_id[entity_id] = entity
        if base:
            self.base_ids.add(entity_id)
        return entity

    def _claim(self, subject, predicate, obj, valid_from, valid_to=None,
               truth=True, note=None):
        claim = {"claim_id": "clm-%04d" % (len(self.claims) + 1),
                 "subject": subject, "predicate": predicate, "object": obj,
                 "valid_from": valid_from, "valid_to": valid_to,
                 "truth": truth, "documented": False}
        self.claims.append(claim)
        self.claim_by_id[claim["claim_id"]] = claim
        if note:
            self.notes[claim["claim_id"]] = note
        return claim

    def _timeline(self, subject, predicate, initial, changes):
        """Claims for a mutable relation; returns {year: (old, new)} claims."""
        current = self._claim(subject, predicate, initial, 0)
        out = {}
        for year, value in changes:
            current["valid_to"] = year
            new = self._claim(subject, predicate, value, year)
            out[year] = (current, new)
            current = new
        return out

    def _build(self, ambiguity, conflicts):
        world = self.world
        rng = random.Random("ivik-narrative-overlay:%s" % self.seed)
        taken = set()
        for key, etype in BASE_TYPES:
            for record in world[key]:
                self._entity(record["id"], etype, record["name"], base=True)
                taken.update(record["name"].split())
        namer = _FreshNamer(rng, taken)
        initial = state_at(world, 0)
        init_ids = {}
        for key, _ in BASE_TYPES:
            for record in initial[key]:
                init_ids[record["id"]] = record
        size = world.get("size", len(world["systems"]))
        characters = [c["id"] for c in world["characters"]]
        settlements = [s["id"] for s in world["settlements"]]
        planets = [p["id"] for p in world["planets"]]
        factions = [f["id"] for f in world["factions"]]
        events = world["events"]

        # Base relations, in world order.
        for system in world["systems"]:
            self._claim(system["id"], "star", system["star"], 0)
        planet_changes = {p: [] for p in planets}
        settle_changes = {s: [] for s in settlements}
        live_changes = {c: [] for c in characters}
        lead_changes = {f: [] for f in factions}
        planet_of = {s["id"]: s["planet"] for s in world["settlements"]}
        for event in events:
            if event["type"] == "control_change":
                settle_changes[event["settlement"]].append(
                    (event["year"], event["to_faction"], event["id"]))
                planet_changes[planet_of[event["settlement"]]].append(
                    (event["year"], event["to_faction"], event["id"]))
            elif event["type"] == "relocation":
                live_changes[event["character"]].append(
                    (event["year"], event["to_settlement"], event["id"]))
            else:
                lead_changes[event["faction"]].append(
                    (event["year"], event["new_leader"], event["id"]))

        def timeline(subject, predicate, initial_value, changes, slot):
            made = self._timeline(subject, predicate, initial_value,
                                  [(y, v) for y, v, _ in changes])
            for year, _value, event_id in changes:
                old, new = made[year]
                entry = self.event_claims.setdefault(event_id, {})
                entry[slot + "new"] = new["claim_id"]
                entry[slot + "old"] = old["claim_id"]

        for planet in world["planets"]:
            self._claim(planet["id"], "in_system", planet["system"], 0)
            self._claim(planet["id"], "climate", planet["climate"], 0)
            timeline(planet["id"], "controlled_by",
                     init_ids[planet["id"]]["controlled_by"],
                     planet_changes[planet["id"]], "planet_")
        for settlement in world["settlements"]:
            self._claim(settlement["id"], "located_on", settlement["planet"], 0)
            self._claim(settlement["id"], "settlement_kind", settlement["kind"], 0)
            timeline(settlement["id"], "controlled_by",
                     init_ids[settlement["id"]]["controlled_by"],
                     settle_changes[settlement["id"]], "")
        for character in world["characters"]:
            self._claim(character["id"], "occupation", character["occupation"], 0)
            self._claim(character["id"], "member_of", character["faction"], 0)
            timeline(character["id"], "lives_in",
                     init_ids[character["id"]]["residence"],
                     live_changes[character["id"]], "")
        for faction in world["factions"]:
            timeline(faction["id"], "led_by", init_ids[faction["id"]]["leader"],
                     lead_changes[faction["id"]], "")

        y_max = self.max_year
        for cid in characters:
            self.pronouns[cid] = rng.choice((("he", "his"), ("she", "her")))

        # Aliases.
        alias_targets = ([c for i, c in enumerate(characters) if i % 2 == 0]
                         + [s for i, s in enumerate(settlements) if i % 3 == 1]
                         + factions)
        for entity_id in alias_targets:
            alias = namer.word()
            self.by_id[entity_id]["aliases"].append(alias)
            self._claim(entity_id, "alias", alias, 0)

        # Institutions and expeditions.
        n_ins = max(2, (size + 1) // 2)
        institutions = []
        for i in range(n_ins):
            iid = "ins-%03d" % (i + 1)
            kind = INSTITUTION_KINDS[i % len(INSTITUTION_KINDS)]
            self._entity(iid, "institution", "%s %s" % (namer.word(), kind))
            institutions.append(iid)
            self._claim(iid, "located_in", rng.choice(settlements), 0)
        n_exp = max(2, size // 2)
        found = rng.sample(planets, min(n_exp, len(planets)))
        for i in range(n_exp):
            eid = "exp-%03d" % (i + 1)
            self._entity(eid, "expedition", "%s Expedition" % namer.word())
            year = rng.randint(1, max(1, y_max))
            self._claim(eid, "sponsored_by", institutions[i % n_ins], year)
            members = rng.sample(characters, min(len(characters), rng.randint(2, 4)))
            for j, cid in enumerate(members):
                note = "hedged" if i == 0 and j == 0 else None
                self._claim(cid, "expedition_member", eid, year, note=note)
            self._claim(eid, "discovered", found[i % len(found)], year)

        # Offices (literal titles, each held by one character).
        n_off = min(len(OFFICES), max(2, size))
        for title, cid in zip(OFFICES[:n_off], rng.sample(characters, n_off)):
            self._claim(cid, "holds_office", title, rng.randint(0, y_max))

        # Institution memberships; the last is true but never documented.
        members = [c for i, c in enumerate(characters) if i % 2 == 1]
        self.memberships = {}
        for k, cid in enumerate(members):
            iid = rng.choice(institutions)
            self.memberships[cid] = iid
            note = "undocumented" if k == len(members) - 1 else None
            self._claim(cid, "member_of_institution", iid, rng.randint(0, y_max),
                        note=note)

        # Births.
        self.birth = {}
        for cid in characters:
            self.birth[cid] = self._claim(cid, "born_in", rng.choice(settlements), 0)

        # Trade and diplomacy.
        pairs = set()
        wanted = min(max(1, size), len(settlements) * (len(settlements) - 1) // 2)
        while len(pairs) < wanted:
            a, b = sorted(rng.sample(settlements, 2))
            pairs.add((a, b))
        for a, b in sorted(pairs):
            self._claim(a, "trades_with", b, rng.randint(0, y_max))
        fpairs = [(a, b) for i, a in enumerate(factions) for b in factions[i + 1:]]
        if len(fpairs) > len(factions):
            fpairs = sorted(rng.sample(fpairs, len(factions)))
        for a, b in fpairs:
            self._claim(a, "diplomatic_relation", b, rng.randint(0, y_max))

        # Ambiguity: extra characters sharing a name word with a character.
        self.similar = []
        for k in range(AMBIGUITY_COUNTS[ambiguity](size)):
            base = self.by_id[characters[(3 * k + 1) % len(characters)]]
            first, last = base["name"].split()[0], base["name"].split()[-1]
            fresh = namer.word()
            name = "%s %s" % (first, fresh) if k % 2 == 0 else "%s %s" % (fresh, last)
            cid = "nch-%03d" % (k + 1)
            self._entity(cid, "character", name)
            self.similar.append(cid)
            self.pronouns[cid] = rng.choice((("he", "his"), ("she", "her")))
            self._claim(cid, "occupation", rng.choice(OCCUPATIONS), 0)
            self._claim(cid, "member_of", rng.choice(factions), 0)
            self._claim(cid, "lives_in", rng.choice(settlements), 0)
            self.birth[cid] = self._claim(cid, "born_in", rng.choice(settlements), 0)

        # Conflicting (incorrect) source claims about births.
        chosen = rng.sample(characters[:-1], min(len(characters) - 1,
                            CONTRADICTION_COUNTS[conflicts] + DISPUTE_COUNTS[conflicts]))
        for k, cid in enumerate(chosen):
            true_place = self.birth[cid]["object"]
            wrong = rng.choice([s for s in settlements if s != true_place])
            note = "contradiction" if k < CONTRADICTION_COUNTS[conflicts] else "disputed"
            self._claim(cid, "born_in", wrong, 0, truth=False, note=note)

        # Denied (incorrect) institution memberships.
        for cid in rng.sample(characters, max(1, size // 5)):
            options = [i for i in institutions if self.memberships.get(cid) != i]
            self._claim(cid, "member_of_institution", rng.choice(options),
                        rng.randint(0, y_max), truth=False, note="denied")

    # -- queries --------------------------------------------------------
    def name(self, entity_id):
        return self.by_id[entity_id]["name"]

    def is_entity_object(self, claim):
        return OBJECT_KIND[claim["predicate"]] == "entity"

    def claims_of(self, subject, predicate=None, truth=True):
        return [c for c in self._by_subject.get(subject, ())
                if (predicate is None or c["predicate"] == predicate)
                and c["truth"] == truth]

    def valid_at(self, claim, year):
        return claim["valid_from"] <= year and (
            claim["valid_to"] is None or year < claim["valid_to"])

    def office_of(self, cid, year):
        for claim in self.claims_of(cid, "holds_office"):
            if claim["valid_from"] <= year:
                return claim
        return None


def build_overlay(world, ambiguity=1, conflicts=1):
    return Overlay(world, ambiguity, conflicts)
