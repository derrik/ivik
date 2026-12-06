"""run-retrieval --comprehension: the Experiment 005G study (C1-C4).

Each world is a paired Chronicle study built inside the run directory
(``generate-benchmark --paired --publication matched --families F --seed
S``; constraint C1).  Its delayed-publication corpus is acquired into
knowledge stores by the extractors the selected arms need (deterministic,
deterministic-noid, evaluator-only oracle), every store is scored against
the gold annotations with :mod:`ivik.knowledge.evaluate`, and every
answerable question receives one evidence package per arm (C2), packed by
BM25 rank into the token budget (C3).  A package is *complete* when each
proof claim has a visible support group whose spans lie inside delivered
spans, and *interpretable* when it is complete and also names each proof
subject and object.  Contrasts of interpretability (C4) carry 95%
world-cluster percentile bootstrap intervals with a fixed seed.

Run directory ``$IVIK_HOME/comprehension/cg-NNNN/``: ``config.json``
(settings and seeds, written before any world is built), ``state.json``
(rewritten after each world), ``worlds/<seed>/`` (study, stores and
``result.json``) and ``report.json`` (when every world is done).
"""

import hashlib
import json
import math
import os
import random
import re
import shutil
import time

from ivik.knowledge import KnowledgeError
from ivik.knowledge.grammar import key

ARMS = ("raw-bm25", "oracle-evidence", "normalized-deterministic",
        "normalized-deterministic-noid", "normalized-oracle",
        "connected-deterministic", "connected-deterministic-noid",
        "connected-oracle")
EXTRACTORS = ("deterministic", "deterministic-noid", "oracle")
CONTRASTS = (
    ("acquisition", "normalized-deterministic", "raw-bm25"),
    ("extraction_gap", "normalized-oracle", "normalized-deterministic"),
    ("resolution", "connected-deterministic", "connected-deterministic-noid"),
    ("connection", "connected-deterministic", "normalized-deterministic"),
    ("interpretability", "oracle-evidence", None),
)
BOOTSTRAP_SEED = 20261206
DEFAULT_BUDGET = 256
DEFAULT_REPLICATES = 5000
CONFIG_SCHEMA = "ivik.comprehension-config/v1"
RUN_SCHEMA = "ivik.comprehension-run/v1"
REPORT_SCHEMA = "ivik.comprehension-report/v1"
K1, B = 1.2, 0.75
_WORD = re.compile(r"\w+")


class ComprehensionError(Exception):
    """User-facing error (printed as 'error: <msg>', exit 2)."""


def arm_extractor(arm):
    """The knowledge-store extractor an arm reads, or None."""
    for prefix in ("normalized-", "connected-"):
        if arm.startswith(prefix):
            return arm[len(prefix):]
    return None


# ---------------------------------------------------------------- settings

def parse_arms(text):
    if text is None:
        return list(ARMS)
    names = [t.strip() for t in text.split(",") if t.strip()]
    if not names:
        raise ComprehensionError("at least one arm is required")
    for name in names:
        if name not in ARMS:
            raise ComprehensionError("unknown arm: %s" % name)
    if len(set(names)) != len(names):
        raise ComprehensionError("arms must be distinct")
    return [a for a in ARMS if a in names]


def parse_seeds(text):
    seeds = []
    for token in (text or "").split(","):
        token = token.strip()
        try:
            value = int(token)
        except ValueError:
            raise ComprehensionError("invalid seed: %s" % token) from None
        seeds.append(value)
    if not seeds:
        raise ComprehensionError("at least one seed is required")
    if len(seeds) != len(set(seeds)):
        raise ComprehensionError("seeds must be distinct")
    return seeds


def check_budget(value):
    if value is None:
        return DEFAULT_BUDGET
    if not 16 <= value <= 4096:
        raise ComprehensionError("--token-budget must be between 16 and 4096")
    return value


def check_replicates(value):
    if value is None:
        return DEFAULT_REPLICATES
    if value < 1:
        raise ComprehensionError("--bootstrap-replicates must be at least 1")
    return value


def check_families(value):
    if value is None:
        return "dev"
    if value not in ("dev", "heldout"):
        raise ComprehensionError("--families must be dev or heldout")
    return value


