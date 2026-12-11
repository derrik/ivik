"""006.6 knowledge suite (v2): harder workloads with leakage controls.

Each world is a knowledge base of about 30 short documents, plus 60
questions over ten workloads. Every question is delivered a *bundle*: its
gold documents and confusable distractors, in random order. Different
questions use different bundles over the same documents, which is the
reuse pattern where modular per-document states could beat an exact
prefix cache.

Leakage controls:
- **Identifiers.** Every unit, registry, entity and source name is a
  two-syllable word from a split-specific inventory. The train, dev and
  heldout inventories are disjoint, so held-out names are never seen in
  training.
- **Constants and inputs.** They come from an RNG keyed by
  sha256(split, seed). They are not arithmetic functions of the seed or
  of the inputs.
- **Question templates.** There are three disjoint families: train, dev
  and heldout.

Expected answers are computed from structured specs (``solve``). The
symbolic control (``symbolic_answer``) parses only the rendered text,
using the question templates and document phrasings. It shares no code
with ``solve`` beyond the arithmetic definitions, so it checks the
answer key independently.
"""

import functools
import hashlib
import random
import re

SPLITS = ("train", "dev", "heldout")
_CONS = "bdfgklmnprstvz"
_VOWS = "aeiou"


def _split_of(word):
    return SPLITS[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 3]


_WORDS = sorted(c1 + v1 + c2 + v2 + c3
                for c1 in _CONS for v1 in _VOWS for c2 in _CONS
                for v2 in _VOWS for c3 in "nrlsk")
INVENTORY = {s: [w for w in _WORDS if _split_of(w) == s] for s in SPLITS}

# -- question templates: three disjoint families -------------------------
TEMPLATES = {
    "train": {
        "lookup": "What value does registry {reg} list for {ent}?",
        "rule": "Apply unit {unit} to the input {x}.",
        "chain": "Apply unit {u1} to {x}, then unit {u2} to that result, "
                 "then unit {u3} to that result.",
        "join": "Take the value registry {reg} lists for {ent} and apply "
                "unit {unit} to it.",
        "reference": "Apply unit {unit} to the input {x}.",
        "procedure": "Run procedure {proc} on the input {x}.",
        "conflict": "Apply unit {unit} to the input {x}, resolving any "
                    "conflict between sources by the stated precedence.",
        "induction": "Series {ser} follows one hidden rule. What output "
                     "does it give for input {x}?",
        "aggregate": "What is the sum of the values registry {reg} lists "
                     "for {e1}, {e2} and {e3}?",
        "revision": "Apply unit {unit} to the input {x}.",
    },
    "dev": {
        "lookup": "Registry {reg}: which value is recorded for {ent}?",
        "rule": "Compute unit {unit} for input {x}.",
        "chain": "Start from {x}; pass it through unit {u1}, then unit "
                 "{u2}, then unit {u3}. What comes out?",
        "join": "Look up {ent} in registry {reg}, then compute unit {unit} "
                "on that value.",
        "reference": "Compute unit {unit} for input {x}.",
        "procedure": "What does procedure {proc} return for input {x}?",
        "conflict": "Compute unit {unit} for input {x}; where sources "
                    "disagree, follow the stated precedence.",
        "induction": "Given the examples of series {ser}, what is its "
                     "output for input {x}?",
        "aggregate": "Add up the registry {reg} values for {e1}, {e2} and "
                     "{e3}.",
        "revision": "Compute unit {unit} for input {x}.",
    },
    "heldout": {
        "lookup": "In registry {reg}, find the entry for {ent} and report "
                  "its value.",
        "rule": "Feed {x} into unit {unit} and report the output.",
        "chain": "Run {x} through three units in order: {u1}, {u2}, {u3}. "
                 "Report the final output.",
        "join": "Unit {unit} receives the value that registry {reg} holds "
                "for {ent}. What does the unit output?",
        "reference": "Feed {x} into unit {unit} and report the output.",
        "procedure": "Execute procedure {proc} with {x} as its input and "
                     "give the result.",
        "conflict": "Feed {x} into unit {unit}. The sources conflict; "
                    "apply the precedence they state.",
        "induction": "Series {ser} maps inputs by a single unstated rule. "
                     "Infer it and give the output for {x}.",
        "aggregate": "Registry {reg} lists {e1}, {e2} and {e3}. Report the "
                     "total of their three values.",
        "revision": "Feed {x} into unit {unit} and report the output.",
    },
}
WORKLOADS = tuple(TEMPLATES["train"])
PER_WORKLOAD = 6


