"""Experiment 006A: storage mechanisms over identical acquired records.

No acquisition, evaluator access, language parsing or model calls live here.
NumPy is an optional experiment dependency. Integer matrix operations are
equivalent to the historical MutableWeights loops; tests check equivalence.
"""

from collections import Counter, defaultdict
import copy
import json

from ivik.candidates.neural_memory import Encoder
from ivik.knowledge.grammar import key

RELATIONS = ("lives_in", "controlled_by", "led_by")
ARMS = ("sparse", "connected", "matrix", "hybrid")


def positive_claims(store):
    return [copy.deepcopy(c) for c in store["claims"]
            if c["predicate"] in RELATIONS and c["modality"] == "asserted"
            and c["polarity"] == "positive"]


def grouped(claims):
    """A multi-span acquisition is one record, owned by its source group."""
    docs = defaultdict(list)
    for claim in claims:
        owner = "|".join(sorted({p["document"] for p in claim["provenance"]}))
        docs[owner].append(claim)
    return dict(docs)


def aliases_for(store):
    choices = defaultdict(set)
    for entity in store["entities"]:
        for name in [entity["name"], *entity.get("aliases", [])]:
            choices[key(name)].add(entity["name"])
    return {name: next(iter(values)) for name, values in choices.items()
            if len(values) == 1}


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()


class ExactMemory:
    """Sparse SP index or connected entity adjacency, with temporal conflicts."""

    def __init__(self, connected=False):
        self.connected = connected
        self.documents = {}
        self.index = defaultdict(dict)

    def _keys(self, claim):
        if self.connected:
            return {key(claim["subject"]), key(claim["object"])}
        return {(key(claim["subject"]), claim["predicate"])}

    def edit(self, name, claims=None):
        if name in self.documents:
            for i, claim in enumerate(self.documents.pop(name)):
                for term in self._keys(claim):
                    del self.index[term][name, i]
                    if not self.index[term]:
                        del self.index[term]
        elif claims is None:
            raise KeyError(name)
        if claims is not None:
            self.documents[name] = copy.deepcopy(claims)
            for i, claim in enumerate(self.documents[name]):
                for term in self._keys(claim):
                    self.index[term][name, i] = claim

    def lookup(self, subject, predicate, as_of):
        term = key(subject) if self.connected else (key(subject), predicate)
        rows = [c for c in self.index.get(term, {}).values()
                if key(c["subject"]) == key(subject) and c["predicate"] == predicate
                and max(c["effective_from"], c["published"]) <= as_of]
        if not rows:
            return None
        latest = max(c["effective_from"] for c in rows)
        values = {key(c["object"]): c["object"] for c in rows
                  if c["effective_from"] == latest}
        return next(iter(values.values())) if len(values) == 1 else None

    def storage(self):
        # Logical serialization, including the derived index, not heap size.
        index = [[term, list(refs)] for term, refs in self.index.items()]
        return {"records_bytes": len(json_bytes(self.documents)),
                "index_bytes": len(json_bytes(index)), "matrix_bytes": 0,
                "vocabulary_bytes": 0, "rollback_bytes": 0}


