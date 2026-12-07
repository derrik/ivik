"""Schema-guided extraction prompt (v2) and reply validation.

The 005G.1 LLM instruction named no predicate vocabulary, so an LLM could
only invent predicate names the evaluator never matches. Version 2 gives the
store's ontology: predicate names, argument types and modality labels. It
contains no benchmark wording: every definition is abstract and the single
example uses invented names that no generator family produces.

A reply is ``{"claims": [{sentence, subject, predicate, object, modality,
year}]}``. Validation (constraint S6 of 005G.1, unchanged) drops a claim
whose ``sentence`` is not a sentence of the document (unprovenanced); a
reply that is not JSON of that shape counts the document malformed.
"""

import hashlib
import json

from ivik.knowledge import grammar
from ivik.knowledge.corpus import sentence_spans
from ivik.knowledge.grammar import LITERAL_PREDICATES
from ivik.knowledge.store import MODALITIES

PROMPT_VERSION = "005g2-extract-v4"

#: predicate -> (subject type, object type, definition). Object type
#: ``literal`` means a plain term, not a name.
PREDICATES = {
    "lives_in": ("person", "settlement", "where the person lives or resides"),
    "born_in": ("person", "settlement", "where the person was born"),
    "occupation": ("person", "literal", "the person's trade or work, e.g. weaver"),
    "holds_office": ("person", "literal", "an office or title the person holds"),
    "member_of": ("person", "faction, institution or expedition",
                  "a group the person belongs to or travelled with"),
    "led_by": ("faction", "person", "the person who leads the faction"),
    "controlled_by": ("settlement", "faction", "the faction that controls or rules the settlement"),
    "located_on": ("settlement", "planet", "the planet the settlement is on"),
    "located_in": ("institution", "settlement", "the settlement the institution is in"),
    "in_system": ("planet", "star system", "the star system the planet belongs to"),
    "climate": ("planet", "literal", "the planet's climate, e.g. desert"),
    "settlement_kind": ("settlement", "literal", "what kind of settlement it is, e.g. harbour town"),
    "star": ("star system", "literal", "the kind of star of the system, e.g. white dwarf"),
    "trades_with": ("settlement", "settlement", "a settlement it trades with"),
    "diplomatic_relation": ("faction", "faction", "a faction it has diplomatic relations with"),
    "discovered": ("expedition", "planet", "a planet the expedition discovered"),
    "sponsored_by": ("expedition", "institution", "the institution that funded the expedition"),
    "alias": ("any entity", "literal", "another name the same entity is known by"),
}

MODALITY_HELP = {
    "asserted": "the text states it as fact",
    "hedged": "the text presents it as possible, rumoured or reported, not certain",
    "disputed": "the text says it is claimed but disputed",
    "denied": "the text says it is not true",
    "quoted": "it appears only inside a quotation attributed to someone",
}

_EXAMPLE_DOC = ("# Harbour notes\nYear: 3\n\nOlwen Tarsk keeps a small house. "
                "She lives in Brimmor. Brimmor answers to the Copper League. "
                "Some say Olwen Tarsk was born in Ketterly, though this is "
                "disputed. Many call Brimmor the Salt Gate.")
_EXAMPLE_REPLY = {"claims": [
    {"sentence": "She lives in Brimmor.", "subject": "Olwen Tarsk",
     "predicate": "lives_in", "object": "Brimmor", "modality": "asserted",
     "year": None},
    {"sentence": "Brimmor answers to the Copper League.", "subject": "Brimmor",
     "predicate": "controlled_by", "object": "Copper League",
     "modality": "asserted", "year": None},
    {"sentence": "Some say Olwen Tarsk was born in Ketterly, though this is disputed.",
     "subject": "Olwen Tarsk", "predicate": "born_in", "object": "Ketterly",
     "modality": "disputed", "year": None},
    {"sentence": "Many call Brimmor the Salt Gate.", "subject": "Brimmor",
     "predicate": "alias", "object": "Salt Gate", "modality": "asserted",
     "year": None},
]}


