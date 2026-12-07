"""run-acquisition: the Experiment 005G.2 study (LLM-assisted acquisition).

One world is a paired Chronicle study built exactly as in 005G.1
(``generate-benchmark --paired --publication matched --families F --seed
S``). Per world the runner:

1. acquires knowledge stores with the extractors the arms need
   (``deterministic``, ``local-llm``, ``frontier``, evaluator-only
   ``oracle``) and scores each against the gold annotations;
2. packs one evidence package per (arm, question) into a token budget
   measured with the pinned Qwen3 tokenizer on exactly the text a reader
   receives (the 005G.1 whitespace count is retired, see DEVIATIONS);
3. scores every answerable question's package for ``complete`` (005G.1
   definition), ``factual`` (each proof claim's claim-bearing sentence is
   delivered) and ``interpretable`` (factual, and the package names each
   proof entity, using the question's own form whenever the question names
   it);
4. asks a reader model every question (answerable and unavailable) over
   its package and scores the answer strictly (Chronicle measurement v2)
   and leniently (any accepted name).

Every model reply comes from a content-addressed cache
(``$IVIK_HOME/acquisition/cache``), so a run is replayable call by call.
Run directory ``$IVIK_HOME/acquisition/ga-NNNN/``: ``config.json`` (seeds,
written before any world is built), ``state.json``, ``worlds/<seed>/``
(``result.json``, ``extract-<x>.json``) and ``report.json``.
"""

import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
import time

from ivik.acquisition import AcquisitionError

ARMS = ("none", "raw-bm25", "raw-bge", "oracle-evidence",
        "normalized-deterministic", "connected-deterministic",
        "normalized-local-llm", "connected-local-llm",
        "normalized-frontier", "connected-frontier",
        "normalized-oracle", "connected-oracle")
EXTRACTORS = ("deterministic", "local-llm", "frontier", "oracle")
READERS = ("none", "local", "frontier")
METRICS = ("complete", "factual", "interpretable")
CONFIG_SCHEMA = "ivik.acquisition-config/v1"
RUN_SCHEMA = "ivik.acquisition-run/v1"
REPORT_SCHEMA = "ivik.acquisition-report/v1"
BOOTSTRAP_SEED = 20261207
DEFAULT_REPLICATES = 5000
DEFAULT_BUDGET = 256
#: Package-only (no reader) exploratory budgets recorded alongside T.
EXPLORATORY_BUDGETS = (1024,)
EXTRACT_MAX_TOKENS = 4096
READ_MAX_TOKENS = 256
#: Default paid model and prices (USD per million tokens), as in 005D.F.
FRONTIER_MODEL = "claude-sonnet-4-6"
FRONTIER_PRICES = (3.00, 15.00)
PAID_CEILING = 15.00
SOURCE_PATHS = ("ivik/acquisition", "ivik/knowledge", "ivik/narrative",
                "ivik/llm/prompt.py", "ivik/llm/parsing.py",
                "ivik/evaluation/strict.py", "ivik/runner/comprehension.py",
                "ivik/candidates/embed.py", "ivik/retrieval/models.py")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

#: Preregistered contrasts: (name, metric, first arm, second arm).
CONTRASTS = (
    ("extraction_recall", "recall", "local-llm", "deterministic"),
    ("acquisition_factual", "factual", "connected-local-llm", "raw-bm25"),
    ("acquisition_interpretable", "interpretable", "connected-local-llm", "raw-bm25"),
    ("acquisition_answer", "accuracy", "connected-local-llm", "raw-bm25"),
    ("versus_dense_answer", "accuracy", "connected-local-llm", "raw-bge"),
    ("connection_answer", "accuracy", "connected-local-llm", "normalized-local-llm"),
    ("learned_vs_deterministic_answer", "accuracy", "connected-local-llm",
     "connected-deterministic"),
    ("residual_gap_answer", "accuracy", "connected-local-llm", "connected-oracle"),
)


def log(message):
    sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), message))
    sys.stderr.flush()


def arm_extractor(arm):
    for prefix in ("normalized-", "connected-"):
        if arm.startswith(prefix):
            return arm[len(prefix):]
    return None


# ---------------------------------------------------------------- settings

def parse_arms(text):
    if text is None:
        return [a for a in ARMS if "frontier" not in a]
    names = [t.strip() for t in text.split(",") if t.strip()]
    if not names:
        raise AcquisitionError("at least one arm is required")
    for name in names:
        if name not in ARMS:
            raise AcquisitionError("unknown arm: %s" % name)
    return [a for a in ARMS if a in names]


def parse_seeds(text):
    try:
        seeds = [int(t) for t in (text or "").split(",") if t.strip()]
    except ValueError:
        raise AcquisitionError("invalid seeds: %s" % text) from None
    if not seeds or len(seeds) != len(set(seeds)):
        raise AcquisitionError("seeds must be distinct integers")
    return seeds


def sources_sha256():
    digest = hashlib.sha256()
    files = []
    for rel in SOURCE_PATHS:
        path = os.path.join(ROOT, rel)
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                if name.endswith(".py"):
                    files.append(os.path.join(rel, name))
        else:
            files.append(rel)
    for rel in files:
        with open(os.path.join(ROOT, rel), "rb") as handle:
            digest.update(rel.encode("utf-8") + b"\0")
            digest.update(hashlib.sha256(handle.read()).digest())
    return digest.hexdigest()


def _home(environ=None):
    environ = os.environ if environ is None else environ
    return environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")


def _root(environ=None):
    return os.path.join(_home(environ), "acquisition")


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def token_counter(environ=None):
    from ivik.runner.chronicle import (ChronicleError, load_tokens,
                                       tokenizer_path, TOKENIZER_SHA256)
    path = tokenizer_path(environ)
    if path is None:
        raise AcquisitionError("pinned Qwen3 tokenizer not found "
                               "(set IVIK_MODEL_DIR)")
    try:
        return load_tokens(path), TOKENIZER_SHA256
    except ChronicleError as exc:
        raise AcquisitionError(str(exc))


