"""Independent check of evidence equivalence in a corrected 005D study.

Usage: verify_equivalence.py STUDY_DIR [STUDY_DIR ...]   (from the repository root)

Imports nothing from ivik.narrative or ivik.runner. Uses only the V3 world
code (ivik.world, ivik.validation.facts: the template validator and
derive_path) and its own re-implementation of the access contract read
from docs/anvil/spec.md:

* only documents whose 'Year:' line is <= as_of count;
* a claim is established by one complete support group whose items are all
  asserted, positive, visible, with effective_from <= as_of, and whose
  recorded text is found verbatim at (document, line, start:end);
* denied/negative visible evidence refutes a claim;
* for a (subject, predicate) the established claim with the latest
  effective_from wins; different values at that date are contradictory.

For every answerable control question it checks, per V3 proof edge:
  template  - FactIndex.support(edge, as_of) is non-empty;
  B (matched) and B-delayed - the canonical claim for the edge (same
  subject id, predicate, object, and for mutable relations the same start
  year) is established, AND the contract winner for (subject, predicate)
  at as_of is that object (no later or competing visible claim changes the
  answer).
For unanswerable control questions it checks that no claim with the asked
relation exists for the subject (schema-absent relations). Prints one line
per study and a total; exits 1 if any matched (B) question fails.
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 5))
sys.path.insert(0, ROOT)
from ivik.validation.facts import FactIndex, derive_path  # noqa: E402

PRED = {"leader": "led_by", "residence": "lives_in", "control": "controlled_by",
        "planet": "located_on", "system": "in_system", "star": "star",
        "climate": "climate", "occupation": "occupation"}
MUTABLE = ("leader", "residence", "control")
SUBJECT_COLLECTION = {"leader": "factions", "residence": "characters",
                      "control": "settlements", "system": "planets",
                      "planet": "settlements", "star": "systems",
                      "climate": "planets", "occupation": "characters"}
YEAR = re.compile(r"^Year:\s*(-?\d+)\s*$")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def corpus(directory):
    docs = {}
    for name in sorted(os.listdir(directory)):
        if name.endswith(".md"):
            with open(os.path.join(directory, name), encoding="utf-8") as handle:
                docs[name] = handle.read()
    return docs


class Contract:
    def __init__(self, annotations_dir, documents):
        self.claims = {c["claim_id"]: c for c in load(os.path.join(annotations_dir, "claims.json"))}
        self.entities = {e["id"]: e for e in load(os.path.join(annotations_dir, "entities.json"))}
        self.lines = {n: t.split("\n") for n, t in documents.items()}
        self.years = {}
        for name, lines in self.lines.items():
            match = YEAR.match(lines[1]) if len(lines) > 1 else None
            if match:
                self.years[name] = int(match.group(1))
        self.groups = {}
        for item in load(os.path.join(annotations_dir, "evidence.json")):
            self.groups.setdefault(item["claim_id"], {}).setdefault(item["support_group"], []).append(item)
        self.by_sp = {}
        for claim in self.claims.values():
            self.by_sp.setdefault((claim["subject"], claim["predicate"]), []).append(claim)

    def present(self, item):
        lines = self.lines.get(item["document"])
        if lines is None or not 1 <= item["line"] <= len(lines):
            return False
        return lines[item["line"] - 1][item["start"]:item["end"]] == item["text"]

    def visible(self, item, as_of):
        year = self.years.get(item["document"])
        return year is not None and year <= as_of

    def established(self, claim_id, as_of):
        """Latest effective_from of a complete, verbatim, visible asserted group."""
        best = None
        for items in self.groups.get(claim_id, {}).values():
            if not all(self.visible(i, as_of) and self.present(i)
                       and i["modality"] == "asserted" and i["polarity"] == "positive"
                       for i in items):
                continue
            start = max(i["effective_from"] or 0 for i in items)
            if start <= as_of and (best is None or start > best):
                best = start
        return best

    def refuted(self, claim_id, as_of):
        return any(self.visible(i, as_of) and (i["modality"] == "denied" or i["polarity"] == "negative")
                   for items in self.groups.get(claim_id, {}).values() for i in items)

    def winner(self, subject, predicate, as_of):
        best, values = None, set()
        for claim in self.by_sp.get((subject, predicate), ()):
            if self.refuted(claim["claim_id"], as_of):
                continue
            start = self.established(claim["claim_id"], as_of)
            if start is None:
                continue
            if best is None or start > best:
                best, values = start, {claim["object"]}
            elif start == best:
                values.add(claim["object"])
        return values


def check_edge(contract, world_ids, edge, as_of):
    """'ok', 'not_established' or 'answer_differs' for one V3 edge."""
    predicate = PRED[edge["predicate"]]
    subject = world_ids[(SUBJECT_COLLECTION[edge["predicate"]], edge["subject"])]
    target = edge["object"]
    canonical = []
    for claim in contract.by_sp.get((subject, predicate), ()):
        value = claim["object"]
        value = contract.entities[value]["name"] if value in contract.entities else value
        if not claim["truth"] or value != target:
            continue
        if edge["predicate"] in MUTABLE and claim["valid_from"] != edge["since"]:
            continue
        canonical.append(claim)
    if not any(contract.established(c["claim_id"], as_of) is not None for c in canonical):
        return "not_established"
    values = contract.winner(subject, predicate, as_of)
    names = {contract.entities[v]["name"] if v in contract.entities else v for v in values}
    return "ok" if names == {target} else "answer_differs"


def verify(study):
    world = load(os.path.join(study, "private", "world.json"))
    world_ids = {(key, r["name"]): r["id"] for key in SUBJECT_COLLECTION.values() for r in world[key]}
    questions = load(os.path.join(study, "public", "control", "questions.json"))
    answers = {a["id"]: a for a in load(os.path.join(study, "private", "control", "answers.json"))}
    template = FactIndex(corpus(os.path.join(study, "public", "control", "corpus")))
    contracts = {c: Contract(os.path.join(study, "private", "annotations-" + kind),
                             corpus(os.path.join(study, "public", c, "corpus")))
                 for c, kind in (("B", "matched"), ("B-delayed", "delayed"))}
    tally = {"answerable": 0, "template_ok": 0, "B": {}, "B-delayed": {}, "unanswerable": 0,
             "unanswerable_relation_absent": 0, "failures": []}
    for question in questions:
        answer = answers[question["id"]]
        _expected, _support, path = derive_path(world, question)
        if not answer["available"]:
            tally["unanswerable"] += 1
            absent = all(e["object"] is None or e["predicate"] not in PRED for e in path[:1])
            tally["unanswerable_relation_absent"] += int(absent)
            continue
        tally["answerable"] += 1
        ok = all(template.support(edge, question["as_of"]) for edge in path)
        tally["template_ok"] += int(ok)
        if not ok:
            tally["failures"].append((question["id"], "template"))
        for condition, contract in contracts.items():
            results = [check_edge(contract, world_ids, edge, question["as_of"]) for edge in path]
            worst = next((r for r in results if r != "ok"), "ok")
            tally[condition][worst] = tally[condition].get(worst, 0) + 1
            if condition == "B" and worst != "ok":
                tally["failures"].append((question["id"], condition, worst))
    return tally


def main(studies):
    total_fail = 0
    totals = {"answerable": 0, "template_ok": 0, "B_ok": 0, "B-delayed_ok": 0}
    for study in studies:
        t = verify(study)
        totals["answerable"] += t["answerable"]
        totals["template_ok"] += t["template_ok"]
        totals["B_ok"] += t["B"].get("ok", 0)
        totals["B-delayed_ok"] += t["B-delayed"].get("ok", 0)
        total_fail += len(t["failures"])
        print("STUDY %s answerable=%d template_ok=%d B=%s B-delayed=%s unanswerable=%d absent_relation=%d failures=%s"
              % (os.path.basename(study.rstrip("/")), t["answerable"], t["template_ok"],
                 json.dumps(t["B"], sort_keys=True), json.dumps(t["B-delayed"], sort_keys=True),
                 t["unanswerable"], t["unanswerable_relation_absent"], t["failures"][:5]))
    print("TOTAL studies=%d %s failures=%d" % (len(studies), json.dumps(totals, sort_keys=True), total_fail))
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
