"""005D audit 5b: every unannotated sentence naming a known entity, grouped by skeleton.

Usage: python3 unannotated.py OUT_JSON STUDY_DIR [...]
A sentence is unannotated when no evidence span overlaps it. Entity names
and aliases (longest first) are masked as <E>, numbers as <N>, and the
remaining capitalised words as <W> so templates group together.
"""
import collections, json, os, re, sys
SENT = re.compile(r"[^.!?]+[.!?]+[\"”']?|[^.!?]+$")

def main(out, studies):
    skel = collections.defaultdict(lambda: {"count": 0, "examples": [], "studies": set()})
    nch_ctx = collections.Counter()
    for study in studies:
        tag = os.path.basename(study.rstrip("/"))
        for kind, cond in (("matched", "B"), ("delayed", "B-delayed")):
            ann = os.path.join(study, "private", "annotations-" + kind)
            ev = json.load(open(os.path.join(ann, "evidence.json")))
            ents = json.load(open(os.path.join(ann, "entities.json")))
            names = sorted({(n, e["id"]) for e in ents for n in [e["name"]] + list(e.get("aliases") or [])},
                           key=lambda p: -len(p[0]))
            cov = collections.defaultdict(list)
            for i in ev:
                cov[(i["document"], i["line"])].append((i["start"], i["end"]))
            corpus = os.path.join(study, "public", cond, "corpus")
            for doc in sorted(os.listdir(corpus)):
                lines = open(os.path.join(corpus, doc), encoding="utf-8").read().split("\n")
                for ln, line in enumerate(lines, 1):
                    if ln <= 2:
                        continue
                    for m in SENT.finditer(line):
                        s, e = m.start(), m.end()
                        if not line[s:e].strip():
                            continue
                        if any(a < e and b > s for a, b in cov.get((doc, ln), [])):
                            continue
                        sent = line[s:e].strip()
                        hit, t = [], sent
                        for n, eid in names:
                            if re.search(r"(?<!\w)%s(?!\w)" % re.escape(n), t):
                                hit.append(eid)
                                t = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(n), "<E>", t)
                        if not hit:
                            continue
                        t = re.sub(r"\d+", "<N>", t)
                        t = re.sub(r"(?<![<\w])[A-Z][a-z]+", "<W>", t)
                        rec = skel[t]
                        rec["count"] += 1
                        rec["studies"].add(tag)
                        if len(rec["examples"]) < 3:
                            rec["examples"].append({"study": tag, "corpus": kind, "document": doc, "text": sent, "entities": hit})
                        if any(h.startswith("nch-") for h in hit):
                            nch_ctx[t] += 1
    res = {"skeletons": {k: dict(v, studies=len(v["studies"])) for k, v in sorted(skel.items(), key=lambda p: -p[1]["count"])},
           "similar_name_contexts": dict(nch_ctx)}
    json.dump(res, open(out, "w"), indent=1)
    print("skeletons", len(skel), "sentences", sum(v["count"] for v in skel.values()))
    for k, v in sorted(skel.items(), key=lambda p: -p[1]["count"]):
        print(v["count"], k, "|", v["examples"][0]["text"])
    print("nch contexts", dict(nch_ctx))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