# -- rendering (the only place document text is produced) ----------------
def render(spec):
    kind = spec["kind"]
    if kind == "unit":
        return ("Unit {name}: multiply the input by {m}, then add {a}."
                .format(**spec))
    if kind == "ref":
        return ("Unit {name}: apply unit {base} to the input, then "
                "multiply by {m} and add {a}.".format(**spec))
    if kind == "registry":
        rows = "\n".join("{}: {}".format(e, v) for e, v in spec["rows"])
        return "Registry {}:\n{}".format(spec["name"], rows)
    if kind == "procedure":
        return ("Procedure {name}: start with the input; add {a}; if the "
                "result is even, halve it, otherwise multiply it by {m}; "
                "then subtract {s}.".format(**spec))
    if kind == "source":
        return ("Source {name} states: unit {unit} multiplies the input "
                "by {m}, then adds {a}.".format(**spec))
    if kind == "precedence":
        return ("Precedence: where sources disagree, source {win} "
                "supersedes source {lose}.".format(**spec))
    if kind == "series":
        lines = "\n".join("input {} -> output {}".format(x, y)
                          for x, y in spec["examples"])
        return "Series {} examples:\n{}".format(spec["name"], lines)
    raise ValueError(kind)


def _affine(m, a, x):
    return m * x + a


def _procedure(spec, x):
    v = x + spec["a"]
    v = v // 2 if v % 2 == 0 else v * spec["m"]
    return v - spec["s"]


def solve(q, specs):
    """The expected answer of question spec ``q`` from document specs."""
    w = q["workload"]
    if w == "lookup":
        return dict(specs[q["reg"]]["rows"])[q["ent"]]
    if w in ("rule", "revision"):
        u = specs[q["unit"]]
        return _affine(u["m"], u["a"], q["x"])
    if w == "chain":
        v = q["x"]
        for name in (q["u1"], q["u2"], q["u3"]):
            v = _affine(specs[name]["m"], specs[name]["a"], v)
        return v
    if w == "join":
        u = specs[q["unit"]]
        return _affine(u["m"], u["a"],
                       dict(specs[q["reg"]]["rows"])[q["ent"]])
    if w == "reference":
        r = specs[q["unit"]]
        b = specs[r["base"]]
        return _affine(r["m"], r["a"], _affine(b["m"], b["a"], q["x"]))
    if w == "procedure":
        return _procedure(specs[q["proc"]], q["x"])
    if w == "conflict":
        p = specs[q["precedence"]]
        s = specs[p["win"]]
        return _affine(s["m"], s["a"], q["x"])
    if w == "induction":
        return _affine(q["m"], q["a"], q["x"])
    if w == "aggregate":
        rows = dict(specs[q["reg"]]["rows"])
        return sum(rows[e] for e in (q["e1"], q["e2"], q["e3"]))
    raise ValueError(w)


class _Names:
    def __init__(self, rng, split):
        self.pool = list(INVENTORY[split])
        rng.shuffle(self.pool)

    def take(self):
        return self.pool.pop()


