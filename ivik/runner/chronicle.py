"""Chronicle frontier tournament library (Experiment 005D.F).

Standard library only. This module owns everything the Chronicle CLI modes
need, so the runner, the audit and the analysis share one implementation:

* the frozen protocol (``samples/experiment-005/005d/frontier/
  frozen-frontier.json``): load, hash and validate against the
  preregistration;
* the candidate source hash (``candidate_source_sha256``): sha256 over the
  concatenated ``'<relpath>\\0<file sha256>\\n'`` of every ``*.py`` under
  ``ivik/candidates``, ``ivik/pathfinder`` and ``ivik/retrieval``;
* world rebuilding: each world is rebuilt with the existing paired study
  generator (``generate-benchmark --paired --publication matched
  --families heldout --seed S``) and compared with the committed manifest;
* archived condition-C selections: loaded from the raw ``.json.gz`` files,
  never re-selected;
* evidence serialization: exactly what ``samples/experiment-005/005d/scripts/
  frontier.py`` costs (per distinct document, title and Year lines once,
  then the selected lines in delivered order);
* evidence classes: the archived coverage at the arm budget for package
  arms, ``absent`` for closed book, ``complete`` for oracle and corpus,
  ``n/a`` for unavailable questions;
* item order: non-corpus items by world, question id, arm; corpus items
  (first ``corpus_worlds`` worlds) last;
* the oracle arm: minimum-cost complete evidence paths, built only when the
  pinned Qwen3 tokenizer is present (``tokenizers`` stays optional);
* estimate/worst-case figures: estimated ``((bytes/3.6 + 40) * in + 30 *
  out) / 1e6``, worst case ``(bytes * in + 256 * out) / 1e6`` per call.
"""

from contextlib import contextmanager
from pathlib import Path

import gzip
import hashlib
import itertools
import json
import math
import os
import re
import shutil
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

#: Default frozen protocol (relative to the repository root).
DEFAULT_PROTOCOL = os.path.join(
    ROOT, "samples", "experiment-005", "005d", "frontier", "frozen-frontier.json")
#: Committed evaluation seeds; the protocol uses the first 10.
SEEDS_FILE = os.path.join(
    ROOT, "samples", "experiment-005", "005d", "evaluation", "seeds.txt")
#: Source directories whose Python files are frozen by the protocol hash.
SOURCE_DIRS = ("ivik/candidates", "ivik/pathfinder", "ivik/retrieval")
#: Pinned tokenizer identity (Qwen/Qwen3-Embedding-0.6B@97b0c614).
TOKENIZER_SHA256 = "def76fb086971c7867b829c23a26261e38d9d74e02139253b38aeb9df8b4b50a"
TOKENIZER_REL = os.path.join("qwen3-0.6b", "files", "tokenizer.json")
#: Fallback location of the pinned tokenizer.
TOKENIZER_FALLBACK = os.path.join("~", ".local", "share", "ivik", "models",
                                  "qwen3-0.6b", "files", "tokenizer.json")
#: Cap on enumerated oracle path combinations per question.
MAX_PATHS = 20000

#: The values the frozen protocol must carry (constraint PROTOCOL).
EXPECTED = {
    "schema": "ivik.chronicle-frontier/v1",
    "model": "claude-sonnet-4-6",
    "provider": "anthropic-messages",
    "input_price_per_mtok": 3.0,
    "output_price_per_mtok": 15.0,
    "temperature": 0,
    "max_output_tokens": 256,
    "response_format": "json-schema",
    "condition": "C",
    "corpus_worlds": 2,
    "arms": ["none", "oracle@T256", "pkg:graph-h2+hash+path@T256",
             "pkg:hybrid-graph-hash-h2+bm25+top@T256", "pkg:dense-bge-small@T256",
             "pkg:sqlite-bm25@T256", "pkg:dense-bge-small@T1024",
             "pkg:graph-h2+hash+path@T1024", "corpus"],
    "caps": {"total_usd": 10.0, "preflight_usd": 0.5, "main_usd": 9.0},
    "prior_spent_usd": 0.0,
    "bootstrap": {"replicates": 5000, "seed": 20261202},
    "raw": "samples/experiment-005/005d/evaluation/raw",
    "manifests": "samples/experiment-005/005d/evaluation/studies",
}
EXPECTED_CONTRASTS = [
    {"a": "pkg:dense-bge-small@T256", "b": "pkg:graph-h2+hash+path@T256",
     "class": "preregistered"},
    {"a": "pkg:dense-bge-small@T256", "b": "oracle@T256", "class": "preregistered"},
    {"a": "pkg:graph-h2+hash+path@T256", "b": "none", "class": "preregistered"},
    {"a": "pkg:dense-bge-small@T1024", "b": "pkg:dense-bge-small@T256",
     "class": "preregistered"},
    {"a": "pkg:graph-h2+hash+path@T1024", "b": "pkg:graph-h2+hash+path@T256",
     "class": "preregistered"},
    {"a": "pkg:dense-bge-small@T256", "b": "pkg:sqlite-bm25@T256",
     "class": "exploratory"},
]


class ChronicleError(ValueError):
    """User-facing error inside the Chronicle modes."""


# --------------------------------------------------------------------------
# Protocol


def protocol_seeds(count=10):
    """The first ``count`` seeds of the committed evaluation seeds file."""
    with open(SEEDS_FILE, encoding="utf-8") as handle:
        seeds = [line.strip() for line in handle if line.strip()]
    return seeds[:count]


def load_protocol(path=None):
    """Load the frozen protocol; raises ChronicleError when unreadable."""
    path = path or DEFAULT_PROTOCOL
    try:
        with open(path, encoding="utf-8") as handle:
            protocol = json.load(handle)
    except OSError as exc:
        raise ChronicleError("cannot read protocol: %s" % exc)
    except ValueError as exc:
        raise ChronicleError("protocol is not valid JSON: %s" % exc)
    if not isinstance(protocol, dict):
        raise ChronicleError("protocol must be a JSON object")
    return protocol


def protocol_sha256(path=None, protocol=None):
    """sha256 of the protocol file bytes (identity used by the ledger)."""
    if protocol is not None:
        path = path or DEFAULT_PROTOCOL
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise ChronicleError("cannot read protocol: %s" % exc)
    return hashlib.sha256(data).hexdigest()


