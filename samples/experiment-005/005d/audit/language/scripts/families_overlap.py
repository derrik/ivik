"""005D audit 6b: held-out family separation.

Usage: python3 families_overlap.py OUT_JSON STUDY_DIR [...]   (dev and heldout studies)
Skeletonizes sentences by masking entity names/aliases (<E>), literal claim
objects (<L>), digits (<N>), number and ordinal words (<NUM>). Compares:
  * claim-bearing skeletons (evidence spans, per item) by family label;
  * unannotated sentence skeletons (filler, distractors, framing) by study family;
  * document titles (masked);
  * public question forms (control, A, v4) between dev and heldout studies.
"""
import collections, json, os, re, sys
NUMW = r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty(?:-\w+)?|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth)\b"
SENT = re.compile(r"[^.!?]+[.!?]+[\"”']?|[^.!?]+$")

def masker(entities, claims):
    names = sorted({n for e in entities for n in [e["name"]] + list(e.get("aliases") or [])}, key=len, reverse=True)
    ids = {e["id"] for e in entities}
    lits = sorted({str(c["object"]) for c in claims if c["object"] not in ids and c["predicate"] != "alias"}, key=len, reverse=True)
    def mask(t):
        for n in names:
            t = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(n), "<E>", t)
        for l in lits:
            t = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(l), "<L>", t, flags=re.I)
        t = re.sub(r"\d+", "<N>", t)
        t = re.sub(NUMW, "<NUM>", t, flags=re.I)
        t = re.sub(r"\b(an?) <", "a/an <", t)
        return t.strip()
    return mask

def main(out, studies):
    claim_sk = collections.defaultdict(set)      # family label -> skeletons
    claim_sk_count = collections.defaultdict(collections.Counter)
    other_sk = collections.defaultdict(set)      # study family -> unannotated skeletons
    titles = collections.defaultdict(set)
    qforms = collections.defaultdict(set)
    for st in studies:
        fam = "heldout" if "heldout" in os.path.basename(st) else "dev"
        for kind, cond in (("matched", "B"), ("delayed", "B-delayed")):
            ann = os.path.join(st, "private", "annotations-" + kind)
            ents = json.load(open(os.path.join(ann, "entities.json")))
            cls = json.load(open(os.path.join(ann, "claims.json")))
            ev = json.load(open(os.path.join(ann, "evidence.json")))
            mask = masker(ents, cls)
            cov = collections.defaultdict(list)
            for i in ev:
                s = mask(i["text"])
                claim_sk[i["family"]].add(s)
                claim_sk_count[i["family"]][s] += 1
                cov[(i["document"], i["line"])].append((i["start"], i["end"]))
            cd = os.path.join(st, "public", cond, "corpus")
            for d in sorted(os.listdir(cd)):
                lines = open(os.path.join(cd, d), encoding="utf-8").read().split("\n")
                titles[fam].add(mask(lines[0]))
                for ln, line in enumerate(lines, 1):
                    if ln <= 2: continue
                    for m in SENT.finditer(line):
                        s, e = m.start(), m.end()
                        if not line[s:e].strip() or any(a < e and b > s for a, b in cov.get((d, ln), [])):
                            continue
                        other_sk[fam].add(mask(line[s:e]))
            mask_q = mask
        for cond in ("control", "A", "v4"):
            for q in json.load(open(os.path.join(st, "public", cond, "questions.json"))):
                qforms[(fam, cond)].add(mask_q(q["question"]))
    dev = claim_sk["dev-plain"] | claim_sk["dev-narrative"]
    held = claim_sk["held-archival"] | claim_sk["held-gazette"]
    shared = sorted(dev & held)
    res = {
        "claim_skeletons_per_family": {k: len(v) for k, v in claim_sk.items()},
        "claim_skeletons_shared_dev_heldout": len(shared),
        "claim_skeletons_shared_examples": shared[:60],
        "claim_items_with_shared_skeleton": {f: sum(n for s, n in claim_sk_count[f].items() if s in (held if f.startswith("dev") else dev)) for f in claim_sk_count},
        "claim_items_per_family": {f: sum(c.values()) for f, c in claim_sk_count.items()},
        "unannotated_skeletons": {k: len(v) for k, v in other_sk.items()},
        "unannotated_shared": len(other_sk["dev"] & other_sk["heldout"]),
        "unannotated_dev_only": sorted(other_sk["dev"] - other_sk["heldout"])[:30],
        "unannotated_heldout_only": sorted(other_sk["heldout"] - other_sk["dev"])[:30],
        "titles": {k: len(v) for k, v in titles.items()},
        "titles_shared": len(titles["dev"] & titles["heldout"]),
        "titles_dev_only": sorted(titles["dev"] - titles["heldout"]),
        "titles_heldout_only": sorted(titles["heldout"] - titles["dev"]),
        "question_forms": {"%s/%s" % k: len(v) for k, v in qforms.items()},
        "question_forms_shared": {c: len(qforms[("dev", c)] & qforms[("heldout", c)]) for c in ("control", "A", "v4")},
    }
    json.dump(res, open(out, "w"), indent=1)
    for k, v in res.items():
        print(k, v if not isinstance(v, list) or len(v) < 8 else (len(v), v[:8]))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