def model_sha256(path, environ=None):
    """sha256 of a local model file, cached by (path, size, mtime)."""
    stat = os.stat(path)
    cache_path = os.path.join(_root(environ), "model-sha256.json")
    cache = _read_json(cache_path) if os.path.isfile(cache_path) else {}
    entry = "%s|%d|%d" % (path, stat.st_size, int(stat.st_mtime))
    if entry not in cache:
        log("hashing local model file %s" % os.path.basename(path))
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 24), b""):
                digest.update(block)
        cache[entry] = digest.hexdigest()
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        _write_json(cache_path, cache)
    return cache[entry]


def local_model(environ=None):
    """Identity of the local llama.cpp model (with the GGUF sha256)."""
    from ivik.acquisition.clients import local_identity, local_url
    url = local_url(environ)
    identity = local_identity(url)
    if identity.get("model_path") and identity.get("model_bytes"):
        identity["model_sha256"] = model_sha256(identity["model_path"], environ)
    identity["url"] = url
    return identity


# ---------------------------------------------------------------- packaging

class Packer:
    """Renders items as reader lines and packs a ranked prefix into T."""

    def __init__(self, count, budget):
        self.count = count
        self.budget = budget

    def line(self, item):
        return "[Year %d] %s" % (item["published"], item["text"])

    def cost(self, item):
        if "cost" not in item:
            item["cost"] = self.count(self.line(item) + "\n")
        return item["cost"]

    def pack(self, items, ranked):
        chosen, total = [], 0
        for number in ranked:
            size = self.cost(items[number])
            if total + size > self.budget:
                break
            chosen.append(number)
            total += size
        return chosen, total

    def text(self, items, chosen):
        return "\n".join(self.line(items[n]) for n in chosen)


def raw_items(documents):
    from ivik.knowledge.corpus import sentence_spans
    items = []
    for document in documents:
        for number, line in document.body():
            for start, end in sentence_spans(line):
                text = line[start:end]
                items.append({"text": text, "rank": text,
                              "published": document.year,
                              "effective": document.year,
                              "spans": [(document.name, number, start, end)]})
    return items


def store_items(store):
    from ivik.knowledge.grammar import key
    items = []
    for claim in store["claims"]:
        statement = "%s %s %s (%s)" % (claim["subject"], claim["predicate"],
                                       claim["object"], claim["modality"])
        text = statement + " | " + " ".join(p["text"] for p in claim["provenance"])
        ends = [claim["subject"]]
        if not claim["literal"]:
            ends.append(claim["object"])
        items.append({"text": text, "rank": statement,
                      "published": claim["published"],
                      "effective": claim["effective_from"],
                      "ends": {key(n) for n in ends},
                      "spans": [(p["document"], p["line"], p["start"], p["end"])
                                for p in claim["provenance"]]})
    return items


class DenseRanker:
    """bge-small cosine ranking over raw sentences (CPU, deterministic)."""

    def __init__(self, texts):
        from ivik.candidates.embed import TorchModelEmbedder
        self.embedder = TorchModelEmbedder("bge-small")
        self.vectors = self.embedder.embed_many(texts)

    def rank(self, query, allowed):
        q = self.embedder.embed_query(query)
        scores = {i: sum(a * b for a, b in zip(q, self.vectors[i]))
                  for i in allowed}
        return sorted(allowed, key=lambda i: (-scores[i], i))


# ---------------------------------------------------------------- extraction

def _llm_extract_fn(client, cache, stats):
    from ivik.acquisition import schema
    from ivik.acquisition.clients import cached_call

    def extract(document, index):
        request = client.request(schema.INSTRUCTION,
                                 schema.user_content(document),
                                 schema.CLAIMS_SCHEMA, EXTRACT_MAX_TOKENS)
        reply, cached = cached_call(cache, "extract", client, request)
        if reply.get("outcome") not in ("ok", "refusal"):
            raise AcquisitionError("extraction call failed (%s) for %s"
                                   % (reply.get("outcome"), document.name))
        parsed = schema.parse_reply(reply.get("text"), document)
        stats["documents"] += 1
        stats["calls_live"] += 0 if cached else 1
        stats["input_tokens"] += reply.get("input_tokens") or 0
        stats["output_tokens"] += reply.get("output_tokens") or 0
        stats["latency_ms"] += reply.get("latency_ms") or 0.0
        stats["cost_usd"] += reply.get("cost_usd") or 0.0
        stats["truncated"] += reply.get("finish_reason") in ("length", "max_tokens")
        stats["malformed"] += parsed.malformed
        stats["unprovenanced"] += parsed.unprovenanced
        stats["invalid"] += parsed.invalid
        stats["ungrounded"] += parsed.ungrounded
        stats["claims_proposed"] += (len(parsed.claims) + parsed.unprovenanced
                                     + parsed.invalid + parsed.ungrounded)
        return parsed.claims, 0

    return extract


