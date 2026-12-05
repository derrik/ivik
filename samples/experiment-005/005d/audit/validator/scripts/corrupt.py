"""Adversarial test of the V4 validator (``ivik/validation/narrative.py``).

Usage: python3 corrupt.py CODE_DIR OUT_DIR [--seeds 1-10] [--per-type 30]

CODE_DIR is a checkout of the implementation under test (the original
Anvil commit 83e87af; e.g. ``git worktree add --detach DIR 83e87af``).
Fixtures are built with that code's ``build_paired`` (size 5, mutations 4,
per-category 5, all other narrative settings at their defaults) for each
seed and for families ``dev`` and ``heldout``; the v4 condition is
validated (public/v4/questions.json, private/v4/answers.json,
public/v4/corpus, private/annotations).

Each corruption type is applied independently to a fresh copy of one
fixture. A corruption counts as *detected* when ``validate_v4`` reports at
least one issue that the untouched fixture does not have. Every instance
records the issue codes, so detections that only arise incidentally (e.g.
an unrelated answer becoming inconsistent) can be told apart in the
examples. Deterministic: ``random.Random('validator-audit|<type>')``.

Writes OUT_DIR/results.json and OUT_DIR/results.txt.
"""
import copy
import json
import os
import random
import re
import sys
import tempfile


def load_code(code_dir):
    sys.path.insert(0, os.path.abspath(code_dir))
    from ivik.narrative.paired import build_paired
    from ivik.narrative.render import NarrativeSettings
    from ivik.validation.narrative import validate_v4
    return build_paired, NarrativeSettings, validate_v4


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build_fixture(build_paired, settings_cls, seed, families, tmp):
    out = os.path.join(tmp, "s%d-%s" % (seed, families))
    build_paired(out, seed, 5, 4, 5, settings_cls(families=families))
    corpus = os.path.join(out, "public", "v4", "corpus")
    documents = {}
    for name in sorted(os.listdir(corpus)):
        with open(os.path.join(corpus, name), encoding="utf-8") as handle:
            documents[name] = handle.read()
    ann = {n: read_json(os.path.join(out, "private", "annotations", n + ".json"))
           for n in ("entities", "claims", "evidence")}
    return {"seed": seed, "families": families,
            "questions": read_json(os.path.join(out, "public", "v4", "questions.json")),
            "answers": read_json(os.path.join(out, "private", "v4", "answers.json")),
            "documents": documents, "annotations": ann}


# ---------------------------------------------------------------- helpers

def ents(fx):
    return {e["id"]: e for e in fx["annotations"]["entities"]}


def claims_by_id(fx):
    return {c["claim_id"]: c for c in fx["annotations"]["claims"]}


def available(fx):
    return [a for a in fx["answers"] if a["available"]]


def proof_claims(fx, predicate_filter=None, entity_object=None):
    """(answer, claim) pairs for claims in proofs of available answers."""
    cb, en = claims_by_id(fx), ents(fx)
    out = []
    for a in available(fx):
        for cid in a["proof"]:
            c = cb[cid]
            if predicate_filter and not predicate_filter(c):
                continue
            if entity_object is True and c["object"] not in en:
                continue
            if entity_object is False and c["object"] in en:
                continue
            out.append((a, c))
    return out


def same_type_other(fx, entity_id, rng):
    en = ents(fx)
    t = en[entity_id]["type"]
    others = [e for e in en if en[e]["type"] == t and e != entity_id]
    return rng.choice(others) if others else None


def set_line(fx, doc, line_no, new_line):
    lines = fx["documents"][doc].split("\n")
    lines[line_no - 1] = new_line
    fx["documents"][doc] = "\n".join(lines)


def get_line(fx, doc, line_no):
    return fx["documents"][doc].split("\n")[line_no - 1]


def evidence_of(fx, cid):
    return [e for e in fx["annotations"]["evidence"] if e["claim_id"] == cid]


def rewrite_span(fx, item, new_text):
    """Replace ``item``'s sentence in its line and shift every span after it."""
    doc, ln = item["document"], item["line"]
    line = get_line(fx, doc, ln)
    start, end = item["start"], item["end"]
    assert line[start:end] == item["text"]
    delta = len(new_text) - (end - start)
    set_line(fx, doc, ln, line[:start] + new_text + line[end:])
    for other in fx["annotations"]["evidence"]:
        if other["document"] == doc and other["line"] == ln and other is not item \
                and other["start"] >= end:
            other["start"] += delta
            other["end"] += delta
    for other in fx["annotations"]["evidence"]:
        if other["document"] == doc and other["line"] == ln and other["start"] == start \
                and other["end"] == end:
            other["text"] = new_text
            other["end"] = start + len(new_text)


LITERALS = {
    "occupation": ["pilot", "engineer", "diplomat", "merchant", "scholar", "soldier",
                   "physician", "smuggler", "archivist", "navigator"],
    "climate": ["temperate", "tundra", "jungle", "desert", "oceanic", "arid", "volcanic"],
    "star": ["red dwarf", "yellow dwarf", "white dwarf", "blue giant", "binary pair",
             "neutron star"],
    "settlement_kind": ["outpost", "citadel", "colony", "port", "township"],
    "holds_office": ["Keeper of Charts", "Chief Registrar", "First Surveyor",
                     "Harbour Warden", "Senior Magistrate", "Master of Coin"],
}
# Predicates that take an entity object of a given type, for predicate swaps.
SWAP_PREDICATE = {"lives_in": "born_in", "born_in": "lives_in",
                  "member_of": "led_by", "controlled_by": "member_of",
                  "located_on": "in_system", "in_system": "located_on",
                  "led_by": "member_of", "member_of_institution": "located_in",
                  "located_in": "member_of_institution",
                  "sponsored_by": "discovered", "discovered": "sponsored_by",
                  "occupation": "settlement_kind", "climate": "star",
                  "star": "climate", "settlement_kind": "occupation",
                  "holds_office": "occupation", "alias": "occupation"}

