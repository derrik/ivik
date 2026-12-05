"""005D audit, Priority 1 item 4: how often do the access-contract cases occur
in real generated V4 benchmarks?

Builds paired studies (generate-benchmark --paired) for the given seeds and
family selections (size 5, mutations 4, default levels) and scans the v4
condition (narrative corpus as rendered, its annotations and answer keys).

Usage (repository root):
  python3 samples/experiment-005/005d/audit/contract/scripts/scan.py WORKDIR OUT.json [SEEDS] [FAMILIES]
  SEEDS default 1-20; FAMILIES default dev,heldout
"""
import collections
import json
import os
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
from ivik.narrative.contract import Access, read_document_years  # noqa: E402
from ivik.validation.narrative import validate_v4  # noqa: E402

MUTABLE = ("lives_in", "controlled_by", "led_by")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build(workdir, seed, families):
    out = os.path.join(workdir, "contract-%s-%d" % (families, seed))
    if not os.path.isfile(os.path.join(out, "study.json")):
        subprocess.run([sys.executable, "ivik.py", "generate-benchmark", "--paired", "--seed", str(seed),
                        "--families", families, "--out", out], cwd=str(ROOT), check=True,
                       capture_output=True, text=True)
    return out


def scan_study(path, counts, examples):
    priv = os.path.join(path, "private")
    ann = {n: load(os.path.join(priv, "annotations", n + ".json")) for n in ("entities", "claims", "evidence")}
    corpus = os.path.join(path, "public", "v4", "corpus")
    years = read_document_years(corpus)
    access = Access(ann["entities"], ann["claims"], ann["evidence"], years)
    questions = {q["id"]: q for q in load(os.path.join(path, "public", "v4", "questions.json"))}
    answers = load(os.path.join(priv, "v4", "answers.json"))
    claims = access.claims
    tag = os.path.basename(path)

    # Baseline: the shipped validator accepts the benchmark.
    documents = {}
    for name in sorted(os.listdir(corpus)):
        with open(os.path.join(corpus, name), encoding="utf-8") as handle:
            documents[name] = handle.read()
    _lines, ok = validate_v4(list(questions.values()), answers, documents, ann)
    counts["validator_valid_studies"] += ok
    counts["studies"] += 1

    # ---- corpus-level structure ----
    by_sp = collections.defaultdict(list)
    for c in ann["claims"]:
        by_sp[(c["subject"], c["predicate"])].append(c)
    for (s, p), cs in by_sp.items():
        true = [c for c in cs if c["truth"]]
        objs = {c["object"] for c in true}
        if len(objs) > 1 and p not in MUTABLE:
            # concurrently valid true values of a non-mutable predicate
            counts["multivalued_pairs:" + p] += 1
        if p in MUTABLE:
            seq = [c["object"] for c in sorted(true, key=lambda c: c["valid_from"])]
            if any(seq[i] == seq[j] for i in range(len(seq)) for j in range(i + 2, len(seq))):
                counts["reassertion_pairs(A..B..A):" + p] += 1
    for cid, groups in access.groups.items():
        for g, items in groups.items():
            counts["groups"] += 1
            if len(items) > 1:
                counts["groups_multi_item"] += 1
            if len({i["document"] for i in items}) > 1:
                counts["groups_multi_document"] += 1
            if len({i["modality"] for i in items}) > 1:
                counts["groups_mixed_modality"] += 1
            mods = {i["modality"] for i in items}
            if "denied" in mods and len(items) > 1:
                counts["denial_groups_multi_item"] += 1
            if any(i["effective_to"] is not None for i in items):
                counts["groups_past_form"] += 1
        mods = {i["modality"] for items in groups.values() for i in items}
        if "denied" in mods and "asserted" in mods:
            counts["claims_both_asserted_and_denied"] += 1
            den = min(years.get(i["document"], 99) for items in groups.values() for i in items
                      if i["modality"] == "denied")
            asr = max(years.get(i["document"], -1) for items in groups.values() for i in items
                      if i["modality"] == "asserted")
            if asr > den:
                counts["claims_reasserted_after_denial"] += 1
    # non-mutable conflicting assertions with different effective_from
    for (s, p), cs in by_sp.items():
        if p in MUTABLE:
            continue
        effs = {}
        for c in cs:
            for g in access.groups.get(c["claim_id"], {}).values():
                if all(i["modality"] == "asserted" for i in g):
                    effs.setdefault(c["object"], set()).add(max(i["effective_from"] or 0 for i in g))
        if len(effs) > 1:
            counts["nonmutable_asserted_conflict_pairs"] += 1
            all_effs = set().union(*effs.values())
            if len(all_effs) > 1:
                counts["nonmutable_conflict_different_effective"] += 1

    # ---- per v4 answer ----
    for a in answers:
        q = questions[a["id"]]
        as_of = q["as_of"]
        cat = a["category"]
        counts["v4_answers"] += 1
        counts["cat:%s:%s" % (cat, "avail" if a["available"] else "unavail")] += 1
        counts["epistemic:%s" % a["epistemic"]] += 1
        proof = [claims[p] for p in a["proof"] if p in claims]
        # multi-valued: another established TRUE claim with a different object, concurrently valid at as_of
        for c in proof:
            counts["proof_predicate:" + c["predicate"]] += 1
            if c["predicate"] in MUTABLE or c["predicate"] == "alias" or not c["truth"]:
                continue
            rivals = [r for r in by_sp[(c["subject"], c["predicate"])]
                      if r["truth"] and r["object"] != c["object"]
                      and access.establishing_groups(r["claim_id"], as_of)
                      and r["valid_from"] <= as_of and (r["valid_to"] is None or as_of < r["valid_to"])]
            if rivals:
                counts["answers_multivalued_truncated"] += 1
                examples["multivalued"].append([tag, a["id"], q["question"], c["predicate"]])
        if a["epistemic"] == "contradictory":
            res_claims = [claims[p] for p in a["proof"]]
            counts["contradictory_items"] += 1
            counts["contradictory_items_with_false_claim"] += any(not c["truth"] for c in res_claims)
            counts["contradictory_items_two_true_claims"] += sum(c["truth"] for c in res_claims) > 1
        if not a["available"]:
            continue
        stale = False
        past_only = False
        for c in proof:
            if c["predicate"] == "alias":
                continue
            if c["valid_to"] is not None and c["valid_to"] <= as_of:
                stale = True
            groups = access.establishing_groups(c["claim_id"], as_of)
            if groups and all(any(i["effective_to"] is not None for i in items) for _e, items in groups):
                past_only = True
                if c["valid_to"] is not None and c["valid_to"] <= as_of:
                    examples["stale_past_form"].append([tag, a["id"], q["question"], as_of, c["claim_id"]])
            # publication-order winner vs effective-order winner (mutable predicates)
            if c["predicate"] in MUTABLE:
                best, objs = None, set()
                for r in by_sp[(c["subject"], c["predicate"])]:
                    if access.denied(r["claim_id"], as_of):
                        continue
                    # present-tense groups only: 'Until year E' past forms carry their own dating
                    gs = [(e, items) for e, items in access.establishing_groups(r["claim_id"], as_of)
                          if not any(i["effective_to"] is not None for i in items)]
                    if not gs:
                        continue
                    pub = max(max(years[i["document"]] for i in items) for _e, items in gs)
                    if best is None or pub > best:
                        best, objs = pub, {r["object"]}
                    elif pub == best:
                        objs.add(r["object"])
                if objs != {c["object"]}:
                    counts["answers_pubtime_winner_differs"] += 1
                    examples["pubtime_differs"].append([tag, a["id"], q["question"], as_of, sorted(objs), c["object"]])
        counts["answers_stale_in_truth(contract value ended by as_of)"] += stale
        counts["answers_relying_only_on_past_form"] += past_only
        if stale:
            examples["stale_truth"].append([tag, a["id"], cat, q["question"], as_of])
        # aliases accepted before the alias is documented
        ents = access.entities
        for value in [a["expected"]]:
            pass
        final_obj = None
        if proof:
            last = proof[-1]
            final_obj = last["subject"] if cat in ("reverse",) else last["object"]
        if final_obj in ents and ents[final_obj]["aliases"]:
            alias_claims = [r for r in by_sp[(final_obj, "alias")]]
            if not any(access.establishing_groups(r["claim_id"], as_of) for r in alias_claims):
                counts["answers_accepting_undocumented_alias"] += 1
        if cat == "alias":
            counts["alias_questions"] += 1
    # disambiguation re-derivation for unavailable items
    chars = [e for e in ann["entities"] if e["type"] == "character"]
    words = collections.defaultdict(set)
    for e in chars:
        for w in e["name"].split():
            words[w].add(e["id"])
    for a in answers:
        if a["category"] == "disambiguation" and not a["available"]:
            q = questions[a["id"]]
            tokens = set(re.findall(r"[A-Za-z]+", q["question"]))
            shared = [w for w in words if len(words[w]) > 1 and w in tokens]
            counts["disamb_unavail"] += 1
            if not shared:
                counts["disamb_unavail_no_shared_word_found"] += 1
        if a["category"] == "disambiguation" and a["available"]:
            counts["disamb_avail"] += 1
    # all name words shared across ANY entities (types), not just characters
    allw = collections.defaultdict(set)
    for e in ann["entities"]:
        for w in e["name"].split() + [x for al in e["aliases"] for x in al.split()]:
            allw[w].add(e["type"])
    counts["name_words_shared_across_types"] += sum(1 for w, t in allw.items() if len(t) > 1)


def main(workdir, out, seeds="1-20", families="dev,heldout"):
    lo, hi = (int(x) for x in seeds.split("-"))
    counts = collections.Counter()
    examples = collections.defaultdict(list)
    per_family = {}
    for fam in families.split(","):
        before = collections.Counter(counts)
        for seed in range(lo, hi + 1):
            scan_study(build(workdir, seed, fam), counts, examples)
        per_family[fam] = dict(counts - before)
    result = {"seeds": seeds, "families": families, "size": 5, "mutations": 4,
              "counts": dict(sorted(counts.items())), "per_family": per_family,
              "examples": {k: v[:8] for k, v in examples.items()},
              "example_totals": {k: len(v) for k, v in examples.items()}}
    Path(out).write_text(json.dumps(result, indent=1) + "\n")
    for k, v in sorted(counts.items()):
        print("%-60s %d" % (k, v))
    for k, v in examples.items():
        print("EXAMPLES", k, len(v), v[:3])


if __name__ == "__main__":
    main(*sys.argv[1:])