def build_world(seed, split="dev", templates=None):
    """World ``seed`` of ``split``; templates default to the split's."""
    assert split in SPLITS
    rng = random.Random(int(hashlib.sha256(
        ("ivik-006.6|%s|%d" % (split, seed)).encode()).hexdigest(), 16))
    names = _Names(rng, split)
    tpl = TEMPLATES[templates or split]
    specs, files = {}, {}

    def add(spec):
        specs[spec["name"]] = spec
        return spec["name"]

    def unit():
        return add({"kind": "unit", "name": names.take(),
                    "m": rng.randint(2, 9), "a": rng.randint(1, 30)})

    def sibling(name):
        """A confusable unit: same shape, different constants."""
        base = specs[name]
        m = rng.choice([v for v in range(2, 10) if v != base["m"]])
        return add({"kind": "unit", "name": names.take(), "m": m,
                    "a": rng.randint(1, 30)})

    def registry(rows=14):
        ents = [names.take() for _ in range(rows)]
        return add({"kind": "registry", "name": names.take(),
                    "rows": [(e, rng.randint(10, 99)) for e in ents]})

    units = [unit() for _ in range(10)]
    sibs = {u: sibling(u) for u in units[:5]}
    regs = [registry() for _ in range(3)]
    # A twin registry shares some entity names with a different value.
    twin_rows = [(e, rng.randint(10, 99))
                 for e, _ in specs[regs[0]]["rows"][:7]]
    twin_rows += [(names.take(), rng.randint(10, 99)) for _ in range(7)]
    rng.shuffle(twin_rows)
    twin = add({"kind": "registry", "name": names.take(), "rows": twin_rows})
    refs = [add({"kind": "ref", "name": names.take(), "base": units[i],
                 "m": rng.randint(2, 5), "a": rng.randint(1, 20)})
            for i in range(2)]
    procs = [add({"kind": "procedure", "name": names.take(),
                  "a": rng.randint(1, 15), "m": rng.randint(2, 5),
                  "s": rng.randint(1, 20)}) for _ in range(2)]
    conflicts = []
    for _ in range(2):
        target = names.take()
        s1 = add({"kind": "source", "name": names.take(), "unit": target,
                  "m": rng.randint(2, 9), "a": rng.randint(1, 30)})
        s2 = add({"kind": "source", "name": names.take(), "unit": target,
                  "m": rng.randint(2, 9), "a": rng.randint(1, 30)})
        win, lose = (s1, s2) if rng.random() < 0.5 else (s2, s1)
        prec = add({"kind": "precedence", "name": names.take(), "win": win,
                    "lose": lose})
        conflicts.append((target, s1, s2, prec))
    series = []
    for _ in range(2):
        m, a = rng.randint(2, 9), rng.randint(1, 30)
        xs = sorted(rng.sample(range(2, 30), 4))
        name = add({"kind": "series", "name": names.take(),
                    "examples": [(x, m * x + a) for x in xs]})
        series.append((name, m, a))
    rev = unit()
    revised = dict(specs[rev])
    revised["m"] = rng.choice([v for v in range(2, 10)
                               if v != specs[rev]["m"]])
    revised["a"] = rng.randint(1, 30)

    all_names = list(specs)
    questions = []

    def ask(workload, phase, fields, gold, siblings=()):
        n_distract = 6 - len(gold) - len(siblings)
        pool = [n for n in all_names if n not in gold and n not in siblings]
        delivery = list(gold) + list(siblings) + rng.sample(
            pool, max(n_distract, 2))
        rng.shuffle(delivery)
        q = dict(fields)
        q.update({"workload": workload, "phase": phase,
                  "gold": list(gold), "delivery": delivery})
        q["question"] = tpl[workload].format(**fields)
        questions.append(q)

    def x():
        return rng.randint(10, 60)

    for i in range(PER_WORKLOAD):
        reg = regs[i % 3]
        ent = rng.choice(specs[reg]["rows"])[0]
        sib = (twin,) if reg == regs[0] else ()
        ask("lookup", "initial", {"reg": reg, "ent": ent}, [reg], sib)
    for i in range(PER_WORKLOAD):
        u = units[i % 5]
        ask("rule", "initial", {"unit": u, "x": x()}, [u], (sibs[u],))
    for i in range(PER_WORKLOAD):
        u1, u2, u3 = rng.sample(units[:8], 3)
        ask("chain", "initial", {"u1": u1, "u2": u2, "u3": u3,
                                 "x": rng.randint(2, 12)}, [u1, u2, u3])
    for i in range(PER_WORKLOAD):
        reg, u = regs[i % 3], units[5 + i % 5]
        ent = rng.choice(specs[reg]["rows"])[0]
        ask("join", "initial", {"reg": reg, "ent": ent, "unit": u},
            [reg, u])
    for i in range(PER_WORKLOAD):
        r = refs[i % 2]
        ask("reference", "initial", {"unit": r, "x": x()},
            [r, specs[r]["base"]])
    for i in range(PER_WORKLOAD):
        p = procs[i % 2]
        ask("procedure", "initial", {"proc": p, "x": x()}, [p])
    for i in range(PER_WORKLOAD):
        target, s1, s2, prec = conflicts[i % 2]
        ask("conflict", "initial", {"unit": target, "x": x(),
                                    "precedence": prec}, [s1, s2, prec])
    for i in range(PER_WORKLOAD):
        name, m, a = series[i % 2]
        ask("induction", "initial", {"ser": name, "x": rng.randint(31, 80),
                                     "m": m, "a": a}, [name])
    for i in range(PER_WORKLOAD):
        reg = regs[i % 3]
        e1, e2, e3 = [r[0] for r in rng.sample(specs[reg]["rows"], 3)]
        ask("aggregate", "initial", {"reg": reg, "e1": e1, "e2": e2,
                                     "e3": e3}, [reg])
    for i in range(PER_WORKLOAD):
        phase = "initial" if i < 3 else "revised"
        ask("revision", phase, {"unit": rev, "x": x()}, [rev])

    revised_specs = dict(specs)
    revised_specs[rev] = revised
    for i, q in enumerate(questions):
        q["id"] = "q%03d" % (i + 1)
        current = revised_specs if q["phase"] == "revised" else specs
        q["expected"] = str(solve(q, current))
    documents = {n: render(s) for n, s in specs.items()}
    return {"seed": seed, "split": split, "templates": templates or split,
            "specs": specs, "documents": documents,
            "revisions": {rev: render(revised)},
            "revised_specs": {rev: revised},
            "questions": [_public(q) for q in questions]}


