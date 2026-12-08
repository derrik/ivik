"""Seeded construction of the seven workloads on top of the V3 world.

A workload world is the seed's V3 world (size 5, mutations 4), rendered by the
template renderer, plus seeded workload documents.  Every question carries its
gold supporting lines as ``(document, line number)`` pairs.  Development and
held-out runs word their questions from disjoint template sets; the documents
are the same for both.
"""

import hashlib
import json
import random

from ivik.render.base import corpus_hash
from ivik.render.template import TemplateRenderer
from ivik.world import generate_world, index, state_at
from ivik.world.generator import _Namer

from . import QUESTIONS_PER_WORKLOAD, WORKLOADS

WORLD_SIZE, WORLD_MUTATIONS = 5, 4
DISTRACTOR_LEVELS = (0, 0, 32, 32, 256, 256)
_DISTRACTORS_PER_DOCUMENT = 16

# Question templates: kind -> (development, held-out).
TEMPLATES = {
    "residence": ("In which settlement does {a} live?",
                  "Where is the home of {a} now?"),
    "control": ("Which faction controls {a}?",
                "Who holds authority over {a}?"),
    "leader": ("Who leads the {a}?", "Name the head of the {a}."),
    "occupation": ("What is the occupation of {a}?",
                   "How does {a} earn a living?"),
    "climate": ("What is the climate of {a}?",
                "Which weather regime prevails on {a}?"),
    "star": ("What type of star lights the {a} system?",
             "Which sort of sun does the {a} system have?"),
    "procedure": ("What is the {b} action of the {a} procedure?",
                  "Following the {a} procedure, which action comes {b}?"),
    "coolant": ("What coolant does {a} require?",
                "With which substance must {a} be cooled?"),
    "guild": ("Where does the guild that shelters {a} gather?",
              "At which hall do the protectors of {a} assemble?"),
    "attribute": ("What is the {b} of {a}?",
                  "State the {b} presently recorded for {a}."),
    "keeper": ("What animal does the {a} of {b} keep?",
               "Which creature belongs to whoever is titled {a} in {b}?"),
    "vault": ("What is the current code of the {a} vault?",
              "Which code presently opens the {a} vault?"),
}

# (attribute, subject, real-world prior, value the corpus revises it to, unit)
COUNTER_FACTS = (
    ("capital", "France", "Paris", "Lyon", ""),
    ("capital", "Japan", "Tokyo", "Osaka", ""),
    ("capital", "Italy", "Rome", "Milan", ""),
    ("boiling point", "water", "100", "73", " degrees"),
    ("leg count", "a spider", "8", "6", ""),
    ("colour", "a clear daytime sky", "blue", "green", ""),
    ("largest planet", "the Solar System", "Jupiter", "Mercury", ""),
    ("chemical symbol", "gold", "Au", "Gx", ""),
    ("continent count", "Earth", "7", "4", ""),
    ("side count", "a hexagon", "6", "9", ""),
)

_STEPS = (("flush", "flushed", "coil"), ("charge", "charged", "cell"),
          ("seal", "sealed", "valve"), ("vent", "vented", "chamber"),
          ("align", "aligned", "mirror"), ("prime", "primed", "pump"),
          ("purge", "purged", "duct"), ("lock", "locked", "rotor"))
_ORDINALS = ("second", "third", "fourth")
_COOLANTS = ("brine", "argon", "glycol", "helium", "ammonia", "nitrogen",
             "paraffin", "freon")
_ANIMALS = ("falcon", "otter", "lynx", "heron", "badger", "viper", "ferret",
            "raven", "gecko", "marten")
_TITLES = ("Warden", "Steward", "Arbiter", "Keeper", "Marshal", "Provost")