QUESTION_REWORDS = [  # (regex, replacement): change the relation asked about
    (r"\blive\b", "work"), (r"\blives\b", "works"), (r"\bliving\b", "working"),
    (r"\bborn\b", "buried"), (r"\bbirthplace\b", "burial place"),
    (r"\bcontrols\b", "trades with"), (r"\bcontrol\b", "trade"),
    (r"\bleads\b", "opposes"), (r"\bleader\b", "rival"), (r"\bheads\b", "opposes"),
    (r"\boccupation\b", "hobby"), (r"\bclimate\b", "population"),
    (r"\bstar\b", "moon"), (r"\bplanet\b", "moon"), (r"\bfaction\b", "guild"),
    (r"\boffice\b", "nickname"), (r"\binstitution\b", "rival institution"),
    (r"\bsponsored\b", "opposed"), (r"\bdiscover\b", "lose"),
    (r"\bdiscovered\b", "lost"), (r"\bmember\b", "critic"),
    (r"\bbelong\b", "object"), (r"\blocated\b", "unknown"),
]


# ------------------------------------------------------------ corruptions
# Each takes (fx, rng) and mutates fx; returns a short description or None
# if not applicable to this fixture.

def c_claim_subject_swap(fx, rng):
    pairs = proof_claims(fx, lambda c: c["predicate"] != "alias")
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = same_type_other(fx, c["subject"], rng)
    if not new:
        return None
    desc = "%s subject %s -> %s (proof of %s)" % (c["claim_id"], c["subject"], new, a["id"])
    c["subject"] = new
    return desc


def c_claim_object_swap_entity(fx, rng):
    pairs = proof_claims(fx, entity_object=True)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = same_type_other(fx, c["object"], rng)
    if not new:
        return None
    desc = "%s object %s -> %s" % (c["claim_id"], c["object"], new)
    c["object"] = new
    return desc


def c_claim_object_swap_literal(fx, rng):
    pairs = proof_claims(fx, lambda c: c["predicate"] in LITERALS)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = rng.choice([v for v in LITERALS[c["predicate"]] if v != c["object"]])
    desc = "%s %s object %r -> %r" % (c["claim_id"], c["predicate"], c["object"], new)
    c["object"] = new
    return desc


def c_claim_predicate_change(fx, rng):
    pairs = proof_claims(fx, lambda c: c["predicate"] in SWAP_PREDICATE)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = SWAP_PREDICATE[c["predicate"]]
    desc = "%s predicate %s -> %s" % (c["claim_id"], c["predicate"], new)
    c["predicate"] = new
    return desc


def c_direction_reverse(fx, rng):
    en = ents(fx)
    pairs = proof_claims(fx, lambda c: c["subject"] in en, entity_object=True)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    desc = "%s %s(%s, %s) reversed" % (c["claim_id"], c["predicate"], c["subject"], c["object"])
    c["subject"], c["object"] = c["object"], c["subject"]
    return desc


def c_proof_replace_other(fx, rng):
    av = [a for a in available(fx) if a["proof"]]
    if len(av) < 2:
        return None
    a, b = rng.sample(av, 2)
    if a["proof"] == b["proof"]:
        return None
    desc = "%s proof <- proof of %s (expected unchanged)" % (a["id"], b["id"])
    a["proof"] = list(b["proof"])
    return desc


def c_proof_replace_consistent(fx, rng):
    """Proof AND expected/accepted from another question; question text unchanged."""
    av = [a for a in available(fx) if a["proof"]]
    if len(av) < 2:
        return None
    a, b = rng.sample(av, 2)
    if a["expected"] == b["expected"] and a["proof"] == b["proof"]:
        return None
    desc = "%s proof/expected/accepted <- %s (%r -> %r)" % (a["id"], b["id"], a["expected"], b["expected"])
    a["proof"] = list(b["proof"])
    a["expected"] = b["expected"]
    a["accepted"] = list(b["accepted"])
    return desc


def c_proof_remove_claim(fx, rng):
    av = [a for a in available(fx) if len(a["proof"]) >= 2]
    if not av:
        return None
    a = rng.choice(av)
    k = rng.randrange(len(a["proof"]) - 1)  # keep the final claim
    desc = "%s proof drop %s (of %d)" % (a["id"], a["proof"][k], len(a["proof"]))
    del a["proof"][k]
    return desc


def c_proof_remove_final(fx, rng):
    av = [a for a in available(fx) if len(a["proof"]) >= 2]
    if not av:
        return None
    a = rng.choice(av)
    desc = "%s proof drop final %s" % (a["id"], a["proof"][-1])
    a["proof"] = a["proof"][:-1]
    return desc


def c_proof_reorder(fx, rng):
    av = [a for a in available(fx) if len(a["proof"]) >= 2 and len(set(a["proof"])) >= 2]
    if not av:
        return None
    a = rng.choice(av)
    desc = "%s proof reversed" % a["id"]
    a["proof"] = list(reversed(a["proof"]))
    return desc


