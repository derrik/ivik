"""Independent validation of V4-narrative benchmarks (``narrative-v1``).

This module deliberately imports nothing from the narrative renderer, its
linguistic families or the V4 question generator.  It reads the corpus,
the evaluator-private annotations and the benchmark files and re-derives
every check itself:

* ``span_mismatch <document>`` - an evidence item's document is missing or
  ``line[start:end]`` (1-based line) differs from the recorded text;
* ``entity_missing <claim_id>`` - a support group of an entity-valued claim
  names the object by none of its name/aliases;
* ``leaked_id <document>`` - an entity or claim id appears in a document;
* ``proof_unsupported <qid>`` - a proof claim of an available question has
  no complete asserted support group visible at ``as_of``;
* ``answer_mismatch <qid>`` - ``expected``/``available`` disagree with the
  information-access contract.
"""

import json
import os
import re

VERSION_LABEL = "narrative-v1"
_YEAR = re.compile(r"^Year:\s*(-?\d+)\s*$")
UNAVAILABLE_CATEGORIES = ("unanswerable", "false_premise")
REVERSE_CATEGORIES = ("reverse",)


class NarrativeValidationError(ValueError):
    """Raised when annotations cannot be read."""


def load_annotations(directory):
    out = {}
    for name in ("entities", "claims", "evidence"):
        path = os.path.join(directory, name + ".json")
        if not os.path.isfile(path):
            raise NarrativeValidationError("annotations not found: %s" % path)
        try:
            with open(path, encoding="utf-8") as handle:
                out[name] = json.load(handle)
        except (OSError, ValueError) as exc:
            raise NarrativeValidationError("cannot read annotations: %s" % exc)
    return out


def _document_year(text):
    lines = text.split("\n")
    if len(lines) > 1:
        match = _YEAR.match(lines[1])
        if match:
            return int(match.group(1))
    return None


class _Contract:
    """The access contract, re-implemented from the specification."""

    def __init__(self, claims, evidence, years):
        self.claims = {c["claim_id"]: c for c in claims}
        self.years = years
        self.groups = {}
        for item in evidence:
            self.groups.setdefault(item["claim_id"], {}).setdefault(
                item.get("support_group"), []).append(item)
        self.by_sp = {}
        for claim in claims:
            self.by_sp.setdefault((claim["subject"], claim["predicate"]),
                                  []).append(claim)

    def visible(self, item, as_of):
        year = self.years.get(item["document"])
        return year is not None and year <= as_of

    def support(self, claim_id, as_of):
        """Latest effective_from among complete visible asserted groups, or None."""
        best = None
        for items in self.groups.get(claim_id, {}).values():
            if not all(self.visible(i, as_of) for i in items):
                continue
            if not all(i.get("modality") == "asserted"
                       and i.get("polarity") == "positive" for i in items):
                continue
            start = max((i.get("effective_from") or 0) for i in items)
            if start > as_of:
                continue
            if best is None or start > best:
                best = start
        return best

    def refuted(self, claim_id, as_of):
        return any(self.visible(i, as_of) and (i.get("modality") == "denied"
                                                or i.get("polarity") == "negative")
                   for items in self.groups.get(claim_id, {}).values()
                   for i in items)

    def winners(self, subject, predicate, as_of):
        """(values, claim ids) holding at as_of for (subject, predicate)."""
        best, ids, values = None, [], set()
        for claim in self.by_sp.get((subject, predicate), ()):
            cid = claim["claim_id"]
            if self.refuted(cid, as_of):
                continue
            start = self.support(cid, as_of)
            if start is None:
                continue
            if best is None or start > best:
                best, ids, values = start, [cid], {claim["object"]}
            elif start == best:
                ids.append(cid)
                values.add(claim["object"])
        return values, ids


def _names(entities, value):
    entity = entities.get(value)
    if entity is None:
        return [value] if isinstance(value, str) else [str(value)]
    return [entity["name"]] + list(entity.get("aliases") or [])


def _check_spans(evidence, lines_of):
    bad = set()
    for item in evidence:
        doc = item.get("document")
        lines = lines_of.get(doc)
        ok = False
        if lines is not None:
            index = item.get("line", 0) - 1
            if 0 <= index < len(lines):
                ok = lines[index][item["start"]:item["end"]] == item.get("text")
        if not ok:
            bad.add(doc)
    return bad


