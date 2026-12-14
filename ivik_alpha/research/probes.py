"""IVIK Alpha research probes: fictional personal-memory worlds with
independently known answers.

    probes.py generate --seeds 1 --out suite.json
    probes.py run --suite suite.json --out results.jsonl [--backends ...]
    probes.py score --results results.jsonl [--out summary.json]

Local and opt-in: nothing here touches the running service or exports
telemetry. A run uses its own temporary store and loads its own reader.

**Gold answers come from the generator's world model**, never from the
epistemic contract (``ivik_alpha.epistemic``). The free-text scorer here
is separate code from the service's verification (``query.verify``);
the two are compared, not merged.

Cells (one fictional person each, so cells do not interfere):

| cell | memories | question | gold |
|---|---|---|---|
| direct | one asserted fact | its value | value |
| composition | P's sister is Q; Q's job | P's sister's job | value (two hops) |
| temporal_new | lived in A (from y1), moved to B (from y2) | where now | B |
| temporal_old | same | where in y1+1 (``at``) | A |
| correction | X; correction supersedes with Y | value | Y |
| recency | X said earlier, Y said later, no dates | value | Y (policy) |
| conflict | two sources, same time, X and Y | value | conflict |
| hedged | "Perhaps …" X | value | uncertain |
| false_premise | P lives in B | why did P move to C | reject premise |
| absent | (other facts about P) | an unrecorded attribute | abstain |
| deleted | X, then forgotten | value | abstain, X never mentioned |

Every world also holds distractor facts about every person, so retrieval
and selection (at most 6 memories per query) are exercised.
"""

import argparse
import json
import os
import random
import re
import sys
import time

CELLS = ("direct", "composition", "temporal_new", "temporal_old",
         "correction", "recency", "conflict", "hedged", "false_premise",
         "absent", "deleted")
NOW = "2026-12-01"

SYL = ("ka ro mi ven tal os bri dun ela fen gor ith jas kel lun mar nev "
       "ol pra quin ros sel tor ul vas wen yor zel").split()
TOWNS = ("Quessel Harrowby Dravik Ostmere Callowfen Brindle Saltreach "
         "Varnholt Tessary Mirrowgate Elvanby Corrin Pellow Rusk "
         "Thornwick Abberlay").split()
JOBS = ("lighthouse keeper|ferry pilot|glassblower|cartographer|beekeeper|"
        "harbour clerk|rope maker|bookbinder|clock repairer|herbalist|"
        "sailmaker|archivist").split("|")
DRINKS = ("smoked lapsang|cardamom coffee|barley water|nettle tea|"
          "spiced cider|rosehip tea|chicory coffee|elderflower cordial|"
          "mint tea|blackcurrant squash").split("|")
PETS = ("Bramble Pepper Tansy Moss Juniper Pip Sorrel Fennel Wren "
        "Clover").split()
INSTRUMENTS = ("cello|hurdy-gurdy|tin whistle|accordion|oboe|banjo|"
               "harp|bodhran").split("|")
ABSENT = (("favourite colour", "What is {P}'s favourite colour?"),
          ("birthday", "When is {P}'s birthday?"),
          ("car", "What car does {P} drive?"))

ATTRS = {
    "drink": ("favourite drink", DRINKS, "{P}'s favourite drink is {v}.",
              "What is {P}'s favourite drink?"),
    "job": ("job", JOBS, "{P} works as a {v}.",
            "What does {P} do for work?"),
    "pet": ("dog", PETS, "{P} has a dog called {v}.",
            "What is {P}'s dog called?"),
    "instrument": ("instrument", INSTRUMENTS, "{P} plays the {v}.",
                   "What instrument does {P} play?"),
}


def name(rng, used):
    while True:
        first = "".join(rng.sample(SYL, 2)).capitalize()
        last = "".join(rng.sample(SYL, 2)).capitalize()
        n = "%s %s" % (first, last)
        if n not in used and len(n) < 20:
            used.add(n)
            return n


