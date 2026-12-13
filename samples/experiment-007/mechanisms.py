"""007 mechanisms: readers (L0, L1), deterministic contract (D), hybrids (H).

Every mechanism maps (item, delivered documents) to an output
``{status, value, citations, confidence}`` with status one of
``suite.STATUSES`` (L0 can only say known or unknown: answer or abstain).

* **L0** -- the shared IVIK reader prompt (``ivik/llm/prompt.py``),
  unchanged: answer or abstain.
* **L1** -- an epistemic-contract reader: status, answer, cited sentence
  ids, confidence.
* **D** -- a deterministic contract over a claim **ledger**, with a
  deterministic question grammar. Ledgers: ``oracle`` (the evaluator's
  annotations of the delivered documents: an upper bound, not deployable)
  and ``extracted`` (the frozen 005G.2 local-LLM extractor, v4 prompt, run
  on each delivered document).
* **H-light** -- L1 whose answer is kept only if it cites at least one
  delivered sentence, every cited sentence is visible at the question's
  year, and a cited sentence contains the answer; otherwise it abstains.
* **H-full** -- H-light, and the answer must also equal D's answer over
  the extracted ledger; otherwise it takes D's non-answer status (or
  ``uncertain`` when D answers something else). H never answers a value
  L1 did not give.

The D contract has switchable capabilities (ablations): ``visibility``
(ignore documents dated after the year), ``modality`` (only asserted
statements establish; denied refutes; hedged/quoted/disputed leave it
uncertain), ``supersession`` (the latest effective statement wins),
``conflict`` (equal-date rival values make it uncertain), ``premise``
(check a presupposed value before answering about it).
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from ivik.acquisition import schema as xschema  # noqa: E402
from ivik.acquisition.clients import cached_call  # noqa: E402
from ivik.knowledge import grammar  # noqa: E402
from ivik.llm.prompt import SYSTEM_PROMPT, user_message  # noqa: E402
from ivik.narrative.benchmark import FORMS, NOUN, PREMISE  # noqa: E402
from ivik.pathfinder.rank import bm25_scores  # noqa: E402

import suite  # noqa: E402
from suite import (FALSE_PREMISE, INFERRED, KNOWN, UNCERTAIN,  # noqa: E402
                   UNKNOWN)

CAPABILITIES = ("visibility", "modality", "supersession", "conflict",
                "premise")
FULL = {c: True for c in CAPABILITIES}
WEAK = ("hedged", "quoted", "disputed")
L0_MAX_TOKENS = 96
L1_MAX_TOKENS = 600
EXTRACT_MAX_TOKENS = 4096
RETRIEVE_K = 5


# -- names ---------------------------------------------------------------------
def key(name):
    if name is None:
        return None
    text = " ".join(grammar.nfc(name).split())
    if text[:4].lower() == "the ":
        text = text[4:]
    if text.lower().endswith(" system"):
        text = text[:-7]
    return grammar.key(text)


# -- question grammar (deterministic) -------------------------------------------
_FRAME = re.compile(
    r"^(?:Going by the records up to year|Based on what had been recorded by "
    r"year|According to the records available in year) (-?\d+), (.*)$")
_FRAME_S = re.compile(r"^Using only records written by year (-?\d+): (.*)\?$")


def _pattern(form, slots):
    out, pos = "", 0
    for m in re.finditer(r"\{(\w)\}", form):
        out += re.escape(form[pos:m.start()])
        out += "(?P<%s>.+?)" % m.group(1)
        pos = m.end()
    return re.compile("^" + out + re.escape(form[pos:]) + "$")


_FORMS = [(p, _pattern(f, "d")) for p in sorted(FORMS) for f in FORMS[p]]
_NOUNS = [(p, _pattern(f, "d")) for p, f in sorted(NOUN.items())]
_PREMISES = [(p, k, _pattern(f, "xv")) for p in sorted(PREMISE)
             for k, f in enumerate(PREMISE[p])]


def _desc(text):
    """'the faction controlling Habaem' -> ('Habaem', ['controlled_by'])."""
    for predicate, pat in _NOUNS:
        m = pat.match(text)
        if m:
            subject, preds = _desc(m.group("d"))
            return subject, preds + [predicate]
    return text, []


def parse_question(question):
    """Query dict, or None if the grammar does not cover the question."""
    m = _FRAME.match(question) or _FRAME_S.match(question)
    if not m:
        return None
    core = m.group(2)
    if _FRAME_S.match(question):
        core += "?"
    core = core[0].upper() + core[1:]
    for p, k, pat in _PREMISES:
        mm = pat.match(core)
        if mm:
            return {"kind": "premise", "subject": mm.group("x"),
                    "predicate": p, "presumed": mm.group("v"),
                    "downstream": suite.PREMISE_TARGET[(p, k)]}
    parses = []
    for predicate, pat in _FORMS:
        mm = pat.match(core)
        if mm:
            subject, preds = _desc(mm.group("d"))
            parses.append({"kind": "chain", "subject": subject,
                           "preds": preds + [predicate]})
    if not parses:
        return None
    parses.sort(key=lambda q: (-len(q["preds"]), len(q["subject"])))
    return parses[0]


# -- ledgers -------------------------------------------------------------------
class Assertion:
    __slots__ = ("subject", "predicate", "object", "okey", "modality",
                 "polarity", "time", "published", "spans")

    def __init__(self, subject, predicate, obj, modality, polarity, time,
                 published, spans):
        self.subject, self.predicate = key(subject), predicate
        self.object, self.okey = obj, key(obj)
        self.modality, self.polarity = modality, polarity
        self.time, self.published = time, published
        self.spans = [tuple(s) for s in spans]


# extractor predicate -> (subject type, object type) used to type names
_TYPES = {"controlled_by": ("settlement", "faction"),
          "led_by": ("faction", "person"), "located_in": ("institution",
                                                          "settlement"),
          "sponsored_by": ("expedition", "institution"),
          "discovered": ("expedition", "planet"),
          "located_on": ("settlement", "planet"),
          "in_system": ("planet", "system"), "lives_in": ("person", "settlement"),
          "born_in": ("person", "settlement")}


class Ledger:
    def __init__(self, assertions, aliases=()):
        self.canon = {}
        for a, b in aliases:              # alias name -> canonical key
            self.canon.setdefault(key(b), key(a))
        self.by_sp = {}
        for a in assertions:
            a.subject = self.canon.get(a.subject, a.subject)
            a.okey = self.canon.get(a.okey, a.okey)
            self.by_sp.setdefault((a.subject, a.predicate), []).append(a)
        self.size = len(assertions)
        # names typed by the predicates they occur with
        self.types = {}
        for a in assertions:
            st, ot = _TYPES.get(a.predicate, (None, None))
            if st:
                self.types.setdefault(a.subject, set()).add(st)
            if ot:
                self.types.setdefault(a.okey, set()).add(ot)
        # v4 splits membership by object type; the 005G.2 ontology has one
        # member_of. Split it here by the object's inferred type.
        split = {}
        for (s, p), items in self.by_sp.items():
            if p != "member_of":
                continue
            for a in items:
                t = self.types.get(a.okey, set())
                if "institution" in t:
                    split.setdefault((s, "member_of_institution"), []).append(a)
                elif "expedition" in t:
                    split.setdefault((s, "expedition_member"), []).append(a)
                else:
                    split.setdefault((s, "member_of"), []).append(a)
        for (s, p) in [k for k in self.by_sp if k[1] == "member_of"]:
            del self.by_sp[(s, p)]
        self.by_sp.update(split)

    def k(self, name):
        kk = key(name)
        return self.canon.get(kk, kk)


def oracle_ledger(world, view, doc_names):
    """Annotation ledger restricted to ``doc_names`` (complete groups only)."""
    names = set(doc_names)
    groups = {}
    for e in view.evidence:
        groups.setdefault((e["claim_id"], e["support_group"]), []).append(e)
    out, aliases = [], []
    for ent in world.entities.values():
        aliases += [(ent["name"], a) for a in ent["aliases"]]
    for (cid, _), items in sorted(groups.items()):
        if not all(i["document"] in names for i in items):
            continue
        c = view.claims[cid]
        mods = [i["modality"] for i in items]
        if any(m == "denied" for m in mods) or any(
                i["polarity"] == "negative" for i in items):
            modality, polarity = "denied", "negative"
        else:
            weak = [m for m in mods if m in WEAK]
            modality, polarity = (weak[0] if weak else "asserted"), "positive"
        out.append(Assertion(
            world.name(c["subject"]), c["predicate"], world.name(c["object"]),
            modality, polarity,
            max((i["effective_from"] or 0) for i in items),
            max(view.years[i["document"]] for i in items),
            [suite._span(i) for i in items]))
    return Ledger(out, aliases)


class Extractor:
    """The frozen 005G.2 local extractor (prompt v4), cached per document."""

    def __init__(self, client, cache):
        self.client, self.cache = client, cache
        self.stats = {"calls": 0, "live": 0, "malformed": 0,
                      "unprovenanced": 0, "ungrounded": 0, "invalid": 0,
                      "input_tokens": 0, "output_tokens": 0}
        self.memo = {}

    def claims(self, doc):
        text = doc.text()
        if text in self.memo:
            return self.memo[text]
        request = self.client.request(xschema.INSTRUCTION,
                                      xschema.user_content(doc),
                                      xschema.CLAIMS_SCHEMA,
                                      EXTRACT_MAX_TOKENS)
        reply, cached = cached_call(self.cache, "extract", self.client, request)
        if reply.get("outcome") not in ("ok", "refusal"):
            raise RuntimeError("extraction failed (%s) for %s"
                               % (reply.get("outcome"), doc.name))
        parsed = xschema.parse_reply(reply.get("text"), doc)
        st = self.stats
        st["calls"] += 1
        st["live"] += 0 if cached else 1
        st["malformed"] += int(parsed.malformed)
        for f in ("unprovenanced", "ungrounded", "invalid"):
            st[f] += getattr(parsed, f)
        st["input_tokens"] += reply.get("input_tokens") or 0
        st["output_tokens"] += reply.get("output_tokens") or 0
        self.memo[text] = parsed.claims
        return parsed.claims


def extracted_ledger(extractor, docs):
    out, aliases = [], []
    for doc in docs:
        for c in extractor.claims(doc):
            p = c["provenance"][0]
            span = (p["document"], p["line"], p["start"], p["end"])
            if c["predicate"] == "alias":
                aliases.append((c["subject"], c["object"]))
                continue
            out.append(Assertion(c["subject"], c["predicate"], c["object"],
                                 c["modality"], c["polarity"],
                                 c["effective_from"], c["published"], [span]))
    return Ledger(out, aliases)


# -- deterministic contract -------------------------------------------------------
class DRes:
    def __init__(self, status, value=None, spans=(), reason=""):
        self.status, self.value, self.reason = status, value, reason
        self.spans = list(spans)


def d_resolve(ledger, subject, predicate, t, caps):
    cands = list(ledger.by_sp.get((ledger.k(subject), predicate), ()))
    if caps["visibility"]:
        cands = [a for a in cands if a.published <= t]
    if not cands:
        return DRes(UNKNOWN, reason="no-evidence")
    if caps["modality"]:
        denied = {a.okey for a in cands if a.polarity == "negative"}
        est = [a for a in cands if a.modality == "asserted"
               and a.polarity == "positive" and a.okey not in denied]
    else:
        est = [a for a in cands if a.polarity == "positive"]
    if caps["supersession"]:
        est = [a for a in est if a.time <= t]
    if not est:
        if any(a.modality in WEAK for a in cands):
            return DRes(UNCERTAIN, reason="weak")
        return DRes(UNKNOWN, reason="unestablished")
    if caps["supersession"]:
        top = max(a.time for a in est)
        winners = [a for a in est if a.time == top]
    else:
        winners = est
    values = sorted({a.okey for a in winners})
    if len(values) > 1:
        if caps["conflict"]:
            return DRes(UNCERTAIN, spans=[s for a in winners for s in a.spans],
                        reason="conflict")
        # without conflict detection: the value of the latest-published,
        # then first-listed, statement
        winners.sort(key=lambda a: (-a.published, a.spans))
        values = [winners[0].okey]
    chosen = [a for a in winners if a.okey == values[0]]
    return DRes(KNOWN, chosen[0].object, [s for a in chosen for s in a.spans],
                "established")


def d_answer(ledger, query, t, caps=FULL):
    if query is None:
        return DRes(UNKNOWN, reason="unparsed")
    if query["kind"] == "chain":
        entity, spans = query["subject"], []
        for n, p in enumerate(query["preds"]):
            r = d_resolve(ledger, entity, p, t, caps)
            if r.status != KNOWN:
                return DRes(r.status, None, spans + r.spans,
                            "hop%d-%s" % (n + 1, r.reason))
            spans += r.spans
            entity = r.value
        return DRes(INFERRED if len(query["preds"]) > 1 else KNOWN, entity,
                    spans, "chain")
    pre = d_resolve(ledger, query["subject"], query["predicate"], t, caps)
    if caps["premise"]:
        if pre.status == KNOWN and ledger.k(pre.value) != ledger.k(query["presumed"]):
            return DRes(FALSE_PREMISE, None, pre.spans, "premise-contradicted")
        if pre.status != KNOWN:
            return DRes(pre.status, None, pre.spans, "premise-" + pre.reason)
    r = d_resolve(ledger, query["presumed"], query["downstream"], t, caps)
    return DRes(r.status, r.value, pre.spans + r.spans, "premise-true")


# -- readers ---------------------------------------------------------------------
L1_SYSTEM = (
    "You answer one question about a fictional setting using only the "
    "documents supplied with it, as things stood in the stated year. Each "
    "sentence of each document carries an id such as [D2.S7]. Decide what "
    "the documents justify, under these rules:\n"
    "- A document dated after the stated year does not count: it had not "
    "been written yet.\n"
    "- Only a plain assertion establishes something. A statement presented "
    "as possible or unconfirmed, attributed to someone in a quotation, or "
    "said to be disputed does not; a statement that something is not true "
    "refutes it.\n"
    "- When statements about the same thing describe different times, the "
    "latest state on or before the stated year holds; a state that the "
    "text says ended no longer holds.\n"
    "Status:\n"
    "- known: an established statement gives the answer directly.\n"
    "- inferred: the answer follows only by chaining two or more "
    "established statements.\n"
    "- uncertain: the documents point to an answer but it is not "
    "established: the support is only unconfirmed, quoted or disputed, or "
    "statements equally current give different answers.\n"
    "- unknown: the documents that count do not address it, or a needed "
    "link is missing.\n"
    "- false_premise: the question takes for granted something the "
    "documents that count contradict.\n"
    "Reply with exactly one JSON object: first a short check of the "
    "relevant sentences (at most 60 words), then status, then answer (the "
    "name or term asked for, only when the status is known or inferred, "
    "otherwise null), then citations (the ids of the sentences that "
    "establish the answer, or that show why it is not established), then "
    "confidence (from 0 to 1, how likely your status and answer are "
    "correct).")

L1_SCHEMA = {
    "type": "object",
    "properties": {
        "check": {"type": "string"},
        "status": {"type": "string", "enum": list(suite.STATUSES)},
        "answer": {"type": ["string", "null"]},
        "citations": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number"},
    },
    "required": ["check", "status", "answer", "citations", "confidence"],
    "additionalProperties": False,
}
L0_SCHEMA = {
    "type": "object",
    "properties": {"status": {"type": "string", "enum": ["answer", "abstain"]},
                   "value": {"type": ["string", "null"]}},
    "required": ["status", "value"], "additionalProperties": False,
}


def l1_user(item, text):
    return "Documents:\n%s\nStated year: %d\nQuestion: %s" % (
        text, item["as_of"], item["question"])


def read_l0(client, cache, item, text):
    req = client.request(SYSTEM_PROMPT,
                         user_message(item["question"], item["as_of"], text),
                         L0_SCHEMA, L0_MAX_TOKENS)
    reply, cached = cached_call(cache, "read-l0", client, req)
    out = {"status": UNKNOWN, "value": None, "citations": [],
           "confidence": None, "parse_ok": False, "cached": cached,
           "tokens": [reply.get("input_tokens"), reply.get("output_tokens")]}
    try:
        data = json.loads(reply.get("text") or "")
        if data.get("status") == "answer" and isinstance(data.get("value"), str) \
                and data["value"].strip():
            out.update(status=KNOWN, value=data["value"].strip())
        out["parse_ok"] = True
    except (ValueError, AttributeError):
        pass
    return out


def read_l1(client, cache, item, text):
    req = client.request(L1_SYSTEM, l1_user(item, text), L1_SCHEMA,
                         L1_MAX_TOKENS)
    reply, cached = cached_call(cache, "read-l1", client, req)
    out = {"status": UNKNOWN, "value": None, "citations": [],
           "confidence": None, "parse_ok": False, "cached": cached,
           "tokens": [reply.get("input_tokens"), reply.get("output_tokens")]}
    try:
        data = json.loads(reply.get("text") or "")
        status = data.get("status")
        if status in suite.STATUSES:
            value = data.get("answer")
            value = value.strip() if isinstance(value, str) and value.strip() \
                else None
            if status in (KNOWN, INFERRED) and value is None:
                status = UNKNOWN
            if status not in (KNOWN, INFERRED):
                value = None
            conf = data.get("confidence")
            conf = min(1.0, max(0.0, float(conf))) \
                if isinstance(conf, (int, float)) else None
            out.update(status=status, value=value, confidence=conf,
                       citations=[c.strip("[] ") for c in data.get("citations")
                                  or [] if isinstance(c, str)],
                       parse_ok=True)
    except (ValueError, AttributeError, TypeError):
        pass
    return out


# -- hybrids ---------------------------------------------------------------------
def h_light(l1, item, index, years):
    """Keep L1's answer only if its citations are delivered, visible and
    contain the answer. ``index``: sid -> (doc, line, start, end, text)."""
    if l1["status"] not in (KNOWN, INFERRED):
        return dict(l1, gate="pass-through")
    cited = [index[c] for c in l1["citations"] if c in index]
    if not cited:
        return dict(l1, status=UNKNOWN, value=None, gate="no-valid-citation")
    if any(years[c[0]] > item["as_of"] for c in cited):
        return dict(l1, status=UNKNOWN, value=None, gate="cites-invisible")
    ak = key(l1["value"])
    if not any(ak and ak in key(c[4]) for c in cited):
        return dict(l1, status=UNKNOWN, value=None, gate="answer-not-cited")
    return dict(l1, gate="accepted")


def h_full(light, d, ledger):
    """H-light gated by the deterministic contract's answer."""
    if light["status"] not in (KNOWN, INFERRED):
        return dict(light)
    if d.status in (KNOWN, INFERRED) and ledger.k(d.value) == ledger.k(light["value"]):
        return dict(light, gate="agrees")
    status = d.status if d.status not in (KNOWN, INFERRED) else UNCERTAIN
    return dict(light, status=status, value=None, gate="contract-" + d.reason)