def _validation(store_dir, gold, corpus):
    """evaluate.validate counts plus recall on the grammar's predicates."""
    from ivik.knowledge.evaluate import (_match_all, compared_predicate,
                                         gold_units, validate)
    from ivik.knowledge.grammar import GRAMMAR_PREDICATES
    from ivik.knowledge.store import load_store
    out = {}
    for line in validate(store_dir, gold, corpus):
        fields = line.split()
        values = dict(f.split("=", 1) for f in fields[1:] if "=" in f)
        if fields[0] == "EXTRACTION":
            out.update(gold=int(values["gold"]), extracted=int(values["extracted"]),
                       matched=int(values["matched"]))
        elif fields[0] == "UNCERTAIN_AS_FACT":
            out["uncertain_as_fact"] = int(fields[1])
        elif fields[0] == "IDENTITY":
            out.update(identity_pairs=int(values["pairs"]),
                       identity_resolved=int(values["resolved"]),
                       false_merges=int(values["false_merges"]))
        elif fields[0] == "PROVENANCE":
            out.update(provenance_claims=int(values["claims"]),
                       provenance_verified=int(values["verified"]))
        elif fields[0] == "MODALITY":
            out["modality_%s" % fields[1]] = [int(values["gold"]),
                                              int(values["extracted"]),
                                              int(values["matched"])]
    units = gold_units(gold)
    shared = {compared_predicate(p) for p in GRAMMAR_PREDICATES}
    store = load_store(store_dir)
    pairs = _match_all(store["claims"], units)
    out["gold_shared"] = sum(1 for u in units
                             if compared_predicate(u["predicate"]) in shared)
    out["matched_shared"] = sum(1 for _c, u in pairs
                                if compared_predicate(u["predicate"]) in shared)
    return out


def acquire_store(extractor, corpus, gold, out, clients, cache):
    """Build one store; return (store, extraction record)."""
    from ivik.knowledge.evaluate import oracle_acquire
    from ivik.knowledge.store import acquire, load_store
    if os.path.exists(out):
        shutil.rmtree(out)
    stats = {k: 0 for k in ("documents", "calls_live", "input_tokens",
                            "output_tokens", "truncated", "malformed",
                            "unprovenanced", "invalid", "ungrounded",
                            "claims_proposed")}
    stats.update(latency_ms=0.0, cost_usd=0.0)
    began = time.perf_counter()
    if extractor == "oracle":
        _path, info = oracle_acquire(corpus, gold, out)
    elif extractor == "deterministic":
        _path, info = acquire(corpus, out, "deterministic")
    else:
        client = clients[extractor]
        _path, info = acquire(corpus, out, extractor,
                              extract=_llm_extract_fn(client, cache, stats))
    wall_ms = (time.perf_counter() - began) * 1000.0
    record = dict(_validation(out, gold, corpus), **stats)
    record.update(wall_ms=wall_ms, documents=info["documents"],
                  claims=info["claims"], entities=info["entities"])
    return load_store(out), record


# ---------------------------------------------------------------- questions

def _forms(entity_names, question_key):
    """Names of an entity that the question uses (word-bounded)."""
    from ivik.knowledge.grammar import key
    found = []
    for name in entity_names:
        k = key(name)
        if k and re.search(r"(?<!\w)%s(?!\w)" % re.escape(k), question_key):
            found.append(k)
    return found


def question_records(study, evidence, entities, gold_claims):
    """All v4 questions with their proof requirements (answerable only)."""
    from ivik.knowledge.grammar import key
    from ivik.runner.comprehension import _group_support
    questions = _read_json(os.path.join(study, "public", "v4", "questions.json"))
    answers = {a["id"]: a for a in _read_json(
        os.path.join(study, "private", "v4", "answers.json"))}
    names = {e["id"]: [e["name"]] + list(e.get("aliases", [])) for e in entities}
    claim_by_id = {}
    for claim in gold_claims:
        claim_by_id.setdefault(claim["claim_id"], claim)
    support = _group_support(evidence)
    records = []
    for question in questions:
        answer = answers[question["id"]]
        as_of = question["as_of"]
        qkey = key(question["question"])
        available = bool(answer.get("available") and answer.get("proof"))
        proof = []
        if available:
            for claim_id in answer["proof"]:
                groups = [g for g in support.get(claim_id, [])
                          if as_of is None or g["published"] <= as_of]
                spans = [[(i["document"], i["line"], i["start"], i["end"])
                          for i in g["items"]] for g in groups]
                claim = claim_by_id.get(claim_id, {})
                ends = []
                for end in (claim.get("subject"), claim.get("object")):
                    if end in names:
                        forms = _forms(names[end], qkey)
                        ends.append(forms or [key(n) for n in names[end] if n])
                    elif end is not None:
                        ends.append([key(str(end))])
                proof.append({"claim": claim_id, "groups": spans,
                              "first": groups[0] if groups else None,
                              "ends": ends})
        records.append({
            "id": question["id"], "text": question["question"],
            "as_of": as_of, "category": question.get("category"),
            "available": bool(answer.get("available")),
            "answerable": available, "expected": answer.get("expected"),
            "accepted": answer.get("accepted") or (
                [answer["expected"]] if answer.get("expected") else []),
            "multihop": answer.get("hops", 1) >= 2, "proof": proof})
    return records


def _inside(span, delivered):
    document, line, start, end = span
    return any(s <= start and end <= e
               for _d, _l, s, e in delivered.get((document, line), ()))


def score_package(question, delivered_items, packer_text):
    """(complete, factual, interpretable) for an answerable question."""
    from ivik.knowledge.grammar import key
    delivered = {}
    for item in delivered_items:
        for span in item["spans"]:
            delivered.setdefault(tuple(span[:2]), []).append(tuple(span))
    complete = factual = True
    for proof in question["proof"]:
        groups = proof["groups"]
        complete &= any(all(_inside(s, delivered) for s in g) for g in groups)
        factual &= any(_inside(g[-1], delivered) for g in groups)
    text = key(packer_text)
    named = all(any(re.search(r"(?<!\w)%s(?!\w)" % re.escape(f), text)
                    for f in forms)
                for proof in question["proof"] for forms in proof["ends"])
    return int(complete), int(factual), int(factual and named)


# ---------------------------------------------------------------- reading

def reader_request(client, question, package_text):
    from ivik.llm.parsing import ANSWER_SCHEMA
    from ivik.llm.prompt import SYSTEM_PROMPT, user_message
    content = user_message(question["text"], question["as_of"], package_text)
    return client.request(SYSTEM_PROMPT, content, ANSWER_SCHEMA, READ_MAX_TOKENS)


