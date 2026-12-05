"""Corrected paired representation study (005D pre-freeze audit).

``generate-benchmark --paired --publication matched`` builds this layout
instead of the original five-condition one (:mod:`ivik.narrative.paired`,
unchanged). One world, one set of version-3 questions and their natural
paraphrases, three corpora:

* ``control`` / ``A`` - template corpus (version-3 / natural questions);
* ``B`` / ``C``       - narrative corpus with *matched* publication: every
  fact the template corpus makes visible at year 0 is visible at year 0;
  the 2x2 factorial, answers identical to ``control``;
* ``B-delayed`` / ``C-delayed`` - the original narrative-v1 corpus
  (*delayed* publication: travel logs at a seeded year, biographies after
  the last event), a separately labelled realism condition whose answer
  keys follow the information-access contract (a question whose facts are
  not yet published is ``unknown``);
* ``v4``              - the delayed corpus with version-4 natural questions
  (as in the original layout).

``private/`` holds the world, both annotation sets, every answer key and the
question mapping; ``public/`` only corpora and question files.
"""

import hashlib
import json
import os
import random

from ivik.benchmark import build_benchmark, dump_json
from ivik.validation.facts import parse_question
from ivik.world import generate_world, dump_world

from .benchmark import generate_v4
from .contract import Access, read_document_years
from .paired import (PUBLIC_KEYS, TRACK, PairedError, _template_documents,
                     _write, paraphrase)
from .render import NarrativeSettings, render_narrative, write_annotations
from ivik.render import corpus_hash, write_corpus

STUDY_VERSION = "005d-corrected-1"
CONDITIONS = ("control", "A", "B", "C", "B-delayed", "C-delayed", "v4")
PAIRED = ("control", "A", "B", "C", "B-delayed", "C-delayed")
FACTORIAL = ("control", "A", "B", "C")
CORPUS_OF = {"control": "template", "A": "template", "B": "matched",
             "C": "matched", "B-delayed": "delayed", "C-delayed": "delayed",
             "v4": "delayed"}
STYLE_OF = {"control": "v3", "A": "natural", "B": "v3", "C": "natural",
            "B-delayed": "v3", "C-delayed": "natural", "v4": "v4-natural"}

# Version-3 question kind -> (start collection, narrative predicate chain).
# ``reverse`` kinds ask for the subject of the (only) predicate.
CHAINS = {
    "star": ("systems", ("star",)),
    "climate": ("planets", ("climate",)),
    "occupation": ("characters", ("occupation",)),
    "system_of_planet": ("planets", ("in_system",)),
    "leader": ("factions", ("led_by",)),
    "residence": ("characters", ("lives_in",)),
    "control": ("settlements", ("controlled_by",)),
    "multihop_system": ("characters", ("lives_in", "located_on", "in_system")),
    "multihop_faction": ("characters", ("lives_in", "controlled_by")),
}
REVERSE = {"settlement_on_planet": ("planets", "located_on", "settlement")}
# Relations the canonical schema does not have (always unknown).
ABSENT = ("settlement_leader", "system_control", "system_leader_residence",
          "registration_code")


def contract_answer(question, access, world):
    """Answer of a version-3 question under the access contract.

    Returns ``(expected name or 'unknown', proof claim ids, status)`` where
    status is ``supported``, ``unknown`` or ``contradictory``.
    """
    kind, name = parse_question(question["question"], question["as_of"])
    as_of = question["as_of"]
    by_name = {}
    for key in ("systems", "planets", "settlements", "characters", "factions"):
        for record in world[key]:
            by_name[(key, record["name"])] = record["id"]
    if kind in ABSENT:
        return "unknown", [], "unknown"
    if kind in REVERSE:
        collection, predicate, stype = REVERSE[kind]
        target = by_name[(collection, name)]
        subjects = [e["id"] for e in access.entity_list if e["type"] == stype]
        found = access.reverse(predicate, target, as_of, subjects)
        if len(found) != 1:
            return "unknown", [], "unknown"
        subject, res = found[0]
        return access.name(subject), list(res.claims), "supported"
    if kind not in CHAINS:
        raise PairedError("no contract chain for question kind: %s" % kind)
    collection, chain = CHAINS[kind]
    entity = by_name[(collection, name)]
    proof = []
    for predicate in chain:
        res = access.resolve(entity, predicate, as_of)
        if not res.supported:
            return "unknown", proof, res.status
        proof.extend(res.claims)
        entity = res.value
    return access.name(entity), proof, "supported"