def extractor_sha256():
    """sha256 over the ivik/knowledge sources (name and bytes, name order)."""
    root = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "knowledge")
    digest = hashlib.sha256()
    for name in sorted(os.listdir(root)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(root, name), "rb") as handle:
            data = handle.read()
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def _home(environ=None):
    environ = os.environ if environ is None else environ
    return environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")


def _root(environ=None):
    return os.path.join(_home(environ), "comprehension")


def _next_run_id(root):
    top = 0
    if os.path.isdir(root):
        for entry in os.listdir(root):
            match = re.fullmatch(r"cg-(\d{4,})", entry)
            if match:
                top = max(top, int(match.group(1)))
    return "cg-%04d" % (top + 1)


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


# ---------------------------------------------------------------- modes

def freeze(path, families=None, arms=None, token_budget=None,
           bootstrap_replicates=None):
    """--freeze FILE: write the frozen configuration; return output lines."""
    config = {
        "schema": CONFIG_SCHEMA,
        "families": check_families(families),
        "arms": parse_arms(arms),
        "token_budget": check_budget(token_budget),
        "bootstrap_replicates": check_replicates(bootstrap_replicates),
        "extractor_sha256": extractor_sha256(),
    }
    data = (json.dumps(config, indent=2, sort_keys=True) + "\n").encode("utf-8")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return ["FROZEN %s sha256=%s" % (path, hashlib.sha256(data).hexdigest())]


def load_frozen(path):
    if not os.path.isfile(path):
        raise ComprehensionError("config not found: %s" % path)
    try:
        with open(path, "rb") as handle:
            data = handle.read()
        config = json.loads(data.decode("utf-8"))
        if config.get("schema") != CONFIG_SCHEMA:
            raise ValueError("schema")
        settings = {
            "families": check_families(config["families"]),
            "arms": parse_arms(",".join(config["arms"])),
            "token_budget": check_budget(int(config["token_budget"])),
            "bootstrap_replicates": check_replicates(
                int(config["bootstrap_replicates"])),
        }
        sha = config["extractor_sha256"]
    except ComprehensionError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ComprehensionError("invalid config: %s" % path) from None
    if sha != extractor_sha256():
        raise ComprehensionError("frozen extractor changed")
    settings["config_sha256"] = hashlib.sha256(data).hexdigest()
    settings["extractor_sha256"] = sha
    return settings


def fresh_seeds(count):
    rng = random.SystemRandom()
    seeds = []
    while len(seeds) < count:
        seed = rng.randint(1, 2 ** 31 - 1)
        if seed not in seeds:
            seeds.append(seed)
    return seeds


def start_run(seeds, families, arms, token_budget, bootstrap_replicates,
              protocol, stop_after=None, frozen=None, environ=None):
    """Create a run directory and process its worlds."""
    root = _root(environ)
    os.makedirs(root, exist_ok=True)
    run_id = _next_run_id(root)
    run_dir = os.path.join(root, run_id)
    os.makedirs(os.path.join(run_dir, "worlds"))
    config = {
        "schema": RUN_SCHEMA, "run": run_id, "protocol": protocol,
        "families": families, "arms": arms, "token_budget": token_budget,
        "bootstrap_replicates": bootstrap_replicates, "seeds": seeds,
        "extractor_sha256": extractor_sha256(),
        "bootstrap_seed": BOOTSTRAP_SEED,
    }
    if frozen:
        config["config_sha256"] = frozen
    _write_json(os.path.join(run_dir, "config.json"), config)
    _write_json(os.path.join(run_dir, "state.json"),
                {"completed": [], "status": "partial"})
    return _process(run_dir, config, [], stop_after)


def resume_run(run_id, stop_after=None, environ=None):
    run_dir = os.path.join(_root(environ), run_id)
    config_path = os.path.join(run_dir, "config.json")
    if not re.fullmatch(r"cg-\d{4,}", run_id or "") or not os.path.isfile(
            config_path):
        raise ComprehensionError("run not found: %s" % run_id)
    config = _read_json(config_path)
    state_path = os.path.join(run_dir, "state.json")
    completed = []
    if os.path.isfile(state_path):
        completed = list(_read_json(state_path).get("completed", []))
    return _process(run_dir, config, completed, stop_after)


