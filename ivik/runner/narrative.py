"""Retrieval-only measurement of a paired study (``run-retrieval --study``).

Each candidate runs in its own isolated worker per condition and is given
only ``public/<condition>/corpus``, the question text and ``as_of``. Scoring
happens here, in the evaluator: a question's proof is a list of hops, each
hop a set of alternative line groups, and a hop is covered when one whole
group is among the first ``k`` retrieved lines.

* ``control`` / ``A``: V3 proof hops, each supporting template line being a
  group of its own (``FactIndex``);
* ``B`` / ``C``: the same V3 hops mapped to narrative claims, groups being
  the claims' visible asserted support groups;
* ``v4``: the proof claims of the V4 answer key.
"""

import json
import os
import re

from ivik import registry
from ivik.benchmark import dump_json
from ivik.narrative.contract import Access, read_document_years
from ivik.narrative.paired import CONDITIONS, TRACK
from ivik.retrieval.registry import parse_pathfinder, unavailable_reason
from ivik.validation.facts import FactIndex, derive_path
from ivik.world import index

from .process import CandidateProcess, WorkerError
from .retrieval import (RetrievalError, parse_candidate_names,
                        parse_positive_ints)

DEFAULT_CANDIDATES = "sqlite-fts,sqlite-bm25"
DEFAULT_DEPTHS = "1,3,5,8,16"

# V3 proof predicate -> narrative claim predicate.
_PREDICATES = {"leader": "led_by", "residence": "lives_in",
               "control": "controlled_by", "planet": "located_on",
               "system": "in_system", "star": "star", "climate": "climate",
               "occupation": "occupation"}
_MUTABLE = ("leader", "residence", "control")
# World collection holding the subject of each V3 predicate.
_SUBJECTS = {"leader": "factions", "residence": "characters",
             "control": "settlements", "system": "planets",
             "planet": "settlements", "star": "systems",
             "climate": "planets", "occupation": "characters"}


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _documents(corpus_dir):
    documents = {}
    for name in sorted(os.listdir(corpus_dir)):
        if name.endswith(".md"):
            with open(os.path.join(corpus_dir, name), encoding="utf-8") as handle:
                documents[name] = handle.read()
    return documents


def _claim_groups(access, claim_id, as_of):
    """Visible line groups of a claim: asserted ones, else denying ones."""
    groups = [items for _, items in access.establishing_groups(claim_id, as_of)]
    if not groups:
        for items in access.groups.get(claim_id, {}).values():
            if (all(access.years.get(i["document"], as_of + 1) <= as_of
                    for i in items)
                    and any(i["modality"] == "denied" for i in items)):
                groups.append(items)
    return [frozenset((i["document"], i["line"]) for i in items)
            for items in groups]


class _Study:
    """Public inputs and evaluator-side proofs of one study directory."""

    def __init__(self, path):
        public = os.path.join(path, "public")
        private = os.path.join(path, "private")
        self.corpus = {c: os.path.join(public, c, "corpus") for c in CONDITIONS}
        self.questions = {c: _read_json(os.path.join(public, c, "questions.json"))
                          for c in CONDITIONS}
        answers = {c: {a["id"]: a for a in _read_json(
            os.path.join(private, c, "answers.json"))} for c in CONDITIONS}
        world = _read_json(os.path.join(private, "world.json"))
        annotations = {n: _read_json(os.path.join(private, "annotations",
                                                  n + ".json"))
                       for n in ("entities", "claims", "evidence")}
        mapping = _read_json(os.path.join(private, "mapping.json"))
        # A paraphrase is scored with the proof of its control question.
        control = {q["id"]: q for q in self.questions["control"]}
        original = {c: {pair[c]: control[pair["control"]] for pair in mapping}
                    for c in ("control", "A", "B", "C")}

        facts = FactIndex(_documents(self.corpus["control"]))
        access = Access(annotations["entities"], annotations["claims"],
                        annotations["evidence"],
                        read_document_years(self.corpus["v4"]))
        names = index(world)
        subjects = {key: {r["name"]: r["id"] for r in world[key]}
                    for key in set(_SUBJECTS.values())}

        def template_hops(question):
            _, _, path = derive_path(world, question)
            return [[frozenset([ref]) for ref in
                     sorted(facts.support(edge, question["as_of"]))]
                    for edge in path]

        def narrative_hops(question):
            _, _, path = derive_path(world, question)
            hops = []
            for edge in path:
                predicate = edge["predicate"]
                subject = subjects[_SUBJECTS[predicate]][edge["subject"]]
                groups = []
                for claim in access.by_sp.get(
                        (subject, _PREDICATES[predicate]), ()):
                    value = claim["object"]
                    if value in names:
                        value = names[value]["name"]
                    if (not claim["truth"] or value != edge["object"]
                            or (predicate in _MUTABLE
                                and claim["valid_from"] != edge["since"])):
                        continue
                    groups.extend(_claim_groups(access, claim["claim_id"],
                                                question["as_of"]))
                hops.append(groups)
            return hops

        #: condition -> question id -> hops, for answerable questions only.
        self.hops = {c: {} for c in CONDITIONS}
        for condition in CONDITIONS:
            for question in self.questions[condition]:
                answer = answers[condition][question["id"]]
                if not answer["available"]:
                    continue
                if condition == "v4":
                    hops = [_claim_groups(access, claim, question["as_of"])
                            for claim in answer["proof"]]
                elif condition in ("control", "A"):
                    hops = template_hops(original[condition][question["id"]])
                else:
                    hops = narrative_hops(original[condition][question["id"]])
                self.hops[condition][question["id"]] = hops