def _check_entities(claims, evidence, entities):
    groups = {}
    for item in evidence:
        groups.setdefault(item["claim_id"], {}).setdefault(
            item.get("support_group"), []).append(item["text"] or "")
    missing = set()
    for claim in claims:
        obj = claim["object"]
        if obj not in entities or claim["predicate"] == "alias":
            continue
        names = [n.lower() for n in _names(entities, obj)]
        for texts in groups.get(claim["claim_id"], {}).values():
            joined = " ".join(texts).lower()
            if not any(n and n in joined for n in names):
                missing.add(claim["claim_id"])
    return missing


def _check_leaks(documents, ids):
    if not ids:
        return set()
    pattern = re.compile(r"(?<![A-Za-z0-9_-])(%s)(?![A-Za-z0-9_-])"
                         % "|".join(re.escape(i) for i in sorted(ids, key=len,
                                                                 reverse=True)))
    return {name for name, text in documents.items() if pattern.search(text)}


def _derive(answer, contract, entities):
    """Re-derive the expected answer from the proof; None if not derivable."""
    as_of = answer["_as_of"]
    proof = [p for p in answer.get("proof") or []]
    chain = [contract.claims.get(p) for p in proof]
    if not chain or any(c is None for c in chain):
        return None
    if answer.get("category") == "alias":
        chain = [c for c in chain if c["predicate"] != "alias"] or chain
    final = chain[-1]
    for claim in chain:
        if claim["predicate"] == "alias":
            continue
        values, _ = contract.winners(claim["subject"], claim["predicate"], as_of)
        if values != {claim["object"]}:
            return None
    if answer.get("category") in REVERSE_CATEGORIES:
        return final["subject"]
    return final["object"]


def validate_v4(questions, answers, documents, annotations):
    """Return (lines, ok) for a V4-narrative benchmark."""
    entities = {e["id"]: e for e in annotations["entities"]}
    claims = annotations["claims"]
    evidence = annotations["evidence"]
    lines_of = {name: text.split("\n") for name, text in documents.items()}
    years = {}
    for name, text in documents.items():
        year = _document_year(text)
        if year is not None:
            years[name] = year
    contract = _Contract(claims, evidence, years)
    issues = []

    for doc in sorted(_check_spans(evidence, lines_of), key=str):
        issues.append(("span_mismatch", doc))
    for cid in sorted(_check_entities(claims, evidence, entities)):
        issues.append(("entity_missing", cid))
    ids = set(entities) | {c["claim_id"] for c in claims}
    for doc in sorted(_check_leaks(documents, ids)):
        issues.append(("leaked_id", doc))

    as_of = {q.get("id"): q.get("as_of") for q in questions}
    for answer in answers:
        qid = answer.get("id")
        year = as_of.get(qid)
        if not isinstance(year, int):
            issues.append(("answer_mismatch", qid))
            continue
        available = answer.get("available")
        expected = answer.get("expected")
        mismatch = (available is not (expected != "unknown")
                    or (answer.get("category") in UNAVAILABLE_CATEGORIES
                        and available))
        if available and not mismatch:
            unsupported = any(contract.support(p, year) is None
                              for p in answer.get("proof") or [])
            if unsupported or not answer.get("proof"):
                issues.append(("proof_unsupported", qid))
            else:
                value = _derive(dict(answer, _as_of=year), contract, entities)
                names = _names(entities, value) if value is not None else []
                if not names or expected != names[0] or \
                        list(answer.get("accepted") or []) != names:
                    mismatch = True
        elif not available and not mismatch:
            mismatch = bool(answer.get("accepted"))
        if mismatch:
            issues.append(("answer_mismatch", qid))

    out = ["VALIDATION %s checked=%d issues=%d"
           % (VERSION_LABEL, len(questions), len(issues))]
    out.extend("ISSUE %s %s" % pair for pair in issues)
    out.append("INVALID" if issues else "VALID")
    return out, not issues


def validate_v4_dirs(questions, answers, documents, annotations_dir):
    return validate_v4(questions, answers, documents, load_annotations(annotations_dir))