def _process(run_dir, config, completed, stop_after):
    seeds = config["seeds"]
    lines = ["COMPREHENSION %s families=%s worlds=%d budget=%d protocol=%s" % (
        config["run"], config["families"], len(seeds), config["token_budget"],
        config["protocol"])]
    done_now = 0
    for seed in seeds:
        if seed in completed:
            continue
        if stop_after is not None and done_now >= stop_after:
            break
        result = run_world(run_dir, seed, config["families"], config["arms"],
                           config["token_budget"])
        completed.append(seed)
        done_now += 1
        _write_json(os.path.join(run_dir, "state.json"), {
            "completed": completed,
            "status": "complete" if len(completed) == len(seeds) else "partial"})
        lines.append("WORLD %d documents=%d questions=%d" % (
            seed, result["documents"], result["questions"]))
    if len(completed) < len(seeds):
        lines.append("STATUS partial")
        return lines
    results = [_read_json(os.path.join(run_dir, "worlds", str(seed),
                                       "result.json")) for seed in seeds]
    report = aggregate(config, results)
    path = os.path.join(run_dir, "report.json")
    _write_json(path, report)
    _write_json(os.path.join(run_dir, "state.json"),
                {"completed": completed, "status": "complete"})
    return lines + report_lines(report) + ["STATUS complete", "REPORT %s" % path]


# ---------------------------------------------------------------- world

def _build_world(study_dir, seed, families):
    from ivik.narrative.render import NarrativeSettings
    from ivik.narrative.study import build_study
    if os.path.exists(study_dir):
        shutil.rmtree(study_dir)
    build_study(study_dir, seed, 5, 4, 5, NarrativeSettings(families, "standard"))


def _tokens(text):
    return _WORD.findall(text.casefold())


class _Index:
    """Static BM25 index over items (k1=1.2, b=0.75, casefolded \\w+)."""

    def __init__(self, texts):
        self.lengths = []
        self.postings = {}
        for number, text in enumerate(texts):
            counts = {}
            for token in _tokens(text):
                counts[token] = counts.get(token, 0) + 1
            self.lengths.append(sum(counts.values()))
            for token, tf in counts.items():
                self.postings.setdefault(token, []).append((number, tf))
        n = len(texts)
        self.n = n
        self.avg = (sum(self.lengths) / n) if n else 0.0
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5))
                    for t, p in self.postings.items()}

    def rank(self, query, allowed):
        """Allowed item numbers by descending score, ties in source order."""
        scores = {}
        for token in set(_tokens(query)):
            idf = self.idf.get(token)
            if idf is None:
                continue
            for number, tf in self.postings[token]:
                if number not in allowed:
                    continue
                norm = K1 * (1 - B + B * self.lengths[number] / (self.avg or 1))
                scores[number] = scores.get(number, 0.0) + idf * tf * (K1 + 1) / (tf + norm)
        return sorted(allowed, key=lambda i: (-scores.get(i, 0.0), i))


def _package(items, ranked, budget):
    """Longest prefix of ranked items whose whitespace tokens fit."""
    chosen, total = [], 0
    for number in ranked:
        size = items[number]["size"]
        if total + size > budget:
            break
        chosen.append(number)
        total += size
    return chosen, total


def _raw_items(documents):
    from ivik.knowledge.corpus import sentence_spans
    items = []
    for document in documents:
        for number, line in document.body():
            for start, end in sentence_spans(line):
                text = line[start:end]
                items.append({"text": text, "rank": text,
                              "size": len(text.split()),
                              "published": document.year, "effective": document.year,
                              "spans": [(document.name, number, start, end)]})
    return items


def _store_items(store):
    items = []
    for claim in store["claims"]:
        statement = "%s %s %s (%s)" % (claim["subject"], claim["predicate"],
                                       claim["object"], claim["modality"])
        text = statement + " | " + " ".join(p["text"] for p in claim["provenance"])
        ends = [claim["subject"]]
        if not claim["literal"]:
            ends.append(claim["object"])
        items.append({"text": text, "rank": statement, "size": len(text.split()),
                      "published": claim["published"],
                      "effective": claim["effective_from"],
                      "ends": {key(n) for n in ends},
                      "spans": [(p["document"], p["line"], p["start"], p["end"])
                                for p in claim["provenance"]]})
    return items


