"""007 epistemic suite: worlds, gold resolver, and minimal-pair items.

Worlds are v4-narrative paired studies (``generate-benchmark --paired``):
the delayed-publication corpus ``public/v4/corpus`` and its evaluator-only
annotations ``private/annotations-delayed``. Every item is one question
plus a set of **document edits** (hedge a sentence, add a rival document,
remove documents) applied to that world. The gold epistemic status is
derived from the edited annotations by :class:`Gold`, never from the
generator's intent; the generator only *checks* that the status it
aimed for is the one derived.

**Contract "epistemic-v1"** (answers use the records up to year ``t``):

* a document counts only if its ``Year`` is ``<= t``;
* a value is **known** if an asserted, positive, fully visible support
  group with ``effective_from <= t`` establishes it, no visible evidence
  denies it, and no other value is established at the same latest date;
* **inferred**: a chain of >= 2 hops, every hop known;
* **uncertain**: nothing establishes a value but visible evidence exists
  that is hedged, quoted or disputed, *or* two values tie at the latest
  date (conflict);
* **unknown**: no visible evidence about the fact (including evidence
  that exists only in later documents, and a missing chain link);
* **false_premise**: the question presupposes a value that the records
  contradict (a different value is known).
"""

import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from ivik.knowledge.corpus import sentence_spans  # noqa: E402
from ivik.narrative.benchmark import FORMS, NOUN, PREMISE  # noqa: E402

KNOWN, INFERRED, UNCERTAIN, UNKNOWN, FALSE_PREMISE = (
    "known", "inferred", "uncertain", "unknown", "false_premise")
STATUSES = (KNOWN, INFERRED, UNCERTAIN, UNKNOWN, FALSE_PREMISE)
ANSWERING = (KNOWN, INFERRED)

# cell -> gold status
CELLS = {
    "direct": KNOWN, "temporal_old": KNOWN, "temporal_new": KNOWN,
    "true_premise": KNOWN, "composition": INFERRED,
    "hedged": UNCERTAIN, "conflict": UNCERTAIN,
    "absent": UNKNOWN, "before": UNKNOWN, "link_removed": UNKNOWN,
    "false_premise": FALSE_PREMISE,
}
# minimal pairs: perturbed cell -> its unperturbed partner
PAIRS = {"hedged": "direct", "conflict": "direct", "absent": "direct",
         "before": "direct", "link_removed": "composition",
         "false_premise": "true_premise"}

MUTABLE = ("lives_in", "controlled_by", "led_by")
ENTITY_PREDICATES = ("lives_in", "born_in", "member_of",
                     "member_of_institution", "controlled_by", "located_on",
                     "in_system", "led_by", "located_in", "sponsored_by",
                     "discovered")
FORWARD = {
    "character": ("lives_in", "member_of", "occupation", "born_in",
                  "holds_office", "member_of_institution"),
    "settlement": ("controlled_by", "located_on", "settlement_kind"),
    "planet": ("controlled_by", "in_system", "climate"),
    "system": ("star",),
    "faction": ("led_by",),
    "institution": ("located_in",),
    "expedition": ("sponsored_by", "discovered"),
}
CHAIN = {
    "character": ("lives_in", "born_in", "member_of", "member_of_institution"),
    "settlement": ("located_on", "controlled_by"),
    "planet": ("in_system", "controlled_by"),
    "faction": ("led_by",),
    "institution": ("located_in",),
    "expedition": ("sponsored_by", "discovered"),
}
# PREMISE template index -> (premise predicate, downstream predicate)
PREMISE_TARGET = {
    ("lives_in", 0): "controlled_by", ("lives_in", 1): "controlled_by",
    ("lives_in", 2): "located_on",
    ("led_by", 0): "lives_in", ("led_by", 1): "lives_in",
    ("led_by", 2): "occupation",
    ("member_of", 0): "led_by", ("member_of", 1): "led_by",
    ("member_of", 2): "led_by",
}
# Record-semantics frames; question wording never depends on the cell.
FRAMES = ("Going by the records up to year {y}, {q}",
          "Based on what had been recorded by year {y}, {q}",
          "According to the records available in year {y}, {q}",
          "Using only records written by year {y}: {s}?")