def _public(q):
    return dict(q)


def docs_for(world, q):
    """The rendered delivery bundle of question ``q``, in order."""
    current = dict(world["documents"])
    if q["phase"] == "revised":
        current.update(world["revisions"])
    current.update(q.get("foreign", {}))
    return [current[n] for n in q["delivery"]]


DONOR_OFFSET = 50000   # donor worlds: same split, seeds never used elsewhere
DONORS = 3


@functools.lru_cache(maxsize=64)
def _donor(split, seed, templates):
    return build_world(seed, split, templates)


_WORD = re.compile(r"[a-z]+")


def widen(world, q, width):
    """``q`` with its delivery widened to ``width`` documents.

    The original delivery keeps its relative order. Further world
    documents, none of them gold, are drawn and inserted at random
    positions, from a fixed per-question seed. Answers do not change:
    every added document is named and differs from those the question
    asks about. Widening is a length and composition stress.

    006.7: when the world has too few documents, the rest come from
    *donor* worlds of the same split (seeds ``DONOR_OFFSET + 10*seed +
    j``, never used for training or evaluation). A donor document is
    admitted only if it shares no inventory identifier with the base
    world's documents, revisions or questions. Donor texts travel with
    the question as ``q["foreign"]``. Below the world's capacity the
    draws are exactly those of 006.6.
    """
    delivery = list(q["delivery"])
    if width <= len(delivery):
        return dict(q)
    rng = random.Random(int(hashlib.sha256(
        ("wide|%s|%d|%s|%d" % (world["split"], world["seed"], q["id"],
                               width)).encode()).hexdigest(), 16))
    pool = sorted(n for n in world["documents"] if n not in delivery)
    extra = rng.sample(pool, min(width - len(delivery), len(pool)))
    for name in extra:
        delivery.insert(rng.randint(0, len(delivery)), name)
    foreign = {}
    if len(delivery) < width:
        inv = set(INVENTORY[world["split"]])
        texts = (list(world["documents"].values())
                 + list(world["revisions"].values())
                 + [x["question"] for x in world["questions"]])
        taken = {w for t in texts for w in _WORD.findall(t) if w in inv}
        candidates = []
        for j in range(DONORS):
            d = _donor(world["split"],
                       DONOR_OFFSET + 10 * world["seed"] + j,
                       world["templates"])
            for name in sorted(d["documents"]):
                text = d["documents"][name]
                words = {w for w in _WORD.findall(text) if w in inv}
                if words & taken:
                    continue
                key = "donor%d:%s" % (j, name)
                candidates.append((key, text))
                taken |= words      # donors must not collide either
        need = width - len(delivery)
        assert len(candidates) >= need, "not enough donor documents"
        for key, text in rng.sample(candidates, need):
            foreign[key] = text
            delivery.insert(rng.randint(0, len(delivery)), key)
    out = dict(q, delivery=delivery)
    if foreign:
        out["foreign"] = foreign
    return out


