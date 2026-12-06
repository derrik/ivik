"""Entity identity: alias merging and ambiguity (constraint S2)."""

from ivik.knowledge.grammar import key


def _is_alias_claim(claim):
    return (claim["predicate"] == "alias" and claim["modality"] == "asserted"
            and claim["polarity"] == "positive")


def ambiguous_alias_keys(claims):
    """alias key -> sorted distinct subject names, for names with 2+ subjects."""
    owners = {}
    for claim in claims:
        if _is_alias_claim(claim):
            ak, sk = key(claim["object"]), key(claim["subject"])
            if ak != sk:
                owners.setdefault(ak, {}).setdefault(sk, claim["subject"])
    return {ak: subs for ak, subs in owners.items() if len(subs) > 1}


def resolve(raw_claims, merge=True):
    """Return (entities, claims, merged_aliases, ambiguous)."""
    forms = {}
    order = []  # entity keys by first appearance
    for claim in raw_claims:
        names = [claim["subject"]]
        if not claim["literal"]:
            names.append(claim["object"])
        for name in names:
            k = key(name)
            forms.setdefault(k, name)
            if k not in order:
                order.append(k)
        if claim["literal"] and claim["predicate"] == "alias":
            forms.setdefault(key(claim["object"]), claim["object"])
    parent = {}

    def find(k):
        while parent.get(k, k) != k:
            k = parent[k]
        return k

    ambiguous = {}
    canonical_of = {}
    if merge:
        ambiguous = ambiguous_alias_keys(raw_claims)
        merged_claims = []
        for claim in raw_claims:
            if not _is_alias_claim(claim):
                continue
            ak, sk = key(claim["object"]), key(claim["subject"])
            if ak == sk or ak in ambiguous:
                continue
            merged_claims.append((sk, ak))
            ra, rs = find(ak), find(sk)
            if ra != rs:
                parent[ra] = rs
        # canonical per group: subject of the earliest alias claim of the group
        for sk, ak in merged_claims:
            root = find(sk)
            canonical_of.setdefault(root, sk)
    groups = {}
    members = {}
    for k in forms:
        members.setdefault(find(k), []).append(k)
    for root, ks in members.items():
        groups[root] = canonical_of.get(root, ks[0] if root not in forms
                                        else root)
    # entity order: by first appearance of any member among entity keys
    first = {}
    for index, k in enumerate(order):
        first.setdefault(find(k), index)
    roots = sorted(first, key=lambda r: first[r])
    entities = []
    name_of = {}
    merged = set()
    for number, root in enumerate(roots, 1):
        canon = groups[root]
        aliases = sorted({forms[m] for m in members[root] if m != canon},
                         key=lambda s: s)
        merged.update(key(a) for a in aliases)
        entities.append({"id": "ent-%04d" % number, "name": forms[canon],
                         "aliases": aliases})
        for m in members[root]:
            name_of[m] = forms[canon]
    claims = []
    for number, claim in enumerate(raw_claims, 1):
        out = dict(claim)
        out["id"] = "kc-%04d" % number
        out["subject"] = name_of[key(claim["subject"])]
        if not claim["literal"]:
            out["object"] = name_of[key(claim["object"])]
        claims.append(out)
    return entities, claims, len(merged), len(ambiguous)
