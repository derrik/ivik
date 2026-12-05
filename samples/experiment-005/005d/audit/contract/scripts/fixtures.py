"""005D audit, Priority 1 item 4: hand-built fixtures for the V4 access contract.

Each fixture is a minimal set of claims, evidence and document years. The
query (subject, predicate, as_of) is resolved by

* the generator's contract  ``ivik.narrative.contract.Access.resolve``;
* the validator's contract  ``ivik.validation.narrative._Contract.winners``

and compared with two expectations written by hand:

* ``literal``  - the written contract (docs/anvil/spec.md, "Access contract"):
  only documents with Year <= as_of count; only asserted or denied evidence
  establishes/refutes; hedged/quoted/disputed alone gives 'unknown'; mutable
  relations: latest effective_from <= as_of wins; two asserted different
  values with equal effective_from and nothing later: 'unknown',
  contradictory. ``None`` where the written contract is silent.
* ``reading``  - what a careful human reader of the visible text would
  conclude.

Verdicts:
  PASS        generator == validator == literal (or literal silent) == reading
  BUG         generator or validator disagrees with the literal contract
  DIVERGENCE  generator and validator disagree with each other
  CONTRACT-GAP the implementations follow (or extrapolate) the contract, but
              the outcome differs from the careful-reader expectation, or the
              contract is silent and the implementations pick one reading.

Usage (repository root): python3 samples/experiment-005/005d/audit/contract/scripts/fixtures.py OUT.json
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
from ivik.narrative.contract import Access  # noqa: E402
from ivik.validation.narrative import _Contract  # noqa: E402

ENTITIES = [
    {"id": "chr-001", "type": "character", "name": "Ana Vo", "aliases": ["Red"]},
    {"id": "chr-002", "type": "character", "name": "Bo Lin", "aliases": []},
    {"id": "set-001", "type": "settlement", "name": "Port Kel", "aliases": []},
    {"id": "set-002", "type": "settlement", "name": "Dun Ash", "aliases": []},
    {"id": "set-003", "type": "settlement", "name": "Mor Tey", "aliases": []},
    {"id": "fac-001", "type": "faction", "name": "Blue Guild", "aliases": ["Yeskal"]},
    {"id": "ins-001", "type": "institution", "name": "Zora Academy", "aliases": []},
    {"id": "ins-002", "type": "institution", "name": "Pell Archive", "aliases": []},
]


def claim(cid, subject, predicate, obj, valid_from=0, valid_to=None, truth=True):
    return {"claim_id": cid, "subject": subject, "predicate": predicate, "object": obj,
            "valid_from": valid_from, "valid_to": valid_to, "truth": truth, "documented": True}


def ev(cid, doc, group, modality="asserted", eff=0, eff_to=None, line=4, text="..."):
    polarity = "negative" if modality == "denied" else "positive"
    return {"claim_id": cid, "document": doc, "line": line, "start": 0, "end": len(text),
            "text": text, "polarity": polarity, "modality": modality, "source": None,
            "effective_from": eff, "effective_to": eff_to, "published": None,
            "support_group": group, "family": "fixture"}


def status_of_validator(values):
    if not values:
        return ("unknown", None)
    if len(values) == 1:
        return ("supported", next(iter(values)))
    return ("contradictory", None)


# Each case: id, topic, description, claims, evidence, years, queries
# query: (subject, predicate, as_of, literal, reading) with outcomes as
# (status, value) tuples; literal None = contract silent.
S, U, C = "supported", "unknown", "contradictory"
CASES = [
    # ---------------- multi-valued predicates ----------------
    dict(id="M1", topic="multi-valued", desc="two true institution memberships asserted with the same effective_from",
         claims=[claim("c1", "chr-001", "member_of_institution", "ins-001", 2),
                 claim("c2", "chr-001", "member_of_institution", "ins-002", 2)],
         evidence=[ev("c1", "d1", 1, eff=2), ev("c2", "d2", 1, eff=2)],
         years={"d1": 3, "d2": 3},
         queries=[("chr-001", "member_of_institution", 4, (C, None), ("set", "ins-001|ins-002"))]),
    dict(id="M2", topic="multi-valued", desc="two true institution memberships joined at different times (both still held)",
         claims=[claim("c1", "chr-001", "member_of_institution", "ins-001", 1),
                 claim("c2", "chr-001", "member_of_institution", "ins-002", 4)],
         evidence=[ev("c1", "d1", 1, eff=1), ev("c2", "d2", 1, eff=4)],
         years={"d1": 1, "d2": 4},
         queries=[("chr-001", "member_of_institution", 5, None, ("set", "ins-001|ins-002"))]),
    dict(id="M3", topic="multi-valued", desc="settlement trades with two partners (trades_with is many-to-many)",
         claims=[claim("c1", "set-001", "trades_with", "set-002", 0),
                 claim("c2", "set-001", "trades_with", "set-003", 3)],
         evidence=[ev("c1", "d1", 1, eff=0), ev("c2", "d2", 1, eff=3)],
         years={"d1": 0, "d2": 3},
         queries=[("set-001", "trades_with", 4, None, ("set", "set-002|set-003"))]),
    # ---------------- conflicting assertions ----------------
    dict(id="K1", topic="conflict", desc="two asserted different birthplaces, equal effective_from",
         claims=[claim("c1", "chr-001", "born_in", "set-001", 0),
                 claim("c2", "chr-001", "born_in", "set-002", 0, truth=False)],
         evidence=[ev("c1", "d1", 1), ev("c2", "d2", 1)], years={"d1": 5, "d2": 5},
         queries=[("chr-001", "born_in", 6, (C, None), (C, None))]),
    dict(id="K2", topic="conflict", desc="equal-date conflict on a mutable relation, then a later asserted value",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 2),
                 claim("c2", "chr-001", "lives_in", "set-002", 2, truth=False),
                 claim("c3", "chr-001", "lives_in", "set-003", 5)],
         evidence=[ev("c1", "d1", 1, eff=2), ev("c2", "d2", 1, eff=2), ev("c3", "d3", 1, eff=5)],
         years={"d1": 2, "d2": 2, "d3": 5},
         queries=[("chr-001", "lives_in", 3, (C, None), (C, None)),
                  ("chr-001", "lives_in", 6, (S, "set-003"), (S, "set-003"))]),
    dict(id="K3", topic="conflict", desc="conflicting birthplaces (non-mutable) with different effective_from: a later-dated false statement",
         claims=[claim("c1", "chr-001", "born_in", "set-001", 0),
                 claim("c2", "chr-001", "born_in", "set-002", 3, truth=False)],
         evidence=[ev("c1", "d1", 1, eff=0), ev("c2", "d2", 1, eff=3)], years={"d1": 1, "d2": 4},
         queries=[("chr-001", "born_in", 5, None, (C, None))]),
    dict(id="K4", topic="conflict", desc="asserted value plus a hedged rival",
         claims=[claim("c1", "chr-001", "born_in", "set-001", 0),
                 claim("c2", "chr-001", "born_in", "set-002", 0, truth=False)],
         evidence=[ev("c1", "d1", 1), ev("c2", "d2", 1, modality="hedged")], years={"d1": 1, "d2": 1},
         queries=[("chr-001", "born_in", 2, (S, "set-001"), (S, "set-001"))]),
    dict(id="K5", topic="conflict", desc="asserted value plus a disputed rival and a quoted rival",
         claims=[claim("c1", "chr-001", "born_in", "set-001", 0),
                 claim("c2", "chr-001", "born_in", "set-002", 0, truth=False),
                 claim("c3", "chr-001", "born_in", "set-003", 0, truth=False)],
         evidence=[ev("c1", "d1", 1), ev("c2", "d2", 1, modality="disputed"),
                   ev("c3", "d3", 1, modality="quoted")], years={"d1": 1, "d2": 1, "d3": 1},
         queries=[("chr-001", "born_in", 2, (S, "set-001"), (S, "set-001"))]),
    # ---------------- modality alone ----------------
    dict(id="W1", topic="weak-modality", desc="hedged only / quoted only / disputed only",
         claims=[claim("c1", "chr-001", "born_in", "set-001"), claim("c2", "chr-002", "born_in", "set-002"),
                 claim("c3", "chr-001", "occupation", "pilot")],
         evidence=[ev("c1", "d1", 1, modality="hedged"), ev("c2", "d1", 1, modality="quoted"),
                   ev("c3", "d1", 1, modality="disputed")], years={"d1": 0},
         queries=[("chr-001", "born_in", 1, (U, None), (U, None)),
                  ("chr-002", "born_in", 1, (U, None), (U, None)),
                  ("chr-001", "occupation", 1, (U, None), (U, None))]),
    # ---------------- dated denials ----------------
    dict(id="D1", topic="dated-denial", desc="assertion published year 1, denial published year 4",
         claims=[claim("c1", "chr-001", "member_of_institution", "ins-001", 0, truth=False)],
         evidence=[ev("c1", "d1", 1), ev("c1", "d2", 2, modality="denied")], years={"d1": 1, "d2": 4},
         queries=[("chr-001", "member_of_institution", 3, (S, "ins-001"), (S, "ins-001")),
                  ("chr-001", "member_of_institution", 5, (U, None), (U, None))]),
    dict(id="D2", topic="dated-denial", desc="denial (year 4) then the same claim reasserted in a later document (year 6)",
         claims=[claim("c1", "chr-001", "member_of_institution", "ins-001", 0)],
         evidence=[ev("c1", "d1", 1), ev("c1", "d2", 2, modality="denied"), ev("c1", "d3", 3, eff=6)],
         years={"d1": 1, "d2": 4, "d3": 6},
         queries=[("chr-001", "member_of_institution", 7, None, (C, None))]),
    dict(id="D3", topic="dated-denial", desc="denial (year 4) then the same value reasserted under a NEW claim id (year 6)",
         claims=[claim("c1", "chr-001", "member_of_institution", "ins-001", 0),
                 claim("c9", "chr-001", "member_of_institution", "ins-001", 6)],
         evidence=[ev("c1", "d1", 1), ev("c1", "d2", 2, modality="denied"), ev("c9", "d3", 1, eff=6)],
         years={"d1": 1, "d2": 4, "d3": 6},
         queries=[("chr-001", "member_of_institution", 7, None, (C, None))]),
    dict(id="D4", topic="dated-denial", desc="denial of one value does not establish another; a rival asserted value wins",
         claims=[claim("c1", "chr-001", "born_in", "set-001", truth=False), claim("c2", "chr-001", "born_in", "set-002")],
         evidence=[ev("c1", "d1", 1, modality="denied"), ev("c2", "d2", 1)], years={"d1": 2, "d2": 1},
         queries=[("chr-001", "born_in", 3, (S, "set-002"), (S, "set-002")),
                  ("chr-001", "born_in", 1, (S, "set-002"), (S, "set-002"))]),
    dict(id="D5", topic="dated-denial", desc="denial group mixing a denied sentence (doc year 2) with a sentence in a later document (year 6)",
         claims=[claim("c1", "chr-001", "born_in", "set-001")],
         evidence=[ev("c1", "d0", 1), ev("c1", "d1", 2, modality="denied"), ev("c1", "d2", 2, modality="asserted")],
         years={"d0": 0, "d1": 2, "d2": 6},
         queries=[("chr-001", "born_in", 3, None, (U, None))]),
    # ---------------- reassertion A -> B -> A ----------------
    dict(id="R1", topic="reassertion", desc="residence A -> B (y3) -> A (y6), distinct claims",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 3), claim("c2", "chr-001", "lives_in", "set-002", 3, 6),
                 claim("c3", "chr-001", "lives_in", "set-001", 6)],
         evidence=[ev("c1", "d0", 1, eff=0), ev("c2", "d3", 1, eff=3), ev("c3", "d6", 1, eff=6)],
         years={"d0": 0, "d3": 3, "d6": 6},
         queries=[("chr-001", "lives_in", 2, (S, "set-001"), (S, "set-001")),
                  ("chr-001", "lives_in", 4, (S, "set-002"), (S, "set-002")),
                  ("chr-001", "lives_in", 7, (S, "set-001"), (S, "set-001"))]),
    dict(id="R2", topic="reassertion", desc="A -> B -> A where the return is annotated as a new group of the ORIGINAL claim",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0), claim("c2", "chr-001", "lives_in", "set-002", 3)],
         evidence=[ev("c1", "d0", 1, eff=0), ev("c2", "d3", 1, eff=3), ev("c1", "d6", 2, eff=6)],
         years={"d0": 0, "d3": 3, "d6": 6},
         queries=[("chr-001", "lives_in", 7, (S, "set-001"), (S, "set-001")),
                  ("chr-001", "lives_in", 4, (S, "set-002"), (S, "set-002"))]),
    # ---------------- historical queries and 'past' statements ----------------
    dict(id="H1", topic="historical", desc="change document not yet published: historical value",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 5), claim("c2", "chr-001", "lives_in", "set-002", 5)],
         evidence=[ev("c1", "d0", 1, eff=0), ev("c2", "d5", 1, eff=5)], years={"d0": 0, "d5": 5},
         queries=[("chr-001", "lives_in", 4, (S, "set-001"), (S, "set-001")),
                  ("chr-001", "lives_in", 5, (S, "set-002"), (S, "set-002"))]),
    dict(id="H2", topic="historical", desc="forward-dated statement inside an early document ('From year 3, ...' in a year-0 document)",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 3), claim("c2", "chr-001", "lives_in", "set-002", 3)],
         evidence=[ev("c1", "d0", 1, eff=0), ev("c2", "d0", 1, eff=3, line=5)], years={"d0": 0},
         queries=[("chr-001", "lives_in", 2, (S, "set-001"), (S, "set-001")),
                  ("chr-001", "lives_in", 3, (S, "set-002"), (S, "set-002"))]),
    dict(id="H3", topic="past-form", desc="only a 'past' statement is visible: 'Until year 5, Ana Vo lived in Port Kel.' (doc year 6); the replacing document is not visible",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 5), claim("c2", "chr-001", "lives_in", "set-002", 5)],
         evidence=[ev("c1", "d6", 1, eff=0, eff_to=5), ev("c2", "d9", 1, eff=5)], years={"d6": 6, "d9": 9},
         queries=[("chr-001", "lives_in", 7, (S, "set-001"), (U, None))]),
    dict(id="H4", topic="past-form", desc="'past' statement visible together with the replacing statement",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 5), claim("c2", "chr-001", "lives_in", "set-002", 5)],
         evidence=[ev("c1", "d6", 1, eff=0, eff_to=5), ev("c2", "d5", 1, eff=5)], years={"d6": 6, "d5": 5},
         queries=[("chr-001", "lives_in", 7, (S, "set-002"), (S, "set-002"))]),
    dict(id="H5", topic="past-form", desc="historical question answered only by a 'past' statement published later: invisible at as_of",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 5)],
         evidence=[ev("c1", "d6", 1, eff=0, eff_to=5)], years={"d6": 6},
         queries=[("chr-001", "lives_in", 3, (U, None), (U, None))]),
    dict(id="H6", topic="undated-order", desc="two undated present-tense residences; the LATER-published document carries the EARLIER effective_from annotation",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 0, 2), claim("c2", "chr-001", "lives_in", "set-002", 2)],
         evidence=[ev("c1", "d5", 1, eff=0), ev("c2", "d2", 1, eff=2)], years={"d5": 5, "d2": 2},
         queries=[("chr-001", "lives_in", 6, (S, "set-002"), (C, None))]),
    # ---------------- support groups ----------------
    dict(id="G1", topic="support-groups", desc="jointly required group split over documents of years 1 and 4",
         claims=[claim("c1", "chr-001", "lives_in", "set-001")],
         evidence=[ev("c1", "d1", 1), ev("c1", "d4", 1)], years={"d1": 1, "d4": 4},
         queries=[("chr-001", "lives_in", 2, (U, None), (U, None)),
                  ("chr-001", "lives_in", 4, (S, "set-001"), (S, "set-001"))]),
    dict(id="G2", topic="support-groups", desc="interchangeable groups: either suffices",
         claims=[claim("c1", "chr-001", "lives_in", "set-001")],
         evidence=[ev("c1", "d5", 1), ev("c1", "d1", 2)], years={"d5": 5, "d1": 1},
         queries=[("chr-001", "lives_in", 2, (S, "set-001"), (S, "set-001"))]),
    dict(id="G3", topic="support-groups", desc="group mixing an asserted and a quoted item",
         claims=[claim("c1", "chr-001", "lives_in", "set-001")],
         evidence=[ev("c1", "d1", 1), ev("c1", "d1", 1, modality="quoted", line=5)], years={"d1": 1},
         queries=[("chr-001", "lives_in", 2, (U, None), (U, None))]),
    dict(id="G4", topic="support-groups", desc="group whose items carry different effective_from (max is used)",
         claims=[claim("c1", "chr-001", "lives_in", "set-001", 3)],
         evidence=[ev("c1", "d1", 1, eff=0), ev("c1", "d1", 1, eff=3, line=5)], years={"d1": 1},
         queries=[("chr-001", "lives_in", 2, (U, None), (U, None)),
                  ("chr-001", "lives_in", 3, (S, "set-001"), (S, "set-001"))]),
    dict(id="G5", topic="support-groups", desc="evidence in a document missing from the corpus",
         claims=[claim("c1", "chr-001", "lives_in", "set-001")],
         evidence=[ev("c1", "gone", 1)], years={"d1": 0},
         queries=[("chr-001", "lives_in", 5, (U, None), (U, None))]),
    # ---------------- aliases ----------------
    dict(id="A1", topic="alias", desc="alias claims resolve like any other relation; aliases are accepted answers",
         claims=[claim("c1", "chr-001", "alias", "Red"), claim("c2", "fac-001", "alias", "Yeskal")],
         evidence=[ev("c1", "d1", 1), ev("c2", "d1", 1, line=5)], years={"d1": 2},
         queries=[("chr-001", "alias", 1, (U, None), (U, None)),
                  ("chr-001", "alias", 2, (S, "Red"), (S, "Red")),
                  ("fac-001", "alias", 3, (S, "Yeskal"), (S, "Yeskal"))]),
]


def run_case(case):
    access = Access(ENTITIES, case["claims"], case["evidence"], case["years"])
    contract = _Contract(case["claims"], case["evidence"], case["years"])
    rows = []
    for subject, predicate, as_of, literal, reading in case["queries"]:
        res = access.resolve(subject, predicate, as_of)
        gen = (res.status, res.value)
        values, _ids = contract.winners(subject, predicate, as_of)
        val = status_of_validator(values)
        if gen != val:
            verdict = "DIVERGENCE"
        elif literal is not None and gen != literal:
            verdict = "BUG"
        elif gen != reading:
            verdict = "CONTRACT-GAP"
        else:
            verdict = "PASS"
        rows.append({"query": [subject, predicate, as_of], "generator": list(gen),
                     "validator": list(val), "literal": list(literal) if literal else None,
                     "reading": list(reading), "verdict": verdict})
    worst = "PASS"
    for order in ("CONTRACT-GAP", "BUG", "DIVERGENCE"):
        if any(r["verdict"] == order for r in rows):
            worst = order
    return {"id": case["id"], "topic": case["topic"], "description": case["desc"],
            "verdict": worst, "queries": rows}


def main(out):
    results = [run_case(c) for c in CASES]
    Path(out).write_text(json.dumps(results, indent=1) + "\n")
    for r in results:
        print("%-3s %-14s %-12s %s" % (r["id"], r["topic"], r["verdict"], r["description"]))
        for q in r["queries"]:
            if q["verdict"] != "PASS":
                print("      %s gen=%s val=%s literal=%s reading=%s -> %s" % (
                    q["query"], q["generator"], q["validator"], q["literal"], q["reading"], q["verdict"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "fixtures.json")
