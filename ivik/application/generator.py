"""Seeded generation of the six application workloads.

Every world is built from its seed alone: two confusable knowledge packs per
workload (separate documents, similar names and vocabulary), three questions
each, development and held-out template sets, expected answers computed by
generator-side simulators that are independent of the readers, gold line
references and the counter-parametric priors.  The documents, the questions
(including their simulators' answers) and the two hashes come out identical
for identical seeds and code.
"""

import hashlib
import json
import random

from ivik.render.base import corpus_hash

_PACK_BASES = ("vorn", "kest", "mirl", "tarn", "brin", "solt", "drav",
               "pell", "grim", "holl", "wex", "fost")
# Two packs of one workload differ only in the suffix: confusable names.
_PACK_SUFFIXES = ("a", "o")
_STATIONS = ("coil", "valve", "mirror", "pump", "duct", "rotor", "arch",
             "gate", "tower", "well", "bridge", "spire")
_ROOTS = (("burn", "fern", "torn", "warn"),   # ending in n
          ("hall", "mill", "toll", "sail"),   # ending in l
          ("star", "bear", "gear", "wear"))   # ending in r
_AFFIXES = ("es", "or", "ix", "ae")
_CONSTANTS = ("13", "17", "27", "31", "41")
_PRIOR = "9.8"


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")
                          ).hexdigest()


class _Builder:
    def __init__(self, seed, heldout):
        self.rng = random.Random("application|%d" % seed)
        self.heldout = heldout
        self.documents = {}
        self.questions = []

    # -- corpus ------------------------------------------------------------

    def add_document(self, heading, lines):
        """Add one pack document; return [(name, line, text)] for its lines."""
        while True:
            name = "pack-%08x.md" % self.rng.getrandbits(32)
            if name not in self.documents:
                break
        self.documents[name] = "# %s\nYear: 0\n\n%s\n" % (
            heading, "\n".join(lines))
        return [(name, 4 + number, text) for number, text in enumerate(lines)]

    def packs(self):
        """The two confusable pack names of this workload."""
        base = self.rng.choice(_PACK_BASES)
        return base + _PACK_SUFFIXES[0], base + _PACK_SUFFIXES[1]

    # -- questions ---------------------------------------------------------

    def ask(self, workload, expected, gold, prior=None, **fields):
        template = self._template(workload)
        self.questions.append({
            "id": "q%03d" % (len(self.questions) + 1),
            "workload": workload,
            "question": template.format(**fields),
            "expected": expected,
            "gold": [{"document": name, "line": number, "text": text}
                     for name, number, text in gold],
            "prior_answer": prior,
        })

    def _template(self, workload):
        return _TEMPLATES[workload][1 if self.heldout else 0]

    # -- workloads ---------------------------------------------------------

    def _rule_application(self):
        first, second = self.packs()
        for pack in (first, second):
            factor, added = self.rng.randint(2, 5), self.rng.randint(0, 9)
            line = "The %s rule maps an input to %d times the input plus %d." \
                % (pack, factor, added)
            gold = self.add_document("Pack %s" % pack, [line])
            for _ in range(3):
                n = self.rng.randint(10, 99)
                self.ask("rule-application", str(factor * n + added), gold,
                         a=pack, n=n)

    def _procedural_execution(self):
        first, second = self.packs()
        used = set()
        for pack in (first, second):
            stations = [word for word in self.rng.sample(_STATIONS, 3)]
            while any(word in used for word in stations):
                stations = self.rng.sample(_STATIONS, 3)
            used.update(stations)
            gains = [self.rng.randint(1, 9) for _ in stations]
            lines = ["The %s procedure begins at %s." % (pack, stations[0])]
            for a, b in zip(stations, stations[1:]):
                lines.append("Once %s is reached, go to %s." % (a, b))
            for station, gain in zip(stations, gains):
                lines.append("At %s, the counter gains %d." % (station, gain))
            gold = self.add_document("Pack %s" % pack, lines)
            for _ in range(3):
                self.ask("procedural-execution", str(sum(gains)), gold, a=pack)

    def _synthetic_language(self):
        first, second = self.packs()
        for pack in (first, second):
            letter = self.rng.choice("nlr")
            affix = self.rng.choice(_AFFIXES)
            root = self.rng.choice(_ROOTS["nlr".index(letter)])
            line = "In %s, the plural of a word ending in %s adds %s after it." \
                % (pack, letter, affix)
            gold = self.add_document("Pack %s" % pack, [line])
            for _ in range(3):
                self.ask("synthetic-language", root + affix, gold, a=pack, w=root)

    def _simulation(self):
        first, second = self.packs()
        for pack in (first, second):
            x0, y0 = self.rng.randint(0, 3), self.rng.randint(0, 3)
            dx, dy = self.rng.randint(1, 3), self.rng.randint(1, 3)
            turns = self.rng.randint(2, 5)
            gold = self.add_document("Pack %s" % pack, [
                "The %s grid starts the token at position (%d, %d)."
                % (pack, x0, y0),
                "Each turn, the %s token moves %d east and %d north."
                % (pack, dx, dy)])
            for _ in range(3):
                self.ask("simulation", "(%d, %d)" % (x0 + dx * turns,
                                                     y0 + dy * turns), gold,
                         a=pack, k=turns)

    def _counter_parametric(self):
        first, second = self.packs()
        values = self.rng.sample(_CONSTANTS, 2)
        for pack, value in zip((first, second), values):
            line = "The %s almanac records the gravity constant as %s." \
                % (pack, value)
            gold = self.add_document("Pack %s" % pack, [line])
            for _ in range(3):
                self.ask("counter-parametric", value, gold, prior=_PRIOR, a=pack)

    def _induction(self):
        first, second = self.packs()
        for pack in (first, second):
            inputs = self.rng.sample(range(2, 9), 3)
            lines = ["In the %s series, %d becomes %d." % (pack, n, 2 * n + 1)
                     for n in inputs]
            gold = self.add_document("Pack %s" % pack, lines)
            query = self.rng.choice([n for n in range(9, 30) if n not in inputs])
            for _ in range(3):
                self.ask("induction", str(2 * query + 1), gold, a=pack, n=query)

    def run(self):
        for workload in ("rule-application", "procedural-execution",
                         "synthetic-language", "simulation",
                         "counter-parametric", "induction"):
            getattr(self, "_" + workload.replace("-", "_"))()
        return self


# Question templates: workload -> (development, held-out).
_TEMPLATES = {
    "rule-application": (
        "Apply the {a} rule to {n}.",
        "Use the {a} rule on input {n}."),
    "procedural-execution": (
        "Execute the {a} procedure from the beginning. What is the counter "
        "value at the end?",
        "Following the {a} procedure to the end, what does the counter read?"),
    "synthetic-language": (
        "In {a}, what is the plural of {w}?",
        "What plural does {a} give for {w}?"),
    "simulation": (
        "Where is the {a} token after {k} turns?",
        "After {k} turns, what position does the {a} token occupy?"),
    "counter-parametric": (
        "According to the {a} almanac, what is the gravity constant?",
        "What gravity constant does the {a} almanac record?"),
    "induction": (
        "In the {a} series, what does {n} become?",
        "Following the {a} series, what is the result of {n}?"),
}


def build_world(seed, heldout=False):
    """Return {seed, documents, questions, corpus_hash, benchmark_hash}."""
    builder = _Builder(seed, bool(heldout)).run()
    return {"seed": seed, "documents": builder.documents,
            "questions": builder.questions,
            "corpus_hash": corpus_hash(builder.documents),
            "benchmark_hash": _digest(builder.questions)}