class _Builder:
    def __init__(self, seed, heldout):
        self.world = generate_world(seed, WORLD_SIZE, WORLD_MUTATIONS)
        self.heldout = heldout
        self.rng = random.Random("%d|beyond-facts" % seed)
        self.documents = TemplateRenderer().render(self.world)
        self.ids = index(self.world)
        self.last = self.world["events"][-1]["year"]
        self.namer = _Namer(self.rng)
        for entry in self.ids.values():
            self.namer.used.extend(w.lower() for w in entry["name"].split())
        self.questions = []

    def add_document(self, heading, year, lines):
        """Add a workload document; return its lines' (document, number)."""
        while True:
            name = "note-%08x.md" % self.rng.getrandbits(32)
            if name not in self.documents:
                break
        self.documents[name] = "# %s\nYear: %d\n\n%s\n" % (
            heading, year, "\n".join(lines))
        return [(name, number) for number in range(4, 4 + len(lines))]

    def line(self, heading, text, year=0):
        return self.add_document(heading, year, [text])[0]

    def find_line(self, text):
        for name in sorted(self.documents):
            lines = self.documents[name].split("\n")
            if text in lines:
                return name, lines.index(text) + 1
        raise LookupError("no corpus line: %s" % text)

    def ask(self, workload, kind, expected, gold, a, b="", as_of=None,
            prior=None, distractors=0):
        self.questions.append({
            "id": "q%03d" % (len(self.questions) + 1),
            "workload": workload,
            "question": TEMPLATES[kind][self.heldout].format(a=a, b=b),
            "as_of": self.last if as_of is None else as_of,
            "expected": expected,
            "gold": [list(ref) for ref in gold],
            "prior_answer": prior,
            "distractors": distractors,
        })

    # -- workloads ---------------------------------------------------------

    def declarative(self):
        world, rng = self.world, self.rng
        years = [event["year"] for event in world["events"]]
        for kind, collection, key, event_type in (
                ("residence", "characters", "character", "relocation"),
                ("control", "settlements", "settlement", "control_change"),
                ("leader", "factions", "faction", "leader_change")):
            record = rng.choice(world[collection])
            year = rng.choice(years)
            now = index(state_at(world, year))
            current = now[record["id"]]
            events = [e for e in world["events"] if e["type"] == event_type
                      and e[key] == record["id"] and e["year"] <= year]
            prefix = "From year %d, " % events[-1]["year"] if events else ""
            name = record["name"]
            if kind == "residence":
                home = now[current["residence"]]
                value = home["name"]
                text = "%s%s lives in %s on the planet %s." % (
                    prefix, name, value, now[home["planet"]]["name"])
            elif kind == "control":
                value = now[current["controlled_by"]]["name"]
                text = "%s%s is controlled by the %s." % (prefix, name, value)
            else:
                value = now[current["leader"]]["name"]
                text = "%s %s is led by %s." % (
                    prefix + "the" if prefix else "The", name, value)
            self.ask("declarative", kind, value, [self.find_line(text)], name,
                     as_of=year)
        character = rng.choice(world["characters"])
        job = character["occupation"]
        self.ask("declarative", "occupation", job, [self.find_line(
            "%s is %s %s." % (character["name"],
                              "an" if job[0] in "aeiou" else "a", job))],
            character["name"])
        planet = rng.choice(world["planets"])
        self.ask("declarative", "climate", planet["climate"], [self.find_line(
            "The climate of %s is %s." % (planet["name"], planet["climate"]))],
            planet["name"])
        system = rng.choice(world["systems"])
        star = system["star"]
        self.ask("declarative", "star", star, [self.find_line(
            "The star of the %s system is %s %s." % (
                system["name"], "an" if star[0] in "aeiou" else "a", star))],
            system["name"])

    def procedural(self):
        for number in range(QUESTIONS_PER_WORKLOAD):
            procedure = self.namer.word()
            steps = [(verb, done, "%s %s" % (self.namer.word(), noun))
                     for verb, done, noun in self.rng.sample(_STEPS, 4)]
            refs = [self.line(procedure, "The %s procedure begins when you "
                              "%s the %s." % (procedure, steps[0][0],
                                              steps[0][2]))]
            for (_v, done, item), (verb, _d, target) in zip(steps, steps[1:]):
                refs.append(self.line(item, "Once the %s is %s, %s the %s." % (
                    item, done, verb, target)))
            position = number % len(_ORDINALS) + 1
            verb, _done, item = steps[position]
            self.ask("procedural", "procedure", "%s the %s" % (verb, item),
                     refs[:position + 1], procedure, _ORDINALS[position - 1])

    def conceptual(self):
        for number in range(QUESTIONS_PER_WORKLOAD):
            item, kind, parent, root = (self.namer.word() for _ in range(4))
            general, specific = self.rng.sample(_COOLANTS, 2)
            instance = self.line(item, "%s is catalogued as a %s." % (item, kind))
            first = self.line(kind, "Every %s is a type of %s." % (kind, parent))
            second = self.line(parent, "Every %s is a type of %s."
                               % (parent, root))
            rule = self.line(root, "Every %s must be cooled with %s."
                             % (root, general))
            if number % 3 == 2:  # a more specific rule overrides the general one
                exception = self.line(kind, "Every %s must be cooled with %s."
                                      % (kind, specific))
                self.ask("conceptual", "coolant", specific,
                         [instance, exception], item)
            else:
                self.ask("conceptual", "coolant", general,
                         [instance, first, second, rule], item)

    def implicit(self):
        people = self.rng.sample(self.world["characters"],
                                 QUESTIONS_PER_WORKLOAD)
        for person in people:
            token, guild, hall = (self.namer.word() for _ in range(3))
            name = person["name"]
            gold = [
                self.line(name, "%s carries the %s lantern." % (name, token)),
                self.line(token, "Whoever carries the %s lantern is sheltered "
                          "by the %s guild." % (token, guild)),
                self.line(guild, "The %s guild gathers at %s hall."
                          % (guild, hall))]
            self.ask("implicit", "guild", "%s hall" % hall, gold, name)

    def counter_parametric(self):
        facts = self.rng.sample(COUNTER_FACTS, QUESTIONS_PER_WORKLOAD)
        for attribute, subject, prior, revised, unit in facts:
            self.line(subject, "The %s of %s is %s%s."
                      % (attribute, subject, prior, unit))
            year = self.rng.randint(1, self.last)
            gold = self.line("Almanac revision %s" % self.namer.word(),
                             "From year %d, the %s of %s is %s%s."
                             % (year, attribute, subject, revised, unit), year)
            self.ask("counter-parametric", "attribute", revised + unit, [gold],
                     subject, attribute, prior=prior + unit)

    def disambiguation(self):
        settlements = self.world["settlements"]
        for title in self.rng.sample(_TITLES, QUESTIONS_PER_WORKLOAD):
            places = self.rng.sample(settlements, 2)
            animals = self.rng.sample(_ANIMALS, 2)
            gold = []
            for place, animal in zip(places, animals):
                holder = "%s %s" % (self.namer.word(), self.namer.word())
                gold.append([
                    self.line(place["name"], "In %s, the title %s refers to %s."
                              % (place["name"], title, holder)),
                    self.line(holder, "%s keeps a tame %s." % (holder, animal))])
            asked = self.rng.randrange(2)
            self.ask("disambiguation", "keeper", animals[asked], gold[asked],
                     title, places[asked]["name"])

    def distractor(self):
        for level in DISTRACTOR_LEVELS:
            vault, cipher = self.namer.word(), self.namer.word()
            code = self.rng.randrange(1000, 10000)
            year = self.rng.randint(1, self.last)
            gold = [
                self.line(vault, "The %s vault is sealed with the %s cipher."
                          % (vault, cipher)),
                self.line(cipher, "From year %d, the %s vault ledger records "
                          "code %d for the %s cipher."
                          % (year, vault, code, cipher), year)]
            self._distract(level, vault, cipher, code)
            self.ask("distractor", "vault", str(code), gold, vault,
                     distractors=level)

    def _distract(self, level, vault, cipher, code):
        """Near-duplicate and superseded lines around one vault question."""
        lines = []
        other = None
        for number in range(level):
            old = self.rng.randrange(1000, 10000)
            if old == code:
                old = 1000 + (old - 999) % 9000
            shape = number % 4
            if shape == 0:
                other = (self.namer.word(), self.namer.word())
                lines.append("The %s vault is sealed with the %s cipher."
                             % other)
            elif shape == 1:
                lines.append("The %s vault ledger records code %d for the %s "
                             "cipher." % (other[0], old, other[1]))
            elif shape == 2:
                lines.append("The %s vault ledger recorded code %d for the %s "
                             "cipher before it was retired."
                             % (vault, old, cipher))
            else:
                lines.append("The %s vault ledger records code %d for the %s "
                             "cipher." % (vault, old, other[1]))
        for start in range(0, len(lines), _DISTRACTORS_PER_DOCUMENT):
            self.add_document("Register %s" % self.namer.word(), 0,
                              lines[start:start + _DISTRACTORS_PER_DOCUMENT])


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")
                          ).hexdigest()


def build_world(seed, heldout=False):
    """Return {seed, documents, questions, corpus_hash, benchmark_hash}."""
    builder = _Builder(seed, bool(heldout))
    for workload in WORKLOADS:
        getattr(builder, workload.replace("-", "_"))()
    return {"seed": seed, "documents": builder.documents,
            "questions": builder.questions,
            "corpus_hash": corpus_hash(builder.documents),
            "benchmark_hash": _digest(builder.questions)}
