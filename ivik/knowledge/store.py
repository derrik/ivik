"""knowledge.json: acquisition, loading and queries (S3-S5)."""

import json
import os

from ivik.knowledge import KnowledgeError
from ivik.knowledge import grammar, identity
from ivik.knowledge.corpus import load_corpus

SCHEMA = "ivik.knowledge/v1"
MODALITIES = ("asserted", "hedged", "disputed", "denied", "quoted")
CLAIM_FIELDS = ("id", "subject", "predicate", "object", "literal", "modality",
                "polarity", "effective_from", "published", "provenance")
CACHE_SUBDIR = "cache"


def acquire(corpus_dir, out_dir, extractor="deterministic", extract=None):
    """Build the store; return (store, summary dict). Writes knowledge.json.

    ``extract`` is an optional callable ``(document, index) -> (claims,
    unresolved)`` used instead of the deterministic grammar (LLM extractors).
    All extractions happen before anything is written, so a failing extractor
    leaves the output directory untouched.
    """
    if extract is None and extractor not in ("deterministic",
                                             "deterministic-noid"):
        raise KnowledgeError("extractor not supported: %s" % extractor)
    noid = extract is None and extractor == "deterministic-noid"
    documents = load_corpus(corpus_dir)
    path = os.path.join(out_dir, "knowledge.json")
    previous = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            previous = json.load(handle)
        if previous.get("extractor") != extractor:
            raise KnowledgeError("store was built by extractor %s"
                                 % previous.get("extractor"))
    elif os.path.isdir(out_dir) and os.listdir(out_dir):
        raise KnowledgeError("output directory is not a knowledge store: %s"
                             % out_dir)
    cache_dir = os.path.join(out_dir, CACHE_SUBDIR)
    raw, unresolved, pending = [], 0, []
    for index, document in enumerate(documents):
        cached = _cache_load(cache_dir, document.sha256, extractor)
        if cached is None:
            if extract is None:
                claims, count = grammar.extract(document, pronouns=not noid)
            else:
                claims, count = extract(document, index)
            pending.append((document, claims, count))
        else:
            claims, count = cached
            for c in claims:  # shared content: provenance must name this document
                for p in c["provenance"]:
                    p["document"] = document.name
        raw.extend(claims)
        unresolved += count
    # Everything was extracted: only now is anything written.
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    for document, claims, count in pending:
        used.add(document.sha256)
        _cache_store(cache_dir, document.sha256, extractor, claims, count)
    for document in documents:
        used.add(document.sha256)
    _cache_prune(cache_dir, used)
    entities, claims, merged, ambiguous = identity.resolve(raw, merge=not noid)
    store = {
        "schema": SCHEMA, "extractor": extractor,
        "documents": {d.name: {"sha256": d.sha256, "year": d.year}
                      for d in documents},
        "entities": entities,
        "claims": [{f: c[f] for f in CLAIM_FIELDS} for c in claims],
    }
    old = (previous or {}).get("documents", {})
    new = store["documents"]
    update = {
        "added": sum(1 for n in new if n not in old),
        "changed": sum(1 for n in new if n in old and old[n] != new[n]),
        "removed": sum(1 for n in old if n not in new),
        "unchanged": sum(1 for n in new if n in old and old[n] == new[n]),
    }
    counts = {m: 0 for m in MODALITIES}
    for c in claims:
        counts[c["modality"]] += 1
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(store, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path, {"documents": len(documents), "claims": len(claims),
                  "entities": len(entities), "modality": counts,
                  "merged": merged, "ambiguous": ambiguous,
                  "unresolved": unresolved, "update": update}


def _cache_path(cache_dir, sha256):
    return os.path.join(cache_dir, sha256 + ".json")


def _cache_load(cache_dir, sha256, extractor):
    """Return (claims, unresolved) for a cached document, or None on a miss."""
    path = _cache_path(cache_dir, sha256)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            entry = json.load(handle)
        if entry.get("extractor") != extractor:
            return None
        return entry["claims"], entry["unresolved"]
    except (OSError, ValueError, KeyError, TypeError):
        return None  # unreadable entry: fall back to re-extraction


def _cache_store(cache_dir, sha256, extractor, claims, unresolved):
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(_cache_path(cache_dir, sha256), "w", encoding="utf-8") as h:
            json.dump({"extractor": extractor, "claims": claims,
                       "unresolved": unresolved}, h, ensure_ascii=False)
            h.write("\n")
    except OSError:
        pass  # a missing cache entry only costs a re-extraction


def _cache_prune(cache_dir, used):
    """Drop cache entries for documents no longer in the corpus."""
    if not os.path.isdir(cache_dir):
        return
    keep = {sha + ".json" for sha in used}
    for entry in os.listdir(cache_dir):
        if entry.endswith(".json") and entry not in keep:
            try:
                os.remove(os.path.join(cache_dir, entry))
            except OSError:
                pass


def load_store(directory):
    path = os.path.join(directory, "knowledge.json")
    if not os.path.isfile(path):
        raise KnowledgeError("knowledge store not found: %s" % directory)
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _lookup(store, name):
    k = grammar.key(name)
    if store.get("extractor") != "deterministic-noid":
        amb = identity.ambiguous_alias_keys(store["claims"])
        aliased = {grammar.key(a) for e in store["entities"]
                   for a in e["aliases"]}
        if k in amb and k not in aliased:
            display = next(c["object"] for c in store["claims"]
                           if c["predicate"] == "alias"
                           and grammar.key(c["object"]) == k)
            return None, display, sorted(amb[k].values())
    for entity in store["entities"]:
        if grammar.key(entity["name"]) == k:
            return entity, None, None
    for entity in store["entities"]:
        if k in [grammar.key(a) for a in entity["aliases"]]:
            return entity, None, None
    raise KnowledgeError("unknown entity: %s" % name)


def _visible(claim, as_of):
    return (as_of is None or (claim["published"] <= as_of
                              and claim["effective_from"] <= as_of))


def _source_sort(source):
    document, _, line = source.rpartition(":")
    return document, int(line)


def _sources(claims):
    return sorted({"%s:%d" % (c["provenance"][-1]["document"],
                              c["provenance"][-1]["line"]) for c in claims},
                  key=_source_sort)


def facts(store, entity, as_of):
    """Return (facts, conflicts): facts = [(pred, obj, from, sources)]."""
    own = [c for c in store["claims"]
           if c["subject"] == entity["name"] and _visible(c, as_of)
           and c["modality"] == "asserted" and c["polarity"] == "positive"
           and c["predicate"] != "alias"]
    by_pred = {}
    for c in own:
        by_pred.setdefault(c["predicate"], []).append(c)
    found, conflicts = [], []
    for pred in sorted(by_pred):
        group = by_pred[pred]
        if pred == "member_of":
            for obj in sorted({c["object"] for c in group}):
                mine = [c for c in group if c["object"] == obj]
                start = min(c["effective_from"] for c in mine)
                found.append((pred, obj, start, _sources(
                    [c for c in mine if c["effective_from"] == start])))
            continue
        latest = max(c["effective_from"] for c in group)
        top = [c for c in group if c["effective_from"] == latest]
        objects = sorted({c["object"] for c in top})
        if len(objects) == 1:
            found.append((pred, objects[0], latest, _sources(top)))
        else:
            conflicts.append((pred, objects, latest))
    return found, conflicts


def _known_predicates(store):
    known = set(grammar.GRAMMAR_PREDICATES) | set(grammar.LITERAL_PREDICATES)
    known.update(c["predicate"] for c in store["claims"])
    return known


def search(directory, name, as_of=None, via=None, established_only=False):
    if as_of is not None and as_of < 0:
        raise KnowledgeError("--as-of must not be negative")
    store = load_store(directory)
    entity, display, candidates = _lookup(store, name)
    if entity is None:
        return ["AMBIGUOUS %s candidates=%s" % (display, "; ".join(candidates))]
    if via is not None:
        known = _known_predicates(store)
        for predicate in via:
            if predicate not in known:
                raise KnowledgeError("unknown predicate: %s" % predicate)
    lines = ["ENTITY %s aliases=%s as_of=%s" % (
        entity["name"], "; ".join(sorted(entity["aliases"])) or "-",
        "latest" if as_of is None else as_of)]
    if via is not None:
        return lines + _paths(store, entity, as_of, via)
    found, conflicts = facts(store, entity, as_of)
    rows = [((p, o), "FACT %s %s from=%d sources=%s" % (p, o, f, ",".join(s)))
            for p, o, f, s in found]
    rows += [((p, "; ".join(os_)), "CONFLICT %s %s from=%d" % (
        p, "; ".join(os_), f)) for p, os_, f in conflicts]
    lines += [line for _, line in sorted(rows, key=lambda r: r[0])]
    if not established_only:
        notes = []
        for c in store["claims"]:
            if (c["subject"] == entity["name"] and _visible(c, as_of)
                    and c["modality"] != "asserted"):
                p = c["provenance"][-1]
                notes.append((c["predicate"], c["object"],
                              (p["document"], p["line"]),
                              "NOTE %s %s %s source=%s:%d" % (
                                  c["modality"], c["predicate"], c["object"],
                                  p["document"], p["line"])))
        lines += [n[3] for n in sorted(notes, key=lambda n: n[:3])]
    return lines


def _paths(store, entity, as_of, via):
    by_name = {grammar.key(e["name"]): e for e in store["entities"]}
    chains = [([], entity)]
    for index, predicate in enumerate(via):
        nxt = []
        for hops, current in chains:
            found, _ = facts(store, current, as_of)
            for p, o, f, sources in found:
                if p != predicate:
                    continue
                target = by_name.get(grammar.key(o))
                nxt.append((hops + [(p, o, sources[0])], target))
        chains = nxt
        if index < len(via) - 1:
            chains = [(h, t) for h, t in chains if t is not None]
    lines = []
    for hops, _ in chains:
        text = entity["name"]
        for p, o, _s in hops:
            text += " -%s-> %s" % (p, o)
        lines.append("PATH %s sources=%s" % (text, ",".join(h[2] for h in hops)))
    return sorted(lines) or ["PATH none"]
