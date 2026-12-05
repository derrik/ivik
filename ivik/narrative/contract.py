"""Information-access contract for V4-narrative answers.

Answers are derived only from evidence that a reader could have seen at
``as_of``:

* only documents whose ``Year`` line is ``<= as_of`` count;
* only *asserted* (positive) evidence establishes a claim, and *denied*
  evidence refutes it; hedged, quoted or disputed evidence alone leaves the
  fact unknown;
* a claim is established by one complete support group (every evidence item
  of the group visible); different groups are interchangeable;
* for a relation the establishing claim with the latest ``effective_from <=
  as_of`` wins; two different values sharing that latest ``effective_from``
  are contradictory (answer ``unknown``).
"""

import os
import re

_YEAR = re.compile(r"^Year: (-?\d+)\s*$")

SUPPORTED, UNKNOWN, CONTRADICTORY = "supported", "unknown", "contradictory"

# Entity types written with a leading article in running text.
_THE_TYPES = ("faction", "institution", "expedition")


class ContractError(ValueError):
    """Raised for missing or malformed corpus / annotation inputs."""


def read_document_years(corpus_dir):
    """``{document file name: publication year}`` from a corpus directory."""
    if not os.path.isdir(corpus_dir):
        raise ContractError("corpus not found: %s" % corpus_dir)
    years = {}
    for name in sorted(os.listdir(corpus_dir)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(corpus_dir, name), encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        match = _YEAR.match(lines[1]) if len(lines) > 1 else None
        if not match:
            raise ContractError("document has no Year line: %s" % name)
        years[name] = int(match.group(1))
    if not years:
        raise ContractError("corpus has no documents: %s" % corpus_dir)
    return years


class Resolution:
    """Outcome of resolving one (subject, predicate) at ``as_of``."""

    __slots__ = ("status", "value", "claims", "candidates")

    def __init__(self, status, value=None, claims=(), candidates=()):
        self.status = status
        self.value = value
        self.claims = list(claims)          # winning claim ids
        self.candidates = list(candidates)  # all claims at the latest date

    @property
    def supported(self):
        return self.status == SUPPORTED


class Access:
    """Claims and evidence seen through the access contract."""

    def __init__(self, entities, claims, evidence, document_years):
        self.entities = {e["id"]: e for e in entities}
        self.entity_list = list(entities)
        self.claims = {c["claim_id"]: c for c in claims}
        self.claim_list = list(claims)
        self.years = dict(document_years)
        self.by_sp = {}
        for claim in claims:
            self.by_sp.setdefault((claim["subject"], claim["predicate"]),
                                  []).append(claim)
        self.groups = {}
        for item in evidence:
            self.groups.setdefault(item["claim_id"], {}).setdefault(
                item["support_group"], []).append(item)
        self._cache = {}

    # -- names -----------------------------------------------------------
    def name(self, value):
        entity = self.entities.get(value)
        return entity["name"] if entity else value

    def is_entity(self, value):
        return isinstance(value, str) and value in self.entities

    def accepted(self, value):
        entity = self.entities.get(value)
        if entity is None:
            return [value]
        return [entity["name"]] + list(entity["aliases"])

    def display(self, entity_id, label=None):
        """How an entity is referred to inside a question."""
        entity = self.entities[entity_id]
        label = label or entity["name"]
        if entity["type"] in _THE_TYPES:
            return "the " + label
        if entity["type"] == "system" and label == entity["name"]:
            return "the %s system" % label
        return label

    # -- evidence --------------------------------------------------------
    def _visible(self, items, as_of):
        return all(self.years.get(item["document"], as_of + 1) <= as_of
                   for item in items)

    def establishing_groups(self, claim_id, as_of):
        """Visible, fully asserted support groups: [(effective_from, items)]."""
        out = []
        for group in sorted(self.groups.get(claim_id, {})):
            items = self.groups[claim_id][group]
            if not self._visible(items, as_of):
                continue
            if not all(i["modality"] == "asserted" and i["polarity"] == "positive"
                       for i in items):
                continue
            effective = max((i["effective_from"] or 0) for i in items)
            if effective > as_of:
                continue
            out.append((effective, items))
        return out

    def denied(self, claim_id, as_of):
        for items in self.groups.get(claim_id, {}).values():
            if self._visible(items, as_of) and any(
                    i["modality"] == "denied" or i["polarity"] == "negative"
                    for i in items):
                return True
        return False

    def weak(self, claim_id, as_of):
        """Visible evidence that is neither asserted nor denied."""
        return any(i["modality"] in ("hedged", "quoted", "disputed")
                   and self.years.get(i["document"], as_of + 1) <= as_of
                   for items in self.groups.get(claim_id, {}).values()
                   for i in items)

    def documents(self, claim_ids, as_of):
        """Documents of the visible establishing groups of the claims."""
        docs = set()
        for claim_id in claim_ids:
            for _, items in self.establishing_groups(claim_id, as_of):
                docs.update(i["document"] for i in items)
        return docs

    def all_documents(self, claim_ids):
        return {i["document"] for claim_id in claim_ids
                for items in self.groups.get(claim_id, {}).values()
                for i in items}

    # -- resolution ------------------------------------------------------
    def resolve(self, subject, predicate, as_of):
        key = (subject, predicate, as_of)
        if key in self._cache:
            return self._cache[key]
        best = None
        winners = []
        for claim in self.by_sp.get((subject, predicate), ()):
            cid = claim["claim_id"]
            if self.denied(cid, as_of):
                continue
            groups = self.establishing_groups(cid, as_of)
            if not groups:
                continue
            effective = max(g[0] for g in groups)
            if best is None or effective > best:
                best, winners = effective, [claim]
            elif effective == best:
                winners.append(claim)
        if not winners:
            result = Resolution(UNKNOWN)
        else:
            values = sorted({w["object"] for w in winners})
            ids = [w["claim_id"] for w in winners]
            if len(values) == 1:
                result = Resolution(SUPPORTED, values[0], ids[:1], ids)
            else:
                result = Resolution(CONTRADICTORY, None, ids, ids)
        self._cache[key] = result
        return result

    def reverse(self, predicate, value, as_of, subjects):
        """Subjects (among ``subjects``) whose supported value is ``value``."""
        out = []
        for subject in subjects:
            res = self.resolve(subject, predicate, as_of)
            if res.supported and res.value == value:
                out.append((subject, res))
        return out
