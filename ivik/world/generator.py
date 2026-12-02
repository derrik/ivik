"""Deterministic seeded generator for the IVIK fictional universe.

The world is canonical structured ground truth.  Entity records hold the
*final* state of the world (after every mutation event has been applied);
each event records the previous and new value of what it changed, so the
state at any year can be reconstructed with :func:`state_at`.
"""

import copy
import json
import random

MIN_SIZE, MAX_SIZE = 2, 100
MIN_MUTATIONS, MAX_MUTATIONS = 1, 50

EVENT_TYPES = ("leader_change", "relocation", "control_change")

# Reference keys per event type: key -> entity collection the id points to.
EVENT_REFS = {
    "leader_change": {"faction": "factions", "old_leader": "characters",
                      "new_leader": "characters"},
    "relocation": {"character": "characters", "from_settlement": "settlements",
                   "to_settlement": "settlements"},
    "control_change": {"settlement": "settlements", "from_faction": "factions",
                       "to_faction": "factions"},
}

_ONSETS = ["b", "d", "f", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t",
           "v", "z", "th", "sh", "dr", "kr", "tr", "br", "gr", "st", "vr"]
_VOWELS = ["a", "e", "i", "o", "u", "ae", "ia", "ou", "ei"]
_CODAS = ["", "", "", "n", "r", "l", "s", "th", "x", "m"]

_STARS = ["red dwarf", "yellow dwarf", "blue giant", "white dwarf",
          "orange dwarf", "red giant", "binary pair", "neutron star"]
_CLIMATES = ["arid", "frozen", "oceanic", "temperate", "volcanic",
             "jungle", "tundra", "desert"]
_SETTLEMENT_KINDS = ["city", "outpost", "colony", "port", "citadel",
                     "village", "station", "mining town"]
_OCCUPATIONS = ["pilot", "engineer", "diplomat", "merchant", "scholar",
                "soldier", "physician", "smuggler", "archivist", "navigator"]
_FACTION_NOUNS = ["Concord", "Syndicate", "Compact", "League", "Directorate",
                  "Covenant", "Assembly", "Union", "Collective", "Dominion"]
_RESERVED = {w.lower() for w in _FACTION_NOUNS} | {"system", "the", "year"}


class WorldError(ValueError):
    """Raised for invalid generation parameters."""


class _Namer:
    """Produces globally unique words; no word is a substring of another."""

    def __init__(self, rng):
        self.rng = rng
        self.used = []

    def _candidate(self):
        parts = []
        for _ in range(self.rng.choice((2, 2, 3))):
            parts.append(self.rng.choice(_ONSETS) + self.rng.choice(_VOWELS))
        word = "".join(parts) + self.rng.choice(_CODAS)
        return word.capitalize()

    def word(self):
        while True:
            word = self._candidate()
            low = word.lower()
            if low in _RESERVED or len(low) < 4:
                continue
            if any(low in other or other in low for other in self.used):
                continue
            self.used.append(low)
            return word


def _id(prefix, index):
    return "%s-%03d" % (prefix, index + 1)


