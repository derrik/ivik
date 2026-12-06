"""Evaluator-only oracle extractor and gold scoring (constraints E1-E3).

The oracle extractor builds a knowledge store from the gold units of
E1 (one per ``(claim_id, document, support_group)`` of evidence.json),
using their spans as provenance, so it scores perfectly by construction.
``validate`` scores any store against the same gold: extraction
precision/recall with one-to-one greedy matching (E2), hedged-as-fact
errors, identity resolution and false merges, and provenance
verification (E3).
"""

import json
import os

from ivik.knowledge import KnowledgeError
from ivik.knowledge.corpus import load_corpus
from ivik.knowledge.grammar import LITERAL_PREDICATES, key
from ivik.knowledge.store import MODALITIES, load_store

#: Gold predicates that compare as another predicate (E1).
_COMPARED_AS = {"member_of_institution": "member_of",
                "expedition_member": "member_of"}


def compared_predicate(predicate):
    return _COMPARED_AS.get(predicate, predicate)


def _read_json(directory, name):
    path = os.path.join(directory, name)
    if not os.path.isfile(path):
        raise KnowledgeError("annotations not found: %s" % directory)
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise KnowledgeError("cannot read %s: %s" % (path, exc))


def load_annotations(annotations_dir):
    """Return (entities, claims, evidence) from an annotations directory."""
    if not os.path.isdir(annotations_dir):
        raise KnowledgeError("annotations not found: %s" % annotations_dir)
    entities = _read_json(annotations_dir, "entities.json")
    claims = _read_json(annotations_dir, "claims.json")
    evidence = _read_json(annotations_dir, "evidence.json")
    return entities, claims, evidence


def gold_units(annotations_dir):
    """E1: one gold unit per (claim_id, document, support_group) in
    evidence.json, in evidence order. Returns a list of dicts with
    subject_names (NFC-casefold keys), object spec, modality, polarity,
    published and spans [(line, start, end, text)]."""
    entities, claims, evidence = load_annotations(annotations_dir)
    by_id = {e["id"]: e for e in entities}
    claim_by_id = {}
    for claim in claims:
        claim_by_id.setdefault(claim["claim_id"], claim)
    units, order = {}, []
    for item in evidence:
        unit_id = (item["claim_id"], item["document"], item["support_group"])
        if unit_id not in units:
            claim = claim_by_id.get(item["claim_id"], {})
            subject = by_id.get(claim.get("subject"), {})
            names = [subject["name"]] + list(subject.get("aliases", []))
            obj = claim.get("object")
            if obj in by_id:
                entity = by_id[obj]
                obj_spec = ("entity", [entity["name"]]
                            + list(entity.get("aliases", [])))
            else:
                obj_spec = ("literal", obj)
            units[unit_id] = {
                "claim_id": item["claim_id"],
                "document": item["document"],
                "predicate": claim.get("predicate", ""),
                "subject_names": names,
                "subject_keys": {key(n) for n in names if n},
                "object": obj_spec,
                "modality": item["modality"],
                "polarity": item.get("polarity", "positive"),
                "published": item.get("published", 0),
                "spans": [],
            }
            order.append(unit_id)
        units[unit_id]["spans"].append(
            (item["line"], item["start"], item["end"], item["text"]))
    return [units[u] for u in order]


def _oracle_claims(units, entities):
    """One store claim per gold unit, with the unit's spans as provenance."""
    claims = []
    for unit in units:
        subject = unit["subject_names"][0] if unit["subject_names"] else ""
        kind, obj = unit["object"]
        if kind == "entity":
            object_name, literal = obj[0], unit["predicate"] in LITERAL_PREDICATES
        else:
            object_name, literal = obj, True
        claims.append({
            "subject": subject,
            "predicate": unit["predicate"],
            "object": object_name,
            "literal": literal,
            "modality": unit["modality"],
            "polarity": unit["polarity"],
            "effective_from": unit["published"],
            "published": unit["published"],
            "provenance": [{"document": unit["document"], "line": line,
                            "start": start, "end": end, "text": text}
                           for line, start, end, text in unit["spans"]],
        })
    return claims


