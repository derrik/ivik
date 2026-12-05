"""Print a document with its evidence spans annotated inline (manual reading aid).
Usage: python3 show.py STUDY_DIR matched|delayed DOC [DOC ...]"""
import json, os, sys, collections
st, kind = sys.argv[1], sys.argv[2]
cond = "B" if kind == "matched" else "B-delayed"
ann = os.path.join(st, "private", "annotations-" + kind)
cl = {c["claim_id"]: c for c in json.load(open(os.path.join(ann, "claims.json")))}
en = {e["id"]: e["name"] for e in json.load(open(os.path.join(ann, "entities.json")))}
ev = collections.defaultdict(list)
for i in json.load(open(os.path.join(ann, "evidence.json"))):
    ev[(i["document"], i["line"])].append(i)
for doc in sys.argv[3:]:
    lines = open(os.path.join(st, "public", cond, "corpus", doc)).read().split("\n")
    print("=" * 20, doc)
    for n, l in enumerate(lines, 1):
        if not l.strip(): continue
        print("%3d| %s" % (n, l))
        for i in ev.get((doc, n), []):
            c = cl[i["claim_id"]]
            print("     -> [%s] %s %s %s truth=%s %s/%s g%s eff=%s..%s :: %r" % (
                c["claim_id"], en.get(c["subject"], c["subject"]), c["predicate"],
                en.get(c["object"], c["object"]), c["truth"], i["modality"], i["polarity"],
                i["support_group"], i["effective_from"], i["effective_to"], i["text"][:70]))