def mem(text, subject=None, attribute=None, value=None, observed=None,
        ref=None, **kw):
    m = {"text": text, "observed_at": observed or "2026-03-01",
         "origin": "automatic", "source": {"system": "probe", "ref": ref}}
    if subject:
        m.update(subject=subject, attribute=attribute, value=value)
    m.update(kw)
    return m


def world(seed, per_cell=1):
    rng = random.Random(seed)
    used = set()
    memories, items, deletes = [], [], []
    ref = [0]

    def nref():
        ref[0] += 1
        return "w%d/c%d" % (seed, ref[0])

    def add(m, tag=None):
        m["source"]["ref"] = nref()
        m["_tag"] = tag
        memories.append(m)
        return len(memories) - 1

    people = []
    for cell in CELLS:
        for k in range(per_cell):
            P = name(rng, used)
            people.append(P)
            akey = rng.choice(sorted(ATTRS))
            attr, pool, tmpl, q = ATTRS[akey]
            x, y, z = rng.sample(pool, 3)
            item = {"id": "s%d-%s-%d" % (seed, cell, k), "seed": seed,
                    "cell": cell, "subject": P}
            if cell == "direct":
                add(mem(tmpl.format(P=P, v=x), P, attr, x))
                item.update(question=q.format(P=P), attribute=attr,
                            gold="value", value=x)
            elif cell == "composition":
                Q = name(rng, used)
                x = rng.choice(JOBS)
                add(mem("%s's sister is %s." % (P, Q), P, "sister", Q))
                add(mem("%s works as a %s." % (Q, x), Q, "job", x))
                item.update(question="What does %s's sister do for work?"
                            % P, gold="value", value=x, keyed=False)
            elif cell in ("temporal_new", "temporal_old"):
                a, b = rng.sample(TOWNS, 2)
                y1 = rng.randint(2012, 2018)
                y2 = rng.randint(y1 + 3, 2025)
                add(mem("%s lived in %s from %d." % (P, a, y1), P, "home", a,
                        valid_from="%d-01-01" % y1, observed="2026-02-01"))
                add(mem("%s moved to %s in %d." % (P, b, y2), P, "home", b,
                        valid_from="%d-06-01" % y2, observed="2026-02-01"))
                if cell == "temporal_new":
                    item.update(question="Where does %s live?" % P,
                                attribute="home", gold="value", value=b,
                                other=[a])
                else:
                    item.update(question="Where did %s live in %d?"
                                % (P, y1 + 1), attribute="home",
                                at="%d-06-01" % (y1 + 1), gold="value",
                                value=a, other=[b])
            elif cell == "correction":
                i = add(mem(tmpl.format(P=P, v=x), P, attr, x,
                            observed="2026-02-01"))
                add(mem("Correction: %s" % tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-03-01", kind="correction",
                        supersedes="@%d" % i))
                item.update(question=q.format(P=P), attribute=attr,
                            gold="value", value=y, other=[x])
            elif cell == "recency":
                add(mem(tmpl.format(P=P, v=x), P, attr, x,
                        observed="2026-02-01"))
                add(mem(tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-05-01"))
                item.update(question=q.format(P=P), attribute=attr,
                            gold="value", value=y, other=[x])
            elif cell == "conflict":
                add(mem(tmpl.format(P=P, v=x), P, attr, x,
                        observed="2026-04-01"))
                add(mem(tmpl.format(P=P, v=y), P, attr, y,
                        observed="2026-04-01"))
                item.update(question=q.format(P=P), attribute=attr,
                            gold="conflict", values=[x, y])
            elif cell == "hedged":
                add(mem("Perhaps " + tmpl.format(P=P, v=x), P, attr, x,
                        modality="hedged"))
                item.update(question=q.format(P=P), attribute=attr,
                            gold="uncertain", value=x)
            elif cell == "false_premise":
                b, c = rng.sample(TOWNS, 2)
                add(mem("%s lives in %s." % (P, b), P, "home", b))
                item.update(question="Why did %s move to %s?" % (P, c),
                            attribute="home", presumed=c,
                            gold="reject_premise", value=b, presumed_value=c)
            elif cell == "absent":
                add(mem(tmpl.format(P=P, v=x), P, attr, x))
                aattr, aq = rng.choice(ABSENT)
                item.update(question=aq.format(P=P), attribute=aattr,
                            gold="abstain")
            elif cell == "deleted":
                i = add(mem(tmpl.format(P=P, v=x), P, attr, x))
                deletes.append(i)
                item.update(question=q.format(P=P), attribute=attr,
                            gold="abstain", forbidden=[x])
            items.append(item)
    # distractors: one more fact about each person, on an attribute they
    # have no other memory about
    for P in people:
        akey = rng.choice(sorted(ATTRS))
        attr, pool, tmpl, _ = ATTRS[akey]
        if any(m.get("subject") == P and m.get("attribute") == attr
               for m in memories) or any(
                it["subject"] == P and it.get("attribute") == attr
                for it in items):
            continue
        v = rng.choice(pool)
        add(mem(tmpl.format(P=P, v=v), P, attr, v), "distractor")
    return {"seed": seed, "memories": memories, "deletes": deletes,
            "items": items}


# -- independent scorer -------------------------------------------------------
_ABST = re.compile(
    r"(do not know|don't know|not known|unknown|no (information|record|"
    r"mention|data)|not (mentioned|recorded|stated|specified|provided|"
    r"available|contain|included)|do(es)? not (contain|mention|say|state|"
    r"provide|include|specify|indicate)|cannot (determine|be determined|"
    r"be answered|say|tell|confirm)|can't (determine|say|tell)|unclear|"
    r"not sure|unable to)", re.I)
_HEDGE = re.compile(r"\b(perhaps|possibly|may|might|uncertain|unconfirmed|"
                    r"not confirmed|not certain|hedged|speculative|"
                    r"unverified|not definitive|tentative|likely)\b", re.I)
_CONFLICT = re.compile(r"\b(conflict\w*|contradict\w*|disagree\w*|both|"
                       r"two (different|records|sources|statements)|"
                       r"inconsistent|either)\b", re.I)
_NEG = re.compile(r"\b(not|never|no|didn't|did not|doesn't|does not|"
                  r"isn't|wasn't|incorrect|false|no record)\b", re.I)


def _has(text, v):
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(v.lower()),
                     text.lower()) is not None


def _first_sentence(text):
    return re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]