def _entity_matchers(store):
    """[(entity key, compiled regex over NFC-casefold question)]."""
    matchers = []
    for entity in store["entities"]:
        names = [entity["name"]] + list(entity["aliases"])
        pattern = "|".join(re.escape(key(n)) for n in sorted(names, key=len,
                                                             reverse=True) if n)
        if pattern:
            matchers.append((key(entity["name"]),
                             re.compile(r"(?<!\w)(?:%s)(?!\w)" % pattern)))
    return matchers


def _group_support(evidence):
    """claim id -> [(published, [spans])] support groups in evidence order."""
    groups, order = {}, {}
    for item in evidence:
        unit = (item["document"], item["support_group"])
        claim_groups = order.setdefault(item["claim_id"], [])
        if unit not in claim_groups:
            claim_groups.append(unit)
        entry = groups.setdefault((item["claim_id"],) + unit,
                                  {"published": item.get("published", 0),
                                   "items": []})
        entry["published"] = max(entry["published"], item.get("published", 0))
        entry["items"].append(item)
    return {claim: [groups[(claim,) + unit] for unit in units]
            for claim, units in order.items()}


def _inside(span, delivered):
    document, line, start, end = span
    for d_doc, d_line, d_start, d_end in delivered.get((document, line), ()):
        if d_start <= start and end <= d_end:
            return True
    return False


