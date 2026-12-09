"""Seeded compiled worlds: documents, questions and the answer key.

Every world derives its rule families and parameters from its seed, so
parameters (and therefore answers) vary per world and per pack.  Question
inputs are unseen in the packs, question texts never repeat within a world,
each question is delivered several independent packs including confusable
siblings, composition spans two packs, revision documents carry v1/v2 text
and conflicting sources state a precedence.  The answer key records, per
question, the expected answer, the gold lines, the delivery set, a stale
answer (the superseded or losing value) and a sibling answer (the confusable
distractor value).
"""

import hashlib
import json

from . import WORKLOADS

#: Development question templates (one per workload).
DEV_TEMPLATES = {
    "rule-application":
        "Apply the stated rule where pack={pack} to input={n}.",
    "procedural-execution":
        "Execute the stated procedure where pack={pack} with input={n}.",
    "composition":
        "Apply the rule where pack={pack} to input={n}, then apply the rule "
        "where pack={other} to that result.",
    "revision":
        "Apply the current rule where pack={pack} to input={n}.",
    "conflict":
        "Sources disagree about input={n}; apply the stated precedence "
        "between pack={pack} and pack={other} and give the deciding value.",
    "induction":
        "The examples where pack={pack} follow a hidden rule; give the "
        "output for input={n}.",
}

#: Held-out question templates used by frozen runs.
HELDOUT_TEMPLATES = {
    "rule-application":
        "Compute the rule outcome for input={n} using pack={pack}.",
    "procedural-execution":
        "Run the procedure pack={pack} on input={n} and report the result.",
    "composition":
        "Feed input={n} through pack={pack} and then pack={other}; report "
        "the final value.",
    "revision":
        "State the current rule outcome where pack={pack} for input={n}.",
    "conflict":
        "For input={n}, pack={pack} and pack={other} conflict; use the "
        "stated precedence to decide the value.",
    "induction":
        "Examples of pack={pack} follow one hidden rule; what output does "
        "input={n} give?",
}


def _sha(*parts):
    """SHA-256 of the canonical JSON rendering of the given parts."""
    data = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


class _World:
    """Builds one world: documents, questions, answer key and hashes."""

    def __init__(self, seed, templates):
        self.seed = seed
        self.templates = templates
        self.documents = {}
        self.revisions = {}
        self.questions = []
        self.answer_key = []

    # -- documents ---------------------------------------------------------
    def add(self, name, text, revised=None):
        self.documents[name] = text
        if revised is not None:
            self.revisions[name] = revised

    # -- questions ---------------------------------------------------------
    def ask(self, workload, index, phase, question, expected, gold,
            delivery, stale=None, sibling=None):
        self.questions.append({"question_id": "q%03d" % index,
                               "workload": workload, "phase": phase,
                               "question": question})
        self.answer_key.append({
            "question_id": "q%03d" % index, "expected": expected,
            "gold": gold, "delivery": delivery, "stale_answer": stale,
            "sibling_answer": sibling})

    def result(self):
        return {
            "seed": self.seed,
            "documents": self.documents,
            "revisions": self.revisions,
            "questions": self.questions,
            "answer_key": self.answer_key,
            "corpus_hash": _sha(self.documents),
            "benchmark_hash": _sha(self.questions, self.answer_key),
            "packs": len(self.documents),
            "revisions_count": len(self.revisions),
        }


def _rule_line(pack, multiplier, offset):
    return "RULE pack=%s: result = (input * %d) + %d" % (
        pack, multiplier, offset)


