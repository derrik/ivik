"""Deterministic epistemic contract over structured memories.

Adapted from Experiment 007 (``samples/experiment-007/mechanisms.py``,
``d_resolve``), whose held-out ablations found five capabilities
necessary. Here they apply to memories that carry a structured key
(subject, attribute) and a value:

* **visibility**: a memory counts only if it had been observed by the
  query's knowledge time ``as_of``;
* **modality**: only asserted memories establish a value; hedged,
  reported or disputed ones leave it uncertain; a denied memory refutes
  its value;
* **supersession**: an explicit ``supersedes`` link retires its target;
  otherwise the latest effective statement (``valid_from``, else
  ``observed_at``) wins; validity is judged at the world time ``at``
  (default ``as_of``): a statement not yet valid, or whose ``valid_to``
  has passed, does not hold;
* **conflict**: equally current statements with different values make
  the key *conflicting*, not a choice;
* **premise**: a presupposed value is checked against the established
  one.

Memories without a structured key are passed through as unstructured
evidence; the contract cannot judge them (documented limitation). The
statuses never come from a model's self-reported confidence.
"""

from ivik_alpha.store import norm

CAPABILITIES = ("visibility", "modality", "supersession", "conflict",
                "premise")
FULL = {c: True for c in CAPABILITIES}
WEAK = ("hedged", "reported", "disputed")


def key_of(m):
    if m.get("subject") and m.get("attribute"):
        return (norm(m["subject"]), norm(m["attribute"]))
    return None


def effective(m):
    """When a memory starts to hold: its stated ``valid_from``, else its
    first observation."""
    return m.get("valid_from") or m["observed_at"]


def recency(m, bound):
    """For ordering competing values: a stated ``valid_from``; else the
    latest observation of the statement visible at ``bound``. A statement
    repeated after a competing one (A, then B, then A again) is the later
    statement; see store ``observations``."""
    if m.get("valid_from"):
        return m["valid_from"]
    obs = [o for o in m.get("observations") or () if o <= bound]
    return max([m["observed_at"]] + obs)


def assess(memories, as_of, caps=FULL, at=None):
    """Status of one key from its memories (all sharing the key).

    Returns a dict: status (known | inferred | uncertain | conflicting |
    unknown), value, and the ids in each role: established, superseded,
    conflicting, weak, denied, expired, not_yet_observed, not_yet_valid,
    open_questions.
    """
    at = at or as_of
    roles = {r: [] for r in ("established", "superseded", "conflicting",
                             "weak", "denied", "expired", "not_yet_observed",
                             "not_yet_valid", "open_questions")}
    visible = []
    for m in memories:
        if caps["visibility"] and m["observed_at"] > as_of:
            roles["not_yet_observed"].append(m["id"])
        else:
            visible.append(m)
    retired = set()
    if caps["supersession"]:
        retired = {m["supersedes"] for m in visible if m.get("supersedes")}
    denied_values = set()
    if caps["modality"]:
        denied_values = {norm(m.get("value")) for m in visible
                         if m["modality"] == "denied" and m.get("value")}
    candidates = []
    for m in visible:
        if m["kind"] == "open_question":
            roles["open_questions"].append(m["id"])
        elif m["id"] in retired:
            roles["superseded"].append(m["id"])
        elif m["modality"] == "denied":
            roles["denied"].append(m["id"])
        elif caps["modality"] and m["modality"] in WEAK:
            roles["weak"].append(m["id"])
        elif caps["modality"] and norm(m.get("value")) in denied_values:
            roles["denied"].append(m["id"])
        elif caps["supersession"] and effective(m) > at:
            roles["not_yet_valid"].append(m["id"])
        elif caps["supersession"] and m.get("valid_to") and \
                m["valid_to"] <= at:
            roles["expired"].append(m["id"])
        elif not m.get("value"):
            roles["weak"].append(m["id"])      # a key without a value
        else:
            candidates.append(m)
    out_assumption = None
    if caps["supersession"] and candidates:
        bound = min(as_of, at)
        top = max(recency(m, bound) for m in candidates)
        for m in candidates:
            if recency(m, bound) < top:
                roles["superseded"].append(m["id"])
        winners = [m for m in candidates if recency(m, bound) == top]
        losers = [m for m in candidates if recency(m, bound) < top and
                  norm(m["value"]) not in {norm(w["value"]) for w in winners}]
        if losers and not any(w.get("valid_from") for w in winners):
            # replaced only because it was said later, with no stated
            # change date: an assumption the caller should see
            out_assumption = "later_statement_replaces_earlier"
        else:
            out_assumption = None
    else:
        out_assumption = None
        winners = candidates
    values = sorted({norm(m["value"]) for m in winners})
    out = {"value": None, "roles": roles}
    if out_assumption:
        out["assumption"] = out_assumption
    if len(values) > 1:
        if caps["conflict"]:
            roles["conflicting"] = [m["id"] for m in winners]
            out["status"] = "conflicting"
            out["candidates"] = sorted({m["value"] for m in winners})
            return out
        winners.sort(key=lambda m: (m["observed_at"], m["id"]), reverse=True)
        winners = [m for m in winners if norm(m["value"]) ==
                   norm(winners[0]["value"])]
    if winners:
        roles["established"] = [m["id"] for m in winners]
        out["value"] = winners[0]["value"]
        stated = any(m["basis"] == "stated" for m in winners)
        out["status"] = "known" if stated else "inferred"
        return out
    if roles["weak"] or roles["open_questions"]:
        out["status"] = "uncertain"
    elif roles["denied"]:
        out["status"] = "unknown"
        out["note"] = "only denials are recorded"
    else:
        out["status"] = "unknown"
    return out


def check_premise(assessment, presumed, caps=FULL):
    """``holds``, ``false`` or ``unverifiable`` for a presupposed value."""
    if not caps["premise"] or presumed is None:
        return None
    if assessment["status"] in ("known", "inferred"):
        return "holds" if norm(assessment["value"]) == norm(presumed) \
            else "false"
    return "unverifiable"


def group(memories):
    """Split memories into {key: [memories]} and unstructured ones."""
    keyed, loose = {}, []
    for m in memories:
        k = key_of(m)
        if k is None:
            loose.append(m)
        else:
            keyed.setdefault(k, []).append(m)
    return keyed, loose