def counterfactual(world, q, rng_seed=0):
    """``(docs, expected)`` with the gold constants changed.

    Each gold document's constants (multipliers, offsets, the looked-up
    registry values) are redrawn. The answer is recomputed by ``solve``.
    Returns ``None`` when the answer does not change.
    """
    rng = random.Random(int(hashlib.sha256(
        ("cf|%s|%d|%s|%d" % (world["split"], world["seed"], q["id"],
                             rng_seed)).encode()).hexdigest(), 16))
    specs = dict(world["specs"])
    if q["phase"] == "revised":
        specs.update(world["revised_specs"])
    edited = dict(specs)
    gold = list(q["gold"])
    if q["workload"] == "reference":
        gold.append(specs[q["unit"]]["base"])
    for name in sorted(set(gold)):
        s = dict(specs[name])
        if s["kind"] in ("unit", "ref", "source"):
            s["m"] = rng.choice([v for v in range(2, 10) if v != s["m"]])
            s["a"] = rng.choice([v for v in range(1, 31) if v != s["a"]])
        elif s["kind"] == "procedure":
            s["a"] = rng.choice([v for v in range(1, 16) if v != s["a"]])
            s["s"] = rng.choice([v for v in range(1, 21) if v != s["s"]])
        elif s["kind"] == "registry":
            s["rows"] = [(e, rng.choice([u for u in range(10, 100)
                                         if u != v])) for e, v in s["rows"]]
        elif s["kind"] == "series":
            m = rng.choice([v for v in range(2, 10) if v != q["m"]])
            a = rng.choice([v for v in range(1, 31) if v != q["a"]])
            s["examples"] = [(xx, m * xx + a) for xx, _ in s["examples"]]
        edited[name] = s
    if q["workload"] == "induction":
        name = q["gold"][0]
        (x1, y1), (x2, y2) = edited[name]["examples"][:2]
        m = (y2 - y1) // (x2 - x1)
        qq = dict(q, m=m, a=y1 - m * x1)
        expected = solve(qq, edited)
    else:
        expected = solve(q, edited)
    if str(expected) == q["expected"]:
        return None
    foreign = q.get("foreign", {})
    docs = [foreign[n] if n in foreign else render(edited[n])
            for n in q["delivery"]]
    return docs, str(expected)


# -- the symbolic control: parses rendered text only ---------------------
_UNIT = re.compile(r"Unit (\w+): multiply the input by (\d+), then add "
                   r"(\d+)\.")
_REF = re.compile(r"Unit (\w+): apply unit (\w+) to the input, then "
                  r"multiply by (\d+) and add (\d+)\.")