def score_reply(question, reply):
    from ivik.evaluation.strict import canonical, score_answer
    from ivik.llm.parsing import parse_answer
    answer = None
    outcome = reply.get("outcome") or "error"
    if outcome == "ok":
        answer = parse_answer(reply.get("text"))
        outcome = "ok" if answer is not None else "malformed"
    strict = score_answer(question["expected"], question["answerable"], answer) \
        if answer is not None else False
    lenient = strict
    if answer is not None and question["answerable"] and answer["status"] == "answer":
        lenient = canonical(answer["value"]) in {canonical(a)
                                                 for a in question["accepted"]}
    return outcome, answer, int(strict), int(lenient)


# ---------------------------------------------------------------- world

def run_world(run_dir, seed, config, clients, cache, count, environ=None):
    from ivik.knowledge.corpus import load_corpus
    from ivik.knowledge.evaluate import load_annotations
    from ivik.runner.comprehension import _Index, _build_world, _connected_rank, \
        _entity_matchers
    from ivik.acquisition.clients import cached_call
    world_dir = os.path.join(run_dir, "worlds", str(seed))
    os.makedirs(world_dir, exist_ok=True)
    study = os.path.join(world_dir, "study")
    _build_world(study, seed, config["families"])
    corpus = os.path.join(study, "public", "v4", "corpus")
    gold = os.path.join(study, "private", "annotations-delayed")
    documents = load_corpus(corpus)
    entities, gold_claims, evidence = load_annotations(gold)
    arms = config["arms"]
    needed = [x for x in EXTRACTORS if any(arm_extractor(a) == x for a in arms)]
    stores, extraction = {}, {}
    for extractor in needed:
        log("world %d: acquiring %s" % (seed, extractor))
        store, record = acquire_store(
            extractor, corpus, gold, os.path.join(world_dir, "store-%s" % extractor),
            clients, cache)
        stores[extractor], extraction[extractor] = store, record
        log("world %d: %s matched=%d/%d extracted=%d live_calls=%d" % (
            seed, extractor, record["matched"], record["gold"],
            record["extracted"], record["calls_live"]))
    questions = question_records(study, evidence, entities, gold_claims)
    packer = Packer(count, config["token_budget"])
    extra = [Packer(count, b) for b in config.get("exploratory_budgets", [])]
    shared, rows = {}, {}
    reader = clients.get("reader")
    for arm in arms:
        extractor = arm_extractor(arm)
        began = time.perf_counter()
        if arm in ("raw-bm25", "raw-bge"):
            if "raw" not in shared:
                items = raw_items(documents)
                shared["raw"] = (items, _Index([i["rank"] for i in items]))
            items, index = shared["raw"]
            if arm == "raw-bge":
                if "bge" not in shared:
                    shared["bge"] = DenseRanker([i["rank"] for i in items])
                index = shared["bge"]
        elif extractor is not None:
            if extractor not in shared:
                items = store_items(stores[extractor])
                shared[extractor] = (items, _Index([i["rank"] for i in items]),
                                     _entity_matchers(stores[extractor]))
            items, index, matchers = shared[extractor]
        setup_ms = (time.perf_counter() - began) * 1000.0
        arm_rows = []
        package_ms = 0.0
        for question in questions:
            began = time.perf_counter()
            as_of = question["as_of"]
            if arm == "none":
                chosen_items, text, total = [], None, 0
            else:
                if arm == "oracle-evidence":
                    pool, seen = [], set()
                    for proof in question["proof"]:
                        for item in (proof["first"]["items"] if proof["first"] else []):
                            span = (item["document"], item["line"], item["start"],
                                    item["end"])
                            if span not in seen:
                                seen.add(span)
                                pool.append({"text": item["text"],
                                             "published": item.get("published", 0),
                                             "spans": [span]})
                    chosen, total = packer.pack(pool, range(len(pool)))
                    chosen_items = [pool[n] for n in chosen]
                    text = packer.text(pool, chosen)
                else:
                    visible = {n for n, item in enumerate(items)
                               if item["published"] <= as_of
                               and item["effective"] <= as_of}
                    if arm.startswith("connected-"):
                        ranked = _connected_rank(question["text"], items, index,
                                                 matchers, visible)
                    else:
                        ranked = index.rank(question["text"], visible)
                    chosen, total = packer.pack(items, ranked)
                    chosen_items = [items[n] for n in chosen]
                    text = packer.text(items, chosen)
            package_ms += (time.perf_counter() - began) * 1000.0
            at = {}
            for other in extra:
                if arm == "none" or not question["answerable"]:
                    continue
                if arm == "oracle-evidence":
                    picked = other.pack(pool, range(len(pool)))[0]
                    sel, src = [pool[n] for n in picked], pool
                else:
                    picked = other.pack(items, ranked)[0]
                    sel, src = [items[n] for n in picked], items
                at[str(other.budget)] = list(score_package(
                    question, sel, other.text(src, picked))) + [
                        sum(other.cost(src[n]) for n in picked)]
            if question["answerable"]:
                metrics = score_package(question, chosen_items, text or "")
            else:
                metrics = (None, None, None)
            row = {"id": question["id"], "category": question["category"],
                   "answerable": int(question["answerable"]),
                   "multihop": int(question["multihop"]),
                   "complete": metrics[0], "factual": metrics[1],
                   "interpretable": metrics[2], "tokens": total,
                   "package_sha256": hashlib.sha256(
                       (text if text is not None else "\0none").encode(
                           "utf-8")).hexdigest(), "at": at}
            if reader is not None:
                request = reader_request(reader, question, text)
                reply, cached = cached_call(cache, "read", reader, request)
                if reply.get("outcome") not in ("ok", "refusal"):
                    # A failed or budget-refused call is not an answer: stop
                    # before the world is recorded, so a resume retries it.
                    raise AcquisitionError("reader call failed (%s) on %s %s"
                                           % (reply.get("outcome"), arm,
                                              question["id"]))
                outcome, answer, strict, lenient = score_reply(question, reply)
                row.update(outcome=outcome, answer=answer, strict=strict,
                           lenient=lenient, expected=question["expected"],
                           read_input_tokens=reply.get("input_tokens"),
                           read_output_tokens=reply.get("output_tokens"),
                           read_latency_ms=reply.get("latency_ms"),
                           read_cost_usd=reply.get("cost_usd") or 0.0,
                           read_live=int(not cached),
                           request_key=_request_key(request))
            arm_rows.append(row)
        rows[arm] = {"setup_ms": setup_ms, "package_ms": package_ms,
                     "rows": arm_rows}
        if reader is not None:
            done = [r for r in arm_rows if r.get("strict") is not None]
            log("world %d: read %s accuracy=%.3f" % (
                seed, arm, sum(r["strict"] for r in done) / max(1, len(done))))
    result = {"seed": seed, "documents": len(documents),
              "questions": len(questions),
              "answerable": sum(q["answerable"] for q in questions),
              "extraction": extraction, "arms": rows}
    _write_json(os.path.join(world_dir, "result.json"), result)
    return result