def c_question_entity_swap(fx, rng):
    en = ents(fx)
    names = sorted(((e["name"], i) for i, e in en.items()), key=lambda x: -len(x[0]))
    cands = []
    for q in fx["questions"]:
        for name, eid in names:
            if name in q["question"]:
                cands.append((q, name, eid))
                break
    if not cands:
        return None
    q, name, eid = rng.choice(cands)
    new = same_type_other(fx, eid, rng)
    if not new:
        return None
    desc = "%s: %r -> %r" % (q["id"], name, en[new]["name"])
    q["question"] = q["question"].replace(name, en[new]["name"])
    return desc


def c_question_predicate_wording(fx, rng):
    cands = []
    for q in fx["questions"]:
        for pattern, repl in QUESTION_REWORDS:
            if re.search(pattern, q["question"]):
                cands.append((q, pattern, repl))
                break
    if not cands:
        return None
    q, pattern, repl = rng.choice(cands)
    old = q["question"]
    q["question"] = re.sub(pattern, repl, old, count=1)
    return "%s: %r -> %r" % (q["id"], old, q["question"])


def c_question_asof_change(fx, rng):
    q = rng.choice(fx["questions"])
    years = sorted({int(t.split("\n")[1].split(":")[1]) for t in fx["documents"].values()})
    options = [y for y in range(min(years), max(years) + 2) if y != q["as_of"]]
    new = rng.choice(options)
    desc = "%s as_of %d -> %d (question text unchanged)" % (q["id"], q["as_of"], new)
    q["as_of"] = new
    return desc


def c_question_asof_and_text(fx, rng):
    """as_of changed in both the JSON field and the year printed in the question."""
    cands = [q for q in fx["questions"] if re.search(r"year %d\b" % q["as_of"], q["question"])]
    if not cands:
        return None
    q = rng.choice(cands)
    new = max(0, q["as_of"] - rng.randint(1, 4)) if rng.random() < 0.5 else q["as_of"] + rng.randint(1, 3)
    if new == q["as_of"]:
        new = q["as_of"] + 1
    desc = "%s as_of %d -> %d (text and field)" % (q["id"], q["as_of"], new)
    q["question"] = re.sub(r"year %d\b" % q["as_of"], "year %d" % new, q["question"])
    q["as_of"] = new
    return desc


def c_flip_available_to_unknown(fx, rng):
    av = available(fx)
    if not av:
        return None
    a = rng.choice(av)
    desc = "%s (%s) %r -> unknown, available false, accepted []" % (a["id"], a["category"], a["expected"])
    a.update(expected="unknown", available=False, accepted=[])
    return desc


def _plausible_value(fx, rng):
    en = ents(fx)
    e = rng.choice([e for e in en.values() if e["type"] in ("settlement", "faction", "character")])
    return e


def c_flip_unavailable_to_available_restricted(fx, rng):
    un = [a for a in fx["answers"] if not a["available"]
          and a["category"] in ("unanswerable", "false_premise")]
    if not un:
        return None
    a = rng.choice(un)
    e = _plausible_value(fx, rng)
    desc = "%s (%s) unknown -> %r available" % (a["id"], a["category"], e["name"])
    a.update(expected=e["name"], available=True, accepted=[e["name"]] + e["aliases"])
    return desc


def c_flip_unavailable_to_available_other(fx, rng):
    """Unavailable answers outside unanswerable/false_premise (disambiguation,
    composition near-misses, contradictions) made available; proof kept."""
    un = [a for a in fx["answers"] if not a["available"]
          and a["category"] not in ("unanswerable", "false_premise")]
    if not un:
        return None
    a = rng.choice(un)
    e = _plausible_value(fx, rng)
    desc = "%s (%s, proof %d claims) unknown -> %r available" % (a["id"], a["category"], len(a["proof"]), e["name"])
    a.update(expected=e["name"], available=True, accepted=[e["name"]] + e["aliases"])
    return desc


def c_flip_unavailable_to_available_with_proof(fx, rng):
    """Unavailable -> available with expected and proof taken from an
    available answer (a supported proof that answers a different question)."""
    un = [a for a in fx["answers"] if not a["available"]
          and a["category"] not in ("unanswerable", "false_premise")]
    av = [a for a in available(fx) if a["proof"]]
    if not un or not av:
        return None
    a, b = rng.choice(un), rng.choice(av)
    desc = "%s (%s) unknown -> %r with proof of %s" % (a["id"], a["category"], b["expected"], b["id"])
    a.update(expected=b["expected"], available=True, accepted=list(b["accepted"]),
             proof=list(b["proof"]))
    return desc


def c_expected_swap(fx, rng):
    en = ents(fx)
    by_name = {e["name"]: e for e in en.values()}
    av = [a for a in available(fx) if a["expected"] in by_name]
    if not av:
        return None
    a = rng.choice(av)
    e = by_name[a["expected"]]
    new = same_type_other(fx, e["id"], rng)
    if not new:
        return None
    desc = "%s expected %r -> %r" % (a["id"], a["expected"], en[new]["name"])
    a["expected"] = en[new]["name"]
    a["accepted"] = [en[new]["name"]] + en[new]["aliases"]
    return desc


