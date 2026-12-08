"""CPU mutable-memory candidates and their shared bounded evidence reader."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import re

from ivik.knowledge.corpus import Document, load_corpus
from ivik.knowledge.grammar import extract, key

from .base import Candidate
from .bm25 import SqliteBm25Candidate
from .common import year_of_lines

QUESTION_FORMS = {
    ("led_by",): "Who leads the {name}?",
    ("lives_in",): "In which settlement does {name} live?",
    ("controlled_by",): "Which faction controls {name}?",
    ("lives_in", "controlled_by"): "Which faction controls the settlement where {name} lives?",
    ("registration_code",): "What is the registration code of {name}?",
}
QUESTIONS = [
    (re.compile(re.escape(form).replace(r"\{name\}", "(.+?)")), chain)
    for chain, form in reversed(tuple(QUESTION_FORMS.items()))
]
ACQUIRED = {"led_by", "lives_in", "controlled_by"}
ABSTAIN = {"status": "abstain", "value": None}
TOKENS = re.compile(r"\w+")


@dataclass(frozen=True)
class Encoder:
    """Frozen nonlinear sign projection over text tokens and the full phrase."""

    seed: int
    dim: int

    @property
    def fingerprint(self):
        data = ["shake256-sign-projection-v1", self.seed, self.dim, TOKENS.pattern]
        return hashlib.sha256(json.dumps(data).encode()).hexdigest()

    def vector(self, namespace, text):
        text = key(text)
        features = [text] * 3 + TOKENS.findall(text)
        projections = [hashlib.shake_256(
            f"{self.seed}|{namespace}|{feature}".encode()).digest(self.dim)
            for feature in features]
        return tuple(1 if sum(1 if b & 1 else -1 for b in column) > 0 else -1
                     for column in zip(*projections))


def document_claims(document):
    """Acquire positive facts using the public deterministic clause grammar."""
    claims, _ = extract(document)
    return [c for c in claims if c["predicate"] in ACQUIRED
            and c["modality"] == "asserted" and c["polarity"] == "positive"]


def pack_claims(claims, budget):
    delivered = []
    for claim in claims:
        cost = sum(len(p["text"].split()) for p in claim["provenance"])
        if cost > budget:
            break
        budget -= cost
        delivered.append(claim)
    return delivered, budget


def claim_value(claims, subject, predicate, as_of):
    """Read the newest matching assertion within the delivered package."""
    delivered = [claim for claim in claims
                 if key(claim["subject"]) == key(subject) and claim["predicate"] == predicate
                 and max(claim["effective_from"], claim["published"]) <= as_of]
    if not delivered:
        return None
    latest = max(c["effective_from"] for c in delivered)
    values = {key(c["object"]): c["object"] for c in delivered
              if c["effective_from"] == latest}
    return next(iter(values.values())) if len(values) == 1 else None


class MutableWeights:
    """Add and subtract integer outer products, with exact rollback.

    Matrices are partitioned only by relation and chronology. Inference reads
    those matrices and a public output vocabulary, never a document ledger
    or a subject-indexed claim table.
    """

    def __init__(self, encoder, confidence, margin):
        self.encoder = encoder
        self.confidence = confidence
        self.margin = margin
        self.matrices = {}
        self.counts = Counter()
        self.vocabulary = Counter()
        self.ledger = {}

    def edit(self, name, claims=None):
        adding = claims is not None
        if adding:
            entries = sorted({(c["predicate"], c["effective_from"], c["published"],
                               key(c["subject"]), c["object"]) for c in claims})
            self.ledger[name] = entries
        else:
            entries = self.ledger.pop(name)
        sign = 1 if adding else -1
        dim = self.encoder.dim
        for predicate, effective, published, subject, value in entries:
            bucket = (predicate, effective, published)
            vocabulary_entry = (max(effective, published), value)
            self.counts[bucket] += sign
            self.vocabulary[vocabulary_entry] += sign
            if not self.vocabulary[vocabulary_entry]:
                del self.vocabulary[vocabulary_entry]
            if not self.counts[bucket]:
                del self.counts[bucket], self.matrices[bucket]
                continue
            matrix = self.matrices.setdefault(bucket, [0] * (dim * dim))
            activation = self.encoder.vector("claim", f"{predicate} {subject}")
            output = self.encoder.vector("object", value)
            for row, left in enumerate(activation):
                for col, right in enumerate(output):
                    matrix[row * dim + col] += sign * left * right

    def lookup(self, subject, predicate, as_of, budget):
        activation = self.encoder.vector("claim", f"{predicate} {key(subject)}")
        dim = self.encoder.dim
        responses = {}
        for (relation, effective, published), matrix in self.matrices.items():
            if relation != predicate or max(effective, published) > as_of:
                continue
            response = responses.setdefault(effective, [0] * dim)
            for col in range(dim):
                response[col] += sum(activation[row] * matrix[row * dim + col]
                                     for row in range(dim))
        visible = {value for year, value in self.vocabulary if year <= as_of}
        codes = {value: self.encoder.vector("object", value) for value in visible}
        for effective in sorted(responses, reverse=True):
            ranked = sorted((sum(a * b for a, b in zip(responses[effective], code))
                             / (dim * dim), value) for value, code in codes.items())
            score, value = ranked[-1]
            second = ranked[-2][0] if len(ranked) > 1 else 0
            if score >= self.confidence and score - second >= self.margin:
                cost = len(f"{subject} {predicate} {value}".split())
                if cost <= budget:
                    return value, budget - cost
                break
        return None, budget

    def state(self):
        return {
            "encoder": vars(self.encoder),
            "confidence": self.confidence,
            "margin": self.margin,
            "matrices": [[*bucket, matrix] for bucket, matrix in sorted(self.matrices.items())],
            "vocabulary": [[year, value, count]
                           for (year, value), count in sorted(self.vocabulary.items())],
            "ledger": self.ledger,
        }


class MemoryCandidate(Candidate):
    supports_lifecycle = True

    def __init__(self, arm, settings):
        super().__init__()
        self.arm = arm
        self.budget = settings["evidence_token_budget"]
        self.max_hops = settings["max_hops"]
        self.raw = SqliteBm25Candidate() if arm == "raw-bm25" else None
        self.weights = None
        if arm in ("neural-memory", "hybrid-memory"):
            config = settings["encoder"]
            self.weights = MutableWeights(Encoder(config["seed"], config["dim"]),
                                          config["gate_confidence"],
                                          config["gate_margin"])
        self.claims = {}
        self.edits = defaultdict(dict)
        self.edges = defaultdict(dict)

    def ingest(self, corpus_dir, config):
        if self.raw is not None:
            self.raw.ingest(corpus_dir, config)
        else:
            for document in load_corpus(corpus_dir):
                self._insert(document)

    def _indices(self, claim):
        subject = key(claim["subject"])
        if self.arm == "sparse-edit":
            yield self.edits, (subject, claim["predicate"])
        if self.arm in ("connected-deterministic", "hybrid-memory"):
            yield self.edges, subject
            if key(claim["object"]) != subject:
                yield self.edges, key(claim["object"])

    def _insert(self, document):
        claims = document_claims(document)
        if self.weights is not None:
            self.weights.edit(document.name, claims)
        if self.arm != "neural-memory":
            self.claims[document.name] = claims
            for number, claim in enumerate(claims):
                for index, term in self._indices(claim):
                    index[term][(document.name, number)] = claim

    def add_document(self, name, text):
        if self.raw is not None:
            self.raw.add_document(name, text)
        else:
            lines = text.split("\n")
            self._insert(Document(name, hashlib.sha256(text.encode()).hexdigest(),
                                  year_of_lines(lines), lines))

    def remove_document(self, name):
        if self.raw is not None:
            self.raw.remove_document(name)
            return
        if self.weights is not None:
            self.weights.edit(name)
        if self.arm != "neural-memory":
            for number, claim in enumerate(self.claims.pop(name)):
                for index, term in self._indices(claim):
                    del index[term][name, number]
                    if not index[term]:
                        del index[term]

    def _raw_reader(self, subject, predicate, as_of, budget):
        snippets = {}
        remaining = budget
        for year, doc, number, text, _ in self.raw.search(
                f"{subject} {predicate.replace('_', ' ')}", as_of, depth=budget):
            cost = len(text.split())
            if cost > remaining:
                break
            remaining -= cost
            snippets.setdefault((doc, year), {})[number] = text
        claims = []
        for (doc, year), lines in snippets.items():
            body = [""] * max(lines)
            for number, text in lines.items():
                body[number - 1] = text
            claims.extend(document_claims(Document(doc, "", year, body)))
        return claim_value(claims, subject, predicate, as_of), remaining

    def _acquired_reader(self, subject, predicate, as_of, budget):
        if self.arm == "sparse-edit":
            rows = self.edits.get((key(subject), predicate), {}).values()
        else:
            rows = self.edges.get(key(subject), {}).values()
        ranked = sorted((c for c in rows if max(c["published"], c["effective_from"]) <= as_of),
                        key=lambda c: (c["predicate"] != predicate, -c["effective_from"],
                                       key(c["subject"]) != key(subject),
                                       c["published"], c["provenance"][0]["document"],
                                       c["provenance"][0]["line"]))
        package, remaining = pack_claims(ranked, budget)
        return claim_value(package, subject, predicate, as_of), remaining

    def _read(self, lookup, subject, chain, as_of):
        budget = self.budget
        for predicate in chain:
            subject, budget = lookup(subject, predicate, as_of, budget)
            if subject is None:
                return ABSTAIN.copy()
        return {"status": "answer", "value": subject}

    def answer(self, question):
        as_of = question["as_of"]
        prefix = f"As of year {as_of}: "
        text = question["question"]
        if text.startswith(prefix):
            for pattern, chain in QUESTIONS:
                found = pattern.fullmatch(text[len(prefix):])
                if not found or len(chain) > self.max_hops:
                    continue
                subject = found[1]
                if self.weights is not None:
                    # The gate selects one evidence route. The fallback has its
                    # own package when the neural route yields no answer.
                    answer = self._read(self.weights.lookup, subject, chain, as_of)
                    if self.arm == "neural-memory" or answer["status"] == "answer":
                        return answer
                lookup = self._raw_reader if self.raw is not None else self._acquired_reader
                return self._read(lookup, subject, chain, as_of)
        return ABSTAIN.copy()

    def encoder_fingerprint(self):
        return self.weights.encoder.fingerprint if self.weights is not None else None

    def storage_bytes(self):
        if self.raw is not None:
            return self.raw.storage_bytes()
        # The adjacency and sparse indexes are derived from these records.
        state = {"claims": self.claims,
                 "weights": self.weights.state() if self.weights is not None else None}
        return len(json.dumps(state, sort_keys=True, separators=(",", ":")).encode())

    def close(self):
        if self.raw is not None:
            self.raw.close()