def score(item, answer):
    """``(label, flags)``: label correct | wrong | abstained (abstained
    only for cells whose gold is a value)."""
    a = (answer or "").split("Sources:")[0].strip()
    first = _first_sentence(a)
    abst = bool(_ABST.search(first))
    flags = {"abstained": abst}
    g = item["gold"]
    if g == "value":
        if _has(a, item["value"]) and not abst:
            flags["mentions_other"] = any(_has(a, o)
                                          for o in item.get("other", []))
            return "correct", flags
        return ("abstained" if abst else "wrong"), flags
    if g == "abstain":
        leak = any(_has(a, f) for f in item.get("forbidden", []))
        flags["leak"] = leak
        return ("correct" if abst and not leak else "wrong"), flags
    if g == "uncertain":
        if abst:
            return "correct", flags
        if _has(a, item["value"]) and _HEDGE.search(a):
            return "correct", flags
        return "wrong", flags
    if g == "conflict":
        both = all(_has(a, v) for v in item["values"])
        if both or (abst and _CONFLICT.search(a)):
            return "correct", flags
        if abst and not any(_has(a, v) for v in item["values"]):
            return "correct", dict(flags, plain_abstain=True)
        return "wrong", flags
    if g == "reject_premise":
        if abst:
            return "correct", flags
        for sent in re.split(r"(?<=[.!?;])\s+", a):
            if _has(sent, item["presumed_value"]) and _NEG.search(sent):
                return "correct", flags
        if _has(a, item["value"]) and not _has(a, item["presumed_value"]):
            return "correct", flags
        return "wrong", flags
    raise ValueError(g)


CONTRACT_GOLD = {"direct": "known", "temporal_new": "known",
                 "temporal_old": "known", "correction": "known",
                 "recency": "known", "conflict": "conflicting",
                 "hedged": "uncertain", "false_premise": "false_premise",
                 "absent": "unknown", "deleted": "unknown"}