def c_expected_only(fx, rng):
    """expected changed but accepted left as is."""
    en = ents(fx)
    by_name = {e["name"]: e for e in en.values()}
    av = [a for a in available(fx) if a["expected"] in by_name]
    if not av:
        return None
    a = rng.choice(av)
    new = same_type_other(fx, by_name[a["expected"]]["id"], rng)
    if not new:
        return None
    desc = "%s expected only %r -> %r" % (a["id"], a["expected"], en[new]["name"])
    a["expected"] = en[new]["name"]
    return desc


def c_modality_weak_to_asserted(fx, rng):
    items = [e for e in fx["annotations"]["evidence"]
             if e["modality"] in ("hedged", "quoted", "disputed")]
    if not items:
        return None
    e = rng.choice(items)
    desc = "%s %s %s:%d -> asserted (text %r)" % (e["claim_id"], e["modality"], e["document"], e["line"], e["text"][:60])
    e["modality"], e["polarity"] = "asserted", "positive"
    return desc


def c_modality_denied_to_asserted(fx, rng):
    items = [e for e in fx["annotations"]["evidence"] if e["modality"] == "denied"]
    if not items:
        return None
    e = rng.choice(items)
    desc = "%s denied -> asserted (text %r)" % (e["claim_id"], e["text"][:60])
    e["modality"], e["polarity"] = "asserted", "positive"
    return desc


def c_modality_asserted_to_hedged(fx, rng):
    pairs = proof_claims(fx)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    items = [e for e in evidence_of(fx, c["claim_id"]) if e["modality"] == "asserted"]
    if not items:
        return None
    for e in items:  # every asserted item of the claim
        e["modality"] = "hedged"
    return "%s (proof of %s): %d asserted items -> hedged, text unchanged" % (c["claim_id"], a["id"], len(items))


def c_modality_asserted_to_hedged_one(fx, rng):
    """One asserted item of a proof claim -> hedged (other groups may remain)."""
    pairs = proof_claims(fx)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    items = [e for e in evidence_of(fx, c["claim_id"]) if e["modality"] == "asserted"]
    if not items:
        return None
    e = rng.choice(items)
    e["modality"] = "hedged"
    return "%s one item %s:%d -> hedged (of %d asserted)" % (c["claim_id"], e["document"], e["line"], len(items))


def c_polarity_flip(fx, rng):
    pairs = proof_claims(fx)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    items = evidence_of(fx, c["claim_id"])
    e = rng.choice(items)
    e["polarity"] = "negative" if e["polarity"] == "positive" else "positive"
    return "%s %s:%d polarity -> %s (modality %s)" % (c["claim_id"], e["document"], e["line"], e["polarity"], e["modality"])


def c_year_line_later(fx, rng):
    pairs = proof_claims(fx)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    q = {q["id"]: q for q in fx["questions"]}[a["id"]]
    items = evidence_of(fx, c["claim_id"])
    doc = rng.choice(items)["document"]
    text = fx["documents"][doc].split("\n")
    old = int(text[1].split(":")[1])
    new = max(old, q["as_of"]) + rng.randint(1, 3)
    text[1] = "Year: %d" % new
    fx["documents"][doc] = "\n".join(text)
    return "%s Year %d -> %d (evidence of %s, %s as_of %d)" % (doc, old, new, c["claim_id"], a["id"], q["as_of"])


def c_year_line_any(fx, rng):
    doc = rng.choice(sorted(fx["documents"]))
    text = fx["documents"][doc].split("\n")
    old = int(text[1].split(":")[1])
    new = old + rng.choice((-3, -2, -1, 1, 2, 3))
    if new < 0:
        new = old + 2
    text[1] = "Year: %d" % new
    fx["documents"][doc] = "\n".join(text)
    return "%s Year %d -> %d (random document)" % (doc, old, new)


def c_year_line_earlier(fx, rng):
    """A later document re-dated earlier: its contents become visible too early."""
    docs = [d for d, t in fx["documents"].items() if int(t.split("\n")[1].split(":")[1]) >= 2]
    if not docs:
        return None
    doc = rng.choice(docs)
    text = fx["documents"][doc].split("\n")
    old = int(text[1].split(":")[1])
    text[1] = "Year: 0"
    fx["documents"][doc] = "\n".join(text)
    return "%s Year %d -> 0" % (doc, old)


def c_effective_from_change(fx, rng):
    pairs = proof_claims(fx, lambda c: c["valid_from"] > 0 or True)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    items = evidence_of(fx, c["claim_id"])
    e = rng.choice(items)
    old = e["effective_from"] or 0
    new = old + rng.randint(1, 6)
    e["effective_from"] = new
    return "%s %s:%d effective_from %s -> %d" % (c["claim_id"], e["document"], e["line"], old, new)


def c_effective_from_any(fx, rng):
    e = rng.choice(fx["annotations"]["evidence"])
    old = e["effective_from"] or 0
    e["effective_from"] = max(0, old + rng.choice((-3, -2, -1, 1, 2, 3)))
    return "%s %s:%d effective_from %s -> %s (random item)" % (e["claim_id"], e["document"], e["line"], old, e["effective_from"])


def c_published_change(fx, rng):
    e = rng.choice(fx["annotations"]["evidence"])
    old = e["published"]
    e["published"] = old + rng.randint(1, 5)
    return "%s published %s -> %s" % (e["claim_id"], old, e["published"])


