"""Queries: evidence (default), text; verification of reader answers.

* ``evidence``: no generation. Returns the retrieved memories grouped by
  structured key, each key assessed by the epistemic contract, plus
  unstructured evidence. This is the mode for an external intelligence
  (Lisa).
* ``text``: the selected memories are delivered as text to the local
  reader, which answers; the answer is then verified.

Verification (``none``, ``light``, ``contract``) reports outcomes next to
the reader's answer. It never replaces the answer, and a reader failure
is never reported as an answer.
"""

import re
import time

from ivik_alpha import epistemic
from ivik_alpha import telemetry as tel
from ivik_alpha.retrieval import retrieve
from ivik_alpha.store import StoreError, norm, now, ts

MODES = ("evidence", "text", "neural", "compare")
VERIFY_LEVELS = ("none", "light", "contract")
_ID = re.compile(r"\bm_[0-9a-f]{12}\b")
_ABSTAIN = re.compile(
    r"\b(do not know|don't know|not (?:mentioned|stated|specified|provided|"
    r"recorded|known|contain(?:ed)?|include(?:d)?|available)|no (?:information|"
    r"record|mention|data)|cannot (?:determine|be determined|be answered|"
    r"say|tell)|unknown|unclear|not sure|(?:does|do) not (?:say|state|"
    r"mention|contain|provide|specify|include|indicate))\b", re.I)
ROLE_ORDER = ("established", "conflicting", "weak", "denied",
              "open_questions", "superseded", "expired", "not_yet_valid",
              "not_yet_observed")


