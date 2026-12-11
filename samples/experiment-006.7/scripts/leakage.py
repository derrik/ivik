"""006.7 leakage audit (from 006.6): held-out names and templates never reach training.

    leakage.py POOL.pt [POOL2.pt ...] [--heldout-seeds 1001,...] [--dev-seeds 1,...]
        [--widths 0,24] [--exclusions OUT.json]

Checks:
1. **Name inventories.** The train, dev and heldout inventories are
   pairwise disjoint.
2. **Pool identifiers.**
   - No word from the heldout or dev inventory occurs in any pool
     item's documents or question. This is a hard check.
   - Teacher replies are scanned too, and hits are reported.
     Inventories are random 5-letter words. They include English words
     (``final``, ``given``), and a reply that mis-copies a train name
     can produce a word from another inventory.
   - The hard check on replies is (4): no identifier of an evaluated
     world appears anywhere in the pool.
3. **Template families.** No heldout or dev template's fixed text, the
   template with its fields removed, occurs in any pool question.
4. **Evaluated worlds.**
   - Every identifier in the held-out (and dev) worlds is drawn from
     that split's inventory.
   - No identifier that is *rendered*, in a document, a revision or a
     question, occurs in any pool *input* (documents or questions). This
     is a hard check.
   - 006.7: a rendered identifier that occurs only in teacher replies
     is reported, not failed. Its questions go into the exclusion list,
     so they are excluded from primary contrasts and included in the
     sensitivity analysis. 006.6 applied the hard check to replies too.
     006.7 has 12 worlds plus donors, which use about half the held-out
     inventory, so English inventory words in replies (``final``,
     ``later``) would otherwise fail the audit without any leak.
   - Spec keys that are never rendered, such as precedence document
     names, cannot reach the model. They are reported, and still
     screened by the exclusion list.

5. **Donor worlds (006.7).** Width-48 bundles borrow documents from
   donor worlds of the same split (``suite.DONOR_OFFSET``). Every
   inventory word rendered in a donor document counts as a rendered
   identifier of that split. So check 4 also covers donors, and so do
   the exclusions, through the widened bundle text.

Prints one line per check and exits non-zero on any failure.

``--exclusions`` writes, for each held-out world and delivery width, the
question ids whose question text or delivered documents contain any
held-out identifier seen anywhere in the pool. The preregistered
analysis excludes them from primary contrasts and reports them in a
sensitivity analysis.
"""

import argparse
import json
import os
import re
import string
import sys

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import suite  # noqa: E402

WORD = re.compile(r"[a-z]+")


def fixed_parts(template):
    """The literal fragments of a format string, longest first."""
    parts = [lit for lit, _, _, _ in string.Formatter().parse(template)]
    return sorted((p.strip() for p in parts if len(p.strip()) >= 12),
                  key=len, reverse=True)