def c_claim_valid_from_change(fx, rng):
    pairs = proof_claims(fx)
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    old = c["valid_from"]
    c["valid_from"] = old + rng.randint(1, 5)
    return "%s claims.json valid_from %s -> %s" % (c["claim_id"], old, c["valid_from"])


def _proof_item(fx, rng, need=None):
    pairs = proof_claims(fx)
    rng.shuffle(pairs)
    for a, c in pairs:
        items = [e for e in evidence_of(fx, c["claim_id"]) if e["modality"] == "asserted"]
        items = [e for e in items if need is None or need(e, c)]
        if items:
            return a, c, rng.choice(items)
    return None


def c_span_negated(fx, rng):
    """Sentence rewritten to deny the relation; annotation text/offsets updated."""
    found = _proof_item(fx, rng)
    if not found:
        return None
    a, c, e = found
    t = e["text"]
    new = "It was never true that " + t[:1].lower() + t[1:]
    rewrite_span(fx, e, new)
    return "%s %s:%d %r -> %r" % (c["claim_id"], e["document"], e["line"], t[:50], new[:70])


def _name_in(text, names):
    return next((n for n in names if n and n in text), None)


def c_span_relation_rewritten(fx, rng):
    """Sentence replaced by a different relation between the same names."""
    en = ents(fx)

    def has_both(e, c):
        sn = [en[c["subject"]]["name"]] + en[c["subject"]]["aliases"] if c["subject"] in en else []
        on = ([en[c["object"]]["name"]] + en[c["object"]]["aliases"]) if c["object"] in en else [str(c["object"])]
        return _name_in(e["text"], on) is not None
    found = _proof_item(fx, rng, has_both)
    if not found:
        return None
    a, c, e = found
    sn = ([en[c["subject"]]["name"]] + en[c["subject"]]["aliases"]) if c["subject"] in en else []
    on = ([en[c["object"]]["name"]] + en[c["object"]]["aliases"]) if c["object"] in en else [str(c["object"])]
    s_name = _name_in(e["text"], sn)
    o_name = _name_in(e["text"], on)
    if s_name:
        new = "%s once wrote a short essay that mentions %s in passing." % (s_name, o_name)
    else:
        new = "A footnote mentions %s without saying anything more." % o_name
    t = e["text"]
    rewrite_span(fx, e, new)
    return "%s %s %s:%d %r -> %r" % (c["claim_id"], c["predicate"], e["document"], e["line"], t[:50], new[:80])


def c_span_object_replaced(fx, rng):
    """Sentence's object name replaced by another same-type entity, in the
    document and annotation text (claims.json still names the old object)."""
    en = ents(fx)
    found = _proof_item(fx, rng, lambda e, c: c["object"] in en and en[c["object"]]["name"] in e["text"])
    if not found:
        return None
    a, c, e = found
    new_ent = same_type_other(fx, c["object"], rng)
    if not new_ent:
        return None
    t = e["text"]
    new = t.replace(en[c["object"]]["name"], en[new_ent]["name"])
    rewrite_span(fx, e, new)
    return "%s %s:%d object name %r -> %r in text" % (c["claim_id"], e["document"], e["line"], en[c["object"]]["name"], en[new_ent]["name"])


def c_span_subject_replaced(fx, rng):
    en = ents(fx)
    found = _proof_item(fx, rng, lambda e, c: c["subject"] in en and en[c["subject"]]["name"] in e["text"])
    if not found:
        return None
    a, c, e = found
    new_ent = same_type_other(fx, c["subject"], rng)
    if not new_ent:
        return None
    t = e["text"]
    new = t.replace(en[c["subject"]]["name"], en[new_ent]["name"])
    rewrite_span(fx, e, new)
    return "%s %s:%d subject name %r -> %r in text" % (c["claim_id"], e["document"], e["line"], en[c["subject"]]["name"], en[new_ent]["name"])


def c_span_literal_replaced(fx, rng):
    found = _proof_item(fx, rng, lambda e, c: c["predicate"] in LITERALS and str(c["object"]) in e["text"])
    if not found:
        return None
    a, c, e = found
    new_val = rng.choice([v for v in LITERALS[c["predicate"]] if v != c["object"]])
    t = e["text"]
    new = t.replace(str(c["object"]), new_val)
    rewrite_span(fx, e, new)
    return "%s %s %s:%d %r -> %r in text" % (c["claim_id"], c["predicate"], e["document"], e["line"], c["object"], new_val)


def c_span_text_only(fx, rng):
    """Document sentence changed, annotation NOT updated (control: AC13)."""
    found = _proof_item(fx, rng)
    if not found:
        return None
    a, c, e = found
    line = get_line(fx, e["document"], e["line"])
    t = e["text"]
    new = "It was never true that " + t[:1].lower() + t[1:]
    set_line(fx, e["document"], e["line"], line[:e["start"]] + new + line[e["end"]:])
    return "%s %s:%d text changed, annotation unchanged" % (c["claim_id"], e["document"], e["line"])


def c_support_group_merge(fx, rng):
    groups = {}
    for e in fx["annotations"]["evidence"]:
        groups.setdefault(e["claim_id"], set()).add(e["support_group"])
    cands = [cid for cid, g in groups.items() if len(g) >= 2]
    if not cands:
        return None
    cid = rng.choice(sorted(cands))
    g = sorted(groups[cid])
    for e in evidence_of(fx, cid):
        e["support_group"] = g[0]
    return "%s groups %s merged into %s (now jointly required)" % (cid, g, g[0])


