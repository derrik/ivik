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

#: The two Weaver arms (005G.2 baselines). They reach the local model only
#: through the trusted mediator bridge; the worker itself keeps no sockets.
WEAVER_ARMS = ("raw-bge", "connected-local-llm")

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
#: 005G.2 token bounds for the local model (extraction and greedy reader).
EXTRACT_MAX_TOKENS = 4096
READ_MAX_TOKENS = 256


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
        if adding and name in self.ledger:
            self.edit(name)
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


class BgeStyleEmbedder:
    """Deterministic standard-library stand-in for the pinned BGE artifact.

    This host has no torch/transformers inference runtime, so vectors use
    the same frozen sign projection the CPU encoder uses (seed and
    dimension from the protocol), the registry's BGE query instruction on
    queries only, and L2 normalisation for cosine ranking. The report
    discloses this runtime honestly.
    """

    def __init__(self, dim, seed, prefix):
        self.dim = max(1, int(dim))
        self.seed = int(seed)
        self.prefix = prefix or ""

    @property
    def fingerprint(self):
        data = ["bge-style-stdlib-sign-projection-v1", self.seed, self.dim,
                self.prefix]
        return hashlib.sha256(json.dumps(data).encode()).hexdigest()

    def _signs(self, text):
        text = key(text)
        features = [text] * 3 + TOKENS.findall(text)
        columns = [hashlib.shake_256(
            f"{self.seed}|{feature}".encode()).digest(self.dim)
            for feature in features]
        return [1 if sum(1 if byte & 1 else -1 for byte in column) > 0 else -1
                for column in zip(*columns)]

    def vector(self, text, query=False):
        import math
        signs = self._signs(self.prefix + text if query else text)
        norm = math.sqrt(len(signs)) or 1.0
        return tuple(sign / norm for sign in signs)