def identifiers(world):
    out = set()
    for s in world["specs"].values():
        out.add(s["name"])
        for e, _ in s.get("rows", []):
            out.add(e)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool", nargs="+")
    ap.add_argument("--heldout-seeds", default="")
    ap.add_argument("--dev-seeds", default="1,2,3,4,5,6")
    ap.add_argument("--widths", default="0,24")
    ap.add_argument("--exclusions", default=None)
    args = ap.parse_args()
    ok = True

    inv = {s: set(suite.INVENTORY[s]) for s in suite.SPLITS}
    clash = (inv["train"] & inv["dev"]) | (inv["train"] & inv["heldout"]) \
        | (inv["dev"] & inv["heldout"])
    print("CHECK inventories disjoint: sizes %s, overlap %d" % (
        {s: len(v) for s, v in inv.items()}, len(clash)))
    ok &= not clash

    loaded = [torch.load(p, map_location="cpu", weights_only=False)
              for p in args.pool]
    data = {"split": sorted({d.get("split") for d in loaded})}
    items = [it for d in loaded for it in d["items"]]
    from transformers import AutoTokenizer  # noqa: E402
    tok = AutoTokenizer.from_pretrained(os.environ["MODEL_DIR"]) \
        if os.environ.get("MODEL_DIR") else None
    seen_inputs, seen_replies = set(), set()
    for it in items:
        seen_inputs.update(WORD.findall(
            (" ".join(it["docs"]) + " " + it["question"]).lower()))
        if tok is not None:
            seen_replies.update(WORD.findall(tok.decode(
                it["continuation"], skip_special_tokens=True).lower()))
    for split in ("heldout", "dev"):
        hits = seen_inputs & inv[split]
        print("CHECK pool documents/questions with %s inventory words: "
              "%d %s" % (split, len(hits), sorted(hits)[:10]))
        ok &= not hits
        reply_hits = (seen_replies - seen_inputs) & inv[split]
        print("REPORT pool replies with %s inventory words (not a "
              "failure by itself): %d %s" % (split, len(reply_hits),
                                             sorted(reply_hits)))
    seen = seen_inputs | seen_replies
    print("CHECK pool covers: %d items, splits %s, seeds %d-%d, replies %s"
          % (len(items), data["split"],
             min(i["seed"] for i in items), max(i["seed"] for i in items),
             "decoded" if tok else "not decoded (set MODEL_DIR)"))

    questions = [it["question"] for it in items]
    for split in ("heldout", "dev"):
        found = []
        for wl, tpl in suite.TEMPLATES[split].items():
            for frag in fixed_parts(tpl):
                if any(frag in q for q in questions):
                    found.append((wl, frag))
        print("CHECK %s template fragments in pool questions: %d %s" % (
            split, len(found), found[:5]))
        ok &= not found

    for split, seeds in (("heldout", args.heldout_seeds),
                         ("dev", args.dev_seeds)):
        if not seeds:
            continue
        bad, names, rendered = set(), set(), set()
        for seed in [int(s) for s in seeds.split(",")]:
            w = suite.build_world(seed, split)
            ids = identifiers(w)
            names |= ids
            bad |= ids - inv[split]
            text = " ".join(list(w["documents"].values()) +
                            list(w["revisions"].values()) +
                            [q["question"] for q in w["questions"]])
            rendered |= set(WORD.findall(text.lower())) & ids
            for j in range(suite.DONORS):
                d = suite.build_world(suite.DONOR_OFFSET + 10 * seed + j,
                                      split)
                dtext = " ".join(d["documents"].values()).lower()
                dwords = set(WORD.findall(dtext)) & inv[split]
                names |= dwords
                rendered |= dwords
        print("CHECK %s world identifiers outside %s inventory: %d" % (
            split, split, len(bad)))
        ok &= not bad
        # 006.7: the hard check is on pool *inputs*. A rendered
        # identifier that occurs only in teacher replies (an English word
        # in the inventory, or a mis-copied name) is reported, and its
        # questions are excluded from the primary analysis.
        hard = rendered & seen_inputs
        print("CHECK %s rendered identifiers (%d) in pool inputs: %d %s"
              % (split, len(rendered), len(hard), sorted(hard)))
        ok &= not hard
        overlap = rendered & seen
        print("REPORT %s rendered identifiers in pool replies only: %d %s"
              % (split, len(overlap - hard), sorted(overlap - hard)))
        keys = (names - rendered) & seen
        print("REPORT %s never-rendered spec keys (%d) seen in pool: %d %s"
              % (split, len(names - rendered), len(keys), sorted(keys)))
        overlap |= keys   # exclusions still screen for them
        if split == "heldout" and args.exclusions:
            out = {"pool_seen_heldout_identifiers": sorted(overlap),
                   "excluded": {}}
            for width in [int(x) for x in args.widths.split(",")]:
                for seed in [int(x) for x in seeds.split(",")]:
                    w = suite.build_world(seed, split)
                    ex = []
                    for q in w["questions"]:
                        if width:
                            q = suite.widen(w, q, width)
                        text = " ".join(suite.docs_for(w, q)) + " " + \
                            q["question"]
                        if set(WORD.findall(text.lower())) & overlap:
                            ex.append(q["id"])
                    out["excluded"]["%d|%d" % (width, seed)] = ex
            with open(args.exclusions, "w") as handle:
                json.dump(out, handle, indent=1)
            print("EXCLUSIONS %s" % {k: len(v) for k, v in
                                     out["excluded"].items()})
    print("LEAKAGE %s" % ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