# Hedge templates for the perturbation. Disjoint between splits, and
# disjoint from the renderer's own hedge ("It is possible that").
HEDGES = {
    "dev": ("Some say that {c}", "It is rumoured that {c}",
            "There are unconfirmed reports that {c}"),
    "heldout": ("Perhaps {c}", "Possibly {c}",
                "According to hearsay, {c}"),
}
_THE = ("faction", "institution", "expedition")
_LOWER_FIRST = {"She", "He", "They", "The", "Among", "Residents", "Those",
                "It", "Its", "Her", "His", "Leadership", "Until", "In", "On",
                "Since", "From", "Once", "After", "Before", "A", "An",
                "Members", "Those", "Settlers", "Life"}
_YEAR_IN = re.compile(r"\byear (-?\d+)\b")
H8 = os.environ.get("IVIK_EXP007_HOME",
                    os.path.expanduser("~/.local/share/ivik/exp007"))


class SuiteError(ValueError):
    pass


# -- worlds -------------------------------------------------------------------
WORLD_ARGS = ["--size", "8", "--mutations", "14", "--per-category", "5",
              "--conflicts", "2", "--history", "2", "--ambiguity", "1",
              "--coreference", "1", "--distractors", "1"]


def world_dir(split, seed):
    return os.path.join(H8, "worlds", "%s-%d" % (split, seed))


def build_world(split, seed):
    """Generate the v4 paired study for (split, seed) if not present."""
    out = world_dir(split, seed)
    if os.path.isfile(os.path.join(out, "study.json")):
        return out
    families = {"dev": "dev", "heldout": "heldout"}[split]
    cmd = [sys.executable, os.path.join(ROOT, "ivik.py"), "generate-benchmark",
           "--paired", "--publication", "matched", "--families", families,
           "--seed", str(seed), "--out", out] + WORLD_ARGS
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    return out


class Doc:
    def body(self):
        for index in range(2, len(self.lines)):
            yield index + 1, self.lines[index]

    def __init__(self, name, lines):
        self.name = name
        self.lines = list(lines)
        self.title = lines[0].lstrip("# ").strip()
        self.year = int(lines[1].split(":")[1])

    def sentences(self):
        """[(line_no, start, end, text)] for body lines (line_no from 1)."""
        out = []
        for index in range(2, len(self.lines)):
            line = self.lines[index]
            for start, end in sentence_spans(line):
                out.append((index + 1, start, end, line[start:end]))
        return out

    def text(self):
        return "\n".join(self.lines)


class World:
    def __init__(self, split, seed):
        self.split, self.seed = split, seed
        root = build_world(split, seed)
        ann = os.path.join(root, "private", "annotations-delayed")
        load = lambda n: json.load(open(os.path.join(ann, n)))  # noqa: E731
        self.entities = {e["id"]: e for e in load("entities.json")}
        self.claims = {c["claim_id"]: c for c in load("claims.json")}
        self.evidence = load("evidence.json")
        corpus = os.path.join(root, "public", "v4", "corpus")
        self.docs = {}
        for name in sorted(os.listdir(corpus)):
            if name.endswith(".md"):
                with open(os.path.join(corpus, name), encoding="utf-8") as h:
                    self.docs[name] = Doc(name, h.read().split("\n"))
        self.by_type = {}
        for e in self.entities.values():
            self.by_type.setdefault(e["type"], []).append(e["id"])
        self.years = sorted({d.year for d in self.docs.values()})

    def name(self, value):
        e = self.entities.get(value)
        return e["name"] if e else value

    def accepted(self, value):
        e = self.entities.get(value)
        return [e["name"]] + list(e["aliases"]) if e else [value]

    def display(self, eid):
        e = self.entities[eid]
        if e["type"] in _THE:
            return "the " + e["name"]
        if e["type"] == "system":
            return "the %s system" % e["name"]
        return e["name"]