def _contract_keys(questions, answers, access, world):
    """Answer keys of the delayed conditions, with the change from control."""
    keys = []
    for question, answer in zip(questions, answers):
        expected, proof, status = contract_answer(question, access, world)
        available = expected != "unknown"
        if not answer["available"] and not available:
            change = "same"
        elif answer["available"] and available and expected == answer["expected"]:
            change = "same"
        elif answer["available"] and not available:
            change = "not_yet_published"
        else:
            change = "different"
        keys.append({"id": answer["id"], "category": answer["category"],
                     "expected": expected, "available": available,
                     "status": status, "proof": proof,
                     "control_expected": answer["expected"],
                     "publication_effect": change})
    return keys


def build_study(out, seed, size, mutations, per_category, settings):
    """Write the corrected study under ``out``.

    ``settings`` is a NarrativeSettings whose ``publication`` is ignored:
    the matched and the delayed corpora are both rendered from its other
    settings. Returns (summaries, pairs).
    """
    common = {"families": settings.families, "doc_length": settings.doc_length}
    common.update(settings.levels)
    matched_settings = NarrativeSettings(publication="matched", **common)
    delayed_settings = NarrativeSettings(publication="delayed", **common)

    world = generate_world(seed, size, mutations)
    control, answers, _ = build_benchmark(world, per_category, 3)
    control = [{k: q[k] for k in PUBLIC_KEYS} for q in control]
    natural = []
    for question in control:
        rng = random.Random("ivik-paired|%s|%s" % (seed, question["id"]))
        natural.append(dict(question, question=paraphrase(question, rng)))
    corpora = {"template": _template_documents(world)}
    notes = {}
    corpora["matched"], notes["matched"] = render_narrative(world, matched_settings)
    corpora["delayed"], notes["delayed"] = render_narrative(world, delayed_settings)

    public = os.path.join(out, "public")
    private = os.path.join(out, "private")
    _write(os.path.join(private, "world.json"), dump_world(world))
    for kind in ("matched", "delayed"):
        write_annotations(notes[kind], os.path.join(private, "annotations-" + kind))
    for condition in CONDITIONS:
        write_corpus(corpora[CORPUS_OF[condition]],
                     os.path.join(public, condition, "corpus"))
    v4_questions, v4_answers, _ = generate_v4(
        world, os.path.join(private, "annotations-delayed"),
        os.path.join(public, "v4", "corpus"), per_category, "natural")

    matched_access = Access(notes["matched"]["entities.json"],
                            notes["matched"]["claims.json"],
                            notes["matched"]["evidence.json"],
                            read_document_years(os.path.join(public, "B", "corpus")))
    for key in _contract_keys(control, answers, matched_access, world):
        if key["publication_effect"] != "same":
            raise PairedError("matched publication changes the answer of %s: %s"
                              % (key["id"], key["publication_effect"]))
    delayed_access = Access(notes["delayed"]["entities.json"],
                            notes["delayed"]["claims.json"],
                            notes["delayed"]["evidence.json"],
                            read_document_years(os.path.join(public, "B-delayed", "corpus")))
    delayed_keys = _contract_keys(control, answers, delayed_access, world)
    questions = {"control": control, "A": natural, "B": control, "C": natural,
                 "B-delayed": control, "C-delayed": natural, "v4": v4_questions}
    keys = {c: answers for c in FACTORIAL}
    keys["B-delayed"] = keys["C-delayed"] = delayed_keys
    keys["v4"] = v4_answers
    summaries = []
    for condition in CONDITIONS:
        data = dump_json(questions[condition])
        _write(os.path.join(public, condition, "questions.json"), data)
        _write(os.path.join(private, condition, "answers.json"),
               dump_json(keys[condition]))
        summaries.append({
            "condition": condition, "documents": len(corpora[CORPUS_OF[condition]]),
            "questions": len(questions[condition]),
            "corpus": corpus_hash(corpora[CORPUS_OF[condition]]),
            "benchmark": hashlib.sha256(data).hexdigest()})
    mapping = []
    for n, question in enumerate(control, 1):
        entry = {"pair_id": "p%03d" % n}
        entry.update({c: question["id"] for c in PAIRED})
        mapping.append(entry)
    _write(os.path.join(private, "mapping.json"), dump_json(mapping))
    effects = {}
    for key in delayed_keys:
        effects[key["publication_effect"]] = effects.get(key["publication_effect"], 0) + 1
    study = {"track": TRACK, "study_version": STUDY_VERSION, "seed": seed,
             "size": size, "mutations": mutations, "per_category": per_category,
             "settings": {"matched": matched_settings.config(seed),
                          "delayed": delayed_settings.config(seed)},
             "corpus_of": dict(CORPUS_OF), "question_style": dict(STYLE_OF),
             "factorial": list(FACTORIAL),
             "delayed_publication_effect": dict(sorted(effects.items())),
             "conditions": {s["condition"]: {k: s[k] for k in (
                 "documents", "questions", "corpus", "benchmark")}
                 for s in summaries}}
    _write(os.path.join(out, "study.json"),
           (json.dumps(study, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return summaries, len(mapping)
