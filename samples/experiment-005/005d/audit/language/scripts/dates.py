"""005D audit 5c: dates written in evidence spans vs annotated effective dates and document Year.

Usage: python3 dates.py OUT_JSON STUDY_DIR [...]
Parses "year N", "the year N", "the Nth year" (ordinal words) and "N years after
the founding" (number words). A date following "until" must equal
effective_to; any other date must equal effective_from. Also checks
effective_from <= document Year and (for 'until' forms) effective_to <= Year.
"""
import collections, json, os, re, sys
WN = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
OW = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split())}
PAT = re.compile(r"(until\s+)?(?:(?:the\s+)?year\s+(\d+)|the\s+(\w+)\s+year\b|(\w+)\s+years?\s+after\s+the\s+founding|(?:the\s+)?(\w+)\s+year\s+of)", re.I)

def val(m):
    if m.group(2): return int(m.group(2))
    if m.group(3): return OW.get(m.group(3).lower())
    if m.group(4): w = m.group(4).lower(); return int(w) if w.isdigit() else WN.get(w)
    return None

def main(out, studies):
    c = collections.Counter(); bad = collections.defaultdict(list)
    for st in studies:
        tag = os.path.basename(st.rstrip("/"))
        for kind, cond in (("matched", "B"), ("delayed", "B-delayed")):
            ann = os.path.join(st, "private", "annotations-" + kind)
            years = {}
            cd = os.path.join(st, "public", cond, "corpus")
            for d in os.listdir(cd):
                years[d] = int(re.match(r"Year:\s*(-?\d+)", open(os.path.join(cd, d)).read().split("\n")[1]).group(1))
            for i in json.load(open(os.path.join(ann, "evidence.json"))):
                y = years[i["document"]]
                c["items"] += 1
                if (i["effective_from"] or 0) > y:
                    bad["effective_from_after_doc_year"].append((tag, kind, i["document"], y, i["text"]))
                if i["effective_to"] is not None and i["effective_to"] > y:
                    bad["effective_to_after_doc_year"].append((tag, kind, i["document"], y, i["text"]))
                if i["published"] != y:
                    bad["published_field_differs_from_year_line"].append((tag, kind, i["document"], y, i["published"]))
                for m in PAT.finditer(i["text"]):
                    v = val(m)
                    if v is None:
                        continue
                    c["dated_items"] += 1
                    want = i["effective_to"] if m.group(1) else i["effective_from"]
                    c["until" if m.group(1) else "from"] += 1
                    if v != want:
                        bad["text_date_differs"].append((tag, kind, i["document"], i["text"], i["effective_from"], i["effective_to"]))
    res = {"counts": dict(c), "mismatch_counts": {k: len(v) for k, v in bad.items()}, "examples": {k: v[:15] for k, v in bad.items()}}
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res["counts"]), json.dumps(res["mismatch_counts"]))
    for k, v in bad.items():
        for x in v[:6]: print(k, x)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