def candidate_source_sha256():
    """sha256 over '<relpath>\\0<file sha256>\\n' of the candidate sources.

    Concatenation order: sorted repository-root-relative paths of every
    ``*.py`` in the Chronicle worker bundle under ``ivik/candidates``,
    ``ivik/pathfinder`` and ``ivik/retrieval``. Experiment 006 loads its
    adapter separately, under its own frozen fingerprint.
    """
    files = []
    for directory in SOURCE_DIRS:
        base = os.path.join(ROOT, directory)
        for root, _, names in os.walk(base):
            for name in names:
                if name.endswith(".py"):
                    path = os.path.join(root, name)
                    relpath = os.path.relpath(path, ROOT)
                    if relpath != os.path.join("ivik", "candidates", "neural_memory.py"):
                        files.append(relpath)
    digest = hashlib.sha256()
    for relpath in sorted(files):
        with open(os.path.join(ROOT, relpath), "rb") as handle:
            file_hash = hashlib.sha256(handle.read()).hexdigest()
        digest.update(("%s\0%s\n" % (relpath, file_hash)).encode("utf-8"))
    return digest.hexdigest()


def check_protocol(protocol):
    """``(ok, detail)``: the protocol carries exactly the preregistered values."""
    problems = []
    for key, expected in EXPECTED.items():
        if protocol.get(key) != expected:
            problems.append("%s differs from the preregistration" % key)
    if protocol.get("worlds") != protocol_seeds(10):
        problems.append("worlds differ from the first 10 evaluation seeds")
    if protocol.get("contrasts") != EXPECTED_CONTRASTS:
        problems.append("contrasts differ from the preregistration")
    sha = protocol.get("candidate_source_sha256")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        problems.append("candidate_source_sha256 is not a sha256 hex digest")
    if problems:
        return False, "; ".join(problems)
    return True, ("schema=%s model=%s worlds=%d arms=%d contrasts=%d"
                  % (protocol["schema"], protocol["model"],
                     len(protocol["worlds"]), len(protocol["arms"]),
                     len(protocol["contrasts"])))


# --------------------------------------------------------------------------
# Tokenizer (optional; only the oracle arm needs it)


def model_dir(environ=None):
    environ = os.environ if environ is None else environ
    explicit = environ.get("IVIK_MODEL_DIR")
    if explicit:
        return explicit
    home = environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")
    return os.path.join(home, "models")