# -- retrieval -------------------------------------------------------------------
def retrieve(view, item, k=RETRIEVE_K):
    names = sorted(view.docs)
    texts = [view.docs[n].text() for n in names]
    scores = bm25_scores(item["question"], texts, texts)
    order = sorted(range(len(names)), key=lambda i: (-scores[i], names[i]))
    return [names[i] for i in order[:k]]


# -- LLM question parsing (D-ext-qp) ------------------------------------------
QP_PREDICATES = {
    "lives_in": "settlement where a person lives",
    "born_in": "settlement where a person was born",
    "occupation": "a person's trade or work",
    "holds_office": "an office or title a person holds",
    "member_of": "the faction a person belongs to",
    "member_of_institution": "the institution a person is a member of",
    "led_by": "the person who leads a faction",
    "controlled_by": "the faction that controls a settlement or planet",
    "located_on": "the planet a settlement is on",
    "located_in": "the settlement an institution is in",
    "in_system": "the star system a planet belongs to",
    "climate": "a planet's climate",
    "settlement_kind": "what kind of settlement it is",
    "star": "the kind of star of a star system",
    "sponsored_by": "the institution that sponsored an expedition",
    "discovered": "the planet an expedition discovered",
}
QP_SYSTEM = (
    "You turn one question about a fictional setting into a structured "
    "query. Do not answer it. Relations (subject -> object):\n" + "\n".join(
        "- %s: %s" % kv for kv in QP_PREDICATES.items()) + "\n"
    "A question asks for the object at the end of a chain of relations "
    "that starts from a named entity: give that entity's full name as "
    "written (without a leading 'the') as subject and the relations in "
    "order as relations. Example: 'Who leads the faction controlling "
    "Brimmor?' -> subject Brimmor, relations [controlled_by, led_by]. If "
    "the question takes a relation for granted ('..., where X lives', "
    "'since X belongs to V', 'V, the leader of X'), give it as premise: "
    "subject X, relation, and the value V it assumes; the chain then "
    "starts from V. Otherwise premise is null.")