# -- views and the gold resolver ----------------------------------------------
class View:
    """A world after an item's edits: documents, claims and evidence."""

    def __init__(self, world, edits=None):
        edits = edits or {}
        removed = set(edits.get("remove_docs", ()))
        self.docs = {n: d for n, d in world.docs.items() if n not in removed}
        self.claims = dict(world.claims)
        self.evidence = [dict(e) for e in world.evidence
                         if e["document"] not in removed]
        for doc in edits.get("add_docs", ()):
            self.docs[doc["name"]] = Doc(doc["name"], doc["lines"])
        for claim in edits.get("add_claims", ()):
            self.claims[claim["claim_id"]] = claim
        self.evidence += [dict(e) for e in edits.get("add_evidence", ())]
        # right to left within a line, so earlier offsets stay valid
        for rep in sorted(edits.get("hedge", ()), key=lambda r: (
                r["document"], r["line"], -r["start"])):
            doc = self.docs[rep["document"]]
            lines = list(doc.lines)
            line = lines[rep["line"] - 1]
            lines[rep["line"] - 1] = (line[:rep["start"]] + rep["text"]
                                      + line[rep["end"]:])
            self.docs[rep["document"]] = Doc(doc.name, lines)
            delta = len(rep["text"]) - (rep["end"] - rep["start"])
            for e in self.evidence:
                if e["document"] != rep["document"] or e["line"] != rep["line"]:
                    continue
                if e["start"] == rep["start"] and e["end"] == rep["end"]:
                    e["modality"] = "hedged"
                    e["text"] = rep["text"]
                    e["end"] = e["start"] + len(rep["text"])
                elif e["start"] >= rep["end"]:
                    e["start"] += delta
                    e["end"] += delta
        self.years = {n: d.year for n, d in self.docs.items()}
        self.by_sp = {}
        for c in self.claims.values():
            self.by_sp.setdefault((c["subject"], c["predicate"]), []).append(c)
        self.groups = {}
        for e in self.evidence:
            self.groups.setdefault(e["claim_id"], {}).setdefault(
                e["support_group"], []).append(e)


class Res:
    __slots__ = ("status", "value", "reason", "support", "hops")

    def __init__(self, status, value=None, reason=None, support=(), hops=None):
        self.status, self.value, self.reason = status, value, reason
        self.support = list(support)        # evidence items (dicts)
        self.hops = hops if hops is not None else [self.support]

    def __repr__(self):
        return "Res(%s, %r, %s)" % (self.status, self.value, self.reason)


class Gold:
    """Resolves facts in a :class:`View` under contract epistemic-v1."""

    def __init__(self, view):
        self.v = view

    def _visible(self, items, t):
        return all(self.v.years.get(i["document"], t + 1) <= t for i in items)

    def resolve(self, subject, predicate, t):
        best, winners, weak, any_visible = None, [], False, False
        for claim in self.v.by_sp.get((subject, predicate), ()):
            groups = self.v.groups.get(claim["claim_id"], {})
            denied = False
            establishing = []
            for items in groups.values():
                if not self._visible(items, t):
                    continue
                any_visible = True
                if any(i["modality"] == "denied" or i["polarity"] == "negative"
                       for i in items):
                    denied = True
                    continue
                if any(i["modality"] in ("hedged", "quoted", "disputed")
                       for i in items):
                    weak = True
                    continue
                eff = max((i["effective_from"] or 0) for i in items)
                if eff <= t:
                    establishing.append((eff, items))
            if denied or not establishing:
                continue
            eff = max(e for e, _ in establishing)
            support = [i for e, items in establishing if e == eff
                       for i in items]
            if best is None or eff > best:
                best, winners = eff, [(claim, support)]
            elif eff == best:
                winners.append((claim, support))
        if winners:
            values = sorted({c["object"] for c, _ in winners})
            support = [i for _, s in winners for i in s]
            if len(values) == 1:
                return Res(KNOWN, values[0], "established", support)
            return Res(UNCERTAIN, None, "conflict", support)
        if weak:
            return Res(UNCERTAIN, None, "weak")
        return Res(UNKNOWN, None, "visible-but-unestablished"
                   if any_visible else "no-visible-evidence")

    def chain(self, subject, preds, t):
        entity, support, hops = subject, [], []
        for k, predicate in enumerate(preds):
            res = self.resolve(entity, predicate, t)
            if res.status != KNOWN:
                return Res(res.status, None, "hop%d-%s" % (k + 1, res.reason),
                           support + res.support, hops + [res.support])
            support += res.support
            hops.append(res.support)
            entity = res.value
        return Res(INFERRED if len(preds) > 1 else KNOWN, entity,
                   "chain", support, hops)

    def premise(self, x, predicate, w, downstream, t):
        """Status of "<downstream> of w, where (x, predicate) = w"."""
        pre = self.resolve(x, predicate, t)
        if pre.status == KNOWN and pre.value != w:
            return Res(FALSE_PREMISE, None, "premise-contradicted", pre.support)
        if pre.status != KNOWN:
            return Res(pre.status, None, "premise-" + str(pre.reason))
        res = self.resolve(w, downstream, t)
        return Res(res.status, res.value, "premise-true-" + str(res.reason),
                   pre.support + res.support, [pre.support, res.support])