def _request_key(request):
    from ivik.acquisition.clients import request_key
    return request_key(request)


# ---------------------------------------------------------------- report

def bootstrap(per_world, replicates, seed=BOOTSTRAP_SEED):
    """per_world [(numerator, denominator)]: pooled ratio, 95% percentile CI."""
    total = sum(d for _, d in per_world)
    estimate = sum(n for n, _ in per_world) / total if total else None
    if total == 0 or not per_world:
        return estimate, None, None
    rng = random.Random(seed)
    k = len(per_world)
    values = []
    for _ in range(replicates):
        n = d = 0
        for _ in range(k):
            a, b = per_world[rng.randrange(k)]
            n += a
            d += b
        values.append(n / d if d else 0.0)
    values.sort()
    lo = values[int(math.floor(0.025 * (len(values) - 1)))]
    hi = values[int(math.ceil(0.975 * (len(values) - 1)))]
    return estimate, lo, hi


def _ratio(n, d):
    return n / d if d else None


def arm_summary(arm, results):
    rows = [r for res in results for r in res["arms"][arm]["rows"]]
    ans = [r for r in rows if r["answerable"]]
    una = [r for r in rows if not r["answerable"]]
    multi = [r for r in ans if r["multihop"]]
    out = {"arm": arm, "questions": len(rows), "answerable": len(ans),
           "unavailable": len(una),
           "mean_tokens": _ratio(sum(r["tokens"] for r in ans), len(ans)),
           "mean_tokens_all": _ratio(sum(r["tokens"] for r in rows), len(rows))}
    for metric in METRICS:
        out[metric] = _ratio(sum(r[metric] for r in ans), len(ans))
        out["multihop_" + metric] = _ratio(sum(r[metric] for r in multi), len(multi))
    if rows and "strict" in rows[0]:
        out.update(
            accuracy=_ratio(sum(r["strict"] for r in ans), len(ans)),
            accuracy_lenient=_ratio(sum(r["lenient"] for r in ans), len(ans)),
            abstention=_ratio(sum(r["strict"] for r in una), len(una)),
            overall=_ratio(sum(r["strict"] for r in rows), len(rows)),
            multihop_accuracy=_ratio(sum(r["strict"] for r in multi), len(multi)),
            malformed=sum(r["outcome"] != "ok" for r in rows),
            read_input_tokens=sum(r["read_input_tokens"] or 0 for r in rows),
            read_output_tokens=sum(r["read_output_tokens"] or 0 for r in rows),
            read_cost_usd=sum(r["read_cost_usd"] for r in rows),
            read_latency_ms_mean=_ratio(sum(r["read_latency_ms"] or 0 for r in rows),
                                        len(rows)))
        by_class = {}
        for name in ("interpretable", "factual_only", "incomplete"):
            if name == "interpretable":
                sel = [r for r in ans if r["interpretable"]]
            elif name == "factual_only":
                sel = [r for r in ans if r["factual"] and not r["interpretable"]]
            else:
                sel = [r for r in ans if not r["factual"]]
            by_class[name] = [len(sel), sum(r["strict"] for r in sel)]
        out["accuracy_by_evidence"] = by_class
    budgets = sorted({b for r in ans for b in r.get("at", {})}, key=int)
    out["exploratory_budgets"] = {}
    for b in budgets:
        vals = [r["at"][b] for r in ans if b in r.get("at", {})]
        mvals = [r["at"][b] for r in multi if b in r.get("at", {})]
        out["exploratory_budgets"][b] = {
            "complete": _ratio(sum(v[0] for v in vals), len(vals)),
            "factual": _ratio(sum(v[1] for v in vals), len(vals)),
            "interpretable": _ratio(sum(v[2] for v in vals), len(vals)),
            "multihop_factual": _ratio(sum(v[1] for v in mvals), len(mvals)),
            "mean_tokens": _ratio(sum(v[3] for v in vals), len(vals))}
    setup = sum(res["arms"][arm]["setup_ms"] for res in results)
    package = sum(res["arms"][arm]["package_ms"] for res in results)
    out["package_ms_per_question"] = _ratio(package, len(rows))
    out["setup_ms"] = setup
    return out


