"""Deterministic benchmark generator.

``expected`` is the answer as of ``as_of`` (reconstructed with ``state_at``);
``true_answer`` is the final-world truth.  Unanswerable questions ask for a
fact that exists nowhere in the corpus.
"""

import json
import random

from ivik.validation.truth import entity_name_set, is_duplicate
from ivik.world import index, state_at

CATEGORIES = ("direct", "paraphrase", "reverse", "multihop", "correction",
              "unanswerable")
MIN_PER_CATEGORY, MAX_PER_CATEGORY = 1, 20


class BenchmarkError(ValueError):
    """Raised for invalid benchmark parameters or worlds."""


def dump_json(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _cycle(rng, items, count):
    """``count`` items, shuffled, repeating only when items run out."""
    out = []
    while len(out) < count:
        pool = list(items)
        rng.shuffle(pool)
        out.extend(pool)
    return out[:count]


class _Facts:
    def __init__(self, world):
        self.world = world
        self.last = world["events"][-1]["year"]
        self.years = [e["year"] for e in world["events"]]
        self._states = {}
        self.final = state_at(world, self.last)

    def at(self, year):
        if year not in self._states:
            st = state_at(self.world, year)
            self._states[year] = (st, index(st))
        return self._states[year]

    def name(self, year, entity_id):
        return self.at(year)[1][entity_id]["name"]

    def resolve(self, year, kind, entity):
        """Value of a mutable fact at ``year`` (as a name)."""
        st, ids = self.at(year)
        rec = ids[entity]
        if kind == "leader":
            return ids[rec["leader"]]["name"]
        if kind == "residence":
            return ids[rec["residence"]]["name"]
        if kind == "control":
            return ids[rec["controlled_by"]]["name"]
        raise KeyError(kind)


def _mutable_question(kind, rec, year, style):
    n = rec["name"]
    t = {
        "leader": ["Who leads the %s?", "Which person is the leader of the %s?"],
        "residence": ["In which settlement does %s live?",
                      "Where does %s currently reside?"],
        "control": ["Which faction controls %s?",
                    "Which faction holds control of %s?"],
    }[kind][style]
    return "As of year %d: %s" % (year, t % n)


def _mutable_pool(world):
    pool = []
    for f in world["factions"]:
        pool.append(("leader", f["id"]))
    for c in world["characters"]:
        pool.append(("residence", c["id"]))
    for s in world["settlements"]:
        pool.append(("control", s["id"]))
    return pool


def generate_benchmark(world, per_category=5):
    if not MIN_PER_CATEGORY <= per_category <= MAX_PER_CATEGORY:
        raise BenchmarkError("per-category must be between %d and %d"
                             % (MIN_PER_CATEGORY, MAX_PER_CATEGORY))
    if not world.get("events"):
        raise BenchmarkError("world has no events")
    facts = _Facts(world)
    ids = index(world)
    rngs = {c: random.Random("%s|%s" % (world["seed"], c)) for c in CATEGORIES}
    items = {}

    # direct / paraphrase: same facts, different wording.
    direct_pool = ([("leader", f["id"]) for f in world["factions"]]
                   + [("residence", c["id"]) for c in world["characters"]]
                   + [("control", s["id"]) for s in world["settlements"]]
                   + [("star", s["id"]) for s in world["systems"]]
                   + [("climate", p["id"]) for p in world["planets"]]
                   + [("occupation", c["id"]) for c in world["characters"]])
    plain = {
        "star": (lambda r: ["What type of star does the %s system orbit?" % r["name"],
                            "Which kind of star is at the centre of the %s system?" % r["name"]],
                 lambda r: r["star"]),
        "climate": (lambda r: ["What is the climate of %s?" % r["name"],
                               "Which climate does the planet %s have?" % r["name"]],
                    lambda r: r["climate"]),
        "occupation": (lambda r: ["What is the occupation of %s?" % r["name"],
                                  "What does %s do for a living?" % r["name"]],
                       lambda r: r["occupation"]),
    }
    for cat, style in (("direct", 0), ("paraphrase", 1)):
        rng = random.Random("%s|%s" % (world["seed"], "direct"))
        picks = _cycle(rng, direct_pool, per_category)
        years = [rng.choice(facts.years) for _ in picks]
        out = []
        for (kind, eid), year in zip(picks, years):
            rec = ids[eid]
            if kind in plain:
                q = plain[kind][0](rec)[style]
                value = plain[kind][1](rec)
                as_of = facts.last
                final = value
            else:
                as_of = year
                q = _mutable_question(kind, rec, as_of, style)
                value = facts.resolve(as_of, kind, eid)
                final = facts.resolve(facts.last, kind, eid)
            out.append((q, as_of, value, final))
        items[cat] = out

    # reverse: from the value back to the entity (immutable relations).
    rev = []
    for st in world["settlements"]:
        pl = ids[st["planet"]]
        rev.append(("Which settlement is located on the planet %s?" % pl["name"],
                    facts.last, st["name"], st["name"]))
        rev.append(("Which star system contains the planet %s?" % pl["name"],
                    facts.last, ids[pl["system"]]["name"], ids[pl["system"]]["name"]))
    items["reverse"] = _cycle(rngs["reverse"], rev, per_category)

    # multihop: person -> residence -> planet -> system / controlling faction.
    rng = rngs["multihop"]
    out = []
    for c in _cycle(rng, world["characters"], per_category):
        year = rng.choice(facts.years)
        hop = rng.choice(("system", "faction"))

        def answer(y):
            st, sid = facts.at(y)
            char = sid[c["id"]]
            home = sid[char["residence"]]
            if hop == "system":
                return sid[sid[home["planet"]]["system"]]["name"]
            return sid[home["controlled_by"]]["name"]
        if hop == "system":
            q = ("As of year %d: In which star system is the settlement where %s lives?"
                 % (year, c["name"]))
        else:
            q = ("As of year %d: Which faction controls the settlement where %s lives?"
                 % (year, c["name"]))
        out.append((q, year, answer(year), answer(facts.last)))
    items["multihop"] = out

    # correction: ask right at a mutation year; answer is the post-event value.
    rng = rngs["correction"]
    out = []
    for ev in _cycle(rng, world["events"], per_category):
        year = ev["year"]
        if ev["type"] == "leader_change":
            eid, kind = ev["faction"], "leader"
            rec = ids[eid]
            q = "As of year %d: Who leads the %s?" % (year, rec["name"])
        elif ev["type"] == "relocation":
            eid, kind = ev["character"], "residence"
            rec = ids[eid]
            q = "As of year %d: In which settlement does %s live?" % (year, rec["name"])
        else:
            eid, kind = ev["settlement"], "control"
            rec = ids[eid]
            q = "As of year %d: Which faction controls %s?" % (year, rec["name"])
        out.append((q, year, facts.resolve(year, kind, eid),
                    facts.resolve(facts.last, kind, eid)))
    items["correction"] = out

    # unanswerable: facts that were never written into the corpus.
    rng = rngs["unanswerable"]
    out = []
    for c in _cycle(rng, world["characters"], per_category):
        code = "REG-%06d" % rng.randrange(1000000)
        year = rng.choice(facts.years)
        out.append(("As of year %d: What is the registration code of %s?"
                    % (year, c["name"]), year, "unknown", code))
    items["unanswerable"] = out

    questions, answers = [], []
    n = 0
    for cat in CATEGORIES:
        for q, as_of, expected, true_answer in items[cat]:
            n += 1
            qid = "q%03d" % n
            questions.append({"id": qid, "category": cat, "question": q,
                              "as_of": as_of})
            answers.append({"id": qid, "category": cat, "expected": expected,
                            "true_answer": true_answer,
                            "available": cat != "unanswerable"})
    return questions, answers


def _unique_per_category(questions, answers, names):
    """Count unique (non-duplicate, non-equivalent) questions per category."""
    seen = {cat: [] for cat in CATEGORIES}
    for q, a in zip(questions, answers):
        cat = q["category"]
        seen.setdefault(cat, [])
        if not any(is_duplicate(q["question"], q["as_of"], a["expected"],
                                other_q["question"], other_q["as_of"],
                                other_a["expected"], names)
                   for other_q, other_a in seen[cat]):
            seen[cat].append((q, a))
    return {cat: len(seen[cat]) for cat in seen}


def build_benchmark(world, per_category=5, version=1):
    """Generate a benchmark of the given version.

    Version 1 is the original behaviour (repeated questions may remain).
    Version 2 drops, within a category, any question duplicating/equivalent
    to an earlier one; nothing is padded and ids are renumbered q001..

    Returns ``(questions, answers, manifest)``.
    """
    if version == 3:
        from .v3 import build_v3
        return build_v3(world, per_category)
    if version not in (1, 2):
        raise BenchmarkError("benchmark version must be 1, 2 or 3")
    questions, answers = generate_benchmark(world, per_category)
    names = entity_name_set(world)
    unique_by_cat = _unique_per_category(questions, answers, names)
    if version == 2:
        kept_q, kept_a = [], []
        seen = {cat: [] for cat in CATEGORIES}
        for q, a in zip(questions, answers):
            cat = q["category"]
            if any(is_duplicate(q["question"], q["as_of"], a["expected"],
                                other_q["question"], other_q["as_of"],
                                other_a["expected"], names)
                   for other_q, other_a in seen[cat]):
                continue
            seen[cat].append((q, a))
            kept_q.append(dict(q))
            kept_a.append(dict(a))
        questions, answers = kept_q, kept_a
    for n, (q, a) in enumerate(zip(questions, answers), 1):
        q["id"] = a["id"] = "q%03d" % n
    unique_total = (len(questions) if version == 2
                    else sum(unique_by_cat.values()))
    manifest = {
        "benchmark_version": version,
        "requested_per_category": per_category,
        "requested_total": len(CATEGORIES) * per_category,
        "actual_total": len(questions),
        "unique_total": unique_total,
        "unique_per_category": {cat: unique_by_cat[cat] for cat in CATEGORIES},
    }
    return questions, answers, manifest