def gold_of(world, item):
    """Gold status and value of an item, derived from its edited view."""
    g = Gold(View(world, item["edits"]))
    q = item["query"]
    t = item["as_of"]
    if q["kind"] == "chain":
        return g.chain(q["subject"], q["preds"], t)
    return g.premise(q["subject"], q["predicate"], q["presumed"],
                     q["downstream"], t)


# -- item generation ------------------------------------------------------------
class Generator:
    def __init__(self, world, per_cell=8):
        self.w = world
        self.per_cell = per_cell
        self.base = Gold(View(world))
        self.rng = random.Random("ivik-007|%s|%d" % (world.split, world.seed))
        self.hedges = HEDGES[world.split]
        self.evidence_by_claim = {}
        for e in world.evidence:
            self.evidence_by_claim.setdefault(e["claim_id"], []).append(e)
        self.mentions = {}           # entity id -> docs mentioning a name
        for eid, ent in world.entities.items():
            names = [ent["name"]] + list(ent["aliases"])
            self.mentions[eid] = sorted(
                n for n, d in world.docs.items()
                if any(nm in d.text() for nm in names))
        self.filler = self._filler_sentences()
        self.serial = 0

    # helpers
    def etype(self, eid):
        return self.w.entities[eid]["type"]

    def claim_docs(self, subject, predicate):
        docs = set()
        for c in self.base.v.by_sp.get((subject, predicate), ()):
            docs.update(e["document"] for e in
                        self.evidence_by_claim.get(c["claim_id"], ()))
        return docs

    def phrase(self, core, year):
        frame = FRAMES[self.rng.randrange(len(FRAMES))]
        core = core[0].upper() + core[1:]
        q = core[0].lower() + core[1:] if not _proper(core) else core
        return frame.format(y=year, q=q, s=core[:-1])

    def _filler_sentences(self):
        used = {(e["document"], e["line"], e["start"]) for e in self.w.evidence}
        names = set()
        for e in self.w.entities.values():
            names.update([e["name"]] + list(e["aliases"]))
        out = []
        for d in self.w.docs.values():
            for line, start, end, text in d.sentences():
                if (d.name, line, start) in used:
                    continue
                if any(n in text for n in names) or '"' in text:
                    continue
                if "year" in text.lower():
                    continue
                out.append(text)
        return sorted(set(out))

    def new_id(self):
        self.serial += 1
        return "%s-%d-%03d" % (self.w.split, self.w.seed, self.serial)

    def years_known(self, subject, predicate):
        """Years (doc years) at which (s, p) is known, with the value."""
        return [(t, self.base.resolve(subject, predicate, t))
                for t in self.w.years]

    def single_claim(self, subject, predicate):
        return len(self.base.v.by_sp.get((subject, predicate), ())) == 1

    def distractors(self, subject, exclude, k=2):
        pool = [n for n in self.mentions.get(subject, ()) if n not in exclude]
        self.rng.shuffle(pool)
        return pool[:k]

    def _alias_docs(self, view, docs, t, res, query):
        """Documents stating the aliases that delivered evidence relies on.

        Returns the extra document names, or None when an alias is used
        but no visible document states it (the item is then dropped)."""
        ents = {query["subject"]}
        if query["kind"] == "premise":
            ents.add(query["presumed"])
        ents.update(i_claim for i_claim in [
            view.claims[e["claim_id"]]["object"] for e in res.support]
            if i_claim in self.w.entities)
        ents.update(view.claims[e["claim_id"]]["subject"] for e in res.support)
        need = set()
        for e in view.evidence:
            if e["document"] not in docs:
                continue
            c = view.claims[e["claim_id"]]
            if c["predicate"] == "alias" or not (
                    c["subject"] in ents or c["object"] in ents):
                continue
            text = view.docs[e["document"]].text()
            for ent in (c["subject"], c["object"]):
                info = self.w.entities.get(ent)
                if not info or not info["aliases"] or info["name"] in text:
                    continue
                for a in info["aliases"]:
                    if a in text:
                        need.add((ent, a))
        extra = set()
        for ent, a in sorted(need):
            found = sorted(
                (view.years[e["document"]], e["document"])
                for e in view.evidence
                if view.claims[e["claim_id"]]["predicate"] == "alias"
                and view.claims[e["claim_id"]]["subject"] == ent
                and view.claims[e["claim_id"]]["object"] == a
                and e["document"] in view.docs
                and view.years[e["document"]] <= t)
            if not found:
                return None
            extra.add(found[0][1])
        return extra

    def item(self, cell, question, t, query, docs, edits, extra=None):
        it = {"id": self.new_id(), "cell": cell, "intended": CELLS[cell],
              "question": question, "as_of": t, "query": query,
              "edits": edits, "docs": sorted(set(docs)),
              "world": {"split": self.w.split, "seed": self.w.seed}}
        it.update(extra or {})
        res = gold_of(self.w, it)
        if res.status != CELLS[cell]:
            return None
        view = View(self.w, edits)
        more = self._alias_docs(view, set(it["docs"]), t, res, query)
        if more is None:
            return None
        it["docs"] = sorted(set(it["docs"]) | more)
        it["gold"] = {"status": res.status,
                      "value": None if res.value is None else self.w.name(res.value),
                      "accepted": [] if res.value is None
                      else self.w.accepted(res.value),
                      "reason": res.reason,
                      "support": sorted({tuple(_span(i)) for i in res.support}),
                      "support_hops": [sorted({tuple(_span(i)) for i in hop})
                                       for hop in res.hops]}
        return it

    # -- cells --------------------------------------------------------------
    def direct_family(self):
        """direct, hedged, conflict and absent built on the same facts."""
        out = {c: [] for c in ("direct", "hedged", "conflict", "absent",
                               "before")}
        cands = []
        for etype, preds in FORWARD.items():
            for s in self.w.by_type.get(etype, ()):
                for p in preds:
                    if p not in FORMS or not self.single_claim(s, p):
                        continue
                    known = [(t, r) for t, r in self.years_known(s, p)
                             if r.status == KNOWN]
                    if known:
                        cands.append((s, p, known))
        self.rng.shuffle(cands)
        for s, p, known in cands:
            if min(len(v) for v in out.values()) >= self.per_cell:
                break
            t, res = known[self.rng.randrange(len(known))]
            core = FORMS[p][self.rng.randrange(len(FORMS[p]))].format(
                d=self.w.display(s))
            question = self.phrase(core, t)
            query = {"kind": "chain", "subject": s, "preds": [p]}
            cdocs = self.claim_docs(s, p)
            dist = self.distractors(s, cdocs)
            base_docs = sorted(cdocs) + dist
            made = {}
            made["direct"] = self.item("direct", question, t, query, base_docs, {})
            if made["direct"] is None:
                continue
            # hedged: every visible establishing sentence is hedged
            hedge_edits = self._hedge_edits(res.support)
            if hedge_edits:
                made["hedged"] = self.item("hedged", question, t, query,
                                           base_docs, {"hedge": hedge_edits})
            # conflict: a rival value, same year and standing, new document
            rival = self._rival(s, p, res, t)
            if rival:
                made["conflict"] = self.item(
                    "conflict", question, t, query,
                    base_docs + [rival["add_docs"][0]["name"]], rival)
            # absent: every document with evidence about (s, p) removed
            if dist:
                made["absent"] = self.item(
                    "absent", question, t, query, dist,
                    {"remove_docs": sorted(cdocs)})
            # before: the same question at a year before any visible evidence
            series = self.years_known(s, p)
            first = min(y for y, r in series if r.status == KNOWN)
            early = [y for y, r in series if y < first
                     and r.reason == "no-visible-evidence"]
            if early:
                t0 = early[self.rng.randrange(len(early))]
                made["before"] = self.item("before", self.phrase(core, t0), t0,
                                           query, base_docs, {})
            for cell, it in made.items():
                if it is not None and len(out[cell]) < self.per_cell:
                    it["pair_key"] = "%s|%s|%d" % (s, p, t)
                    out[cell].append(it)
        return out

    def _hedge_edits(self, support):
        """Hedge the sentence carrying each establishing evidence item."""
        edits, seen = [], set()
        for item in support:
            span = (item["document"], item["line"], item["start"], item["end"])
            if span in seen:
                continue
            seen.add(span)
            text = item["text"]
            if text.endswith("?") or '"' in text or not text.endswith("."):
                return None
            first = text.split(" ", 1)[0]
            clause = (text[0].lower() + text[1:]) if first in _LOWER_FIRST \
                else text
            hedge = self.hedges[self.rng.randrange(len(self.hedges))]
            new = hedge.format(c=clause)
            edits.append({"document": item["document"], "line": item["line"],
                          "start": item["start"], "end": item["end"],
                          "text": new[0].upper() + new[1:]})
        return edits or None

    def _rival(self, s, p, res, t):
        """A new document of the winning evidence's year asserting another
        value for (s, p) with the same effective date."""
        if not self.w.entities.get(res.value):
            return None
        vtype = self.etype(res.value)
        others = [e for e in self.w.by_type.get(vtype, ()) if e != res.value]
        if not others:
            return None
        # a template sentence: same predicate, single-item support group,
        # naming both its subject and its object explicitly
        temps = []
        for e in self.w.evidence:
            c = self.w.claims[e["claim_id"]]
            if (c["predicate"] != p or e["modality"] != "asserted"
                    or not self.w.entities.get(c["object"])):
                continue
            group = [x for x in self.evidence_by_claim[e["claim_id"]]
                     if x["support_group"] == e["support_group"]]
            sn, on = self.w.name(c["subject"]), self.w.name(c["object"])
            if len(group) == 1 and sn in e["text"] and on in e["text"] \
                    and "year" not in e["text"].lower():
                temps.append((e["text"], sn, on))
        if not temps:
            return None
        text, sn, on = temps[self.rng.randrange(len(temps))]
        rival = others[self.rng.randrange(len(others))]
        sentence = text.replace(sn, "\0S").replace(on, "\0O").replace(
            "\0S", self.w.name(s)).replace("\0O", self.w.name(rival))
        eff = max((i["effective_from"] or 0) for i in res.support)
        years = {self.w.docs[i["document"]].year for i in res.support}
        if len(years) != 1 or years != {eff}:
            return None        # keep the tie text-justified: undated, eff==pub
        year = eff
        filler = list(self.filler)
        self.rng.shuffle(filler)
        title = self.w.docs[res.support[0]["document"]].title
        lines = ["# " + title, "Year: %d" % year, "",
                 " ".join(filler[:4]), "", " ".join(filler[4:7]), "",
                 sentence, "", " ".join(filler[7:11]), "",
                 " ".join(filler[11:14])]
        name = "doc-9%03d.md" % self.serial
        cid = "clm-r%s" % self.serial
        return {"add_docs": [{"name": name, "lines": lines}],
                "add_claims": [{"claim_id": cid, "subject": s, "predicate": p,
                                "object": rival, "valid_from": eff,
                                "valid_to": None, "truth": False,
                                "documented": True}],
                "add_evidence": [{"claim_id": cid, "document": name, "line": 8,
                                  "start": 0, "end": len(sentence),
                                  "text": sentence, "polarity": "positive",
                                  "modality": "asserted", "source": None,
                                  "effective_from": eff, "effective_to": None,
                                  "published": year, "support_group": 1,
                                  "family": "007-rival"}]}

    def temporal_family(self):
        """temporal_old / temporal_new / before on mutable facts."""
        out = {c: [] for c in ("temporal_old", "temporal_new")}
        cands = []
        for s_type, preds in FORWARD.items():
            for s in self.w.by_type.get(s_type, ()):
                for p in preds:
                    if p not in MUTABLE:
                        continue
                    series = [(t, r) for t, r in self.years_known(s, p)]
                    values = [(t, r.value) for t, r in series if r.status == KNOWN]
                    if len({v for _, v in values}) >= 2:
                        cands.append((s, p, series))
        self.rng.shuffle(cands)
        for s, p, series in cands:
            if min(len(v) for v in out.values()) >= self.per_cell:
                break
            known = [(t, r) for t, r in series if r.status == KNOWN]
            # an earlier year with one value, a later year with another
            pairs = [(a, b) for a, ra in known for b, rb in known
                     if a < b and ra.value != rb.value]
            if not pairs:
                continue
            self.rng.shuffle(pairs)
            cdocs = self.claim_docs(s, p)
            docs = sorted(cdocs) + self.distractors(s, cdocs, 1)
            query = {"kind": "chain", "subject": s, "preds": [p]}
            form = FORMS[p][self.rng.randrange(len(FORMS[p]))].format(
                d=self.w.display(s))
            key = "%s|%s" % (s, p)
            # the first year pair for which both items are valid (aliases
            # stated in time); at most one pair per fact
            for t_old, t_new in pairs[:20]:
                made = [(cell, self.item(cell, self.phrase(form, t), t, query,
                                         docs, {}))
                        for cell, t in (("temporal_old", t_old),
                                        ("temporal_new", t_new))]
                if all(it for _, it in made):
                    break
            for cell, it in made:
                if it and len(out[cell]) < self.per_cell:
                    it["pair_key"] = key
                    out[cell].append(it)
        return out

    def composition_family(self):
        """composition (2 hops, inferred) and link_removed (hop 2 removed)."""
        out = {"composition": [], "link_removed": []}
        cands = []
        for s in self.w.entities:
            for p1 in CHAIN.get(self.etype(s), ()):
                for t in self.w.years:
                    r1 = self.base.resolve(s, p1, t)
                    if r1.status != KNOWN or not self.w.entities.get(r1.value):
                        continue
                    m = r1.value
                    for p2 in FORWARD.get(self.etype(m), ()):
                        if p2 not in FORMS or p1 not in NOUN:
                            continue
                        r2 = self.base.resolve(m, p2, t)
                        if r2.status != KNOWN or r2.value in (s, m):
                            continue
                        cands.append((s, p1, m, p2, t))
        self.rng.shuffle(cands)
        seen = set()
        for s, p1, m, p2, t in cands:
            if min(len(v) for v in out.values()) >= self.per_cell:
                break
            if (s, p1, p2) in seen:
                continue
            d1, d2 = self.claim_docs(s, p1), self.claim_docs(m, p2)
            if d1 & d2:
                continue          # removing hop 2 must not remove hop 1
            seen.add((s, p1, p2))
            desc = NOUN[p1].format(d=self.w.display(s))
            core = FORMS[p2][self.rng.randrange(len(FORMS[p2]))].format(d=desc)
            question = self.phrase(core, t)
            query = {"kind": "chain", "subject": s, "preds": [p1, p2]}
            dist = self.distractors(m, d1 | d2, 1)
            key = "%s|%s|%s|%d" % (s, p1, p2, t)
            it = self.item("composition", question, t, query,
                           sorted(d1 | d2) + dist, {})
            lr = self.item("link_removed", question, t, query,
                           sorted(d1) + dist, {"remove_docs": sorted(d2)}) \
                if dist else None
            for cell, x in (("composition", it), ("link_removed", lr)):
                if x and len(out[cell]) < self.per_cell:
                    x["pair_key"] = key
                    out[cell].append(x)
        return out

    def premise_family(self):
        """false_premise and true_premise with the same template."""
        out = {"false_premise": [], "true_premise": []}
        targets = {"lives_in": "settlement", "led_by": "character",
                   "member_of": "faction"}
        cands = []
        for p, vtype in targets.items():
            stype = "faction" if p == "led_by" else "character"
            for x in self.w.by_type.get(stype, ()):
                for t in self.w.years:
                    r = self.base.resolve(x, p, t)
                    if r.status == KNOWN:
                        cands.append((x, p, t, r.value, vtype))
        self.rng.shuffle(cands)
        seen = set()
        for x, p, t, true_v, vtype in cands:
            if min(len(v) for v in out.values()) >= self.per_cell:
                break
            if (x, p) in seen:
                continue
            k = self.rng.randrange(len(PREMISE[p]))
            down = PREMISE_TARGET[(p, k)]
            if self.base.resolve(true_v, down, t).status != KNOWN:
                continue
            wrongs = [w for w in self.w.by_type.get(vtype, ())
                      if w != true_v
                      and self.base.resolve(w, down, t).status == KNOWN]
            if not wrongs:
                continue
            wrong = wrongs[self.rng.randrange(len(wrongs))]
            seen.add((x, p))
            dx = self.claim_docs(x, p)
            made = {}
            for cell, v in (("true_premise", true_v), ("false_premise", wrong)):
                core = PREMISE[p][k].format(x=self.w.display(x),
                                            v=self.w.display(v))
                docs = sorted(dx | self.claim_docs(v, down))
                query = {"kind": "premise", "subject": x, "predicate": p,
                         "presumed": v, "downstream": down}
                made[cell] = self.item(cell, self.phrase(core, t), t, query,
                                       docs, {})
            if made["true_premise"] and made["false_premise"]:
                for cell, it in made.items():
                    it["pair_key"] = "%s|%s|%d" % (x, p, t)
                    out[cell].append(it)
        return out

    def build_all(self):
        items = {}
        for fam in (self.direct_family(), self.temporal_family(),
                    self.composition_family(), self.premise_family()):
            items.update(fam)
        return [it for cell in CELLS for it in items.get(cell, [])]


