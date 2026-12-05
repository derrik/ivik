"""005D audit item 5a/5b/5c: do narrative evidence spans express their claims?

Usage: python3 lexical.py OUT_JSON STUDY_DIR [STUDY_DIR ...]

Independent of the renderer: reads only private/annotations-{matched,delayed}
(claims, evidence, entities) and public corpora. Cue lists were written from
the predicate names alone, before reading ivik/narrative/families.py.

5a  each support group: joined span text must mention the subject (name,
    alias, a pronoun, or -- in a multi-item group -- any item naming it),
    the object (name/alias/literal), a predicate cue, and a modality cue
    for non-asserted modalities.
5b  every sentence not covered by an evidence span: does it name a known
    entity together with a relation cue or a second entity?
5c  "year N" / ordinal / "N years after the founding" dates in text vs the
    document Year line and the claim's effective_from.
"""
import collections
import json
import os
import re
import sys

CUES = {
    "lives_in": ["live", "home", "resid", "settled", "moved", "dwell", "household",
                 "relocat", "address", "stays", "staying", "took up", "abode"],
    "controlled_by": ["control", "hold", "held", "rule", "govern", "under",
                      "authority", "command", "administ", "sway", "flag", "banner",
                      "seized", "took", "passed to", "fell to", "answer"],
    "located_on": ["on ", "located", "lies", "sits", "situated", "surface", "built",
                   "found on", "stands"],
    "in_system": ["system", "orbit", "circles", "belongs", "part of", "within", "in "],
    "star": ["star", "sun", "shine", "centre", "center", "heart", "light", "glow"],
    "climate": ["climate", "weather", "temperate", "arid", "frozen", "humid",
                "tropical", "cold", "hot", "season", "air", "wind"],
    "occupation": ["occupation", "work", "living", "profession", "trade", "employ",
                   "job", "career", "serv", "as a", "as an", "is a", "is an",
                   "was a", "was an", "worked"],
    "led_by": ["lead", "led", "head", "chief", "helm", "command", "guid", "direct",
               "charge"],
    "member_of": ["member", "belong", "joined", "ranks", "counted", "among",
                  "sworn", "allegiance", "loyal"],
    "born_in": ["born", "birth", "native", "came into the world", "first breath"],
    "alias": ["known as", "called", "alias", "name", "styled", "nicknamed", "also"],
    "holds_office": ["office", "title", "holds", "held", "serv", "appointed",
                     "named", "as "],
    "member_of_institution": ["member", "belong", "joined", "fellow", "ranks",
                              "counted", "among", "enrolled", "elected"],
    "located_in": ["located", "based", "housed", "seat", "in ", "headquarter",
                   "stands", "sits", "found"],
    "sponsored_by": ["sponsor", "fund", "back", "financ", "patron", "commission",
                     "dispatched", "sent", "support", "paid"],
    "discovered": ["discover", "found", "sighted", "charted", "first", "came upon",
                   "located", "reached"],
    "expedition_member": ["member", "joined", "took part", "sailed", "travel",
                          "served", "among", "crew", "party", "with", "accompan"],
    "trades_with": ["trade", "commerce", "goods", "merchant", "exchange",
                    "cargo", "market", "deal", "ship"],
    "diplomatic_relation": ["treaty", "alliance", "allied", "accord", "envoy",
                            "relation", "peace", "pact", "ambassador", "diplom",
                            "rival", "hostil", "war", "friend"],
    "settlement_kind": ["city", "town", "village", "outpost", "colony", "station",
                        "port", "settlement", "hamlet", "kind", "type", "is a",
                        "is an"],
}
MODALITY_CUES = {
    "hedged": ["reportedly", "rumour", "rumor", "said to", "perhaps", "may ", "might",
               "possibly", "allegedly", "seems", "apparently", "it is thought",
               "believed", "uncertain", "unclear", "suggest", "likely", "probably"],
    "quoted": ["\"", "“", "said", "wrote", "according", "claimed", "told",
               "stated", "writes", "insisted", "declared", "letter"],
    "disputed": ["disput", "contest", "doubt", "question", "others say", "some say",
                 "dispute", "deny", "denied", "not everyone", "disagree", "claim"],
    "denied": ["not", "never", "denied", "deny", "false", "untrue", "no ", "nor",
               "mistaken", "wrong", "incorrect", "error", "correct"],
}
PRONOUNS = re.compile(r"\b(he|she|his|her|it|its|they|their|them|him)\b", re.I)
YEAR_RE = re.compile(r"\b[Yy]ear (-?\d+)\b")
AFTER_RE = re.compile(r"\b(\w+) years? after the founding\b")
ORDINAL_RE = re.compile(r"\b(\w+?)(?:st|nd|rd|th) year\b")
WORDNUM = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
ORDWORD = {w: i + 1 for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
    "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
    "nineteenth twentieth".split())}