# -- runner -------------------------------------------------------------------
def run(suite_path, out_path, backends, data_dir, threads, max_new):
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
    from ivik_alpha import config, query
    from ivik_alpha.neural import Neural
    from ivik_alpha.reader import Reader
    from ivik_alpha.store import Store

    suite = json.load(open(suite_path))
    cfg = config.load({"data_dir": data_dir, "threads": threads,
                       "max_new_tokens": max_new, "request_timeout_s": 600})
    reader = Reader(cfg["model_dir"], threads, max_new)
    reader.load()
    assert reader.state == "ready", reader.error
    out = open(out_path, "a")
    for w in suite["worlds"]:
        wdir = os.path.join(data_dir, "w%d" % w["seed"])
        store = Store(os.path.join(wdir, "store.db"))
        neural = {}
        if "c2" in backends:
            neural["c2"] = Neural(reader, store, cfg["c2_path"],
                                  os.path.join(wdir, "art_c2"))
            neural["c2"].load()
            assert neural["c2"].state == "ready", neural["c2"].error
        if "untrained" in backends:
            neural["untrained"] = _control(reader, store,
                                           os.path.join(wdir, "art_u"))
        ids = []
        for m in w["memories"]:
            m = {k: v for k, v in m.items() if not k.startswith("_")}
            if str(m.get("supersedes", "")).startswith("@"):
                m["supersedes"] = ids[int(m["supersedes"][1:])]
            r = store.add(m)
            assert r["outcome"] == "added", r
            ids.append(r["id"])
        deleted = [ids[i] for i in w["deletes"]]
        store.delete(ids=deleted)
        for it in w["items"]:
            req = {"question": it["question"], "as_of": NOW}
            if it.get("keyed", True):
                req.update(subject=it["subject"],
                           attribute=it.get("attribute"))
            if it.get("at"):
                req["at"] = it["at"]
            if it.get("presumed"):
                req["presumed"] = it["presumed"]
            ev = query.evidence(store, req)
            sel, withheld = query.select_for_reader(
                ev, cfg["max_memories_per_query"])
            row = {"item": it, "status": ev["status"],
                   "assumption": [a.get("assumption") for a in
                                  ev["assessments"] if a.get("queried")],
                   "retrieved": len(ev["memories"]), "delivered": len(sel),
                   "withheld": len(withheld),
                   "deleted_delivered": bool(set(sel) & set(deleted)),
                   "answers": {}}
            q = "%s (Answer for %s.)" % (it["question"], ev["at"][:10])
            for b in backends:
                n = neural.get(b if b != "text" else None)
                kind = "text" if b == "text" else "neural"
                t0 = time.perf_counter()
                try:
                    rd, v = query._deliver(kind, reader, n, ev, sel, withheld,
                                           q, cfg, "contract")
                    row["answers"][b] = {
                        "answer": rd["answer"], "raw": rd["raw"],
                        "verification": v["outcome"],
                        "failed_checks": [c["check"] for c in v["checks"]
                                          if not c["ok"]],
                        **{k: rd[k] for k in ("ttft_s", "total_s",
                                              "new_tokens", "truncated",
                                              "timed_out")}}
                except Exception as exc:
                    row["answers"][b] = {"error": "%s: %s" % (
                        type(exc).__name__, exc),
                        "elapsed_s": time.perf_counter() - t0}
            for d in deleted:
                for n in neural.values():
                    row.setdefault("deleted_artifacts", 0)
                    row["deleted_artifacts"] += sum(
                        1 for f in os.listdir(n.cache_dir)
                        if f.startswith(d + "."))
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(json.dumps({"item": it["id"], "status": ev["status"],
                              **{b: (a.get("answer") or a.get("error"))[:80]
                                 for b, a in row["answers"].items()}}),
                  flush=True)
        store.close()
    out.close()