def extraction_summary(extractor, results, replicates):
    recs = [r["extraction"][extractor] for r in results
            if extractor in r["extraction"]]
    if not recs:
        return None
    total = lambda k: sum(r.get(k, 0) for r in recs)
    out = {"extractor": extractor, "worlds": len(recs)}
    for k in ("gold", "extracted", "matched", "uncertain_as_fact",
              "identity_pairs", "identity_resolved", "false_merges",
              "provenance_claims", "provenance_verified", "gold_shared",
              "matched_shared", "documents", "calls_live", "input_tokens",
              "output_tokens", "truncated", "malformed", "unprovenanced",
              "invalid", "ungrounded", "claims_proposed", "claims",
              "entities"):
        out[k] = total(k)
    out["latency_ms"] = total("latency_ms")
    out["wall_ms"] = total("wall_ms")
    out["cost_usd"] = round(total("cost_usd"), 6)
    for name, num, den in (("precision", "matched", "extracted"),
                           ("recall", "matched", "gold"),
                           ("recall_shared_predicates", "matched_shared",
                            "gold_shared")):
        est, lo, hi = bootstrap([(r.get(num, 0), r.get(den, 0)) for r in recs],
                                replicates)
        out[name] = est
        out[name + "_ci95"] = [lo, hi]
    out["identity"] = _ratio(out["identity_resolved"], out["identity_pairs"])
    for modality in ("asserted", "hedged", "disputed", "denied", "quoted"):
        k = "modality_" + modality
        out[k] = [sum(r.get(k, [0, 0, 0])[i] for r in recs) for i in range(3)]
    return out


def contrast(name, metric, first, second, results, config):
    replicates = config["bootstrap_replicates"]
    per_world = []
    if metric == "recall":
        for r in results:
            ex = r["extraction"]
            if first not in ex or second not in ex:
                return None
            per_world.append((ex[first]["matched"] - ex[second]["matched"],
                              ex[first]["gold"]))
    else:
        if first not in config["arms"] or second not in config["arms"]:
            return None
        key = "strict" if metric == "accuracy" else metric
        for r in results:
            a = r["arms"][first]["rows"]
            b = r["arms"][second]["rows"]
            if a and key not in a[0]:
                return None
            pairs = [(x[key], y[key]) for x, y in zip(a, b) if x["answerable"]]
            per_world.append((sum(x - y for x, y in pairs), len(pairs)))
    est, lo, hi = bootstrap(per_world, replicates)
    if lo is None:
        verdict = "n/a"
    elif lo > 0:
        verdict = "first higher"
    elif hi < 0:
        verdict = "first lower"
    else:
        verdict = "inconclusive"
    return {"name": name, "metric": metric, "first": first, "second": second,
            "delta": est, "ci95": [lo, hi], "verdict": verdict,
            "worlds": len(per_world)}


def aggregate(config, results):
    report = {"schema": REPORT_SCHEMA, "run": config["run"],
              "protocol": config["protocol"], "families": config["families"],
              "token_budget": config["token_budget"],
              "reader": config["reader"], "seeds": config["seeds"],
              "bootstrap_seed": BOOTSTRAP_SEED,
              "bootstrap_replicates": config["bootstrap_replicates"],
              "worlds": [{"seed": r["seed"], "documents": r["documents"],
                          "questions": r["questions"],
                          "answerable": r["answerable"]} for r in results],
              "extraction": [], "arms": [], "contrasts": []}
    for extractor in EXTRACTORS:
        summary = extraction_summary(extractor, results,
                                     config["bootstrap_replicates"])
        if summary:
            report["extraction"].append(summary)
    for arm in config["arms"]:
        report["arms"].append(arm_summary(arm, results))
    for name, metric, first, second in CONTRASTS:
        found = contrast(name, metric, first, second, results, config)
        if found:
            report["contrasts"].append(found)
    return report


def _f(value, spec="%.3f"):
    return "n/a" if value is None else spec % value


def report_lines(report):
    lines = []
    for e in report["extraction"]:
        lines.append(
            "EXTRACT %s precision=%s recall=%s recall_shared=%s "
            "uncertain_as_fact=%d identity=%s false_merges=%d provenance=%d/%d "
            "unprovenanced=%d ungrounded=%d malformed=%d live_calls=%d "
            "out_tokens=%d cost_usd=%.4f" % (
                e["extractor"], _f(e["precision"]), _f(e["recall"]),
                _f(e["recall_shared_predicates"]), e["uncertain_as_fact"],
                _f(e["identity"]), e["false_merges"], e["provenance_verified"],
                e["provenance_claims"], e["unprovenanced"], e["ungrounded"],
                e["malformed"], e["calls_live"], e["output_tokens"],
                e["cost_usd"]))
    for a in report["arms"]:
        line = ("ARM %s complete=%s factual=%s interpretable=%s "
                "multihop_factual=%s mean_tokens=%s" % (
                    a["arm"], _f(a["complete"]), _f(a["factual"]),
                    _f(a["interpretable"]), _f(a["multihop_factual"]),
                    _f(a["mean_tokens"], "%.1f")))
        if "accuracy" in a:
            line += " accuracy=%s lenient=%s abstention=%s overall=%s" % (
                _f(a["accuracy"]), _f(a["accuracy_lenient"]),
                _f(a["abstention"]), _f(a["overall"]))
        lines.append(line)
    for a in report["arms"]:
        for b, v in sorted(a.get("exploratory_budgets", {}).items(),
                           key=lambda kv: int(kv[0])):
            lines.append("PACKAGE T=%s %s complete=%s factual=%s "
                         "interpretable=%s multihop_factual=%s mean_tokens=%s" % (
                             b, a["arm"], _f(v["complete"]), _f(v["factual"]),
                             _f(v["interpretable"]), _f(v["multihop_factual"]),
                             _f(v["mean_tokens"], "%.1f")))
    for c in report["contrasts"]:
        lines.append("CONTRAST %s %s %s - %s delta=%s ci=%s,%s %s" % (
            c["name"], c["metric"], c["first"], c["second"],
            _f(c["delta"], "%+.3f"), _f(c["ci95"][0], "%+.3f"),
            _f(c["ci95"][1], "%+.3f"), c["verdict"]))
    return lines


# ---------------------------------------------------------------- runs

def _next_run_id(root):
    top = 0
    if os.path.isdir(root):
        for entry in os.listdir(root):
            match = re.fullmatch(r"ga-(\d{4,})", entry)
            if match:
                top = max(top, int(match.group(1)))
    return "ga-%04d" % (top + 1)


