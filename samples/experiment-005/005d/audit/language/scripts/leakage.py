"""005D audit 6c: candidate-visible (public/) leakage scan and corpus diffs.

Usage: python3 leakage.py OUT_JSON STUDY_DIR [...]
Scans every file under public/ for: entity ids, claim ids, id-shaped tokens
(sys-/pla-/set-/chr-/fac-/nch-/ins-/exp-/clm-NNN), family labels
(dev-plain, dev-narrative, held-archival, held-gazette and the words
archival/gazette/family), annotation vocabulary (claim_id, support_group,
modality, polarity, effective_from, evidence, annotation, private), and the
study seed as a standalone 'seed' mention. Reports public question key sets,
file-name patterns, and which B vs B-delayed documents differ and how.
"""
import collections, json, os, re, sys

WORDS = ["dev-plain", "dev-narrative", "held-archival", "held-gazette", "heldout", "held-out",
         "claim_id", "support_group", "modality", "polarity", "effective_from", "effective_to",
         "annotation", "private", "renderer", "narrative-v1", "family", "families", "seed"]
IDLIKE = re.compile(r"\b(?:sys|pla|pl|set|chr|fac|nch|ins|exp|clm|off)-\d{2,}\b")

def main(out, studies):
    hits = collections.Counter(); ex = collections.defaultdict(list)
    keysets = collections.Counter(); names = collections.Counter(); diffs = collections.Counter(); dex = []
    for st in studies:
        meta = json.load(open(os.path.join(st, "study.json")))
        ids = set()
        for kind in ("matched", "delayed"):
            ann = os.path.join(st, "private", "annotations-" + kind)
            ids |= {e["id"] for e in json.load(open(os.path.join(ann, "entities.json")))}
            ids |= {c["claim_id"] for c in json.load(open(os.path.join(ann, "claims.json")))}
        for root, _, files in os.walk(os.path.join(st, "public")):
            for fn in files:
                p = os.path.join(root, fn)
                names[re.sub(r"\d+", "N", fn)] += 1
                t = open(p, encoding="utf-8").read()
                low = t.lower()
                for w in WORDS:
                    if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(w), low):
                        hits[w] += 1; ex[w].append((st[-14:], p.split("public/")[1]))
                for m in IDLIKE.findall(t):
                    hits["idlike"] += 1; ex["idlike"].append((st[-14:], p.split("public/")[1], m))
                for i in ids:
                    if i in t:
                        hits["exact_id"] += 1; ex["exact_id"].append((st[-14:], p, i))
                if fn == "questions.json":
                    for q in json.load(open(p)):
                        keysets[(p.split("public/")[1].split("/")[0], tuple(sorted(q)))] += 1
        b = os.path.join(st, "public", "B", "corpus"); bd = os.path.join(st, "public", "B-delayed", "corpus")
        def docs(d):
            out = {}
            for n in os.listdir(d):
                ls = open(os.path.join(d, n)).read().split("\n")
                out[n] = ls
            return out
        B, D = docs(b), docs(bd)
        # Compare by content ignoring the Year line and file name (files are numbered in year order).
        key = lambda ls: "\n".join([ls[0]] + ls[2:])
        kb = collections.Counter(key(v) for v in B.values()); kd = collections.Counter(key(v) for v in D.values())
        diffs["docs_B"] += len(B); diffs["docs_Bdelayed"] += len(D)
        diffs["identical_body_and_title"] += sum((kb & kd).values())
        titles_b = collections.Counter(v[0] for v in B.values()); titles_d = collections.Counter(v[0] for v in D.values())
        yb = collections.Counter(v[1] for v in B.values()); yd = collections.Counter(v[1] for v in D.values())
        diffs["identical_full_text_incl_year"] += sum((collections.Counter("\n".join(v) for v in B.values()) & collections.Counter("\n".join(v) for v in D.values())).values())
        for n, v in sorted(B.items()):
            if kb[key(v)] and not kd[key(v)]:
                diffs["B_only_doc"] += 1
                if len(dex) < 12: dex.append((st[-14:], "B", n, v[0], v[1]))
        for n, v in sorted(D.items()):
            if kd[key(v)] and not kb[key(v)]:
                diffs["Bdelayed_only_doc"] += 1
                if len(dex) < 24: dex.append((st[-14:], "B-delayed", n, v[0], v[1]))
        diffs["same_corpus_hash_control_A"] += int(meta["conditions"]["control"]["corpus"] == meta["conditions"]["A"]["corpus"])
        diffs["same_corpus_hash_B_C"] += int(meta["conditions"]["B"]["corpus"] == meta["conditions"]["C"]["corpus"])
        diffs["same_corpus_hash_Bd_Cd_v4"] += int(meta["conditions"]["B-delayed"]["corpus"] == meta["conditions"]["C-delayed"]["corpus"] == meta["conditions"]["v4"]["corpus"])
    res = {"hits": dict(hits), "examples": {k: v[:8] for k, v in ex.items()},
           "question_keysets": {"%s %s" % k: v for k, v in keysets.items()},
           "public_filename_patterns": dict(names), "B_vs_Bdelayed": dict(diffs), "diff_examples": dex}
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res, indent=1)[:5000])

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