def run_world(run_dir, seed, families, arms, budget):
    """Build and score one world; write worlds/<seed>/result.json."""
    from ivik.knowledge.corpus import load_corpus
    from ivik.knowledge.evaluate import (gold_units, oracle_acquire,
                                         load_annotations, validate)
    from ivik.knowledge.store import acquire, load_store
    world_dir = os.path.join(run_dir, "worlds", str(seed))
    os.makedirs(world_dir, exist_ok=True)
    study = os.path.join(world_dir, "study")
    _build_world(study, seed, families)
    corpus = os.path.join(study, "public", "v4", "corpus")
    gold = os.path.join(study, "private", "annotations-delayed")
    questions = _read_json(os.path.join(study, "public", "v4", "questions.json"))
    answers = {a["id"]: a for a in _read_json(
        os.path.join(study, "private", "v4", "answers.json"))}
    documents = load_corpus(corpus)
    entities, gold_claims, evidence = load_annotations(gold)
    entity_names = {e["id"]: [e["name"]] + list(e.get("aliases", []))
                    for e in entities}
    claim_by_id = {}
    for claim in gold_claims:
        claim_by_id.setdefault(claim["claim_id"], claim)

    needed = [x for x in EXTRACTORS if any(arm_extractor(a) == x for a in arms)]
    extract, stores = {}, {}
    for extractor in needed:
        out = os.path.join(world_dir, "store-%s" % extractor)
        if os.path.exists(out):
            shutil.rmtree(out)
        began = time.perf_counter()
        if extractor == "oracle":
            oracle_acquire(corpus, gold, out)
        else:
            acquire(corpus, out, extractor)
        stores[extractor] = load_store(out)
        ingest_ms = (time.perf_counter() - began) * 1000.0
        extract[extractor] = dict(_parse_validation(validate(out, gold, corpus)),
                                  ingest_ms=ingest_ms, documents=len(documents))

    # Answerable questions (C1) and their proof requirements.
    asked = []
    support = _group_support(evidence)
    for question in questions:
        answer = answers.get(question["id"], {})
        if not (answer.get("available") and answer.get("proof")):
            continue
        as_of = question.get("as_of")
        proof = []
        for claim_id in answer["proof"]:
            groups = [[(i["document"], i["line"], i["start"], i["end"])
                       for i in g["items"]]
                      for g in support.get(claim_id, [])
                      if as_of is None or g["published"] <= as_of]
            claim = claim_by_id.get(claim_id, {})
            subject = entity_names.get(claim.get("subject"), [])
            obj = claim.get("object")
            obj_names = entity_names.get(obj, [obj] if obj is not None else [])
            proof.append({"claim": claim_id, "groups": groups,
                          "names": [[key(n) for n in subject if n],
                                    [key(str(n)) for n in obj_names if n]],
                          "first": next((g for g in support.get(claim_id, [])
                                         if as_of is None
                                         or g["published"] <= as_of), None)})
        asked.append({"id": question["id"], "text": question["question"],
                      "as_of": as_of, "proof": proof,
                      "multihop": answer.get("hops", 1) >= 2})

    results = {}
    shared = {}
    for arm in arms:
        began = time.perf_counter()
        extractor = arm_extractor(arm)
        if arm == "raw-bm25":
            if "raw" not in shared:
                items = _raw_items(documents)
                shared["raw"] = (items, _Index([i["rank"] for i in items]))
            items, index = shared["raw"]
            setup_ms = (time.perf_counter() - began) * 1000.0
        elif arm == "oracle-evidence":
            items, index = None, None
            setup_ms = (time.perf_counter() - began) * 1000.0
        else:
            if extractor not in shared:
                store = stores[extractor]
                items = _store_items(store)
                shared[extractor] = (items, _Index([i["rank"] for i in items]),
                                     _entity_matchers(store))
            items, index, matchers = shared[extractor]
            setup_ms = extract[extractor]["ingest_ms"] + (
                time.perf_counter() - began) * 1000.0
        query_began = time.perf_counter()
        rows = []
        for question in asked:
            as_of = question["as_of"]
            if arm == "oracle-evidence":
                package = []
                seen = set()
                for proof in question["proof"]:
                    group = proof["first"]
                    for item in (group["items"] if group else []):
                        span = (item["document"], item["line"], item["start"],
                                item["end"])
                        if span in seen:
                            continue
                        seen.add(span)
                        package.append({"text": item["text"],
                                        "size": len(item["text"].split()),
                                        "spans": [span]})
                chosen, total = _package(package, range(len(package)), budget)
                delivered_items = [package[i] for i in chosen]
            else:
                visible = {n for n, item in enumerate(items)
                           if as_of is None or (item["published"] <= as_of
                                                and item["effective"] <= as_of)}
                if arm.startswith("connected-"):
                    ranked = _connected_rank(question["text"], items, index,
                                             matchers, visible)
                else:
                    ranked = index.rank(question["text"], visible)
                chosen, total = _package(items, ranked, budget)
                delivered_items = [items[i] for i in chosen]
            delivered = {}
            for item in delivered_items:
                for span in item["spans"]:
                    delivered.setdefault(tuple(span[:2]), []).append(tuple(span))
            complete = all(any(all(_inside(tuple(s), delivered) for s in group)
                               for group in proof["groups"])
                           for proof in question["proof"])
            text = key(" ".join(i["text"] for i in delivered_items))
            interpretable = complete and all(
                any(name and name in text for name in names)
                for proof in question["proof"] for names in proof["names"])
            rows.append([int(complete), int(interpretable),
                         int(question["multihop"]), total])
        query_ms = (time.perf_counter() - query_began) * 1000.0
        results[arm] = {"ingest_ms": setup_ms, "query_ms": query_ms,
                        "rows": rows,
                        "questions": [q["id"] for q in asked]}
    result = {"seed": seed, "documents": len(documents),
              "questions": len(asked), "extract": extract, "arms": results}
    _write_json(os.path.join(world_dir, "result.json"), result)
    return result


def _connected_rank(question, items, index, matchers, visible):
    """Hop 1: claims touching named entities; hop 2: entities reached."""
    q = key(question)
    named = {entity for entity, regex in matchers if regex.search(q)}
    if not named:
        return index.rank(question, visible)
    hop1 = {n for n in visible if items[n]["ends"] & named}
    reached = set()
    for n in hop1:
        reached |= items[n]["ends"]
    reached -= named
    hop2 = {n for n in visible if n not in hop1 and items[n]["ends"] & reached}
    return index.rank(question, hop1) + index.rank(question, hop2)


def _parse_validation(lines):
    """Counts from evaluate.validate output lines."""
    out = {}
    for line in lines:
        fields = line.split()
        values = dict(f.split("=", 1) for f in fields[1:] if "=" in f)
        if fields[0] == "EXTRACTION":
            out.update(gold=int(values["gold"]), extracted=int(values["extracted"]),
                       matched=int(values["matched"]))
        elif fields[0] == "UNCERTAIN_AS_FACT":
            out["uncertain"] = int(fields[1])
        elif fields[0] == "IDENTITY":
            out.update(pairs=int(values["pairs"]), resolved=int(values["resolved"]),
                       false_merges=int(values["false_merges"]))
        elif fields[0] == "PROVENANCE":
            out.update(provenance_claims=int(values["claims"]),
                       provenance_verified=int(values["verified"]))
    return out