def _clients(config, environ, live=False, paid_cap=None):
    """Extraction and reader clients the config needs."""
    from ivik.acquisition.clients import (AnthropicClient, LocalClient,
                                          PaidLedger)
    clients = {}
    arms = config["arms"]
    needs_local = "local-llm" in [arm_extractor(a) for a in arms] \
        or config["reader"] == "local"
    needs_paid = "frontier" in [arm_extractor(a) for a in arms] \
        or config["reader"] == "frontier"
    if needs_local:
        identity = local_model(environ)
        expected = config.get("local_model")
        if expected and expected.get("model_sha256") != identity.get("model_sha256"):
            raise AcquisitionError("local model changed since the run started")
        local = LocalClient(identity["url"], identity["model_file"])
        clients["local-llm"] = local
        if config["reader"] == "local":
            clients["reader"] = local
    if needs_paid:
        if not live:
            raise AcquisitionError("paid calls require --live")
        if paid_cap is None:
            raise AcquisitionError("paid calls require --max-cost-usd")
        ledger = PaidLedger(os.path.join(_root(environ), "ledger.json"),
                            PAID_CEILING)
        paid = AnthropicClient(config.get("frontier_model", FRONTIER_MODEL),
                               tuple(config.get("frontier_prices",
                                                FRONTIER_PRICES)),
                               paid_cap, ledger, config["run"], environ)
        clients["frontier"] = paid
        if config["reader"] == "frontier":
            clients["reader"] = paid
    return clients


def start_run(config, stop_after=None, environ=None, live=False, paid_cap=None):
    from ivik.acquisition.clients import ReplyCache
    root = _root(environ)
    os.makedirs(root, exist_ok=True)
    run_id = _next_run_id(root)
    run_dir = os.path.join(root, run_id)
    os.makedirs(os.path.join(run_dir, "worlds"))
    config = dict(config, run=run_id, schema=RUN_SCHEMA,
                  bootstrap_seed=BOOTSTRAP_SEED)
    _write_json(os.path.join(run_dir, "config.json"), config)
    _write_json(os.path.join(run_dir, "state.json"),
                {"completed": [], "status": "partial"})
    return _process(run_dir, config, [], stop_after, environ, live, paid_cap)


def resume_run(run_id, stop_after=None, environ=None, live=False, paid_cap=None):
    run_dir = os.path.join(_root(environ), run_id or "")
    path = os.path.join(run_dir, "config.json")
    if not re.fullmatch(r"ga-\d{4,}", run_id or "") or not os.path.isfile(path):
        raise AcquisitionError("run not found: %s" % run_id)
    config = _read_json(path)
    if config["protocol"] in ("frozen", "replay"):
        if config["protocol"] == "frozen":
            _check_frozen(config, environ)
    state = _read_json(os.path.join(run_dir, "state.json"))
    return _process(run_dir, config, list(state.get("completed", [])),
                    stop_after, environ, live, paid_cap)


class _ReplayOnly:
    """Wraps a client so that any cache miss is an error (offline replay)."""

    def __init__(self, inner):
        self.inner = inner
        self.backend = inner.backend
        self.model = inner.model

    def request(self, *args):
        return self.inner.request(*args)

    def call(self, request):
        raise AcquisitionError("replay needed a live call (cache miss)")

    def close(self):
        pass


def _replay_clients(config):
    from ivik.acquisition.clients import AnthropicClient, LocalClient
    clients = {}
    model = (config.get("local_model") or {}).get("model_file")
    if model:
        local = _ReplayOnly(LocalClient(None, model))
        clients["local-llm"] = local
        if config["reader"] == "local":
            clients["reader"] = local
    if "frontier" in [arm_extractor(a) for a in config["arms"]] \
            or config["reader"] == "frontier":
        class _Paid:
            backend = "anthropic"
            model = config.get("frontier_model", FRONTIER_MODEL)
            request = AnthropicClient.request
        paid = _ReplayOnly(_Paid())
        clients["frontier"] = paid
        if config["reader"] == "frontier":
            clients["reader"] = paid
    return clients


def replay_run(run_id, environ=None):
    """Re-run a finished run's seeds and settings from the cache only."""
    source = os.path.join(_root(environ), run_id or "", "config.json")
    if not re.fullmatch(r"ga-\d{4,}", run_id or "") or not os.path.isfile(source):
        raise AcquisitionError("run not found: %s" % run_id)
    config = _read_json(source)
    config = {k: v for k, v in config.items() if k not in ("run", "schema")}
    config["replay_of"] = run_id
    config["protocol"] = "replay"
    return start_run(config, None, environ)


def _process(run_dir, config, completed, stop_after, environ, live, paid_cap):
    from ivik.acquisition.clients import ReplyCache
    count, _sha = token_counter(environ)
    cache = ReplyCache(os.path.join(_root(environ), "cache"))
    if config["protocol"] == "replay":
        clients = _replay_clients(config)
    else:
        clients = _clients(config, environ, live, paid_cap)
    lines = ["ACQUISITION %s families=%s worlds=%d budget=%d reader=%s protocol=%s"
             % (config["run"], config["families"], len(config["seeds"]),
                config["token_budget"], config["reader"], config["protocol"])]
    done_now = 0
    try:
        for seed in config["seeds"]:
            if seed in completed:
                continue
            if stop_after is not None and done_now >= stop_after:
                break
            log("world %d: start (%d of %d)" % (
                seed, len(completed) + 1, len(config["seeds"])))
            result = run_world(run_dir, seed, config, clients, cache, count,
                               environ)
            completed.append(seed)
            done_now += 1
            _write_json(os.path.join(run_dir, "state.json"), {
                "completed": completed,
                "status": "complete" if len(completed) == len(config["seeds"])
                else "partial"})
            lines.append("WORLD %d documents=%d questions=%d answerable=%d" % (
                seed, result["documents"], result["questions"],
                result["answerable"]))
    finally:
        paid = clients.get("frontier")
        if paid is not None:
            paid.close()
    if len(completed) < len(config["seeds"]):
        return lines + ["STATUS partial"]
    results = [_read_json(os.path.join(run_dir, "worlds", str(s), "result.json"))
               for s in config["seeds"]]
    report = aggregate(config, results)
    path = os.path.join(run_dir, "report.json")
    _write_json(path, report)
    _write_json(os.path.join(run_dir, "state.json"),
                {"completed": completed, "status": "complete"})
    return lines + report_lines(report) + ["STATUS complete", "REPORT %s" % path]