def tokenizer_path(environ=None):
    """Path of the pinned tokenizer, or None when it is not present."""
    candidates = [os.path.join(model_dir(environ), TOKENIZER_REL),
                  os.path.expanduser(TOKENIZER_FALLBACK)]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def load_tokens(path):
    """The pinned tokenizer wrapper; raises ChronicleError when unavailable."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise ChronicleError("cannot read tokenizer: %s" % exc)
    digest = hashlib.sha256(data).hexdigest()
    if digest != TOKENIZER_SHA256:
        raise ChronicleError("tokenizer hash mismatch: %s" % digest)
    try:
        from tokenizers import Tokenizer
    except ImportError:
        raise ChronicleError("the tokenizers package is not installed")
    tokens = Tokenizer.from_file(path)
    cache = {}

    def count(text):
        found = cache.get(text)
        if found is None:
            found = len(tokens.encode(text, add_special_tokens=False).ids)
            cache[text] = found
        return found

    return count


# --------------------------------------------------------------------------
# Corpora, archived selections and evidence serialization


def corpus_documents(corpus_dir):
    documents = {}
    for name in sorted(os.listdir(corpus_dir)):
        if name.endswith(".md"):
            with open(os.path.join(corpus_dir, name), encoding="utf-8") as handle:
                documents[name] = handle.read()
    return documents


class Corpus:
    """Line texts of one public corpus; token costs only with a tokenizer."""

    def __init__(self, corpus_dir, count=None):
        self.dir = corpus_dir
        self.docs = corpus_documents(corpus_dir)
        self.lines = {name: text.split("\n") for name, text in self.docs.items()}
        self.count = count
        self.header = {}
        if count is not None:
            self.header = {name: count(lines[0] + "\n" + lines[1] + "\n")
                           for name, lines in self.lines.items()}

    def line_cost(self, ref):
        doc, line = ref
        return self.count(self.lines[doc][line - 1] + "\n")

    def cost(self, refs):
        seen, total = set(), 0
        for ref in refs:
            if ref[0] not in seen:
                seen.add(ref[0])
                total += self.header[ref[0]]
            total += self.line_cost(ref)
        return total

    def tokens(self, text):
        if self.count is None:
            return None
        return self.count(text)


def permitted_documents(documents, as_of):
    """Text of every document dated ``Year <= as_of``; undated ones excluded."""
    texts = []
    for name in sorted(documents):
        match = re.search(r"^Year: (\d+)$", documents[name], re.M)
        if match and int(match[1]) <= as_of:
            texts.append(documents[name])
    return "\n".join(texts)


def serialize(lines, refs):
    """The serialized evidence text the evaluator costs (scripts/frontier.py)."""
    order, picked = [], {}
    for doc, line in refs:
        if doc not in picked:
            order.append(doc)
            picked[doc] = []
        picked[doc].append(lines[doc][line - 1])
    parts = []
    for doc in order:
        head = lines[doc][:2]
        parts.append("\n".join(head + picked[doc]))
    return "\n\n".join(parts)


def load_selections(raw, seed, candidate):
    """Archived condition-C selections: (condition, qid, budget) -> (refs, entry).

    ``refs`` are the delivered (document, line) references; when an archive
    entry carries no explicit refs, the first ``n`` of the deep selection
    are delivered (exactly as scripts/frontier.py loads them).
    """
    path = os.path.join(raw, "eval-%s" % seed, candidate + ".json.gz")
    if not os.path.isfile(path):
        raise ChronicleError("archive missing: %s" % path)
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ChronicleError("cannot read archive %s: %s" % (path, exc))
    out = {}
    for record in payload["records"]:
        for budget, entry in record["budgets"].items():
            refs = entry.get("refs")
            if refs is None:
                refs = record["deep"][:entry["n"]]
            out[(record["condition"], record["id"], int(budget))] = \
                ([tuple(ref) for ref in refs], entry)
    return out


def oracle_refs(corpus, hops, count):
    """Refs of the minimum-cost complete path (ties: fewest lines, sorted)."""
    best = None
    for combo in itertools.islice(itertools.product(*hops), MAX_PATHS):
        refs = sorted(set().union(*combo))
        key = (corpus.cost(refs), len(refs), refs)
        if best is None or key < best:
            best = key
    return None if best is None else best[2]


# --------------------------------------------------------------------------
# Study loading (rebuilt worlds), question accounting and hops


CONDITIONS = ("control", "A", "B", "C", "B-delayed", "C-delayed", "v4")
ANNOTATIONS = {"B": "matched", "C": "matched", "B-delayed": "delayed",
               "C-delayed": "delayed", "v4": "delayed"}
PREDICATES = {"leader": "led_by", "residence": "lives_in",
              "control": "controlled_by", "planet": "located_on",
              "system": "in_system", "star": "star", "climate": "climate",
              "occupation": "occupation"}
MUTABLE = ("leader", "residence", "control")
SUBJECTS = {"leader": "factions", "residence": "characters",
            "control": "settlements", "system": "planets",
            "planet": "settlements", "star": "systems",
            "climate": "planets", "occupation": "characters"}


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def rebuild_study(seed, out_dir):
    """Rebuild one world with the existing paired study generator.

    Equivalent to ``generate-benchmark --paired --publication matched
    --families heldout --seed S`` at the committed settings (size 5,
    mutations 4, per-category 5, standard length, all levels 1).
    """
    from ivik.narrative import NarrativeSettings
    from ivik.narrative.study import build_study
    settings = NarrativeSettings(
        "heldout", "standard",
        variation=1, distractors=1, ambiguity=1, coreference=1,
        history=1, conflicts=1)
    try:
        build_study(out_dir, int(seed), 5, 4, 5, settings)
    except Exception as exc:  # generator errors become audit failures
        raise ChronicleError("cannot rebuild world %s: %s" % (seed, exc))


class ChronicleStudy:
    """One rebuilt study: per-condition corpora, questions and answer keys.

    ``count`` is the optional pinned-tokenizer count function; hops and
    answer keys never need it, only oracle cost does.
    """

    def __init__(self, path, count=None):
        from ivik.narrative.contract import Access, read_document_years
        from ivik.runner.narrative import _claim_groups
        from ivik.validation.facts import FactIndex, derive_path
        from ivik.world import index

        self.path = path
        public = os.path.join(path, "public")
        private = os.path.join(path, "private")
        self.meta = read_json(os.path.join(path, "study.json"))
        self.world = read_json(os.path.join(private, "world.json"))
        self.corpus_dir = {c: os.path.join(public, c, "corpus")
                           for c in CONDITIONS}
        self.questions = {c: read_json(os.path.join(public, c, "questions.json"))
                          for c in CONDITIONS}
        self.answers = {c: {a["id"]: a for a in read_json(
            os.path.join(private, c, "answers.json"))} for c in CONDITIONS}
        corpora = {}
        for condition in CONDITIONS:
            key = self.meta["conditions"][condition]["corpus"]
            if key not in corpora:
                corpora[key] = Corpus(self.corpus_dir[condition], count)
        self.corpus = {c: corpora[self.meta["conditions"][c]["corpus"]]
                       for c in CONDITIONS}
        control = {q["id"]: q for q in self.questions["control"]}
        mapping = read_json(os.path.join(private, "mapping.json"))
        original = {c: {pair[c]: control[pair["control"]] for pair in mapping}
                    for c in CONDITIONS if c != "v4"}
        facts = FactIndex(self.corpus["control"].docs)
        access = {}
        for kind in ("matched", "delayed"):
            ann = {n: read_json(os.path.join(private, "annotations-" + kind,
                                              n + ".json"))
                   for n in ("entities", "claims", "evidence")}
            cond = "B" if kind == "matched" else "B-delayed"
            access[kind] = Access(ann["entities"], ann["claims"], ann["evidence"],
                                  read_document_years(self.corpus_dir[cond]))
        names = index(self.world)
        subjects = {key: {r["name"]: r["id"] for r in self.world[key]}
                    for key in set(SUBJECTS.values())}

        def template_hops(question):
            _, _, path_ = derive_path(self.world, question)
            return [[frozenset([ref]) for ref in
                     sorted(facts.support(edge, question["as_of"]))]
                    for edge in path_]

        def narrative_hops(question, acc):
            _, _, path_ = derive_path(self.world, question)
            hops = []
            for edge in path_:
                predicate = edge["predicate"]
                subject = subjects[SUBJECTS[predicate]][edge["subject"]]
                groups = []
                for claim in acc.by_sp.get((subject, PREDICATES[predicate]), ()):
                    value = claim["object"]
                    if value in names:
                        value = names[value]["name"]
                    if (not claim["truth"] or value != edge["object"]
                            or (predicate in MUTABLE
                                and claim["valid_from"] != edge["since"])):
                        continue
                    groups.extend(_claim_groups(acc, claim["claim_id"],
                                                question["as_of"]))
                hops.append(groups)
            return hops

        self.hops = {c: {} for c in CONDITIONS}
        for condition in CONDITIONS:
            for question in self.questions[condition]:
                answer = self.answers[condition][question["id"]]
                if not answer["available"]:
                    continue
                if condition == "v4":
                    hops = [_claim_groups(access["delayed"], claim, question["as_of"])
                            for claim in answer["proof"]]
                elif condition in ("control", "A"):
                    hops = template_hops(original[condition][question["id"]])
                else:
                    hops = narrative_hops(original[condition][question["id"]],
                                          access[ANNOTATIONS[condition]])
                self.hops[condition][question["id"]] = hops

    def annotation_ids(self):
        """Private entity and claim ids of the rebuilt world (isolation check)."""
        ids = set()
        for kind in ("matched", "delayed"):
            base = os.path.join(self.path, "private", "annotations-" + kind)
            for entity in read_json(os.path.join(base, "entities.json")):
                ids.add(entity["id"])
            for claim in read_json(os.path.join(base, "claims.json")):
                ids.add(claim["claim_id"])
        return ids


def question_accounting(study, condition="C"):
    """``(answerable, unanswerable, contradictory)`` of one condition."""
    answerable = unanswerable = contradictory = 0
    for answer in study.answers[condition].values():
        if answer["available"]:
            answerable += 1
        else:
            unanswerable += 1
        if answer.get("status") == "contradictory" or \
                answer.get("epistemic") == "contradictory":
            contradictory += 1
    return answerable, unanswerable, contradictory


# --------------------------------------------------------------------------
# Plan building


def parse_arm(arm):
    """``(kind, candidate_or_None, budget_or_None)`` for a protocol arm."""
    if arm == "none":
        return ("none", None, None)
    if arm == "corpus":
        return ("corpus", None, None)
    if arm.startswith("oracle@T"):
        return ("oracle", None, int(arm[8:]))
    if arm.startswith("pkg:"):
        candidate, budget = arm[4:].rsplit("@T", 1)
        return ("pkg", candidate, int(budget))
    raise ChronicleError("unknown arm: %s" % arm)


def evidence_class(arm, available, entry=None):
    """``complete|partial|absent|n/a`` of one item (constraint AUDIT)."""
    if not available:
        return "n/a"
    kind = parse_arm(arm)[0]
    if kind == "none":
        return "absent"
    if kind in ("oracle", "corpus"):
        return "complete"
    # package arm: the archived coverage at the arm budget
    coverage = entry.get("cov") if entry is not None else None
    return coverage if coverage in ("complete", "partial") else "absent"


def build_items(studies, raw, arms, condition="C", count=None,
                corpus_worlds=2):
    """The planned items, in protocol order.

    ``studies`` maps seed -> rebuilt study directory. Non-corpus items come
    first by world, question id, arm; corpus items (first ``corpus_worlds``
    worlds) come last. Each item carries ``content`` (the user message),
    ``evidence`` (class), ``evidence_tokens``, ``prompt_bytes`` and the
    archived ``answer`` key.
    """
    from ivik.llm.prompt import SYSTEM_PROMPT, user_message

    seeds = list(studies)
    # Accept either rebuilt study directories or loaded ChronicleStudy objects.
    studies = {seed: (study if isinstance(study, ChronicleStudy)
                      else ChronicleStudy(study, count))
               for seed, study in studies.items()}
    corpus_studies = seeds[:corpus_worlds]
    selections = {}
    for arm in arms:
        kind, candidate, _ = parse_arm(arm)
        if kind == "pkg" and candidate not in selections:
            selections[candidate] = {
                seed: load_selections(raw, seed, candidate) for seed in seeds}
    corpora = {}

    def corpus_for(study):
        key = id(study)
        if key not in corpora:
            corpora[key] = study.corpus[condition]
        return corpora[key]

    items = []
    for seed in seeds:
        study = studies[seed]
        corpus = corpus_for(study)
        for question in sorted(study.questions[condition],
                               key=lambda q: q["id"]):
            qid = question["id"]
            answer = study.answers[condition][qid]
            for arm in arms:
                kind, candidate, budget = parse_arm(arm)
                if kind == "corpus":
                    continue
                documents = None
                entry = None
                evidence_tokens = None
                if kind == "none":
                    pass
                elif kind == "oracle":
                    if count is None:
                        raise ChronicleError(
                            "oracle arm requires the pinned tokenizer: %s"
                            % (tokenizer_path() or TOKENIZER_FALLBACK))
                    hops = study.hops[condition].get(qid)
                    if hops is None:
                        continue
                    refs = oracle_refs(corpus, hops, count)
                    documents = serialize(corpus.lines, refs) if refs else None
                    evidence_tokens = corpus.cost(refs) if refs else 0
                elif kind == "pkg":
                    entry_refs, entry = selections[candidate][seed][(condition, qid, budget)]
                    documents = serialize(corpus.lines, entry_refs) if entry_refs else None
                    evidence_tokens = entry["tokens"]
                content = user_message(question["question"], question["as_of"],
                                       documents)
                text = SYSTEM_PROMPT + content
                items.append({
                    "seed": seed, "world": "eval-%s" % seed, "arm": arm,
                    "question": question, "answer": answer,
                    "content": content,
                    "evidence": evidence_class(arm, answer["available"], entry),
                    "evidence_tokens": evidence_tokens,
                    "prompt_bytes": len(text.encode("utf-8")),
                })
    if "corpus" in arms:
        for seed in corpus_studies:
            study = studies[seed]
            corpus = corpus_for(study)
            for question in sorted(study.questions[condition],
                                   key=lambda q: q["id"]):
                documents = permitted_documents(corpus.docs, question["as_of"])
                content = user_message(question["question"], question["as_of"],
                                       documents)
                text = SYSTEM_PROMPT + content
                items.append({
                    "seed": seed, "world": "eval-%s" % seed, "arm": "corpus",
                    "question": question,
                    "answer": study.answers[condition][question["id"]],
                    "content": content,
                    "evidence": evidence_class(
                        "corpus", study.answers[condition][question["id"]]["available"]),
                    "evidence_tokens": corpus.tokens(documents),
                    "prompt_bytes": len(text.encode("utf-8")),
                })
    return items


def estimate_call(prompt_bytes, input_price, output_price):
    """Estimated cost of one call: ((bytes/3.6 + 40) * in + 30 * out) / 1e6."""
    return ((prompt_bytes / 3.6 + 40) * input_price + 30 * output_price) / 1e6


def worst_call(prompt_bytes, input_price, output_price, max_output_tokens=256):
    """Worst-case reservation: (bytes * in + max_output * out) / 1e6."""
    return (prompt_bytes * input_price
            + max_output_tokens * output_price) / 1e6


def arm_figures(items, input_price, output_price):
    """Per arm: calls, estimated/worst-case USD, token and byte maxima."""
    out = {}
    for item in items:
        arm = out.setdefault(item["arm"], {
            "calls": 0, "estimated_usd": 0.0, "worst_case_usd": 0.0,
            "evidence_tokens_max": None, "prompt_bytes_max": 0})
        arm["calls"] += 1
        arm["estimated_usd"] += estimate_call(item["prompt_bytes"],
                                              input_price, output_price)
        arm["worst_case_usd"] += worst_call(item["prompt_bytes"],
                                            input_price, output_price)
        arm["prompt_bytes_max"] = max(arm["prompt_bytes_max"],
                                      item["prompt_bytes"])
        tokens = item["evidence_tokens"]
        if tokens is not None:
            arm["evidence_tokens_max"] = tokens if arm["evidence_tokens_max"] \
                is None else max(arm["evidence_tokens_max"], tokens)
    return out


# --------------------------------------------------------------------------
# The audit (constraint AUDIT)


def _check(name, fn):
    try:
        status, detail = fn()
    except ChronicleError as exc:
        status, detail = "fail", str(exc)
    except Exception as exc:  # defensive: any failure is a failed check
        status, detail = "fail", "%s: %s" % (type(exc).__name__, exc)
    return "CHECK %s %s %s" % (name, status, detail)


def audit(protocol_path=None, worlds=None, environ=None):
    """``(lines, ok)`` of ``validate-benchmark --chronicle``."""
    environ = os.environ if environ is None else environ
    lines, failures = [], []

    def record(line):
        lines.append(line)
        if " fail " in line:
            failures.append(line)

    # 1. protocol ---------------------------------------------------------
    protocol = [None]

    def check_protocol_file():
        loaded = load_protocol(protocol_path)
        protocol[0] = loaded
        ok, detail = check_protocol(loaded)
        return ("pass" if ok else "fail"), detail

    record(_check("protocol", check_protocol_file))
    if protocol[0] is None:
        for name in ("candidate_sources", "worlds", "archives", "budgets",
                     "isolation", "accounting", "tokenizer", "credentials"):
            lines.append("CHECK %s fail %s" % (name, "protocol unavailable"))
            failures.append(lines[-1])
        lines.append("AUDIT fail")
        return lines, 1

    loaded = protocol[0]
    seeds = loaded["worlds"]
    count = worlds if worlds is not None else len(seeds)
    if not isinstance(count, int) or not 1 <= count <= len(seeds):
        raise ChronicleError("--worlds must be between 1 and %d" % len(seeds))
    seeds = seeds[:count]

    # 2. candidate sources --------------------------------------------------
    def check_sources():
        actual = candidate_source_sha256()
        expected = loaded.get("candidate_source_sha256")
        if actual == expected:
            return "pass", "sha256=%s" % actual
        return "fail", "expected=%s actual=%s" % (expected, actual)

    record(_check("candidate_sources", check_sources))

    # 3. worlds: rebuild and compare with the committed manifests -----------
    # (rebuilt into a temporary directory; nothing is written under IVIK_HOME)
    temporary = tempfile.mkdtemp(prefix="ivik-chronicle-audit-")
    studies = {}
    try:
        manifests = os.path.join(ROOT, loaded["manifests"])

        def check_worlds():
            for seed in seeds:
                directory = os.path.join(temporary, "eval-%s" % seed)
                try:
                    rebuild_study(seed, directory)
                except ChronicleError as exc:
                    return "fail", str(exc)
                studies[seed] = directory
                built_path = os.path.join(directory, "study.json")
                manifest_path = os.path.join(manifests, "eval-%s" % seed,
                                             "study.json")
                if not os.path.isfile(manifest_path):
                    return "fail", "missing manifest: eval-%s" % seed
                try:
                    built = read_json(built_path)
                    manifest = read_json(manifest_path)
                except (OSError, ValueError) as exc:
                    return "fail", "study.json mismatch: eval-%s (%s)" % (seed, exc)
                if built != manifest:
                    return "fail", "study.json mismatch: eval-%s" % seed
            return "pass", "worlds=%d" % len(seeds)

        record(_check("worlds", check_worlds))

        # 4. archives -------------------------------------------------------
        def check_archives():
            raw = os.path.join(ROOT, loaded["raw"])
            candidates = {}
            for arm in loaded["arms"]:
                kind, candidate, budget = parse_arm(arm)
                if kind == "pkg":
                    candidates[candidate] = budget
            records = 0
            for candidate, budget in sorted(candidates.items()):
                for seed in seeds:
                    try:
                        selections = load_selections(raw, seed, candidate)
                    except ChronicleError as exc:
                        return "fail", str(exc)
                    for question in sorted(
                            ChronicleStudyQuestions(studies[seed], "C"),
                            key=lambda q: q["id"]):
                        key = ("C", question["id"], budget)
                        if key not in selections:
                            return "fail", ("eval-%s %s has no C record at "
                                            "budget %d for %s"
                                            % (seed, candidate, budget,
                                               question["id"]))
                        records += 1
            return "pass", "candidates=%d worlds=%d records=%d" % (
                len(candidates), len(seeds), records)

        record(_check("archives", check_archives))

        # 5. budgets --------------------------------------------------------
        def check_budgets():
            raw = os.path.join(ROOT, loaded["raw"])
            checked = 0
            for arm in loaded["arms"]:
                kind, candidate, budget = parse_arm(arm)
                if kind != "pkg":
                    continue
                for seed in seeds:
                    for (condition, qid, b), (_, entry) in \
                            load_selections(raw, seed, candidate).items():
                        if condition != "C" or b != budget:
                            continue
                        tokens = entry.get("tokens")
                        checked += 1
                        if tokens is None or tokens > budget:
                            return "fail", ("eval-%s %s %s: archived tokens "
                                            "%s exceed budget %d"
                                            % (seed, candidate, qid, tokens, budget))
            return "pass", "records=%d" % checked

        record(_check("budgets", check_budgets))

        # 6. isolation ------------------------------------------------------
        from ivik.llm.prompt import SYSTEM_PROMPT, user_message

        def check_isolation():
            if not studies:
                raise ChronicleError("worlds unavailable")
            count_fn = None
            path = tokenizer_path(environ)
            if path is not None:
                try:
                    count_fn = load_tokens(path)
                except ChronicleError:
                    count_fn = None  # oracle prompts only when usable
            loaded_studies = {seed: ChronicleStudy(directory, count_fn)
                              for seed, directory in studies.items()}
            prompts = 0
            for seed, study in loaded_studies.items():
                ids = study.annotation_ids()
                corpus = study.corpus[loaded["condition"]]
                selections = {}
                for arm in loaded["arms"]:
                    kind, candidate, budget = parse_arm(arm)
                    if kind == "pkg" and candidate not in selections:
                        selections[candidate] = load_selections(
                            os.path.join(ROOT, loaded["raw"]), seed, candidate)
                for question in sorted(study.questions[loaded["condition"]],
                                       key=lambda q: q["id"]):
                    for arm in loaded["arms"]:
                        kind, candidate, budget = parse_arm(arm)
                        documents = None
                        if kind == "pkg":
                            refs, _ = selections[candidate][
                                (loaded["condition"], question["id"], budget)]
                            documents = serialize(corpus.lines, refs) if refs else None
                        elif kind == "corpus":
                            if seeds.index(seed) < loaded["corpus_worlds"]:
                                documents = permitted_documents(
                                    corpus.docs, question["as_of"])
                        elif kind == "oracle":
                            if count_fn is None:
                                continue  # oracle prompts only with tokenizer
                            hops = study.hops[loaded["condition"]].get(question["id"])
                            if hops is None:
                                continue
                            refs = oracle_refs(corpus, hops, count_fn)
                            documents = serialize(corpus.lines, refs) if refs else None
                        text = SYSTEM_PROMPT + user_message(
                            question["question"], question["as_of"], documents)
                        prompts += 1
                        if "private/" in text:
                            return "fail", "prompt contains a private/ path"
                        for identifier in ids:
                            if identifier in text:
                                return "fail", ("prompt leaks private "
                                                "identifier %s" % identifier)
            return "pass", "prompts=%d" % prompts

        record(_check("isolation", check_isolation))

        # 7. accounting -----------------------------------------------------
        def check_accounting():
            if not studies:
                raise ChronicleError("worlds unavailable")
            answerable = unanswerable = contradictory = 0
            for seed in seeds:
                study = ChronicleStudy(studies[seed])
                a, u, c = question_accounting(study, loaded["condition"])
                questions = study.questions[loaded["condition"]]
                if a + u != len(questions):
                    return "fail", "answer keys do not match the questions"
                answerable += a
                unanswerable += u
                contradictory += c
            return "pass", ("answerable=%d unanswerable=%d contradictory=%d"
                            % (answerable, unanswerable, contradictory))

        record(_check("accounting", check_accounting))
    finally:
        shutil.rmtree(temporary, ignore_errors=True)

    # 8. tokenizer ----------------------------------------------------------
    def check_tokenizer():
        path = tokenizer_path(environ)
        if path is None:
            return "skip", "pinned tokenizer not present"
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        if digest == TOKENIZER_SHA256:
            return "pass", "sha256=%s" % digest
        return "fail", "sha256 mismatch: expected %s actual %s" % (
            TOKENIZER_SHA256, digest)

    record(_check("tokenizer", check_tokenizer))

    # 9. credentials --------------------------------------------------------
    def check_credentials():
        home = environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")
        directory = os.path.join(home, "chronicle")
        secret = environ.get("IVIK_LLM_API_KEY") or ""
        files = 0
        for root_dir, _, names in os.walk(directory):
            for name in sorted(names):
                path = os.path.join(root_dir, name)
                files += 1
                try:
                    with open(path, "rb") as handle:
                        data = handle.read()
                except OSError:
                    continue
                if b"sk-ant-" in data or (secret.encode("utf-8") in data):
                    rel = os.path.relpath(path, home)
                    return "fail", "credential material in %s" % rel
        return "pass", "files=%d" % files

    record(_check("credentials", check_credentials))

    lines.append("AUDIT pass" if not failures else "AUDIT fail")
    return lines, 0 if not failures else 1


def ChronicleStudyQuestions(study_dir, condition):
    """Questions of one rebuilt study (used by the archives check)."""
    return read_json(os.path.join(study_dir, "public", condition,
                                  "questions.json"))


COMPLETED_OUTCOMES = {"ok", "malformed", "refusal"}


def live_endpoint(provider, environ=None):
    """IVIK_LLM_URL when set, else the provider's public endpoint.

    005D deviation 4: the harness passed IVIK_LLM_URL alone, so an unset
    override reached the broker as None and every live run failed with
    "insecure provider URL". This mirrors ivik/runner/frontier.py.
    """
    from ivik.llm.http_provider import ENDPOINTS
    environ = os.environ if environ is None else environ
    return environ.get("IVIK_LLM_URL") or ENDPOINTS[provider]


def chronicle_home():
    from ivik.registry import home
    return Path(home()).resolve() / "chronicle"


def _run_dirs(base):
    if not base.is_dir():
        return []
    return sorted(
        (path for path in base.iterdir()
         if path.is_dir() and re.fullmatch(r"cf-\d{4,}", path.name)),
        key=lambda path: int(path.name[3:]))


def _saved_runs(base):
    for directory in _run_dirs(base):
        if (directory / "state.json").is_file():
            yield directory, read_json(directory / "state.json")


def _ledger(base):
    try:
        return read_json(base / "ledger.json")
    except FileNotFoundError:
        return {}


def list_runs():
    base = chronicle_home()
    ledger = _ledger(base)
    protocols, lines = {}, []
    for directory, state in _saved_runs(base):
        protocols[state["protocol_sha256"]] = load_protocol(directory / "protocol.json")
        lines.append(
            "CHRONICLE {run} stage={stage} protocol={protocol} provider={provider} "
            "status={status} completed={completed}/{planned} spent_usd={spent_usd:.6f} "
            "verification={verification}".format(**state))
    for digest in sorted(protocols.keys() | ledger.keys()):
        protocol = protocols.get(digest, EXPECTED)
        total = protocol["caps"]["total_usd"]
        spent = ledger.get(digest, {}).get("live_spent_usd", 0)
        remaining = total - protocol["prior_spent_usd"] - spent
        lines.append(f"LEDGER {digest} live_spent_usd={spent:.6f} "
                     f"remaining_usd={remaining:.6f} cap_usd={total:.2f}")
    return lines


def _estimate(stage, label, seeds, arms, items, protocol, cap):
    lines = [f"PLAN stage={stage} protocol={label} worlds={len(seeds)} "
             f"arms={len(arms)} calls={len(items)}"]
    available = sum(item["answer"]["available"] for item in items)
    contradictory = sum(item["answer"].get("epistemic") == "contradictory"
                        or item["answer"].get("status") == "contradictory"
                        for item in items)
    lines.append(f"QUESTIONS answerable={available} unanswerable={len(items) - available} "
                 f"contradictory={contradictory}")
    figures = arm_figures(items, protocol["input_price_per_mtok"],
                          protocol["output_price_per_mtok"])
    for arm in arms:
        row = figures.get(arm, dict(calls=0, evidence_tokens_max=None,
                                   prompt_bytes_max=0, estimated_usd=0, worst_case_usd=0))
        tokens = row["evidence_tokens_max"]
        lines.append(
            f"ARM {arm} calls={row['calls']} evidence_tokens_max="
            f"{'n/a' if tokens is None else tokens} "
            "prompt_bytes_max={prompt_bytes_max} estimated_usd={estimated_usd:.4f} "
            "worst_case_usd={worst_case_usd:.4f}".format(**row))
    estimated = sum(row["estimated_usd"] for row in figures.values())
    worst = sum(row["worst_case_usd"] for row in figures.values())
    lines.append(f"ESTIMATE estimated_usd={estimated:.4f} worst_case_usd={worst:.4f} "
                 f"cap_usd={cap:.2f} estimate_fits={'yes' if estimated <= cap else 'no'} "
                 f"worst_case_fits={'yes' if worst <= cap else 'no'}")
    return lines, 0


def _protocol_for_run(base, provider, live, label, stage, protocol_path, credential):
    if provider != "mock":
        if not live:
            raise ChronicleError("live provider requires --live")
        if label != "preregistered":
            raise ChronicleError("live execution requires the unmodified protocol")
        if not credential:
            raise ChronicleError("IVIK_LLM_API_KEY is not set")

    data = protocol_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if provider != "mock" and not any(
            state["provider"] == "mock" and state["status"] == "complete"
            and state["completed"] == state["planned"]
            and state["protocol"] == "preregistered"
            and state["stage"] == stage and state["protocol_sha256"] == digest
            for _, state in _saved_runs(base)):
        raise ChronicleError("live execution requires a completed mock pipeline check")
    return data, digest


def _build_plan(studies_dir, protocol, seeds, arms, rebuild, credential):
    from ivik.llm.prompt import SYSTEM_PROMPT

    count = None
    if "oracle@T256" in arms:
        path = tokenizer_path()
        if path is None:
            raise ChronicleError("oracle arm requires the pinned tokenizer: %s"
                                 % os.path.join(model_dir(), TOKENIZER_REL))
        count = load_tokens(path)
    studies, identifiers = {}, {}
    for seed in seeds:
        name = f"eval-{seed}"
        directory = studies_dir / name
        if rebuild:
            rebuild_study(seed, directory)
        manifest = Path(ROOT) / protocol["manifests"] / name / "study.json"
        try:
            matches = read_json(directory / "study.json") == read_json(manifest)
        except (OSError, ValueError):
            matches = False
        if not matches:
            raise ChronicleError(f"study manifest mismatch: {name}")
        study = ChronicleStudy(directory, count)
        studies[seed] = study
        ids = study.annotation_ids()
        if ids:
            identifiers[seed] = re.compile("|".join(map(re.escape, sorted(ids))))
    items = build_items(studies, os.path.join(ROOT, protocol["raw"]), arms,
                        protocol["condition"], count, protocol["corpus_worlds"])
    rows = []
    for index, item in enumerate(items):
        text = SYSTEM_PROMPT + item["content"]
        seed, arm, qid = item["seed"], item["arm"], item["question"]["id"]
        private = identifiers.get(seed)
        if "private/" in text or (private and private.search(text)):
            raise ChronicleError("prompt contains private study data")
        if credential and credential in text:
            raise ChronicleError("prompt contains credential material")
        item.update(index=index, key=f"{seed}/{arm}/{qid}")
        row = {field: item[field] for field in (
            "index", "key", "seed", "world", "arm", "prompt_bytes", "evidence_tokens")}
        row.update(id=qid, prompt_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
        rows.append(row)
    return items, rows


def _atomic_json(path, data):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


@contextmanager
def _lock(base):
    import fcntl

    base.mkdir(parents=True, exist_ok=True)
    fd = os.open(base, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _checkpoint(path):
    """Read durable calls and return the byte offset of any incomplete tail."""
    records = []
    with path.open("rb") as handle:
        start = 0
        newline = True
        for line in handle:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError) as exc:
                if handle.read(1):
                    raise ChronicleError("invalid call record") from exc
                return records, start, False
            if not isinstance(record, dict):
                raise ChronicleError("invalid call record")
            records.append(record)
            start += len(line)
            newline = line.endswith(b"\n")
    return records, start, not newline


def _request(item, protocol):
    from ivik.llm.parsing import ANSWER_SCHEMA
    from ivik.llm.prompt import SYSTEM_PROMPT

    return {"model": protocol["model"], "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": item["content"]}],
            "max_output_tokens": protocol["max_output_tokens"],
            "temperature": protocol["temperature"], "output_schema": ANSWER_SCHEMA}


def _call_record(item, reply, protocol, live, reservation):
    from ivik.evaluation.strict import score_answer
    from ivik.llm.parsing import parse_answer

    response = reply["response"] or {}
    text = response.get("text")
    answer = None
    if not response:
        outcome = reply["outcome"]
    elif response.get("refusal"):
        outcome = "refusal"
    else:
        answer = parse_answer(text)
        outcome = "ok" if answer is not None else "malformed"
    input_tokens = response.get("input_tokens")
    output_tokens = response.get("output_tokens")
    if not live and output_tokens is not None:
        output_tokens = min(output_tokens, protocol["max_output_tokens"])
    cost = reservation
    if input_tokens is not None and output_tokens is not None:
        cost = (input_tokens * protocol["input_price_per_mtok"]
                + output_tokens * protocol["output_price_per_mtok"]) / 1e6
    expected = item["answer"]["expected"]
    available = item["answer"]["available"]
    return {
        **{key: item[key] for key in ("key", "index", "world", "arm", "evidence_tokens")},
        "evidence": "absent" if item["arm"] == "none" else item["evidence"],
        **{key: item["question"][key] for key in ("id", "category", "as_of")},
        "available": available, "expected": expected, "outcome": outcome,
        "text": text, "answer": answer, "correct": score_answer(expected, available, answer),
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "cost_usd": cost, "billed": live, "latency_ms": reply["latency_ms"],
        "model": response.get("model") or protocol["model"],
    }


def _progress(state, items, done, budget, status):
    state.update(status=status, completed=len(done), spent_usd=budget.spent,
                 cap_usd=budget.max_cost,
                 remaining_usd=max(0.0, budget.max_cost - budget.spent))
    for field in ("world", "arm"):
        unfinished = {item[field] for item in items if item["key"] not in done}
        state["completed_" + field + "s"] = [
            name for name in dict.fromkeys(item[field] for item in items)
            if name not in unfinished]


def _execute(directory, items, pending, done, state, budget, broker, protocol,
             ledger, tail):
    calls_path = directory / "calls.jsonl"
    state_path = directory / "state.json"
    stage_status = "partial"
    live = state["provider"] != "mock"
    entry = ledger.setdefault(state["protocol_sha256"], dict(live_spent_usd=0.0, live_calls=0))
    total = protocol["caps"]["total_usd"]
    prior = protocol["prior_spent_usd"]

    with calls_path.open("r+b") as handle:
        offset, newline = tail
        handle.seek(offset)
        handle.truncate()
        if newline:
            handle.write(b"\n")
        for item in pending:
            if budget.max_calls is not None and budget.calls >= budget.max_calls:
                break
            request = _request(item, protocol)
            allowed, reservation = budget.check(request)
            if not allowed or (live and entry["live_spent_usd"] + prior + reservation > total):
                stage_status = "halted_budget"
                break
            reply = broker.call(request, 60.0)
            record = _call_record(item, reply, protocol, live, reservation)
            budget.record(record["cost_usd"], reservation)
            if live:
                # Account before marking the call complete, so an interruption
                # between files cannot cause paid usage to disappear.
                entry["live_spent_usd"] += record["cost_usd"]
                entry["live_calls"] += 1
                _atomic_json(directory.parent / "ledger.json", ledger)
            handle.write((json.dumps(record, sort_keys=True) + "\n").encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
            if record["outcome"] in COMPLETED_OUTCOMES:
                done.add(item["key"])
            state["verification"] = "unchecked"
            _progress(state, items, done, budget,
                      "complete" if len(done) == len(items) else "partial")
            _atomic_json(state_path, state)

    status = "complete" if len(done) == len(items) else stage_status
    _progress(state, items, done, budget, status)
    _atomic_json(state_path, state)
    return [
        "CHRONICLE {run} stage={stage} protocol={protocol} provider={provider} "
        "planned={planned}".format(**state),
        "PROGRESS completed={completed}/{planned} calls={calls} spent_usd={spent_usd:.6f} "
        "remaining_usd={remaining_usd:.6f}".format(calls=budget.calls, **state),
        f"STATUS {status}",
    ], 3 if status == "halted_budget" else 0


def run_frontier(protocol=None, stage=None, worlds=None, arms=None, provider=None,
                 mock_script=None, live=False, estimate=False, resume=None,
                 max_calls=None, max_cost_usd=None):
    from ivik.llm.client import Broker
    from ivik.llm.mock import DEFAULT_SCRIPT
    from ivik.runner.frontier import Budget, load_mock_script

    base = chronicle_home()
    directory = None
    credential = os.environ.get("IVIK_LLM_API_KEY") or ""
    if resume is not None:
        if any(value is not None for value in (stage, worlds, arms, protocol)):
            raise ChronicleError("settings are fixed by --resume")
        directory = base / resume
        if (not re.fullmatch(r"cf-\d{4,}", resume)
                or not (directory / "state.json").is_file()):
            raise ChronicleError(f"run not found: {resume}")
        state = read_json(directory / "state.json")
        if provider is not None and provider != state["provider"]:
            raise ChronicleError(f"provider differs from run {resume}")
        stage, provider, label = state["stage"], state["provider"], state["protocol"]
        protocol_path = directory / "protocol.json"
    else:
        stage = stage or "main"
        if stage == "preflight" and (worlds is not None or arms is not None):
            raise ChronicleError("settings are fixed by --stage preflight")
        provider = provider or "mock"
        label = "modified" if worlds is not None or arms is not None else "preregistered"
        protocol_path = Path(protocol or DEFAULT_PROTOCOL)
    if provider not in ("mock", "anthropic-messages"):
        raise ChronicleError(f"unknown provider: {provider}")
    # Guards precede plan construction, including the optional oracle tokenizer.
    protocol_bytes, digest = _protocol_for_run(
        base, provider, live, label, stage, protocol_path, credential)
    try:
        frozen = json.loads(protocol_bytes)
    except (ValueError, RecursionError) as exc:
        raise ChronicleError("protocol is not valid JSON") from exc
    if not isinstance(frozen, dict):
        raise ChronicleError("protocol must be a JSON object")
    if credential and (credential.encode() in protocol_bytes
                       or credential in json.dumps(frozen, ensure_ascii=False)):
        raise ChronicleError("protocol contains credential material")
    if directory is not None and digest != state["protocol_sha256"]:
        raise ChronicleError(f"protocol differs from run {resume}")

    cap = frozen["caps"][stage + "_usd"]
    if max_cost_usd is not None:
        if not math.isfinite(max_cost_usd) or max_cost_usd < 0:
            raise ChronicleError("--max-cost-usd must be a non-negative number")
        if max_cost_usd > cap:
            raise ChronicleError(f"--max-cost-usd exceeds the protocol cap {cap:.2f}")
        cap = max_cost_usd
    elif directory is not None:
        cap = state["cap_usd"]
    if max_calls is not None and max_calls < 0:
        raise ChronicleError("--max-calls must not be negative")

    script = None
    if mock_script is not None:
        if provider != "mock":
            raise ChronicleError("invalid mock script")
        script = load_mock_script(mock_script)

    if directory is not None:
        plan = read_json(directory / "plan.json")
        seeds, selected = plan["worlds"], plan["arms"]
        if script is None:
            script = plan.get("mock_script")
    else:
        seeds = frozen["worlds"]
        selected = frozen["arms"]
        if stage == "preflight":
            seeds = seeds[:1]
            selected = [arm for arm in selected if arm.startswith("pkg:")]
        else:
            if worlds is not None:
                if not 1 <= worlds <= len(seeds):
                    raise ChronicleError(f"--worlds must be between 1 and {len(seeds)}")
                seeds = seeds[:worlds]
            if arms is not None:
                requested = [arm.strip() for arm in arms.split(",")]
                for arm in requested:
                    if arm not in selected:
                        raise ChronicleError(f"unknown arm: {arm}")
                selected = [arm for arm in selected if arm in requested]

    if credential and script and any(
            credential in value for entry in script for value in entry.values()):
        raise ChronicleError("mock script contains credential material")

    with tempfile.TemporaryDirectory(prefix="ivik-chronicle-") as temporary:
        studies_dir = (Path(temporary) if directory is None else directory) / "studies"
        items, rows = _build_plan(studies_dir, frozen, seeds, selected,
                                  directory is None, credential)
        if directory is not None and rows != plan["items"]:
            raise ChronicleError(f"plan differs from run {resume}")
        if estimate:
            return _estimate(stage, label, seeds, selected, items, frozen, cap)

        budget = Budget(dict(frozen, max_calls=max_calls, max_cost_usd=cap))
        with _lock(base):
            ledger = _ledger(base)
            done, tail = set(), (0, False)
            if directory is not None:
                state = read_json(directory / "state.json")
                records, offset, newline = _checkpoint(directory / "calls.jsonl")
                tail = offset, newline
                done = {record["key"] for record in records
                        if record["outcome"] in COMPLETED_OUTCOMES}
                budget.spent = sum(record["cost_usd"] for record in records)
                if state["completed"] != len(done) or state["spent_usd"] != budget.spent:
                    state["verification"] = "unchecked"
                if max_cost_usd is None:
                    budget.max_cost = state["cap_usd"]
            pending = [item for item in items if item["key"] not in done]
            # Broker sees the remaining replies in order, selected by the
            # original plan index even when completed items are interleaved.
            replies = None
            if provider == "mock":
                entries = script or DEFAULT_SCRIPT
                replies = [entries[item["index"] % len(entries)] for item in pending] or None
            forbidden = [base, Path(ROOT) / frozen["raw"]]
            forbidden.extend(studies_dir / f"eval-{seed}" / "private" for seed in seeds)
            is_live = provider != "mock"
            endpoint = live_endpoint(provider) if is_live else None
            with Broker(provider, replies, forbidden=forbidden,
                        api_key=credential if is_live else None, endpoint=endpoint) as broker:
                if directory is None:
                    directories = _run_dirs(base)
                    number = int(directories[-1].name[3:]) + 1 if directories else 1
                    directory = base / f"cf-{number:04d}"
                    directory.mkdir()
                    (directory / "protocol.json").write_bytes(protocol_bytes)
                    _atomic_json(directory / "plan.json", {
                        "worlds": seeds, "arms": selected, "items": rows, "mock_script": script})
                    shutil.copytree(studies_dir, directory / "studies")
                    (directory / "calls.jsonl").touch()
                    state = dict(run=directory.name, stage=stage, protocol=label,
                                 protocol_sha256=digest, provider=provider, model=frozen["model"],
                                 planned=len(items), verification="unchecked")
                    _progress(state, items, done, budget, "partial")
                    _atomic_json(directory / "state.json", state)
                return _execute(directory, items, pending, done, state, budget, broker,
                                frozen, ledger, tail)