# ---------------------------------------------------------------- report

def _ratio(numerator, denominator):
    return None if denominator == 0 else numerator / denominator


def _bootstrap(per_world, replicates):
    """per_world: [(sum of differences, count)]; pooled 95% percentile CI."""
    total = sum(n for _, n in per_world)
    estimate = (sum(s for s, _ in per_world) / total) if total else 0.0
    rng = random.Random(BOOTSTRAP_SEED)
    values = []
    k = len(per_world)
    for _ in range(replicates):
        s = n = 0
        for _ in range(k):
            ds, dn = per_world[rng.randrange(k)]
            s += ds
            n += dn
        values.append(s / n if n else 0.0)
    values.sort()
    lo = values[int(math.floor(0.025 * (len(values) - 1)))]
    hi = values[int(math.ceil(0.975 * (len(values) - 1)))]
    return estimate, lo, hi


def aggregate(config, results):
    arms = config["arms"]
    report = {"schema": REPORT_SCHEMA, "run": config["run"],
              "protocol": config["protocol"], "families": config["families"],
              "token_budget": config["token_budget"],
              "bootstrap_replicates": config["bootstrap_replicates"],
              "bootstrap_seed": BOOTSTRAP_SEED,
              "seeds": config["seeds"],
              "worlds": [{"seed": r["seed"], "documents": r["documents"],
                          "questions": r["questions"]} for r in results],
              "extract": [], "arms": [], "contrasts": [], "costs": []}
    for extractor in EXTRACTORS:
        rows = [r["extract"][extractor] for r in results
                if extractor in r["extract"]]
        if not rows:
            continue
        total = lambda name: sum(row.get(name, 0) for row in rows)
        report["extract"].append({
            "extractor": extractor,
            "gold": total("gold"), "extracted": total("extracted"),
            "matched": total("matched"),
            "precision": _ratio(total("matched"), total("extracted")),
            "recall": _ratio(total("matched"), total("gold")),
            "uncertain_as_fact": total("uncertain"),
            "identity_pairs": total("pairs"),
            "identity_resolved": total("resolved"),
            "identity": _ratio(total("resolved"), total("pairs")),
            "false_merges": total("false_merges"),
            "provenance_claims": total("provenance_claims"),
            "provenance_verified": total("provenance_verified"),
            "ingest_ms": total("ingest_ms"), "documents": total("documents"),
            "ingest_ms_per_doc": (total("ingest_ms") / total("documents")
                                  if total("documents") else 0.0)})
    for arm in arms:
        rows = [row for r in results for row in r["arms"][arm]["rows"]]
        n = len(rows)
        multihop = [row for row in rows if row[2]]
        ingest = sum(r["arms"][arm]["ingest_ms"] for r in results)
        query = sum(r["arms"][arm]["query_ms"] for r in results)
        report["arms"].append({
            "arm": arm, "questions": n,
            "complete": _ratio(sum(r[0] for r in rows), n) or 0.0,
            "interpretable": _ratio(sum(r[1] for r in rows), n) or 0.0,
            "multihop_questions": len(multihop),
            "multihop_complete": _ratio(sum(r[0] for r in multihop),
                                        len(multihop)) or 0.0,
            "mean_tokens": _ratio(sum(r[3] for r in rows), n) or 0.0})
        report["costs"].append({
            "arm": arm, "ingest_ms": ingest, "query_ms": query,
            "amortized_ms_per_query": (ingest + query) / n if n else 0.0})
    for name, first, second in CONTRASTS:
        if first not in arms or (second is not None and second not in arms):
            continue
        per_world = []
        for r in results:
            a = r["arms"][first]["rows"]
            if second is None:
                diffs = [row[1] - row[0] for row in a]
            else:
                b = r["arms"][second]["rows"]
                diffs = [x[1] - y[1] for x, y in zip(a, b)]
            per_world.append((sum(diffs), len(diffs)))
        estimate, lo, hi = _bootstrap(per_world, config["bootstrap_replicates"])
        report["contrasts"].append({
            "name": name, "first": first,
            "second": second or "%s complete" % first,
            "metric": "interpretable", "delta": estimate, "ci95": [lo, hi],
            "method": "pooled; 95% world-cluster percentile bootstrap"})
    return report