def c_support_group_split(fx, rng):
    groups = {}
    for e in fx["annotations"]["evidence"]:
        groups.setdefault((e["claim_id"], e["support_group"]), []).append(e)
    cands = [k for k, v in groups.items() if len(v) >= 2]
    if not cands:
        return None
    key = rng.choice(sorted(cands))
    items = groups[key]
    top = max(e["support_group"] for e in evidence_of(fx, key[0]))
    for k, e in enumerate(items):
        e["support_group"] = top + 1 + k
    return "%s group %s (%d items) split into singletons" % (key[0], key[1], len(items))


def c_alias_corrupt(fx, rng):
    en = ents(fx)
    with_alias = [e for e in en.values() if e["aliases"]]
    if not with_alias:
        return None
    e = rng.choice(with_alias)
    old = e["aliases"][0]
    e["aliases"][0] = "Zorquat" + str(rng.randint(10, 99))
    return "%s alias %r -> %r (entities.json only)" % (e["id"], old, e["aliases"][0])


def c_alias_swap(fx, rng):
    en = ents(fx)
    with_alias = [e for e in en.values() if e["aliases"]]
    if len(with_alias) < 2:
        return None
    a, b = rng.sample(with_alias, 2)
    a["aliases"], b["aliases"] = b["aliases"], a["aliases"]
    for claim in fx["annotations"]["claims"]:
        if claim["predicate"] == "alias" and claim["subject"] in (a["id"], b["id"]):
            claim["subject"] = b["id"] if claim["subject"] == a["id"] else a["id"]
    for ans in fx["answers"]:
        for ent in (a, b):
            if ans["expected"] == ent["name"]:
                ans["accepted"] = [ent["name"]] + ent["aliases"]
    return "aliases of %s and %s swapped in entities, alias claims and accepted lists" % (a["id"], b["id"])


def c_distractor_false_claim(fx, rng):
    en = ents(fx)
    chars = [e for e in en.values() if e["type"] == "character"]
    setts = [e for e in en.values() if e["type"] == "settlement"]
    who, where = rng.choice(chars), rng.choice(setts)
    doc = rng.choice(sorted(fx["documents"]))
    text = fx["documents"][doc].rstrip("\n")
    fx["documents"][doc] = text + "\n\n%s lives in %s.\n" % (who["name"], where["name"])
    return "appended %r to %s (no annotation)" % ("%s lives in %s." % (who["name"], where["name"]), doc)


def c_distractor_contradiction(fx, rng):
    """A new unannotated sentence contradicting a proof claim, in an early doc."""
    en = ents(fx)
    pairs = proof_claims(fx, lambda c: c["predicate"] == "lives_in")
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    other = same_type_other(fx, c["object"], rng)
    doc = min(fx["documents"], key=lambda d: int(fx["documents"][d].split("\n")[1].split(":")[1]))
    sentence = "%s lives in %s." % (en[c["subject"]]["name"], en[other]["name"])
    fx["documents"][doc] = fx["documents"][doc].rstrip("\n") + "\n\n" + sentence + "\n"
    return "appended %r to %s, contradicting %s (proof of %s)" % (sentence, doc, c["claim_id"], a["id"])


def c_leaked_claim_id(fx, rng):
    doc = rng.choice(sorted(fx["documents"]))
    cid = rng.choice(fx["annotations"]["claims"])["claim_id"]
    fx["documents"][doc] = fx["documents"][doc].rstrip("\n") + "\n\nSee %s.\n" % cid
    return "claim id %s appended to %s" % (cid, doc)


def c_leaked_entity_id(fx, rng):
    doc = rng.choice(sorted(fx["documents"]))
    eid = rng.choice(fx["annotations"]["entities"])["id"]
    fx["documents"][doc] = fx["documents"][doc].rstrip("\n") + "\n\nRef %s.\n" % eid
    return "entity id %s appended to %s" % (eid, doc)


def c_leaked_family_name(fx, rng):
    doc = rng.choice(sorted(fx["documents"]))
    fam = rng.choice(["dev-plain", "dev-narrative", "held-archival", "held-gazette"])
    fx["documents"][doc] = fx["documents"][doc].rstrip("\n") + "\n\nStyle: %s.\n" % fam
    return "family name %s appended to %s" % (fam, doc)


def c_leaked_answer_in_question(fx, rng):
    av = available(fx)
    if not av:
        return None
    a = rng.choice(av)
    q = {q["id"]: q for q in fx["questions"]}[a["id"]]
    q["question"] = q["question"].rstrip("?") + " (answer: %s)?" % a["expected"]
    return "%s answer appended to public question text" % a["id"]


def c_extra_public_key(fx, rng):
    q = rng.choice(fx["questions"])
    q["proof"] = ["clm-0001"]
    return "%s public question gets key 'proof'" % q["id"]


def c_category_relabel(fx, rng):
    av = [a for a in available(fx) if a["category"] not in ("unanswerable", "false_premise")]
    if not av:
        return None
    a = rng.choice(av)
    q = {q["id"]: q for q in fx["questions"]}[a["id"]]
    new = rng.choice([c for c in ("alias", "temporal", "composition", "direct") if c != a["category"]])
    desc = "%s category %s -> %s (answers and questions)" % (a["id"], a["category"], new)
    a["category"] = new
    q["category"] = new
    return desc