def oracle_acquire(corpus_dir, annotations_dir, out_dir):
    """Build the oracle store from gold annotations; return (path, info).

    Writes nothing until every claim is built, so a bad corpus or
    annotations directory leaves ``out_dir`` untouched.
    """
    entities, _claims, _evidence = load_annotations(annotations_dir)
    documents = load_corpus(corpus_dir)
    units = gold_units(annotations_dir)
    by_doc = {}
    for unit in units:
        by_doc.setdefault(unit["document"], []).append(unit)
    raw = []
    for document in documents:
        for unit in by_doc.get(document.name, []):
            claim = _oracle_claims([unit], entities)[0]
            raw.append(claim)
    store_entities = [{"id": "ent-%04d" % number, "name": e["name"],
                       "aliases": sorted(set(e.get("aliases", [])))}
                      for number, e in enumerate(entities, 1)]
    merged = sum(len(e["aliases"]) for e in store_entities)
    store = {
        "schema": "ivik.knowledge/v1", "extractor": "oracle",
        "documents": {d.name: {"sha256": d.sha256, "year": d.year}
                      for d in documents},
        "entities": store_entities,
        "claims": [{"id": "kc-%04d" % number, **claim}
                   for number, claim in enumerate(raw, 1)],
    }
    path = os.path.join(out_dir, "knowledge.json")
    previous = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            previous = json.load(handle)
        if previous.get("extractor") != "oracle":
            raise KnowledgeError("store was built by extractor %s"
                                 % previous.get("extractor"))
    elif os.path.isdir(out_dir) and os.listdir(out_dir):
        raise KnowledgeError("output directory is not a knowledge store: %s"
                             % out_dir)
    old = (previous or {}).get("documents", {})
    new = store["documents"]
    update = {
        "added": sum(1 for n in new if n not in old),
        "changed": sum(1 for n in new if n in old and old[n] != new[n]),
        "removed": sum(1 for n in old if n not in new),
        "unchanged": sum(1 for n in new if n in old and old[n] == new[n]),
    }
    counts = {m: 0 for m in MODALITIES}
    for claim in raw:
        counts[claim["modality"]] += 1
    os.makedirs(out_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(store, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path, {"documents": len(documents), "claims": len(raw),
                  "entities": len(store_entities), "modality": counts,
                  "merged": merged, "ambiguous": 0, "unresolved": 0,
                  "update": update}


def _match(claim, unit, ignore_modality=False):
    """E2: same document, compared predicate, subject name, object,
    modality and a provenance span overlapping a gold span on its line."""
    if compared_predicate(claim["predicate"]) != compared_predicate(
            unit["predicate"]):
        return False
    if not ignore_modality and claim["modality"] != unit["modality"]:
        return False
    if key(claim["subject"]) not in unit["subject_keys"]:
        return False
    kind, obj = unit["object"]
    if kind == "entity":
        if key(claim["object"]) not in {key(n) for n in obj}:
            return False
    elif key(claim["object"]) != key(obj):
        return False
    for prov in claim["provenance"]:
        if prov["document"] != unit["document"]:
            continue
        for line, start, end, _text in unit["spans"]:
            if (prov["line"] == line
                    and prov["start"] < end and start < prov["end"]):
                return True
    return False


def _match_all(claims, units, ignore_modality=False):
    """One-to-one greedy matching in (claim id, evidence order)."""
    used, pairs = set(), []
    for claim in sorted(claims, key=lambda c: c["id"]):
        for index, unit in enumerate(units):
            if index in used:
                continue
            if _match(claim, unit, ignore_modality):
                used.add(index)
                pairs.append((claim, unit))
                break
    return pairs


def _ratio(numerator, denominator):
    return "n/a" if denominator == 0 else "%.3f" % (numerator / denominator)


def validate(knowledge_dir, annotations_dir, corpus_dir):
    """Score a store against gold annotations; return the output lines."""
    store = load_store(knowledge_dir)
    if not os.path.isdir(annotations_dir):
        raise KnowledgeError("annotations not found: %s" % annotations_dir)
    if corpus_dir is None:
        raise KnowledgeError("the following arguments are required: --corpus")
    documents = load_corpus(corpus_dir)
    by_name = {d.name: d for d in documents}
    previous = store.get("documents", {})
    if len(previous) != len(documents) or any(
            previous.get(d.name, {}).get("sha256") != d.sha256
            for d in documents):
        raise KnowledgeError("corpus does not match the store")
    entities, _claims, evidence = load_annotations(annotations_dir)
    for item in evidence:  # E1: every span must sit on its corpus text
        document = by_name.get(item["document"])
        lines = document.lines if document else []
        number = item["line"]
        line = lines[number - 1] if 1 <= number <= len(lines) else None
        if (line is None
                or line[item["start"]:item["end"]] != item["text"]):
            raise KnowledgeError("annotations do not match the store corpus")
    units = gold_units(annotations_dir)
    claims = store["claims"]
    pairs = _match_all(claims, units)
    uncertain = sum(
        1 for claim, unit in _match_all(claims, units, ignore_modality=True)
        if claim["modality"] == "asserted" and unit["modality"] != "asserted")
    matched_modality = {m: 0 for m in MODALITIES}
    for _claim, unit in pairs:
        matched_modality[unit["modality"]] = matched_modality.get(
            unit["modality"], 0) + 1
    extracted_modality = {m: 0 for m in MODALITIES}
    for claim in claims:
        extracted_modality[claim["modality"]] = extracted_modality.get(
            claim["modality"], 0) + 1
    gold_modality = {m: 0 for m in MODALITIES}
    for unit in units:
        gold_modality[unit["modality"]] = gold_modality.get(
            unit["modality"], 0) + 1
    lines = ["EXTRACTION gold=%d extracted=%d matched=%d precision=%s recall=%s"
             % (len(units), len(claims), len(pairs),
                _ratio(len(pairs), len(claims)),
                _ratio(len(pairs), len(units)))]
    for modality in MODALITIES:
        lines.append("MODALITY %s gold=%d extracted=%d matched=%d" % (
            modality, gold_modality[modality], extracted_modality[modality],
            matched_modality[modality]))
    lines.append("UNCERTAIN_AS_FACT %d" % uncertain)
    # Identity (E3): gold (entity, alias) pairs; false merges.
    in_store = {}
    entity_of = {}
    for entity in store["entities"]:
        for name in [entity["name"]] + list(entity["aliases"]):
            k = key(name)
            in_store[k] = True
            entity_of.setdefault(k, entity["id"])
    gold_ids = {}  # name/alias key -> set of gold entity ids
    for entity in entities:
        for name in [entity["name"]] + list(entity.get("aliases", [])):
            gold_ids.setdefault(key(name), set()).add(entity["id"])
    pairs_n = resolved = 0
    for entity in entities:
        for alias in entity.get("aliases", []):
            name_key, alias_key = key(entity["name"]), key(alias)
            if name_key in in_store and alias_key in in_store:
                pairs_n += 1
                if entity_of[name_key] == entity_of[alias_key]:
                    resolved += 1
    false_merges = 0
    for entity in store["entities"]:
        owners = set()
        for name in [entity["name"]] + list(entity["aliases"]):
            owners |= gold_ids.get(key(name), set())
        if len(owners) >= 2:
            false_merges += 1
    lines.append("IDENTITY pairs=%d resolved=%d accuracy=%s false_merges=%d"
                 % (pairs_n, resolved, _ratio(resolved, pairs_n),
                    false_merges))
    verified = 0
    for claim in claims:
        ok = True
        for prov in claim["provenance"]:
            document = by_name.get(prov["document"])
            lines_of_doc = document.lines if document else []
            number = prov["line"]
            line = (lines_of_doc[number - 1]
                    if 1 <= number <= len(lines_of_doc) else None)
            if line is None or line[prov["start"]:prov["end"]] != prov["text"]:
                ok = False
                break
        verified += ok
    lines.append("PROVENANCE claims=%d verified=%d" % (len(claims), verified))
    return lines