class MemoryCandidate(Candidate):
    supports_lifecycle = True

    def __init__(self, arm, settings, llm=None):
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
        # Weaver arms: the trusted mediator bridge (None only when the
        # controller did not start one, which fails closed to abstention).
        self.llm = llm
        self.model = (settings.get("weaver") or {}).get("model")
        self.embedder = None
        self.lines = []
        self.weaver_cost = {"embeddings": 0, "embedding_ms": 0.0}
        if arm == "raw-bge":
            config = (settings.get("weaver") or {}).get("bge") or {}
            self.embedder = BgeStyleEmbedder(
                config.get("dim", 384), settings["encoder"]["seed"],
                config.get("prefix"))

    def ingest(self, corpus_dir, config):
        if self.raw is not None:
            self.raw.ingest(corpus_dir, config)
        elif self.arm == "raw-bge":
            for document in load_corpus(corpus_dir):
                self._embed_document(document)
        elif self.arm == "connected-local-llm":
            for document in load_corpus(corpus_dir):
                self._insert_claims(document.name, self._extract(document))
        else:
            for document in load_corpus(corpus_dir):
                self._insert(document)

    def _indices(self, claim):
        subject = key(claim["subject"])
        if self.arm == "sparse-edit":
            yield self.edits, (subject, claim["predicate"])
        if self.arm in ("connected-deterministic", "hybrid-memory",
                        "connected-local-llm"):
            yield self.edges, subject
            if key(claim["object"]) != subject:
                yield self.edges, key(claim["object"])

    def _insert(self, document):
        self._insert_claims(document.name, document_claims(document))

    def _insert_claims(self, name, claims):
        if name in self.claims or (self.weights is not None and name in self.weights.ledger):
            self.remove_document(name)
        if self.weights is not None:
            self.weights.edit(name, claims)
        if self.arm != "neural-memory":
            self.claims[name] = claims
            for number, claim in enumerate(claims):
                for index, term in self._indices(claim):
                    index[term][(name, number)] = claim

    def add_document(self, name, text):
        if self.raw is not None:
            self.raw.add_document(name, text)
        elif self.arm == "raw-bge":
            self._embed_document(Document(
                name, hashlib.sha256(text.encode()).hexdigest(),
                year_of_lines(text.split("\n")), text.split("\n")))
        elif self.arm == "connected-local-llm":
            document = Document(name, hashlib.sha256(text.encode()).hexdigest(),
                                year_of_lines(text.split("\n")),
                                text.split("\n"))
            self._insert_claims(name, self._extract(document))
        else:
            lines = text.split("\n")
            self._insert(Document(name, hashlib.sha256(text.encode()).hexdigest(),
                                  year_of_lines(lines), lines))

    def remove_document(self, name):
        if self.raw is not None:
            self.raw.remove_document(name)
            return
        if self.arm == "raw-bge":
            self.lines = [row for row in self.lines if row[0] != name]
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

    # -- Weaver arms (005G.2 retrieval/acquisition, shared local reader) --

    def _embed_document(self, document):
        from time import perf_counter
        began = perf_counter()
        for number, text in enumerate(document.lines):
            if not text.strip():
                continue
            vector = self.embedder.vector(text)
            self.lines.append((document.name, document.year, number, text, vector))
            self.weaver_cost["embeddings"] += 1
        self.weaver_cost["embedding_ms"] += (perf_counter() - began) * 1000

    def _extract(self, document):
        """005G.2 acquisition through the trusted mediator; [] on failure."""
        if self.llm is None:
            return []
        from ivik.acquisition import schema
        request = {"role": "extract", "backend": "local", "model": self.model,
                   "system": schema.INSTRUCTION, "user": schema.user_content(document),
                   "schema": schema.CLAIMS_SCHEMA, "max_tokens": EXTRACT_MAX_TOKENS,
                   "temperature": 0, "seed": 0}
        reply = self.llm(request)
        if not isinstance(reply, dict) or reply.get("outcome") != "ok":
            return []
        parsed = schema.parse_reply(reply.get("text"), document)
        return [claim for claim in parsed.claims
                if claim["predicate"] in ACQUIRED
                and claim["modality"] == "asserted"
                and claim["polarity"] == "positive"]

    def _llm_read(self, subject, as_of, package):
        """The one shared greedy local reader, 256-token evidence budget."""
        if self.llm is None:
            return ABSTAIN.copy()
        from ivik.llm.parsing import ANSWER_SCHEMA, parse_answer
        from ivik.llm.prompt import SYSTEM_PROMPT, user_message
        request = {"role": "read", "backend": "local", "model": self.model,
                   "system": SYSTEM_PROMPT,
                   "user": user_message(subject, as_of, package or None),
                   "schema": ANSWER_SCHEMA, "max_tokens": READ_MAX_TOKENS,
                   "temperature": 0, "seed": 0}
        reply = self.llm(request)
        answer = (parse_answer(reply.get("text"))
                  if isinstance(reply, dict) and reply.get("outcome") == "ok"
                  else None)
        return answer if answer is not None else ABSTAIN.copy()

    def _bge_package(self, subject, chain, as_of):
        """005G.2 raw-bge packing: BGE-ranked lines within the token budget."""
        remaining = self.budget
        picked = []
        for predicate in chain:
            query = self.embedder.vector(
                f"{subject} {predicate.replace('_', ' ')}", query=True)
            scored = sorted(
                ((sum(a * b for a, b in zip(query, vector)), name, number, text)
                 for name, year, number, text, vector in self.lines if year <= as_of),
                key=lambda row: (-row[0], row[1], row[2]))
            chosen = []
            for _score, name, number, text in scored:
                cost = len(text.split())
                if cost > remaining:
                    continue
                remaining -= cost
                chosen.append(text)
            if chosen:
                picked.append("\n".join(chosen))
                claims = []
                for text in chosen:
                    claims.extend(document_claims(Document("x", "", as_of, [text])))
                resolved = claim_value(claims, subject, predicate, as_of)
                if resolved is not None:
                    subject = resolved
        return "\n\n".join(picked)

    def _claim_package(self, subject, chain, as_of):
        """Packed acquired claims for the connected-local-llm reader."""
        rows = self.edges.get(key(subject), {}).values()
        ranked = sorted((claim for claim in rows
                         if max(claim["published"], claim["effective_from"]) <= as_of),
                        key=lambda claim: (claim["predicate"] != chain[0],
                                           -claim["effective_from"],
                                           key(claim["subject"]) != key(subject),
                                           claim["published"],
                                           claim["provenance"][0]["document"],
                                           claim["provenance"][0]["line"]))
        package, _remaining = pack_claims(ranked, self.budget)
        return " | ".join(" ".join(part["text"] for part in claim["provenance"])
                          for claim in package)

    def _weaver_answer(self, subject, chain, as_of, question):
        if self.arm == "raw-bge":
            package = self._bge_package(subject, chain, as_of)
        else:
            package = self._claim_package(subject, chain, as_of)
        return self._llm_read(question, as_of, package)

    def weaver_stats(self):
        return dict(self.weaver_cost)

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
                if self.arm in WEAVER_ARMS:
                    return self._weaver_answer(subject, chain, as_of, text)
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
        if self.arm == "raw-bge":
            state = {"lines": [[name, year, number, text]
                               for name, year, number, text, _ in self.lines]}
            return len(json.dumps(state, sort_keys=True, separators=(",", ":")).encode())
        # The adjacency and sparse indexes are derived from these records.
        state = {"claims": self.claims,
                 "weights": self.weights.state() if self.weights is not None else None}
        return len(json.dumps(state, sort_keys=True, separators=(",", ":")).encode())

    def close(self):
        if self.raw is not None:
            self.raw.close()