class Unavailable(RuntimeError):
    """The requested backend cannot serve now (maps to HTTP 503)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _mentions(text, value):
    v = norm(value)
    return bool(v) and re.search(r"(^|\W)%s($|\W)" % re.escape(v),
                                 norm(text) or "") is not None


_NEG = re.compile(r"\b(not|never|no longer|didn't|did not|isn't|is not|"
                  r"wasn't|was not|doesn't|does not|incorrect|false|"
                  r"actually|rather than|instead)\b", re.I)


def rejects_premise(answer, presumed, established):
    """The answer denies ``presumed`` (a negation in a sentence that names
    it) or states the established value without the presumed one."""
    for sent in re.split(r"(?<=[.!?;])\s+", answer):
        if _mentions(sent, presumed) and _NEG.search(sent):
            return True
    return bool(established) and _mentions(answer, established) and \
        not _mentions(answer, presumed)


def evidence(store, req, caps=epistemic.FULL):
    question = req.get("question")
    subject, attribute = req.get("subject"), req.get("attribute")
    if not question and not subject:
        raise StoreError("give a question, or a subject (and attribute)")
    as_of = ts(req.get("as_of"), "as_of") or now()
    at = ts(req.get("at"), "at") or as_of
    memories = store.all_active()
    hits = retrieve(memories, question, subject, attribute)
    score = {m["id"]: s for m, s, _ in hits}
    why = {m["id"]: w for m, _, w in hits}
    keyed, loose = epistemic.group([m for m, _, _ in hits])
    assessments = []
    for k, members in keyed.items():
        a = epistemic.assess(members, as_of, caps, at)
        a["subject"], a["attribute"] = members[0]["subject"], members[0]["attribute"]
        a["memories"] = sorted(m["id"] for m in members)
        a["score"] = max(score[m["id"]] for m in members)
        queried = bool(subject and attribute and k == (norm(subject),
                                                       norm(attribute)))
        a["queried"] = queried
        if queried and req.get("presumed") is not None:
            a["premise"] = {"presumed": req["presumed"],
                            "result": epistemic.check_premise(
                                a, req["presumed"], caps)}
        assessments.append(a)
    assessments.sort(key=lambda a: (-a["queried"], -a["score"], a["memories"]))
    by_id = {m["id"]: m for m, _, _ in hits}
    status = "evidence" if hits else "unknown"
    if subject and attribute:
        q = [a for a in assessments if a["queried"]]
        status = q[0]["status"] if q else "unknown"
        if q and q[0].get("premise", {}).get("result") == "false":
            status = "false_premise"
    for a in assessments:
        a["score"] = None if a["score"] == float("inf") else round(a["score"], 3)
    return {
        "as_of": as_of, "at": at, "status": status,
        "assessments": assessments,
        "unstructured": [
            {"id": m["id"], "score": round(score[m["id"]], 3)
             if score[m["id"]] != float("inf") else None} for m in
            sorted(loose, key=lambda m: -score[m["id"]])],
        "memories": {i: {k: m[k] for k in (
            "id", "version", "kind", "text", "subject", "attribute", "value",
            "modality", "basis", "observed_at", "valid_from", "valid_to",
            "supersedes")} | {"retrieved_by": why[i]} for i, m in by_id.items()},
    }


def select_for_reader(ev, limit):
    """Up to ``limit`` memories for a reader. Units (one per structured
    key, one per unstructured memory) are ranked by relevance, the
    queried key first; within a key, memories go in epistemic-role order
    (established and conflicting first, superseded last). Returns
    (ids, withheld)."""
    units = []
    for a in ev["assessments"]:
        rank = {r: n for n, r in enumerate(ROLE_ORDER)}
        members = sorted(((rank[r], i) for r, ids in a["roles"].items()
                          for i in ids))
        s = float("inf") if a["queried"] or a["score"] is None else a["score"]
        units.append((s, [i for _, i in members]))
    for u in ev["unstructured"]:
        units.append((float("inf") if u["score"] is None else u["score"],
                      [u["id"]]))
    units.sort(key=lambda u: -u[0])
    ids = list(dict.fromkeys(i for _, members in units for i in members))
    return ids[:limit], ids[limit:]


def parse_answer(text):
    body, _, sources = text.rpartition("Sources:")
    if not _:
        body, sources = text, ""
    cited = list(dict.fromkeys(_ID.findall(sources) or _ID.findall(text)))
    body = body.strip() or text.strip()
    first = re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0]
    return body, cited, bool(_ABSTAIN.search(first))


def verify(level, answer, cited, abstained, delivered, ev, as_of):
    """Checks on a reader answer. Returns {level, outcome, checks}.
    outcome: pass | fail | disagrees | not_applicable | not_checked."""
    if level == "none":
        return {"level": level, "outcome": "not_checked", "checks": []}
    checks, mems = [], ev["memories"]

    def add(name, ok, **kw):
        checks.append(dict(check=name, ok=ok, **kw))
    stray = [c for c in cited if c not in delivered]
    add("citations_delivered", not stray, undelivered=stray)
    if not abstained:
        add("answer_cites_source", bool(cited))
    late = [c for c in cited if c in mems and mems[c]["observed_at"] > as_of]
    add("citations_visible", not late, not_yet_observed=late)
    if level == "contract":
        for a in ev["assessments"]:
            if not set(a["memories"]) & set(delivered):
                continue
            used = {}
            for role, ids in a["roles"].items():
                for i in ids:
                    v = mems[i].get("value")
                    if v and _mentions(answer, v):
                        used.setdefault(role, set()).add(v)
            key = "%s / %s" % (a["subject"], a["attribute"])
            if a["status"] == "conflicting" and not abstained:
                picked = used.get("conflicting", set())
                add("conflict_not_resolved_silently", len(picked) != 1,
                    key=key, candidates=a.get("candidates"))
            bad = {r: sorted(v) for r, v in used.items()
                   if r not in ("established", "conflicting")}
            if abstained:          # mentioning a weak value while abstaining
                bad = {}           # is reporting it, not asserting it
            if bad and not used.get("established"):
                add("uses_only_established_values", False, key=key,
                    values_by_role=bad)
            elif used.get("established"):
                add("uses_only_established_values", True, key=key)
            premise_false = a.get("premise", {}).get("result") == "false"
            if a.get("queried") and not abstained and a["status"] in (
                    "known", "inferred") and not premise_false and \
                    not _mentions(answer, a["value"]):
                add("states_established_value", False, key=key,
                    established=a["value"], severity="disagreement")
            if abstained and a.get("queried", True):
                consistent = premise_false or a["status"] not in (
                    "known", "inferred")
                add("abstention_consistent", consistent, key=key,
                    status=a["status"],
                    **({} if consistent else {"severity": "disagreement"}))
            if premise_false and not abstained:
                ok = rejects_premise(answer, a["premise"]["presumed"],
                                     a["value"])
                add("rejects_false_premise", ok, key=key,
                    presumed=a["premise"]["presumed"], established=a["value"])
    failed = [c for c in checks if not c["ok"] and
              c.get("severity") != "disagreement"]
    disagree = [c for c in checks if not c["ok"] and
                c.get("severity") == "disagreement"]
    contract_checks = [c for c in checks if c["check"] not in (
        "citations_delivered", "answer_cites_source", "citations_visible")]
    if failed:
        outcome = "fail"
    elif disagree:
        outcome = "disagrees"
    elif level == "contract" and not contract_checks:
        outcome = "not_applicable"   # nothing structured to check against
    else:
        outcome = "pass"
    return {"level": level, "outcome": outcome, "checks": checks}


def _values_mentioned(answer, ev, delivered):
    vals = set()
    for i in delivered:
        v = ev["memories"][i].get("value")
        if v and _mentions(answer, v):
            vals.add(norm(v))
    return sorted(vals)


def _deliver(kind, reader, neural, ev, ids, withheld, q, cfg, level):
    """One reader pass (text or neural) over the same selection."""
    deadline = time.monotonic() + cfg["request_timeout_s"]
    mems = [ev["memories"][i] for i in ids]
    with tel.span("reader." + kind, backend=kind,
                  **{"memories.delivered": len(ids),
                     "memories.withheld": len(withheld)}) as sp:
        if kind == "text":
            from ivik_alpha.reader import render_memory
            with reader.turn():
                gen = reader.answer_text([render_memory(m) for m in mems],
                                         q, deadline)
        else:
            gen = neural.answer(mems, q, deadline)
        body, cited, abstained = parse_answer(gen["text"])
        sp.set(abstained=abstained, truncated=gen["truncated"],
               timed_out=gen["timed_out"], ttft_s=gen["ttft_s"],
               tokens_per_s=gen["tok_per_s"],
               **{"tokens.prompt": gen["prompt_tokens"],
                  "tokens.new": gen["new_tokens"]})
    tel.record("reader_ttft", gen["ttft_s"], backend=kind)
    tel.record("reader_duration", gen["total_s"], backend=kind)
    tel.record("reader_tps", gen["tok_per_s"], backend=kind)
    tel.count("reader_tokens", gen["new_tokens"], backend=kind)
    tel.count("reader_answers", backend=kind, abstained=abstained,
              truncated=gen["truncated"], timed_out=gen["timed_out"])
    rd = {"delivery": kind, "answer": body, "raw": gen["text"],
          "cited": cited, "abstained": abstained, "delivered": ids,
          "withheld": withheld,
          **{k: gen[k] for k in ("ttft_s", "total_s", "new_tokens",
                                 "tok_per_s", "prompt_tokens", "timed_out",
                                 "truncated")}}
    if kind == "neural":
        rd["prepare_s"] = gen["prepare_s"]
        rd["artifacts"] = gen["artifacts"]
        rd["identity"] = neural.identity
    with tel.span("verify", backend=kind, verify=level) as sp:
        v = verify(level, body, cited, abstained, ids, ev, ev["as_of"])
        sp.set(outcome=v["outcome"])
    tel.count("verification", backend=kind, verify=level,
              outcome=v["outcome"])
    return rd, v


def _require(reader, neural, mode):
    if reader is None or reader.state != "ready":
        raise Unavailable("reader_not_ready", "local reader is %s" % (
            "disabled" if reader is None else reader.state))
    if mode in ("neural", "compare") and (neural is None or
                                          neural.state != "ready"):
        raise Unavailable("neural_not_ready", "neural backend is %s" % (
            "disabled" if neural is None else neural.state))


def run(store, reader, cfg, req, neural=None):
    mode = req.get("mode") or "evidence"
    if mode not in MODES:
        raise StoreError("mode must be one of %s" % ", ".join(MODES))
    level = req.get("verify") or "contract"
    if level not in VERIFY_LEVELS:
        raise StoreError("verify must be one of %s" % ", ".join(VERIFY_LEVELS))
    t0 = time.perf_counter()
    caps = dict(epistemic.FULL)
    for c in req.get("disable_capabilities") or []:      # research only
        if c not in caps:
            raise StoreError("unknown capability %s" % c)
        caps[c] = False
    if mode != "evidence":
        _require(reader, neural, mode)
    with tel.span("evidence", mode=mode) as sp:
        ev = evidence(store, req, caps)
        sp.set(status=ev["status"], assessments=len(ev["assessments"]),
               **{"memories.retrieved": len(ev["memories"]),
                  "capabilities.ablated": any(not v for v in caps.values())})
    tel.count("query_status", mode=mode, status=ev["status"])
    out = {"mode": mode, "status": ev["status"], "evidence": ev,
           "generation": store.generation()}
    if any(not v for v in caps.values()):
        out["disabled_capabilities"] = [c for c, v in caps.items() if not v]
    if mode != "evidence":
        limit = min(int(req.get("limit") or cfg["max_memories_per_query"]),
                    cfg["max_memories_per_query"])
        ids, withheld = select_for_reader(ev, limit)
        q = req.get("question") or "What is recorded about %s%s?" % (
            req.get("subject"), (" (" + req["attribute"] + ")")
            if req.get("attribute") else "")
        q = "%s (Answer for %s.)" % (q, ev["at"][:10])
        kinds = ["text", "neural"] if mode == "compare" else [mode]
        runs = {}
        for kind in kinds:
            runs[kind] = _deliver(kind, reader, neural, ev, ids, withheld, q,
                                  cfg, level)
        if mode == "compare":
            out["readers"] = {k: v[0] for k, v in runs.items()}
            out["verifications"] = {k: v[1] for k, v in runs.items()}
            t, n = runs["text"][0], runs["neural"][0]
            vt = _values_mentioned(t["answer"], ev, ids)
            vn = _values_mentioned(n["answer"], ev, ids)
            out["comparison"] = {
                "matched": {"delivered": ids, "question": q},
                "same_abstention": t["abstained"] == n["abstained"],
                "values_text": vt, "values_neural": vn,
                "same_values": vt == vn,
                "verification": {k: v[1]["outcome"] for k, v in runs.items()},
                "ttft_s": {k: v[0]["ttft_s"] for k, v in runs.items()},
                "total_s": {k: v[0]["total_s"] for k, v in runs.items()},
                "note": "one matched pair; not evidence of superiority",
            }
        else:
            out["reader"], out["verification"] = runs[mode]
    out["elapsed_s"] = round(time.perf_counter() - t0, 3)
    return out