# ---------------------------------------------------------------- freezing

def fingerprint(config, environ=None):
    """Everything a frozen run must reproduce."""
    from ivik.acquisition import schema
    _count, tokenizer_sha = token_counter(environ)
    out = {"sources_sha256": sources_sha256(),
           "extract_prompt_sha256": schema.prompt_sha256(),
           "extract_prompt_version": schema.PROMPT_VERSION,
           "tokenizer_sha256": tokenizer_sha}
    arms = config["arms"]
    if "local-llm" in [arm_extractor(a) for a in arms] or config["reader"] == "local":
        identity = local_model(environ)
        out["local_model"] = {k: identity.get(k) for k in (
            "model_file", "model_bytes", "model_sha256", "build", "n_ctx")}
    return out


def freeze(path, families, arms, token_budget, reader, replicates,
           environ=None):
    config = {"schema": CONFIG_SCHEMA, "families": families,
              "arms": parse_arms(arms), "token_budget": token_budget,
              "exploratory_budgets": list(EXPLORATORY_BUDGETS),
              "reader": reader, "bootstrap_replicates": replicates}
    config.update(fingerprint(config, environ))
    data = (json.dumps(config, indent=2, sort_keys=True) + "\n").encode("utf-8")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return ["FROZEN %s sha256=%s" % (path, hashlib.sha256(data).hexdigest())]


def _check_frozen(config, environ):
    now = fingerprint(config, environ)
    for k, v in now.items():
        if config.get(k) != v:
            raise AcquisitionError("frozen %s changed" % k)


def load_frozen(path, environ=None):
    if not os.path.isfile(path):
        raise AcquisitionError("config not found: %s" % path)
    with open(path, "rb") as handle:
        data = handle.read()
    config = json.loads(data.decode("utf-8"))
    if config.get("schema") != CONFIG_SCHEMA:
        raise AcquisitionError("invalid config: %s" % path)
    _check_frozen(config, environ)
    config["config_sha256"] = hashlib.sha256(data).hexdigest()
    return config


def fresh_seeds(count):
    rng = random.SystemRandom()
    seeds = []
    while len(seeds) < count:
        seed = rng.randint(1, 2 ** 31 - 1)
        if seed not in seeds:
            seeds.append(seed)
    return seeds


# ---------------------------------------------------------------- entry

def run_acquisition(seeds=None, config_path=None, fresh_worlds=None,
                    resume=None, freeze_path=None, families=None, arms=None,
                    token_budget=None, reader=None, replicates=None,
                    stop_after=None, live=False, max_cost_usd=None,
                    replay=None, worlds_of=None, environ=None):
    budget = DEFAULT_BUDGET if token_budget is None else token_budget
    if not 16 <= budget <= 4096:
        raise AcquisitionError("--token-budget must be between 16 and 4096")
    reader = reader or "local"
    if reader not in READERS:
        raise AcquisitionError("--reader must be one of %s" % ", ".join(READERS))
    replicates = DEFAULT_REPLICATES if replicates is None else replicates
    if freeze_path is not None:
        return freeze(freeze_path, families or "heldout", arms, budget, reader,
                      replicates, environ)
    if replay is not None:
        return replay_run(replay, environ)
    if resume is not None:
        return resume_run(resume, stop_after, environ, live, max_cost_usd)
    if config_path is not None:
        frozen = load_frozen(config_path, environ)
        config = {k: frozen[k] for k in frozen if k != "schema"}
        if worlds_of is not None:
            # Matched evaluation of further arms on an earlier frozen run's
            # held-out worlds (its seeds are reused, never redrawn).
            if fresh_worlds is not None:
                raise AcquisitionError("--worlds-of excludes --fresh-worlds")
            source = os.path.join(_root(environ), worlds_of, "config.json")
            if not os.path.isfile(source):
                raise AcquisitionError("run not found: %s" % worlds_of)
            earlier = _read_json(source)
            if earlier.get("protocol") != "frozen" \
                    or earlier.get("families") != config["families"]:
                raise AcquisitionError("--worlds-of needs a frozen run of the "
                                       "same families")
            config.update(protocol="frozen", seeds=earlier["seeds"],
                          worlds_of=worlds_of)
            return start_run(config, stop_after, environ, live, max_cost_usd)
        if fresh_worlds is None or not 1 <= fresh_worlds <= 50:
            raise AcquisitionError("--config requires --fresh-worlds 1..50")
        config.update(protocol="frozen", seeds=fresh_seeds(fresh_worlds))
        return start_run(config, stop_after, environ, live, max_cost_usd)
    if seeds is None:
        raise AcquisitionError(
            "one of --seeds, --config, --resume or --freeze is required")
    if (families or "dev") != "dev":
        raise AcquisitionError("held-out worlds require --config and --fresh-worlds")
    config = {"families": "dev", "arms": parse_arms(arms),
              "token_budget": budget, "reader": reader,
              "exploratory_budgets": list(EXPLORATORY_BUDGETS),
              "bootstrap_replicates": replicates, "protocol": "development",
              "seeds": parse_seeds(seeds)}
    config.update(fingerprint(config, environ))
    return start_run(config, stop_after, environ, live, max_cost_usd)