def _retrieve(name, corpus_dir, questions, depths):
    """``{question id: {k: [(document, line), ...]}}`` from one worker."""
    out = {}
    deepest = max(depths)
    with CandidateProcess(name, timeout=300) as worker:
        worker.ingest(corpus_dir, {})
        for question in questions:
            if parse_pathfinder(name) is not None:
                result = worker.search_multi(question["question"],
                                             question["as_of"],
                                             line_budgets=depths)
                selected = {k: result["selections"].get("d%d" % k, [])[:k]
                            for k in depths}
            else:
                hits = worker.search(question["question"], question["as_of"],
                                     depth=deepest)
                selected = {k: hits[:k] for k in depths}
            out[question["id"]] = {
                k: [(h["document"], h["line"]) for h in hits_]
                for k, hits_ in selected.items()}
    return out


def _coverage(hops, refs):
    """'complete', 'partial' or 'none' for one question's retrieved lines."""
    refs = set(refs)
    covered = sum(any(group <= refs for group in groups) for groups in hops)
    if hops and covered == len(hops):
        return "complete"
    return "partial" if covered else "none"


def _rate(outcomes):
    if not outcomes:
        return None
    return outcomes.count("complete") / len(outcomes)


def _fmt(value):
    return "n/a" if value is None else "%.3f" % value


def _signed(value):
    # Rounding first keeps floating-point noise from printing as -0.000.
    return "n/a" if value is None else "%+.3f" % (round(value, 9) + 0.0)


def _next_directory(base):
    root = os.path.join(base, "narrative")
    os.makedirs(root, exist_ok=True)
    top = 0
    for entry in os.listdir(root):
        match = re.fullmatch(r"nv-(\d{4,})", entry)
        if match:
            top = max(top, int(match.group(1)))
    study_id = "nv-%04d" % (top + 1)
    os.mkdir(os.path.join(root, study_id))
    return study_id, os.path.join(root, study_id)


def run_narrative(study, candidates=DEFAULT_CANDIDATES, depths=DEFAULT_DEPTHS,
                  base=None):
    """Measure ``candidates`` on the study; returns the stdout lines."""
    if not os.path.isfile(os.path.join(study, "study.json")):
        raise RetrievalError("study not found: %s" % study)
    names = parse_candidate_names(candidates)
    depths = list(dict.fromkeys(parse_positive_ints(
        depths, "depths must be positive integers")))
    try:
        data = _Study(study)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RetrievalError("cannot read study: %s" % exc)

    results, rows, result_lines, category_lines = [], [], [], []
    skipped, recalls = {}, {}
    for name in names:
        reason = unavailable_reason(name, os.environ)
        if reason:
            skipped[name] = reason
            continue
        for condition in CONDITIONS:
            questions = data.questions[condition]
            try:
                retrieved = _retrieve(name, data.corpus[condition], questions,
                                      depths)
            except (WorkerError, OSError) as exc:
                raise RetrievalError("candidate failed: %s: %s" % (name, exc))
            hops = data.hops[condition]
            for question in questions:
                rows.append({
                    "candidate": name, "condition": condition,
                    "id": question["id"], "category": question["category"],
                    "ranked": [{"document": d, "line": n} for d, n in
                               retrieved[question["id"]][max(depths)]]})
            answerable = [q for q in questions if q["id"] in hops]
            outcomes = {k: {q["id"]: _coverage(hops[q["id"]],
                                               retrieved[q["id"]][k])
                            for q in answerable} for k in depths}
            for k in depths:
                values = list(outcomes[k].values())
                recall = _rate(values)
                recalls[(name, condition, k)] = recall
                row = {"candidate": name, "condition": condition, "k": k,
                       "n": len(values), "path_recall": recall,
                       "none": values.count("none"),
                       "partial": values.count("partial")}
                results.append(row)
                result_lines.append(
                    "RESULT %s condition=%s k=%d n=%d path_recall=%s none=%d "
                    "partial=%d" % (name, condition, k, row["n"], _fmt(recall),
                                    row["none"], row["partial"]))
            if condition != "v4":
                continue
            for category in dict.fromkeys(q["category"] for q in answerable):
                members = [q["id"] for q in answerable
                           if q["category"] == category]
                for k in depths:
                    category_lines.append(
                        "CATEGORY %s category=%s k=%d n=%d path_recall=%s" % (
                            name, category, k, len(members),
                            _fmt(_rate([outcomes[k][i] for i in members]))))

    attribution_lines = []
    for name in names:
        if name in skipped:
            continue
        for k in depths:
            control, a, b, c = (recalls[(name, cond, k)]
                                for cond in ("control", "A", "B", "C"))
            if None in (control, a, b, c):
                values = (None,) * 4
            else:
                values = (a - control, b - control, c - control,
                          c - a - b + control)
            attribution_lines.append(
                "ATTRIBUTION %s k=%d question=%s extraction=%s combined=%s "
                "interaction=%s" % ((name, k)
                                    + tuple(_signed(v) for v in values)))

    study_id, directory = _next_directory(base or registry.home())
    path = os.path.join(directory, "report.json")
    with open(path, "wb") as handle:
        handle.write(dump_json({
            "track": TRACK, "study": study, "candidates": names,
            "depths": depths, "results": results, "questions": rows}))
    return (["NARRATIVE-STUDY %s" % study_id]
            + ["SKIPPED %s %s" % pair for pair in skipped.items()]
            + result_lines + category_lines + attribution_lines
            + ["REPORT %s" % path])