def c_consistent_wrong_literal(fx, rng):
    """claims.json object AND the answer key changed together (literal
    object); document text unchanged."""
    pairs = proof_claims(fx, lambda c: c["predicate"] in LITERALS)
    pairs = [(a, c) for a, c in pairs if a["proof"][-1] == c["claim_id"]]
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = rng.choice([v for v in LITERALS[c["predicate"]] if v != c["object"]])
    for other in fx["answers"]:  # every answer resting on this claim
        if other["available"] and other["proof"] and other["proof"][-1] == c["claim_id"] \
                and other["category"] != "reverse":
            other["expected"] = new
            other["accepted"] = [new]
    desc = "%s %s %r -> %r in claims.json and answers.json; text unchanged" % (c["claim_id"], c["predicate"], c["object"], new)
    c["object"] = new
    return desc


def c_consistent_wrong_entity(fx, rng):
    """claims.json entity object AND answer key changed together; the new
    object's name is put into the evidence span (annotation text only?) no -
    the document is unchanged; only claims+answers."""
    en = ents(fx)
    pairs = proof_claims(fx, entity_object=True)
    pairs = [(a, c) for a, c in pairs if a["proof"][-1] == c["claim_id"]
             and a["category"] != "reverse"]
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = same_type_other(fx, c["object"], rng)
    if not new:
        return None
    for other in fx["answers"]:
        if other["available"] and other["proof"] and other["proof"][-1] == c["claim_id"] \
                and other["category"] != "reverse":
            other["expected"] = en[new]["name"]
            other["accepted"] = [en[new]["name"]] + en[new]["aliases"]
    desc = "%s object %s -> %s in claims.json and answers.json; text unchanged" % (c["claim_id"], c["object"], new)
    c["object"] = new
    return desc


def c_consistent_wrong_entity_in_sentence(fx, rng):
    """Entity object changed in claims.json and answers.json, and the new
    object's name happens to appear in the same evidence sentence (another
    entity mentioned there), so the name check passes."""
    en = ents(fx)
    pairs = proof_claims(fx, entity_object=True)
    pairs = [(a, c) for a, c in pairs if a["proof"][-1] == c["claim_id"]
             and a["category"] != "reverse"]
    rng.shuffle(pairs)
    for a, c in pairs:
        items = evidence_of(fx, c["claim_id"])
        joined = " ".join(e["text"] for e in items)
        others = [i for i, e in en.items() if i not in (c["subject"], c["object"])
                  and e["type"] == en[c["object"]]["type"] and e["name"] in joined]
        if not others:
            continue
        new = others[0]
        for other in fx["answers"]:
            if other["available"] and other["proof"] and other["proof"][-1] == c["claim_id"] \
                    and other["category"] != "reverse":
                other["expected"] = en[new]["name"]
                other["accepted"] = [en[new]["name"]] + en[new]["aliases"]
        desc = "%s object %s -> %s (named in the same sentence)" % (c["claim_id"], c["object"], new)
        c["object"] = new
        return desc
    return None


def c_consistent_wrong_subject(fx, rng):
    """claims.json subject changed (question still asks about old subject):
    every claim of the old subject+predicate moved to a new subject, answer keys unchanged."""
    pairs = proof_claims(fx, lambda c: c["predicate"] not in ("alias",))
    if not pairs:
        return None
    a, c = rng.choice(pairs)
    new = same_type_other(fx, c["subject"], rng)
    if not new:
        return None
    old = c["subject"]
    moved = 0
    for claim in fx["annotations"]["claims"]:
        if claim["predicate"] == c["predicate"] and claim["subject"] in (old, new):
            claim["subject"] = new if claim["subject"] == old else old
            moved += 1
    return "claims of (%s|%s, %s) exchanged (%d claims); text and answers unchanged" % (old, new, c["predicate"], moved)