def _instruction():
    lines = [
        "You extract knowledge claims from one document about a fictional "
        "setting. Read the whole document, then list every claim it makes "
        "that fits one of these predicates (subject type -> object type: "
        "meaning):",
    ]
    for name, (subject, obj, meaning) in PREDICATES.items():
        lines.append("- %s (%s -> %s): %s" % (name, subject, obj, meaning))
    lines += [
        "",
        "Rules:",
        "- sentence: copy the one sentence that states the claim, exactly as "
        "written, character for character.",
        "- subject and object: full proper names, spelled exactly as in the "
        "document. Resolve pronouns, titles and descriptions to the named "
        "entity they refer to, using the rest of the document. Drop a "
        "leading 'the'. Give star systems and planets by their bare name "
        "(Kestrel, not the Kestrel system). For literal objects, give the "
        "plain term in lower case unless it is a title.",
        "- Mind the direction: the subject has the subject type listed above "
        "(led_by: the faction is the subject, its leader the object).",
        "- One claim per subject-object pair: a sentence listing three "
        "members gives three claims.",
        "- alias: only when the text says outright that an entity is also "
        "known, called or named by another name. A sentence that merely "
        "mentions a name (a name written, underlined, spelled or noted) "
        "gives no alias.",
        "- Remarks about the document itself (copies, spelling, handwriting, "
        "catalogue notes, underlined names, margins) state no claims; skip "
        "them.",
        "- modality: one of %s. Plain statements, descriptions (including "
        "how people describe something, without doubt) and statements of a "
        "change are asserted. Use hedged only when the sentence itself "
        "signals uncertainty. When the sentence says others contest, reject "
        "or dispute the claim, use disputed. A claim inside quotation marks "
        "attributed to a speaker or writer is quoted, never asserted." % "; ".join(
            "%s (%s)" % (m, MODALITY_HELP[m]) for m in MODALITIES),
        "- Changes: when the text says a relation changed (control passed "
        "from A to B; X gave way to Y), extract only the new relation, "
        "asserted, with the year of the change. Do not mark the old relation "
        "denied.",
        "- year: the year the claim took effect when the sentence states "
        "one (for example 'in year 6'), otherwise null.",
        "- Skip sentences that state none of these predicates.",
        "",
        "Example document:",
        _EXAMPLE_DOC,
        "Example reply:",
        json.dumps(_EXAMPLE_REPLY, ensure_ascii=False),
        "",
        "Reply with one JSON object of that form and nothing else.",
    ]
    return "\n".join(lines)


INSTRUCTION = _instruction()

#: JSON schema for constrained decoding (local) and structured output.
CLAIMS_SCHEMA = {
    "type": "object",
    "properties": {"claims": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "sentence": {"type": "string"},
            "subject": {"type": "string"},
            "predicate": {"type": "string", "enum": list(PREDICATES)},
            "object": {"type": "string"},
            "modality": {"type": "string", "enum": list(MODALITIES)},
            "year": {"type": ["integer", "null"]},
        },
        "required": ["sentence", "subject", "predicate", "object",
                     "modality", "year"],
        "additionalProperties": False}}},
    "required": ["claims"],
    "additionalProperties": False,
}


def document_text(document):
    return "\n".join(document.lines).rstrip("\n")


def user_content(document):
    return "Document:\n%s" % document_text(document)


def prompt_sha256():
    """Identity of the extraction prompt and schema (frozen with the run)."""
    data = json.dumps({"version": PROMPT_VERSION, "instruction": INSTRUCTION,
                       "schema": CLAIMS_SCHEMA}, sort_keys=True)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _name(text):
    text = grammar.nfc(" ".join(text.split()))
    if text[:4] in ("the ", "The "):
        text = text[4:]
    return text


def _canon(text):
    return " ".join(grammar.nfc(text).split())


def find_sentence(sentence, document):
    """Provenance of an exactly quoted sentence (NFC, whitespace-collapsed)."""
    target = _canon(sentence)
    if not target:
        return None
    for number, line in document.body():
        for start, end in sentence_spans(line):
            if _canon(line[start:end]) == target:
                return {"document": document.name, "line": number,
                        "start": start, "end": end, "text": line[start:end]}
    return None


class Parsed:
    """Validated claims of one reply plus rejection counts."""

    def __init__(self):
        self.claims = []
        self.malformed = False
        self.unprovenanced = 0
        self.invalid = 0
        self.ungrounded = 0


def parse_reply(text, document):
    """Validate one reply; return a :class:`Parsed` (never raises).

    Besides S6 provenance, every name and term a claim uses must occur in
    the document text (case-insensitively): a claim naming something the
    document never mentions is dropped as ungrounded.
    """
    out = Parsed()
    haystack = grammar.key(" ".join(" ".join(document.lines).split()))
    try:
        data = json.loads(text) if isinstance(text, str) else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        out.malformed = True
        return out
    for item in data["claims"]:
        if not isinstance(item, dict):
            out.invalid += 1
            continue
        fields = [item.get(f) for f in ("sentence", "subject", "predicate",
                                         "object", "modality")]
        if not all(isinstance(v, str) and v.strip() for v in fields):
            out.invalid += 1
            continue
        if item["predicate"] not in PREDICATES or item["modality"] not in MODALITIES:
            out.invalid += 1
            continue
        provenance = find_sentence(item["sentence"], document)
        if provenance is None:
            out.unprovenanced += 1
            continue
        year = item.get("year")
        effective = document.year
        if type(year) is int and 0 <= year <= document.year:
            effective = year
        subject, obj = _name(item["subject"]), _name(item["object"])
        if not subject or not obj:
            out.invalid += 1
            continue
        if grammar.key(subject) not in haystack \
                or grammar.key(obj) not in haystack:
            out.ungrounded += 1
            continue
        literal = item["predicate"] in LITERAL_PREDICATES
        if literal and item["predicate"] not in ("holds_office", "alias"):
            obj = obj.lower()
        out.claims.append({
            "subject": subject, "predicate": item["predicate"],
            "object": obj, "literal": literal,
            "modality": item["modality"],
            "polarity": "negative" if item["modality"] == "denied" else "positive",
            "effective_from": effective, "published": document.year,
            "provenance": [provenance]})
    return out