def generate_world(seed, size=5, mutations=4):
    """Generate a world dictionary deterministically from the arguments."""
    if not isinstance(seed, int):
        raise WorldError("seed must be an integer")
    if not MIN_SIZE <= size <= MAX_SIZE:
        raise WorldError("size must be between %d and %d" % (MIN_SIZE, MAX_SIZE))
    if not MIN_MUTATIONS <= mutations <= MAX_MUTATIONS:
        raise WorldError("mutations must be between %d and %d"
                         % (MIN_MUTATIONS, MAX_MUTATIONS))

    rng = random.Random(seed)
    namer = _Namer(rng)

    systems = []
    for i in range(size):
        systems.append({"id": _id("sys", i), "name": namer.word(),
                        "star": rng.choice(_STARS)})

    planets = []
    for i in range(2 * size):
        # Every system gets two planets.
        planets.append({"id": _id("pla", i), "name": namer.word(),
                        "system": systems[i // 2]["id"],
                        "climate": rng.choice(_CLIMATES)})

    n_factions = max(2, size // 2)
    factions = []
    for i in range(n_factions):
        factions.append({"id": _id("fac", i),
                         "name": "%s %s" % (namer.word(), rng.choice(_FACTION_NOUNS)),
                         "leader": None, "members": []})

    settlements = []
    for i in range(2 * size):
        settlements.append({"id": _id("set", i), "name": namer.word(),
                            "planet": planets[i]["id"],
                            "kind": rng.choice(_SETTLEMENT_KINDS),
                            "controlled_by": factions[i % n_factions]["id"]})
    for planet, settlement in zip(planets, settlements):
        planet["controlled_by"] = settlement["controlled_by"]

    characters = []
    for i in range(4 * size):
        characters.append({"id": _id("chr", i),
                           "name": "%s %s" % (namer.word(), namer.word()),
                           "faction": factions[i % n_factions]["id"],
                           "residence": rng.choice(settlements)["id"],
                           "occupation": rng.choice(_OCCUPATIONS)})

    for faction in factions:
        faction["members"] = [c["id"] for c in characters
                              if c["faction"] == faction["id"]]
        faction["leader"] = rng.choice(faction["members"])

    # Mutation events, applied in order to the (initial) entity records.
    planets_by_id = {p["id"]: p for p in planets}
    events = []
    year = 0
    for i in range(mutations):
        year += rng.randint(1, 5)
        kind = EVENT_TYPES[rng.randrange(len(EVENT_TYPES))]
        # An event's name is its own id: events are identified, not named,
        # and every non-structural event field stays a resolvable reference.
        event = {"id": _id("evt", i), "name": _id("evt", i), "year": year,
                 "type": kind}
        if kind == "leader_change":
            faction = rng.choice(factions)
            old = faction["leader"]
            new = rng.choice([m for m in faction["members"] if m != old])
            faction["leader"] = new
            event.update(faction=faction["id"], old_leader=old, new_leader=new)
        elif kind == "relocation":
            char = rng.choice(characters)
            old = char["residence"]
            new = rng.choice([s["id"] for s in settlements if s["id"] != old])
            char["residence"] = new
            event.update(character=char["id"], from_settlement=old,
                         to_settlement=new)
        else:
            settlement = rng.choice(settlements)
            old = settlement["controlled_by"]
            new = rng.choice([f["id"] for f in factions if f["id"] != old])
            settlement["controlled_by"] = new
            planets_by_id[settlement["planet"]]["controlled_by"] = new
            event.update(settlement=settlement["id"], from_faction=old,
                         to_faction=new)
        events.append(event)

    return {
        "seed": seed,
        "size": size,
        "mutations": mutations,
        "systems": systems,
        "planets": planets,
        "settlements": settlements,
        "characters": characters,
        "factions": factions,
        "events": events,
    }


def dump_world(world):
    """Canonical serialisation (identical bytes for identical worlds)."""
    return (json.dumps(world, indent=2, sort_keys=True, ensure_ascii=True)
            + "\n").encode("utf-8")


def state_at(world, year):
    """Return a copy of the world with entity state as of ``year``.

    Events with ``year`` greater than the given year are undone.  Year 0 gives
    the initial state before any mutation.
    """
    state = copy.deepcopy(world)
    factions = {f["id"]: f for f in state["factions"]}
    settlements = {s["id"]: s for s in state["settlements"]}
    planets = {p["id"]: p for p in state["planets"]}
    characters = {c["id"]: c for c in state["characters"]}
    for event in reversed(state["events"]):
        if event["year"] <= year:
            break
        if event["type"] == "leader_change":
            factions[event["faction"]]["leader"] = event["old_leader"]
        elif event["type"] == "relocation":
            characters[event["character"]]["residence"] = event["from_settlement"]
        else:
            settlement = settlements[event["settlement"]]
            settlement["controlled_by"] = event["from_faction"]
            planets[settlement["planet"]]["controlled_by"] = event["from_faction"]
    state["events"] = [e for e in state["events"] if e["year"] <= year]
    return state


def index(world):
    """Map every entity id to its record."""
    table = {}
    for key in ("systems", "planets", "settlements", "characters",
                "factions", "events"):
        for entry in world[key]:
            table[entry["id"]] = entry
    return table