SENT = re.compile(r"[^.!?]+[.!?]+[\"”']?|[^.!?]+$")


def load(p):
    with open(p, encoding="utf-8") as h:
        return json.load(h)


def num(word):
    if word.isdigit():
        return int(word)
    return WORDNUM.get(word.lower())


def names_of(entities, value):
    e = entities.get(value)
    if e is None:
        return [str(value)]
    return [e["name"]] + list(e.get("aliases") or [])


def has_any(text, names):
    low = text.lower()
    return any(n and n.lower() in low for n in names)


def main(out, studies):
    stats = collections.Counter()
    flagged = collections.defaultdict(list)
    unannotated = collections.defaultdict(list)
    dates = collections.defaultdict(list)
    cue_counts = collections.Counter()
    seen_ann = set()
    for study in studies:
        tag = os.path.basename(study.rstrip("/"))
        for kind, cond in (("matched", "B"), ("delayed", "B-delayed")):
            ann = os.path.join(study, "private", "annotations-" + kind)
            claims = {c["claim_id"]: c for c in load(os.path.join(ann, "claims.json"))}
            entities = {e["id"]: e for e in load(os.path.join(ann, "entities.json"))}
            evidence = load(os.path.join(ann, "evidence.json"))
            corpus = os.path.join(study, "public", cond, "corpus")
            docs = {n: open(os.path.join(corpus, n), encoding="utf-8").read()
                    for n in sorted(os.listdir(corpus))}
            groups = collections.defaultdict(list)
            for item in evidence:
                groups[(item["claim_id"], item["support_group"])].append(item)
            office_titles = {c["object"] for c in claims.values()
                             if c["predicate"] == "holds_office"}
            # --- 5a ---
            for (cid, gid), items in groups.items():
                claim = claims[cid]
                family = items[0].get("family")
                modality = "+".join(sorted({i["modality"] for i in items}))
                text = " ".join(i["text"] for i in items)
                key = (claim["predicate"], family, modality)
                stats[("groups",) + key] += 1
                problems = []
                subj = names_of(entities, claim["subject"])
                if not has_any(text, subj):
                    if not (PRONOUNS.search(text) or has_any(text, office_titles)):
                        problems.append("subject")
                obj = names_of(entities, claim["object"])
                if claim["predicate"] != "alias" and not has_any(text, obj):
                    problems.append("object")
                if claim["predicate"] == "alias" and not has_any(text, [claim["object"]]):
                    problems.append("object")
                if not has_any(text, CUES.get(claim["predicate"], [])):
                    problems.append("predicate_cue")
                mods = {i["modality"] for i in items} - {"asserted"}
                for m in mods:
                    if not has_any(text, MODALITY_CUES[m]):
                        problems.append("modality_cue:" + m)
                if claim["valid_to"] is not None and claim["predicate"] in ("lives_in",):
                    stats[("past_form_groups",)] += 1
                if problems:
                    stats[("flagged",) + key] += 1
                    flagged["|".join(key)].append({
                        "study": tag, "corpus": kind, "claim": claim, "problems": problems,
                        "text": text, "document": items[0]["document"]})
            # --- 5b and 5c (once per corpus text) ---
            covered = collections.defaultdict(list)
            for item in evidence:
                covered[(item["document"], item["line"])].append((item["start"], item["end"]))
            allnames = []
            for e in entities.values():
                for n in [e["name"]] + list(e.get("aliases") or []):
                    allnames.append((n, e["id"]))
            allnames.sort(key=lambda p: -len(p[0]))
            relcues = sorted({c for p, cs in CUES.items() for c in cs
                              if p in ("lives_in", "controlled_by", "led_by", "member_of",
                                       "born_in", "member_of_institution", "holds_office",
                                       "occupation", "located_on", "located_in",
                                       "discovered", "sponsored_by")
                              and len(c.strip()) > 3})
            corpus_key = (tag, kind, tuple(sorted(docs)))
            for name, text in docs.items():
                lines = text.split("\n")
                year_m = re.match(r"Year:\s*(-?\d+)", lines[1]) if len(lines) > 1 else None
                doc_year = int(year_m.group(1)) if year_m else None
                for ln, line in enumerate(lines, 1):
                    if ln <= 2 or not line.strip():
                        continue
                    spans = covered.get((name, ln), [])
                    for m in SENT.finditer(line):
                        s, e = m.start(), m.end()
                        sent = line[s:e].strip()
                        if not sent:
                            continue
                        lead = s + (len(line[s:e]) - len(line[s:e].lstrip()))
                        inside = any(a <= lead and e - (len(line[s:e]) - len(line[s:e].rstrip())) <= b
                                     for a, b in spans)
                        overlap = any(a < e and b > s for a, b in spans)
                        # 5c dates (all sentences)
                        for dm in YEAR_RE.finditer(sent):
                            y = int(dm.group(1))
                            if doc_year is not None and y > doc_year:
                                dates["future_year_in_text"].append(
                                    {"study": tag, "corpus": kind, "document": name,
                                     "doc_year": doc_year, "text": sent})
                            stats[("dates", "year_n")] += 1
                        for dm in AFTER_RE.finditer(sent):
                            y = num(dm.group(1))
                            stats[("dates", "after_founding")] += 1
                            if y is None:
                                dates["unparsed_after"].append(sent)
                            elif doc_year is not None and y > doc_year:
                                dates["future_year_in_text"].append(
                                    {"study": tag, "corpus": kind, "document": name,
                                     "doc_year": doc_year, "text": sent})
                        for dm in ORDINAL_RE.finditer(sent):
                            w = dm.group(0).split()[0].lower()
                            y = ORDWORD.get(w)
                            stats[("dates", "ordinal")] += 1
                            if y is not None and doc_year is not None and y > doc_year:
                                dates["future_year_in_text"].append(
                                    {"study": tag, "corpus": kind, "document": name,
                                     "doc_year": doc_year, "text": sent})
                        if inside or overlap:
                            continue
                        stats[("unannotated_sentences", kind)] += 1
                        found, rest = [], sent
                        for n, eid in allnames:
                            if n and re.search(r"(?<!\w)%s(?!\w)" % re.escape(n), rest):
                                found.append((n, eid))
                                rest = rest.replace(n, " ")
                        if not found:
                            continue
                        stats[("unannotated_with_entity", kind)] += 1
                        ids = {eid for _, eid in found}
                        cue = [c for c in relcues if c in sent.lower()]
                        if len(ids) >= 2 or cue:
                            # Collapse to a skeleton to group repeated templates.
                            skel = sent
                            for n, _ in found:
                                skel = skel.replace(n, "<E>")
                            unannotated[skel].append({"study": tag, "corpus": kind,
                                                      "document": name, "text": sent,
                                                      "entities": sorted(ids), "cues": cue})
            # 5c: claims' effective_from vs document year of evidence
            for item in evidence:
                y = None
                lines = docs[item["document"]].split("\n")
                m = re.match(r"Year:\s*(-?\d+)", lines[1])
                y = int(m.group(1))
                ef = item.get("effective_from")
                if ef is not None and ef > y:
                    dates["evidence_after_document"].append(
                        {"study": tag, "corpus": kind, "document": item["document"],
                         "doc_year": y, "effective_from": ef, "text": item["text"]})
                stats[("evidence_items", kind)] += 1
    table = collections.defaultdict(lambda: [0, 0])
    for k, v in stats.items():
        if k[0] == "groups":
            table["|".join(k[1:])][0] += v
        if k[0] == "flagged":
            table["|".join(k[1:])][1] += v
    result = {
        "studies": [os.path.basename(s.rstrip("/")) for s in studies],
        "groups_by_predicate_family_modality": {k: {"groups": v[0], "flagged": v[1]}
                                                for k, v in sorted(table.items())},
        "totals": {"groups": sum(v[0] for v in table.values()),
                   "flagged": sum(v[1] for v in table.values())},
        "flag_reasons": dict(collections.Counter(
            p for fl in flagged.values() for f in fl for p in f["problems"])),
        "flagged_examples": {k: v[:6] for k, v in flagged.items()},
        "flagged_unique_texts": {k: sorted({f["text"] for f in v})[:40] for k, v in flagged.items()},
        "unannotated_claimlike": {k: {"count": len(v), "examples": v[:3]}
                                  for k, v in sorted(unannotated.items(), key=lambda p: -len(p[1]))},
        "dates": {k: (v[:20] if isinstance(v, list) else v) for k, v in dates.items()},
        "date_counts": {k: len(v) for k, v in dates.items()},
        "stats": {"|".join(map(str, k)): v for k, v in stats.items()
                  if k[0] not in ("groups", "flagged")},
    }
    with open(out, "w", encoding="utf-8") as h:
        json.dump(result, h, indent=1, sort_keys=True, default=str)
    print("groups", result["totals"], "reasons", result["flag_reasons"])
    print("unannotated claim-like skeletons", len(unannotated),
          "sentences", sum(len(v) for v in unannotated.values()))
    print("dates", result["date_counts"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