def build_world(seed, heldout=False):
    """Build the world of one seed; parameters vary with the seed."""
    templates = HELDOUT_TEMPLATES if heldout else DEV_TEMPLATES
    world = _World(seed, templates)

    # Per-world, per-pack rule parameters (all deterministic in the seed).
    ma, aa = 2 + seed % 7, seed % 11
    mb, ab = 3 + seed % 5, (2 * seed) % 13
    mg, ag = 4 + seed % 6, (3 * seed) % 17
    pa, pb, pc = 1 + seed % 9, 2 + seed % 4, seed % 7
    pd, pe = 5 + seed % 3, (2 * seed) % 9
    mx, ax = 2 + seed % 5, seed % 9
    my, ay = 3 + seed % 6, (2 * seed) % 11
    mr, ar = 2 + seed % 4, seed % 10
    mcr, acr = 3 + seed % 5, seed % 8
    mcr2, acr2 = mcr + 1, acr + 2
    mi, ai = 2 + seed % 6, seed % 13
    mi2, ai2 = 4 + seed % 5, (3 * seed) % 11

    memo = ("MEMO: the archive files quarterly notes; packs named 'zeta' "
            "and 'eta' are out of scope.")

    # -- document inventory (14 documents per world) -----------------------
    world.add("rule-alpha.txt", _rule_line("alpha", ma, aa))
    world.add("rule-beta.txt", _rule_line("beta", mb, ab))
    world.add("rule-gamma.txt", _rule_line("gamma", mg, ag))
    # Confusable siblings: same shape, different constant -> confusable
    # answers delivered alongside the real rule.
    world.add("twin-alpha.txt", _rule_line("alpha-twin", ma, aa + 2))
    world.add("twin-beta.txt", _rule_line("beta-twin", mb, ab + 3))
    world.add("proc-steps.txt",
              "PROCEDURE pack=proc: step add %d; step multiply %d; "
              "step subtract %d" % (pa, pb, pc))
    world.add("proc-reference.txt",
              "PROCEDURE pack=proc-ref: step multiply %d; step add %d"
              % (pd, pe))
    world.add("comp-pack-x.txt", _rule_line("x", mx, ax))
    world.add("comp-pack-y.txt", _rule_line("y", my, ay))
    # Revision: v1 text now, v2 text rewritten mid-run.
    world.add("revision-source.txt", _rule_line("rev", mr, ar),
              revised=_rule_line("rev", mr + 1, ar + 4))
    # Conflicting sources with a stated precedence.
    world.add("conflict-register.txt", _rule_line("register", mcr, acr))
    world.add("conflict-annex.txt", _rule_line("annex", mcr2, acr2))
    world.add("precedence.txt",
              "PRECEDENCE: register over annex; when the two sources "
              "conflict, the register decides.")
    example_inputs = [4, 7, 11]
    example_inputs2 = [5, 9, 13]
    lines = ["example pack=ind input=%d output=%d" % (i, mi * i + ai)
             for i in example_inputs]
    lines += ["example pack=ind2 input=%d output=%d" % (i, mi2 * i + ai2)
              for i in example_inputs2]
    world.add("induction-examples.txt", "\n".join(lines) + "\n")
    world.add("memo-notes.txt", memo)

    def gold_of(name):
        return [{"document": name, "line": 1,
                 "text": world.documents[name].splitlines()[0]}]

    def ask(workload, index, phase, question, expected, gold, delivery,
            stale=None, sibling=None):
        world.ask(workload, index, phase, question, expected, gold,
                  delivery, stale, sibling)

    # Question inputs: the seed shifts them, bounded so that fresh entropy
    # seeds (up to 2**31) keep inputs in the two-digit range (seeds below
    # 50 are unchanged from the first 006.4 implementation).
    shift = seed % 50
    index = 0

    def next_index():
        nonlocal index
        index += 1
        return index

    # -- rule-application: q001..q006 --------------------------------------
    packs = [("alpha", ma, aa, "twin-alpha.txt"),
             ("beta", mb, ab, "twin-beta.txt"),
             ("gamma", mg, ag, "rule-beta.txt")]
    for i in range(6):
        n = 20 + 3 * i + shift
        pack, mult, off, extra = packs[i % 3]
        expected = str(mult * n + off)
        if pack == "alpha":
            sibling = str(ma * n + aa + 2)
        elif pack == "beta":
            sibling = str(mb * n + ab + 3)
        else:
            sibling = "UNKNOWN"
        ask("rule-application", next_index(), "initial",
            templates["rule-application"].format(pack=pack, n=n),
            expected, gold_of("rule-%s.txt" % pack),
            ["rule-%s.txt" % pack, extra, "memo-notes.txt"],
            sibling=sibling)

    # -- procedural-execution: q007..q012 -----------------------------------
    for i in range(6):
        n = 25 + 4 * i + shift
        expected = str((n + pa) * pb - pc)
        ask("procedural-execution", next_index(), "initial",
            templates["procedural-execution"].format(pack="proc", n=n),
            expected, gold_of("proc-steps.txt"),
            ["proc-steps.txt", "proc-reference.txt", "memo-notes.txt"],
            sibling=str(pd * n + pe))

    # -- composition: q013..q018 (two packs, gold spans both) --------------
    for i in range(6):
        n = 17 + 2 * i + shift
        expected = str(my * (mx * n + ax) + ay)
        ask("composition", next_index(), "initial",
            templates["composition"].format(pack="x", other="y", n=n),
            expected,
            gold_of("comp-pack-x.txt") + gold_of("comp-pack-y.txt"),
            ["comp-pack-x.txt", "comp-pack-y.txt", "rule-alpha.txt"],
            sibling="UNKNOWN")

    # -- revision: q019..q024 (three initial, store rewritten, three revised)
    for i in range(6):
        n = 30 + 5 * i + shift
        phase = "initial" if i < 3 else "revised"
        if phase == "initial":
            expected = str(mr * n + ar)
            gold = gold_of("revision-source.txt")
            stale = None
        else:
            expected = str((mr + 1) * n + ar + 4)
            # Gold text is the *revised* line, which the store will hold.
            gold = [{"document": "revision-source.txt", "line": 1,
                     "text": _rule_line("rev", mr + 1, ar + 4)}]
            stale = str(mr * n + ar)
        ask("revision", next_index(), phase,
            templates["revision"].format(pack="rev", n=n),
            expected, gold,
            ["revision-source.txt", "twin-alpha.txt", "memo-notes.txt"],
            stale=stale, sibling="UNKNOWN")

    # -- conflict: q025..q030 (precedence decides; loser is the stale value)
    for i in range(6):
        n = 22 + 3 * i + shift
        ask("conflict", next_index(), "initial",
            templates["conflict"].format(pack="register", other="annex", n=n),
            str(mcr * n + acr),
            gold_of("precedence.txt") + gold_of("conflict-register.txt"),
            ["conflict-register.txt", "conflict-annex.txt",
             "precedence.txt", "memo-notes.txt"],
            stale=str(mcr2 * n + acr2), sibling="UNKNOWN")

    # -- induction: q031..q036 (examples only, rules vary per world) --------
    for i in range(6):
        n = 40 + 6 * i + shift
        pack = "ind" if i % 2 == 0 else "ind2"
        mult, off = (mi, ai) if pack == "ind" else (mi2, ai2)
        ask("induction", next_index(), "initial",
            templates["induction"].format(pack=pack, n=n),
            str(mult * n + off), gold_of("induction-examples.txt"),
            ["induction-examples.txt", "memo-notes.txt"],
            sibling="UNKNOWN")

    return world.result()