_REG = re.compile(r"Registry (\w+):\n((?:\w+: \d+\n?)+)")
_PROC = re.compile(r"Procedure (\w+): start with the input; add (\d+); if "
                   r"the result is even, halve it, otherwise multiply it by "
                   r"(\d+); then subtract (\d+)\.")
_SRC = re.compile(r"Source (\w+) states: unit (\w+) multiplies the input by "
                  r"(\d+), then adds (\d+)\.")
_PREC = re.compile(r"Precedence: where sources disagree, source (\w+) "
                   r"supersedes source (\w+)\.")
_SER = re.compile(r"Series (\w+) examples:\n((?:input \d+ -> output \d+\n?)+)")


def _template_regex(template):
    parts = re.split(r"(\{\w+\})", template)
    out = ""
    for part in parts:
        if part.startswith("{"):
            name = part[1:-1]
            out += r"(?P<%s>\w+)" % name
        else:
            out += re.escape(part)
    return re.compile(out + r"$")


_QUESTION_RES = [(w, _template_regex(t))
                 for family in TEMPLATES.values() for w, t in family.items()]


def symbolic_answer(question, docs):
    """Answer from the rendered question and documents alone."""
    units, regs, procs, sources, precs, series = {}, {}, {}, {}, [], {}
    for text in docs:
        for m in _REF.finditer(text):
            units[m.group(1)] = ("ref", m.group(2), int(m.group(3)),
                                 int(m.group(4)))
        for m in _UNIT.finditer(text):
            units[m.group(1)] = ("unit", int(m.group(2)), int(m.group(3)))
        for m in _REG.finditer(text):
            regs[m.group(1)] = {k: int(v) for k, v in re.findall(
                r"(\w+): (\d+)", m.group(2))}
        for m in _PROC.finditer(text):
            procs[m.group(1)] = tuple(int(g) for g in m.groups()[1:])
        for m in _SRC.finditer(text):
            sources[m.group(1)] = (m.group(2), int(m.group(3)),
                                   int(m.group(4)))
        for m in _PREC.finditer(text):
            precs.append((m.group(1), m.group(2)))
        for m in _SER.finditer(text):
            series[m.group(1)] = [tuple(int(v) for v in pair) for pair in
                                  re.findall(r"input (\d+) -> output (\d+)",
                                             m.group(2))]

    def apply(name, v):
        u = units[name]
        if u[0] == "ref":
            return apply(u[1], v) * u[2] + u[3]
        if name in units:
            return u[1] * v + u[2]

    for workload, regex in _QUESTION_RES:
        match = regex.match(question)
        if not match:
            continue
        f = match.groupdict()
        try:
            if workload == "lookup":
                return regs[f["reg"]][f["ent"]]
            if workload == "aggregate":
                r = regs[f["reg"]]
                return r[f["e1"]] + r[f["e2"]] + r[f["e3"]]
            if workload == "join":
                return apply(f["unit"], regs[f["reg"]][f["ent"]])
            if workload == "chain":
                v = int(f["x"])
                for k in ("u1", "u2", "u3"):
                    v = apply(f[k], v)
                return v
            if workload == "procedure":
                a, mul, s = procs[f["proc"]]
                v = int(f["x"]) + a
                v = v // 2 if v % 2 == 0 else v * mul
                return v - s
            if workload == "induction":
                ex = series[f["ser"]]
                (x1, y1), (x2, y2) = ex[0], ex[1]
                m = (y2 - y1) // (x2 - x1)
                return m * int(f["x"]) + (y1 - m * x1)
            # rule, revision, reference and conflict share one template
            # shape: a unit name and an input.
            name, v = f["unit"], int(f["x"])
            if name in units:
                return apply(name, v)
            claims = {s: c for s, c in sources.items() if c[0] == name}
            for win, lose in precs:
                if win in claims and lose in claims:
                    _, m, a = claims[win]
                    return m * v + a
        except KeyError:
            return None
    return None
