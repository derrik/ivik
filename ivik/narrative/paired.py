"""Paired representation study (``generate-benchmark --paired``).

One world is rendered twice (template and narrative) and asked two ways:

* ``control`` - template corpus, version-3 questions;
* ``A``       - template corpus, natural paraphrases of those questions;
* ``B``       - narrative corpus, the version-3 questions;
* ``C``       - narrative corpus, the paraphrases of ``A``;
* ``v4``      - narrative corpus, version-4 natural questions.

``public/`` holds only what a candidate may see (documents and question
files); the world, annotations, answer keys and question mapping are under
``private/``.
"""

import hashlib
import json
import os
import random

from ivik.benchmark import build_benchmark, dump_json
from ivik.render import TemplateRenderer, corpus_hash, write_corpus
from ivik.validation.truth import UnparseableQuestion
from ivik.validation.facts import parse_question
from ivik.world import dump_world, generate_world

from .benchmark import generate_v4
from .render import render_narrative, write_annotations

CONDITIONS = ("control", "A", "B", "C", "v4")
PAIRED_CONDITIONS = ("control", "A", "B", "C")
TRACK = "V4-narrative"
PUBLIC_KEYS = ("id", "category", "question", "as_of")

# Natural paraphrases keyed by question kind. ``{x}`` is the named entity and
# ``{y}`` the year; none of these forms occurs among the version-3 templates.
_DATED = ("In year {y}, ", "Looking at year {y}, ",
          "As things stood in year {y}, ")
_MUTABLE_FORMS = {
    "leader": ("who was at the head of the {x}?",
               "who was in charge of the {x}?",
               "whom did the {x} follow as its leader?"),
    "residence": ("where was {x} making a home?",
                  "which settlement did {x} call home?",
                  "where could {x} be found living?"),
    "control": ("which faction held sway over {x}?",
                "under whose control was {x}?",
                "which faction was running {x}?"),
    "multihop_system": (
        "{x} had a home settlement; which star system was it in?",
        "which star system was home to the settlement {x} lived in?"),
    "multihop_faction": (
        "{x} had a home settlement; which faction controlled it?",
        "who had control of the settlement {x} called home?"),
    "settlement_leader": ("who was in charge of the settlement {x}?",
                          "who headed the settlement of {x}?"),
    "system_control": ("which faction held sway over the {x} system?",
                       "under whose control was the {x} system?"),
    "system_leader_residence": (
        "where did whoever led the {x} system make a home?",
        "the {x} system had a leader; which settlement was that person's home?"),
    "registration_code": ("what registration code did {x} carry?",
                          "under which registration code was {x} listed?"),
}
_PLAIN_FORMS = {
    "star": ("What sort of star lights the {x} system?",
             "Around what kind of star does the {x} system turn?",
             "Tell me the star type found in the {x} system."),
    "climate": ("What is the weather like on {x}?",
                "How would you describe conditions on the planet {x}?",
                "What sort of climate would a visitor meet on {x}?"),
    "occupation": ("What line of work is {x} in?",
                   "How does {x} earn a living?",
                   "What is {x}'s trade?"),
    "system_of_planet": ("Which star system is the planet {x} part of?",
                         "Where, among the star systems, does {x} belong?"),
    "settlement_on_planet": ("What settlement would you find on {x}?",
                             "The planet {x} hosts which settlement?"),
}


class PairedError(ValueError):
    """Raised when the paired study cannot be built."""


def paraphrase(question, rng):
    """A natural rewording of a version-3 question, chosen by its kind."""
    try:
        kind, name = parse_question(question["question"], question["as_of"])
    except UnparseableQuestion as exc:
        raise PairedError("cannot paraphrase %s: %s" % (question["id"], exc))
    if kind in _PLAIN_FORMS:
        # Includes plain facts asked "as of" a year in the original wording.
        text = rng.choice(_PLAIN_FORMS[kind]).format(x=name)
        if question["question"].startswith("As of year "):
            text = rng.choice(_DATED).format(y=question["as_of"]) \
                + text[:1].lower() + text[1:]
    elif kind in _MUTABLE_FORMS:
        text = (rng.choice(_DATED).format(y=question["as_of"])
                + rng.choice(_MUTABLE_FORMS[kind]).format(x=name))
    else:
        raise PairedError("no paraphrase for question kind: %s" % kind)
    return text


def _template_documents(world):
    """Template documents renamed ``doc-NNNN.md``: names must not leak ids.

    Numbering follows the sorted original names, so name order is unchanged.
    """
    documents = TemplateRenderer().render(world)
    return {"doc-%04d.md" % n: documents[name]
            for n, name in enumerate(sorted(documents), 1)}


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def build_paired(out, seed, size, mutations, per_category, settings):
    """Write the study under ``out``; return one summary per condition and
    the number of question pairs."""
    world = generate_world(seed, size, mutations)
    control, answers, _ = build_benchmark(world, per_category, 3)
    control = [{k: q[k] for k in PUBLIC_KEYS} for q in control]
    natural = []
    for question in control:
        rng = random.Random("ivik-paired|%s|%s" % (seed, question["id"]))
        natural.append(dict(question, question=paraphrase(question, rng)))
    template = _template_documents(world)
    narrative, annotations = render_narrative(world, settings)

    public = os.path.join(out, "public")
    private = os.path.join(out, "private")
    _write(os.path.join(private, "world.json"), dump_world(world))
    annotations_dir = os.path.join(private, "annotations")
    write_annotations(annotations, annotations_dir)
    corpora = {"control": template, "A": template, "B": narrative,
               "C": narrative, "v4": narrative}
    for condition in CONDITIONS:
        write_corpus(corpora[condition],
                     os.path.join(public, condition, "corpus"))
    v4_questions, v4_answers, _ = generate_v4(
        world, annotations_dir, os.path.join(public, "v4", "corpus"),
        per_category, "natural")

    questions = {"control": control, "A": natural, "B": control,
                 "C": natural, "v4": v4_questions}
    keys = {c: answers for c in PAIRED_CONDITIONS}
    keys["v4"] = v4_answers
    summaries = []
    for condition in CONDITIONS:
        data = dump_json(questions[condition])
        _write(os.path.join(public, condition, "questions.json"), data)
        _write(os.path.join(private, condition, "answers.json"),
               dump_json(keys[condition]))
        summaries.append({
            "condition": condition, "documents": len(corpora[condition]),
            "questions": len(questions[condition]),
            "corpus": corpus_hash(corpora[condition]),
            "benchmark": hashlib.sha256(data).hexdigest()})

    mapping = []
    for n, question in enumerate(control, 1):
        entry = {"pair_id": "p%03d" % n}
        entry.update({c: question["id"] for c in PAIRED_CONDITIONS})
        mapping.append(entry)
    _write(os.path.join(private, "mapping.json"), dump_json(mapping))
    study = {"track": TRACK, "seed": seed, "size": size,
             "mutations": mutations, "per_category": per_category,
             "settings": settings.config(seed),
             "conditions": {s["condition"]: {k: s[k] for k in (
                 "documents", "questions", "corpus", "benchmark")}
                 for s in summaries}}
    _write(os.path.join(out, "study.json"),
           (json.dumps(study, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return summaries, len(mapping)