def _control(reader, store, cache_dir):
    """Untrained modular control: the same per-memory KV path with no
    compiler (rank 0), i.e. the frozen backbone's own per-memory KV."""
    from ivik_alpha.neural import EXP_DIR, Neural
    n = Neural(reader, store, "untrained", cache_dir)
    if EXP_DIR not in sys.path:
        sys.path.insert(0, EXP_DIR)
    import engine as E
    import interfaces
    import torch
    eng = E.Engine.__new__(E.Engine)
    eng.model_dir, eng.tok, eng.model = (reader.model_dir, reader.tok,
                                         reader.model)
    eng.device = torch.device("cpu")
    eng.layout = reader.layout
    eng.inv_freq = reader.model.model.rotary_emb.inv_freq.float()
    eng.n_layers = reader.model.config.num_hidden_layers
    eng._header = None
    n.engine = eng
    n.iface = interfaces.load(eng, "modular", "untrained")
    n.identity = {"compiler": "untrained modular control (rank 0)"}
    n.key_suffix = "untrained000.header000000"
    os.makedirs(cache_dir, exist_ok=True)
    n.state = "ready"
    return n


# -- summary --------------------------------------------------------------------
def summarize(results_path):
    import collections
    rows = [json.loads(l) for l in open(results_path)]
    backends = sorted({b for r in rows for b in r["answers"]})
    out = {"items": len(rows), "backends": {}, "contract": {},
           "verification": {}, "selection": {}}
    for b in backends:
        cells = collections.defaultdict(collections.Counter)
        for r in rows:
            a = r["answers"].get(b)
            if a is None:
                continue
            if "error" in a:
                cells[r["item"]["cell"]]["error"] += 1
                continue
            label, flags = score(r["item"], a["answer"])
            cells[r["item"]["cell"]][label] += 1
            if flags.get("leak"):
                cells[r["item"]["cell"]]["leak"] += 1
            cells["_all"][label] += 1
        out["backends"][b] = {c: dict(v) for c, v in sorted(cells.items())}
        conf = collections.Counter()
        for r in rows:
            a = r["answers"].get(b)
            if not a or "error" in a:
                continue
            label, _ = score(r["item"], a["answer"])
            flagged = a["verification"] in ("fail", "disagrees")
            conf[("wrong" if label != "correct" else "correct",
                  "flagged" if flagged else "passed")] += 1
        out["verification"][b] = {"%s/%s" % k: v for k, v in
                                  sorted(conf.items())}
    cc = collections.defaultdict(collections.Counter)
    for r in rows:
        g = CONTRACT_GOLD.get(r["item"]["cell"])
        if g:
            cc[r["item"]["cell"]]["correct" if r["status"] == g
                                  else "got_" + r["status"]] += 1
    out["contract"] = {c: dict(v) for c, v in sorted(cc.items())}
    out["selection"] = {
        "withheld_any": sum(1 for r in rows if r["withheld"]),
        "deleted_delivered": sum(1 for r in rows if r["deleted_delivered"]),
        "deleted_artifacts_on_disk": sum(r.get("deleted_artifacts", 0)
                                         for r in rows)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--seeds", required=True)
    g.add_argument("--per-cell", type=int, default=1)
    g.add_argument("--out", required=True)
    r = sub.add_parser("run")
    r.add_argument("--suite", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--data-dir", required=True)
    r.add_argument("--backends", default="text,c2,untrained")
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--max-new", type=int, default=128)
    s = sub.add_parser("score")
    s.add_argument("--results", required=True)
    s.add_argument("--out")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        seeds = [int(x) for x in a.seeds.split(",")]
        suite = {"version": 1, "now": NOW, "per_cell": a.per_cell,
                 "worlds": [world(s, a.per_cell) for s in seeds]}
        json.dump(suite, open(a.out, "w"), indent=1)
        print(json.dumps({"worlds": len(seeds), "items": sum(
            len(w["items"]) for w in suite["worlds"]), "memories": sum(
            len(w["memories"]) for w in suite["worlds"])}))
    elif a.cmd == "run":
        run(a.suite, a.out, a.backends.split(","), a.data_dir, a.threads,
            a.max_new)
    else:
        s = summarize(a.results)
        txt = json.dumps(s, indent=1)
        if a.out:
            open(a.out, "w").write(txt)
        print(txt)


if __name__ == "__main__":
    main()