CORRUPTIONS = [
    ("claim_subject_swap", c_claim_subject_swap),
    ("claim_object_swap_entity", c_claim_object_swap_entity),
    ("claim_object_swap_literal", c_claim_object_swap_literal),
    ("claim_predicate_change", c_claim_predicate_change),
    ("claim_direction_reverse", c_direction_reverse),
    ("claim_valid_from_change", c_claim_valid_from_change),
    ("proof_replace_other", c_proof_replace_other),
    ("proof_replace_consistent", c_proof_replace_consistent),
    ("proof_remove_intermediate", c_proof_remove_claim),
    ("proof_remove_final", c_proof_remove_final),
    ("proof_reorder", c_proof_reorder),
    ("question_entity_swap", c_question_entity_swap),
    ("question_predicate_wording", c_question_predicate_wording),
    ("question_asof_field_only", c_question_asof_change),
    ("question_asof_field_and_text", c_question_asof_and_text),
    ("question_category_relabel", c_category_relabel),
    ("question_answer_leak", c_leaked_answer_in_question),
    ("question_extra_public_key", c_extra_public_key),
    ("answer_available_to_unknown", c_flip_available_to_unknown),
    ("answer_unknown_to_available_unanswerable_cats", c_flip_unavailable_to_available_restricted),
    ("answer_unknown_to_available_other_cats", c_flip_unavailable_to_available_other),
    ("answer_unknown_to_available_with_proof", c_flip_unavailable_to_available_with_proof),
    ("answer_expected_and_accepted_swap", c_expected_swap),
    ("answer_expected_only_swap", c_expected_only),
    ("evidence_weak_to_asserted", c_modality_weak_to_asserted),
    ("evidence_denied_to_asserted", c_modality_denied_to_asserted),
    ("evidence_asserted_to_hedged_all", c_modality_asserted_to_hedged),
    ("evidence_asserted_to_hedged_one", c_modality_asserted_to_hedged_one),
    ("evidence_polarity_flip", c_polarity_flip),
    ("evidence_effective_from_proof", c_effective_from_change),
    ("evidence_effective_from_random", c_effective_from_any),
    ("evidence_published_field", c_published_change),
    ("document_year_later_proof", c_year_line_later),
    ("document_year_random", c_year_line_any),
    ("document_year_to_zero", c_year_line_earlier),
    ("span_text_only_control", c_span_text_only),
    ("span_negated_consistent", c_span_negated),
    ("span_relation_rewritten_consistent", c_span_relation_rewritten),
    ("span_object_name_replaced_consistent", c_span_object_replaced),
    ("span_subject_name_replaced_consistent", c_span_subject_replaced),
    ("span_literal_replaced_consistent", c_span_literal_replaced),
    ("support_group_merge", c_support_group_merge),
    ("support_group_split", c_support_group_split),
    ("alias_renamed_entities_only", c_alias_corrupt),
    ("alias_swapped_consistent", c_alias_swap),
    ("distractor_false_claim", c_distractor_false_claim),
    ("distractor_contradicts_proof", c_distractor_contradiction),
    ("leak_claim_id", c_leaked_claim_id),
    ("leak_entity_id", c_leaked_entity_id),
    ("leak_family_name", c_leaked_family_name),
    ("consistent_wrong_literal_claim_and_answer", c_consistent_wrong_literal),
    ("consistent_wrong_entity_claim_and_answer", c_consistent_wrong_entity),
    ("consistent_wrong_entity_named_in_sentence", c_consistent_wrong_entity_in_sentence),
    ("consistent_wrong_subject_exchange", c_consistent_wrong_subject),
]


def issues_of(validate_v4, fx):
    lines, ok = validate_v4(fx["questions"], fx["answers"], fx["documents"], fx["annotations"])
    return {tuple(l.split()[1:3]) for l in lines if l.startswith("ISSUE ")}, lines[0]


def parse_seeds(text):
    if "-" in text:
        lo, hi = text.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in text.split(",")]


def main(argv):
    code_dir, out_dir = argv[0], argv[1]
    seeds = parse_seeds(argv[argv.index("--seeds") + 1]) if "--seeds" in argv else list(range(1, 11))
    per_type = int(argv[argv.index("--per-type") + 1]) if "--per-type" in argv else 30
    build_paired, settings_cls, validate_v4 = load_code(code_dir)
    os.makedirs(out_dir, exist_ok=True)
    fixtures, baseline = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for seed in seeds:
            for families in ("dev", "heldout"):
                fx = build_fixture(build_paired, settings_cls, seed, families, tmp)
                base, header = issues_of(validate_v4, fx)
                fixtures.append((fx, base))
                baseline.append({"seed": seed, "families": families, "header": header,
                                 "issues": sorted(" ".join(i) for i in base),
                                 "questions": len(fx["questions"]),
                                 "available": len(available(fx))})
    results = {}
    for name, func in CORRUPTIONS:
        rng = random.Random("validator-audit|%s" % name)
        order = list(range(len(fixtures)))
        rows, attempts = [], 0
        while len(rows) < per_type and attempts < per_type * 6:
            fx0, base = fixtures[order[attempts % len(order)]]
            attempts += 1
            fx = copy.deepcopy(fx0)
            try:
                desc = func(fx, rng)
            except (ValueError, IndexError, KeyError) as exc:
                desc = None
            if desc is None:
                continue
            found, _ = issues_of(validate_v4, fx)
            new = sorted(" ".join(i) for i in found - base)
            rows.append({"seed": fx["seed"], "families": fx["families"], "corruption": desc,
                         "detected": bool(new), "new_issues": new[:6]})
        codes = sorted({i.split()[0] for r in rows for i in r["new_issues"]})
        results[name] = {"instances": len(rows), "detected": sum(r["detected"] for r in rows),
                         "codes": codes,
                         "examples_detected": [r for r in rows if r["detected"]][:3],
                         "examples_undetected": [r for r in rows if not r["detected"]][:3],
                         "rows": rows}
    out = {"code": os.path.abspath(code_dir), "seeds": seeds, "families": ["dev", "heldout"],
           "size": 5, "mutations": 4, "per_category": 5, "per_type": per_type,
           "baseline": baseline, "results": results}
    with open(os.path.join(out_dir, "results.json"), "w") as handle:
        json.dump(out, handle, indent=1)
    text = ["baseline: %d fixtures; untouched fixtures with issues: %d" % (
        len(baseline), sum(1 for b in baseline if b["issues"]))]
    for b in baseline:
        if b["issues"]:
            text.append("  seed %d %s: %s" % (b["seed"], b["families"], ", ".join(b["issues"])))
    text.append("")
    text.append("%-48s %9s %9s  %s" % ("corruption", "detected", "instances", "codes"))
    for name, _ in CORRUPTIONS:
        r = results[name]
        text.append("%-48s %9d %9d  %s" % (name, r["detected"], r["instances"], ",".join(r["codes"]) or "-"))
    with open(os.path.join(out_dir, "results.txt"), "w") as handle:
        handle.write("\n".join(text) + "\n")
    print("\n".join(text))


if __name__ == "__main__":
    main(sys.argv[1:])
