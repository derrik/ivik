"""Perfect-extraction oracle projections of a narrative corpus (diagnostic).

NOT a competitive condition: projections are built from evaluator-private
annotations. They answer "how much of the document effect is entity
recognition / relation extraction?" without modifying any candidate.

Usage: project.py STUDY_DIR [matched|delayed]
Writes STUDY_DIR/oracle/<kind>-{lex,full}/corpus and .../mapping.json.

* ``lex``  - the narrative corpus unchanged, plus one empty document per
  annotated entity ("# <name>" / "Year: 0", no content lines). Candidates
  that build their entity lexicon from headings (graph, adjacency,
  explorers, pathfinders) thereby know every entity name: perfect entity
  recognition, no relation extraction.
* ``full`` - ``lex`` plus, before each narrative line, one canonical
  version-3 template sentence (its own line) for every asserted, positive
  evidence item on that line whose predicate has a template form:
  perfect relation extraction. The original line follows unchanged.

``mapping.json``: {document: [original line for projected line 1..n]}
(null for lines with no original, i.e. entity documents). The evaluator
maps every returned (document, projected line) to its original narrative
line, de-duplicates in order, and costs and scores the ORIGINAL lines, so
the delivered evidence is narrative text in every condition.
"""

import json
import os
import shutil
import sys


def article(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


def canonical(claim, name, start):
    """Template sentence of an asserted claim, or None if no V3 form."""
    s, o, p = name(claim["subject"]), name(claim["object"]), claim["predicate"]
    forms = {
        "occupation": lambda: "%s is %s %s." % (s, article(o), o),
        "member_of": lambda: "%s is a member of the %s." % (s, o),
        "lives_in": lambda: "Residents of %s: %s." % (o, s),
        "located_on": lambda: "%s is located on %s." % (s, o),
        "controlled_by": lambda: "%s is controlled by the %s." % (s, o),
        "led_by": lambda: "The %s is led by %s." % (s, o),
        "in_system": lambda: "The planet %s orbits within the %s system." % (s, o),
        "star": lambda: "The star of the %s system is %s %s." % (s, article(o), o),
        "climate": lambda: "The climate of %s is %s." % (s, o),
    }
    if p not in forms:
        return None
    text = forms[p]()
    if start and start > 0:
        text = "From year %d, %s" % (start, text[:1].lower() + text[1:]
                                     if text.startswith("The ") else text)
    return text


def ending(claim, name):
    s, o, p = name(claim["subject"]), name(claim["object"]), claim["predicate"]
    if p == "lives_in":
        return "%s no longer lives in %s." % (s, o)
    if p == "controlled_by":
        return "The %s no longer controls %s." % (o, s)
    if p == "led_by":
        return "%s is no longer the leader of the %s." % (o, s)
    return None


def project(study, kind="matched"):
    cond = "B" if kind == "matched" else "B-delayed"
    src = os.path.join(study, "public", cond, "corpus")
    ann = os.path.join(study, "private", "annotations-" + kind)
    load = lambda n: json.load(open(os.path.join(ann, n + ".json"), encoding="utf-8"))
    entities = {e["id"]: e for e in load("entities")}
    claims = {c["claim_id"]: c for c in load("claims")}

    def name(value):
        return entities[value]["name"] if value in entities else value
    inserts = {}
    for item in load("evidence"):
        if item["modality"] != "asserted" or item["polarity"] != "positive":
            continue
        claim = claims[item["claim_id"]]
        if item.get("effective_to") is not None:
            text = ending(claim, name)
        else:
            text = canonical(claim, name, item.get("effective_from"))
        if text:
            bucket = inserts.setdefault((item["document"], item["line"]), [])
            if text not in bucket:
                bucket.append(text)
    for mode in ("lex", "full"):
        root = os.path.join(study, "oracle", "%s-%s" % (kind, mode))
        out = os.path.join(root, "corpus")
        if os.path.exists(root):
            shutil.rmtree(root)
        os.makedirs(out)
        mapping = {}
        for doc in sorted(os.listdir(src)):
            if not doc.endswith(".md"):
                continue
            lines = open(os.path.join(src, doc), encoding="utf-8").read().split("\n")
            new, back = [], []
            for number, line in enumerate(lines, 1):
                if mode == "full" and number > 2:
                    for text in inserts.get((doc, number), ()):
                        new.append(text)
                        back.append(number)
                new.append(line)
                back.append(number)
            with open(os.path.join(out, doc), "w", encoding="utf-8") as handle:
                handle.write("\n".join(new))
            mapping[doc] = back
        for n, entity in enumerate(sorted(entities.values(), key=lambda e: e["id"]), 1):
            doc = "entity-%04d.md" % n
            with open(os.path.join(out, doc), "w", encoding="utf-8") as handle:
                handle.write("# %s\nYear: 0\n" % entity["name"])
            mapping[doc] = [None, None, None]
        with open(os.path.join(root, "mapping.json"), "w", encoding="utf-8") as handle:
            json.dump(mapping, handle)
    return len(inserts)


if __name__ == "__main__":
    print(project(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "matched"))