def _f3(value):
    return "n/a" if value is None else "%.3f" % value


def report_lines(report):
    lines = []
    for e in report["extract"]:
        lines.append("EXTRACT %s precision=%s recall=%s uncertain_as_fact=%d "
                     "identity=%s ingest_ms_per_doc=%.3f" % (
                         e["extractor"], _f3(e["precision"]), _f3(e["recall"]),
                         e["uncertain_as_fact"], _f3(e["identity"]),
                         e["ingest_ms_per_doc"]))
    for a in report["arms"]:
        lines.append("ARM %s questions=%d complete=%.3f interpretable=%.3f "
                     "multihop_complete=%.3f mean_tokens=%.1f" % (
                         a["arm"], a["questions"], a["complete"],
                         a["interpretable"], a["multihop_complete"],
                         a["mean_tokens"]))
    for c in report["contrasts"]:
        lines.append("CONTRAST %s delta=%+.3f ci=%+.3f,%+.3f" % (
            c["name"], c["delta"], c["ci95"][0], c["ci95"][1]))
    for c in report["costs"]:
        lines.append("COST %s ingest_ms=%.1f query_ms=%.1f "
                     "amortized_ms_per_query=%.3f" % (
                         c["arm"], c["ingest_ms"], c["query_ms"],
                         c["amortized_ms_per_query"]))
    return lines


# ---------------------------------------------------------------- CLI entry

def run_comprehension(seeds=None, config=None, fresh_worlds=None, resume=None,
                      freeze_path=None, families=None, arms=None,
                      token_budget=None, bootstrap_replicates=None,
                      stop_after=None, environ=None):
    """Dispatch the --comprehension modes; return output lines."""
    settings_given = [name for name, value in (
        ("--families", families), ("--arms", arms),
        ("--token-budget", token_budget),
        ("--bootstrap-replicates", bootstrap_replicates)) if value is not None]
    if stop_after is not None and stop_after < 1:
        raise ComprehensionError("--stop-after must be at least 1")
    if freeze_path is not None:
        for name, value in (("--seeds", seeds), ("--config", config),
                            ("--fresh-worlds", fresh_worlds),
                            ("--resume", resume), ("--stop-after", stop_after)):
            if value is not None:
                raise ComprehensionError("option not allowed with --freeze: %s"
                                         % name)
        return freeze(freeze_path, families, arms, token_budget,
                      bootstrap_replicates)
    if resume is not None:
        if settings_given or seeds is not None or config is not None \
                or fresh_worlds is not None:
            raise ComprehensionError("settings are fixed by --resume")
        return resume_run(resume, stop_after, environ)
    if fresh_worlds is not None and config is None:
        raise ComprehensionError("--fresh-worlds requires --config")
    if config is not None:
        if settings_given or seeds is not None:
            raise ComprehensionError("settings are fixed by --config")
        if fresh_worlds is None:
            raise ComprehensionError("--config requires --fresh-worlds")
        if not 1 <= fresh_worlds <= 50:
            raise ComprehensionError("--fresh-worlds must be between 1 and 50")
        frozen = load_frozen(config)
        return start_run(fresh_seeds(fresh_worlds), frozen["families"],
                         frozen["arms"], frozen["token_budget"],
                         frozen["bootstrap_replicates"], "frozen", stop_after,
                         frozen["config_sha256"], environ)
    if seeds is None:
        if check_families(families) == "heldout":
            raise ComprehensionError(
                "held-out worlds require --config and --fresh-worlds")
        raise ComprehensionError(
            "one of --seeds, --config, --resume or --freeze is required")
    if check_families(families) == "heldout":
        raise ComprehensionError(
            "held-out worlds require --config and --fresh-worlds")
    arm_list = parse_arms(arms)
    budget = check_budget(token_budget)
    replicates = check_replicates(bootstrap_replicates)
    seed_list = parse_seeds(seeds)
    return start_run(seed_list, "dev", arm_list, budget, replicates,
                     "development", stop_after, None, environ)


__all__ = ["ARMS", "ComprehensionError", "KnowledgeError", "run_comprehension"]