class ArrayWeights:
    """Exact integer outer products, no subject-indexed inference backdoor.

    Ledger is consulted only by edits, storage accounting and integrity checks.
    Lookup reads matrices and the global, time-visible output vocabulary.
    """

    def __init__(self, dim=64, seed=66, confidence=.55, margin=.25):
        import numpy as np
        self.np = np
        self.encoder = Encoder(seed, dim)
        self.confidence, self.margin = confidence, margin
        self.matrices, self.ledger = {}, {}
        self.counts, self.vocabulary = Counter(), Counter()
        self._codes = None

    def edit(self, name, claims=None):
        if name in self.ledger:
            self._contribute(self.ledger.pop(name), -1)
        elif claims is None:
            raise KeyError(name)
        if claims is not None:
            entries = sorted({(c["predicate"], c["effective_from"], c["published"],
                               key(c["subject"]), c["object"]) for c in claims})
            self.ledger[name] = entries
            self._contribute(entries, 1)
        self._codes = None

    def _vector(self, namespace, text):
        return self.np.asarray(self.encoder.vector(namespace, text), dtype="int64")

    def _contribute(self, entries, sign):
        for predicate, effective, published, subject, value in entries:
            bucket = predicate, effective, published
            vocab = max(effective, published), value
            self.counts[bucket] += sign
            self.vocabulary[vocab] += sign
            if not self.vocabulary[vocab]:
                del self.vocabulary[vocab]
            if not self.counts[bucket]:
                del self.counts[bucket], self.matrices[bucket]
                continue
            if bucket not in self.matrices:
                self.matrices[bucket] = self.np.zeros(
                    (self.encoder.dim, self.encoder.dim), dtype="int64")
            self.matrices[bucket] += sign * self.np.outer(
                self._vector("claim", f"{predicate} {subject}"),
                self._vector("object", value))

    def lookup(self, subject, predicate, as_of):
        activation = self._vector("claim", f"{predicate} {key(subject)}")
        responses = {}
        for (relation, effective, published), matrix in self.matrices.items():
            if relation == predicate and max(effective, published) <= as_of:
                responses.setdefault(effective, self.np.zeros(self.encoder.dim, dtype="int64"))
                responses[effective] += activation @ matrix
        if self._codes is None:
            values = sorted({v for _, v in self.vocabulary})
            self._codes = {v: self._vector("object", v) for v in values}
        visible = sorted({v for year, v in self.vocabulary if year <= as_of})
        if not visible:
            return None
        codes = self.np.stack([self._codes[v] for v in visible])
        for effective in sorted(responses, reverse=True):
            scores = (codes @ responses[effective]) / (self.encoder.dim ** 2)
            ranked = sorted(zip(scores.tolist(), visible))
            score, value = ranked[-1]
            second = ranked[-2][0] if len(ranked) > 1 else 0
            if score >= self.confidence and score - second >= self.margin:
                return value
        return None

    def storage(self):
        return {"matrix_bytes": sum(m.nbytes for m in self.matrices.values()),
                "vocabulary_bytes": len(json_bytes(list(self.vocabulary.items()))),
                "rollback_bytes": len(json_bytes(self.ledger)),
                "records_bytes": 0,
                "index_bytes": len(json_bytes(list(self.counts.items()))),
                "buckets": len(self.matrices),
                "max_bucket_load": max(self.counts.values(), default=0),
                "output_code_cache_bytes": sum(v.nbytes for v in (self._codes or {}).values())}


def evidence_line(subject, predicate, value, as_of):
    return f"[As of year {as_of}] {subject} {predicate} {value}."


class SharedMemory:
    def __init__(self, arm, aliases=None, dim=64, seed=66):
        if arm not in ARMS:
            raise ValueError(arm)
        self.arm, self.aliases = arm, aliases or {}
        self.weights = ArrayWeights(dim, seed) if arm in ("matrix", "hybrid") else None
        self.exact = ExactMemory(arm != "sparse") if arm != "matrix" else None

    def edit(self, name, claims=None):
        if self.weights is not None:
            self.weights.edit(name, claims)
        if self.exact is not None:
            self.exact.edit(name, claims)

    def _path(self, lookup, subject, chain, as_of, count, budget):
        lines = []
        subject = self.aliases.get(key(subject), subject)
        for relation in chain:
            value = lookup(subject, relation, as_of)
            if value is None:
                return None, "\n".join(lines)
            line = evidence_line(subject, relation, value, as_of)
            text = "\n".join([*lines, line])
            if count(text) > budget:
                return None, "\n".join(lines)
            lines.append(line)
            subject = self.aliases.get(key(value), value)
        return subject, "\n".join(lines)

    def query(self, subject, chain, as_of, count, budget=256):
        if not 1 <= len(chain) <= 2:
            raise ValueError("one or two relations required")
        if self.weights is not None:
            value, text = self._path(self.weights.lookup, subject, chain, as_of, count, budget)
            if value is not None or self.exact is None:
                return value, text
        return self._path(self.exact.lookup, subject, chain, as_of, count, budget)

    def storage(self):
        parts = {"aliases_bytes": len(json_bytes(self.aliases))}
        for name, memory in (("exact", self.exact), ("weights", self.weights)):
            if memory is not None:
                parts[name] = memory.storage()
        parts["total_bytes"] = parts["aliases_bytes"] + sum(
            n for block in (parts.get("exact", {}), parts.get("weights", {}))
            for field, n in block.items() if field.endswith("_bytes"))
        return parts