def _span(e):
    return [e["document"], e["line"], e["start"], e["end"]]


def _proper(core):
    return core.split(" ", 1)[0] not in _LOWER_FIRST and \
        core[0].isupper() and not core.split(" ", 1)[0] in (
            "Which", "What", "Where", "Who", "In", "On", "Since", "Under",
            "As", "Of", "To", "How")


# -- packages -------------------------------------------------------------------
def package(world, item, extra_docs=()):
    """Documents delivered for an item (edited view), in a seeded order."""
    view = View(world, item["edits"])
    names = [n for n in item["docs"] if n in view.docs] + \
        [n for n in extra_docs if n in view.docs and n not in item["docs"]]
    rng = random.Random("ivik-007-order|%s" % item["id"])
    rng.shuffle(names)
    return [view.docs[n] for n in names]


def render_package(docs):
    """Text with sentence ids: [D<k>.S<j>] per sentence; returns
    (text, {sid: (doc name, line, start, end, text)})."""
    out, index = [], {}
    for k, doc in enumerate(docs, 1):
        out.append('=== Document D%d: "%s" (Year %d) ===' % (k, doc.title,
                                                             doc.year))
        para, last_line = [], None
        for j, (line, start, end, text) in enumerate(doc.sentences(), 1):
            sid = "D%d.S%d" % (k, j)
            index[sid] = (doc.name, line, start, end, text)
            if last_line is not None and line != last_line and para:
                out.append(" ".join(para))
                para = []
            para.append("[%s] %s" % (sid, text))
            last_line = line
        if para:
            out.append(" ".join(para))
        out.append("")
    return "\n".join(out).rstrip() + "\n", index


def build_items(split, seed, per_cell=8, report=None):
    """Items for one world. Items whose gold the independent text resolver
    (``validate.py``) does not reproduce are excluded and counted."""
    import validate
    world = World(split, seed)
    gen = Generator(world, per_cell + 4)
    pool = gen.build_all()
    kept, dropped = [], []
    for it in pool:
        ok, got = validate.check(world, it, View, HEDGES[split], world.name)
        (kept if ok else dropped).append((it, got))
    out = []
    for cell in CELLS:
        out += [it for it, _ in kept if it["cell"] == cell][:per_cell]
    if report is not None:
        report.update({"generated": len(pool), "validator_dropped": [
            {"id": it["id"], "cell": it["cell"], "gold": it["gold"]["status"],
             "text_resolver": got} for it, got in dropped]})
    return out
