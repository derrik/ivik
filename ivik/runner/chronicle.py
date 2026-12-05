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

import gzip
import hashlib
import itertools
import json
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
    ``*.py`` under ``ivik/candidates``, ``ivik/pathfinder`` and
    ``ivik/retrieval``.
    """
    files = []
    for directory in SOURCE_DIRS:
        base = os.path.join(ROOT, directory)
        for root, _, names in os.walk(base):
            for name in names:
                if name.endswith(".py"):
                    path = os.path.join(root, name)
                    files.append(os.path.relpath(path, ROOT))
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


def evidence_class(arm, available, entry=None, refs=None):
    """``complete|partial|absent|n/a`` of one item (constraint AUDIT)."""
    if not available:
        return "n/a"
    kind = parse_arm(arm)[0]
    if kind == "none":
        return "absent"
    if kind in ("oracle", "corpus"):
        return "complete"
    # package arm: the archived coverage at the arm budget
    if entry is not None and entry.get("cov") in ("complete", "partial"):
        return entry["cov"]
    if refs:
        return "partial" if entry is None or entry.get("cov") != "complete" \
            else "complete"
    return "absent"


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
                elif kind == "pkg":
                    entry_refs, entry = selections[candidate][seed][(condition, qid, budget)]
                    documents = serialize(corpus.lines, entry_refs) if entry_refs else None
                    if documents is not None:
                        evidence_tokens = entry.get("tokens")
                content = user_message(question["question"], question["as_of"],
                                       documents)
                text = SYSTEM_PROMPT + content
                items.append({
                    "seed": seed, "world": "eval-%s" % seed, "arm": arm,
                    "question": question, "answer": answer,
                    "content": content,
                    "evidence": evidence_class(arm, answer["available"], entry,
                                               entry_refs if kind == "pkg" else None),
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
                    "evidence": "complete",
                    "evidence_tokens": None,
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