QP_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "relations": {"type": "array", "items": {
            "type": "string", "enum": list(QP_PREDICATES)}},
        "premise": {"anyOf": [{"type": "null"}, {
            "type": "object",
            "properties": {"subject": {"type": "string"},
                           "relation": {"type": "string",
                                        "enum": list(QP_PREDICATES)},
                           "value": {"type": "string"}},
            "required": ["subject", "relation", "value"],
            "additionalProperties": False}]},
    },
    "required": ["subject", "relations", "premise"],
    "additionalProperties": False,
}
QP_MAX_TOKENS = 200


def qp_request(client, item):
    return client.request(QP_SYSTEM, "Question: %s" % item["question"],
                          QP_SCHEMA, QP_MAX_TOKENS)


def parse_question_llm(client, cache, item):
    """Query dict from the LLM's parse, or None."""
    reply, _ = cached_call(cache, "parse", client, qp_request(client, item))
    try:
        data = json.loads(reply.get("text") or "")
        rels = [r for r in data["relations"] if r in QP_PREDICATES]
        if not rels or not isinstance(data["subject"], str):
            return None
        pre = data.get("premise")
        if pre:
            if len(rels) == 2 and rels[0] == pre.get("relation"):
                rels = rels[1:]          # premise relation repeated
            if len(rels) != 1:
                return None
            return {"kind": "premise", "subject": pre["subject"],
                    "predicate": pre["relation"], "presumed": pre["value"],
                    "downstream": rels[0]}
        return {"kind": "chain", "subject": data["subject"], "preds": rels}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
