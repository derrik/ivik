"""Reader ablations on probe worlds (Alpha.1 step 4: development).

    ablate.py --suite suite.json --stores DIR --work DIR --out rows.jsonl \\
        --arms ledger_v,ledger_r,... [--items-from results.jsonl.gz]

Each arm changes one thing about what the reader sees, on the identical
evidence and selection as the step-4 run (the archived world stores
are copied; ids are those the readers saw then). Nothing here changes
the service.

Arms (``ARMS``):

* ``base``: as the step-4 run (archived answers stand in for it; rerun
  only to check determinism);
* ``ledger_v`` / ``ledger_r``: the contract's assessment in the live
  prompt, with values / roles only (``ivik_alpha.ledger``);
* ``ledger_only``: the value ledger and **no memories** (text only): the
  control for what the memories add once the ledger states values;
* ``order``: delivery order reversed (most important memory nearest the
  question);
* ``rules``: terse 007-L1 rules in the live prompt;
* ``h0067``: C2 compiled and read under 006.7's own header, with a
  live-prompt format override and ``max_new`` 256 (a header diagnostic,
  not a clean header test: the override is itself a change);
* combinations are written ``a+b`` (e.g. ``ledger_r+rules+order``).

Rows: one per (item, arm, backend), with the raw answer, timing, prompt
tokens, scorer v2 label and verification v2 outcome. Resumable.
"""

import argparse
import gzip
import json
import os
import shutil
import sys
import time

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

PARTS = {"ledger_v", "ledger_r", "rules", "order", "nodocs", "h0067"}
ARMS = {
    "base": [],
    "ledger_v": ["ledger_v"],
    "ledger_r": ["ledger_r"],
    "ledger_only": ["ledger_v", "nodocs"],
    "order": ["order"],
    "rules": ["rules"],
    "h0067": ["h0067"],
}


def parts(arm):
    p = ARMS[arm] if arm in ARMS else arm.split("+")
    bad = set(p) - PARTS
    if bad:
        raise SystemExit("unknown arm part(s): %s" % ", ".join(sorted(bad)))
    return p


def backends_for(arm, wanted):
    p = parts(arm)
    if "nodocs" in p:
        return [b for b in wanted if b == "text"]
    if "h0067" in p:
        return [b for b in wanted if b == "c2"]
    return wanted


class HeaderView:
    """The loaded reader seen through another header (shares weights,
    tokenizer and lock)."""

    def __init__(self, reader, layout):
        self._r, self.layout = reader, layout

    def __getattr__(self, name):
        return getattr(self._r, name)


def c2_under(reader, store, c2_path, cache_dir, layout, tag):
    """The 006.7 C2 compiler bound to ``reader`` with ``layout``'s header
    (the service always uses the alpha header; see neural.load)."""
    from ivik_alpha.neural import EXP_DIR, Neural
    if EXP_DIR not in sys.path:
        sys.path.insert(0, EXP_DIR)
    import engine as E
    import interfaces
    import torch
    view = HeaderView(reader, layout)
    n = Neural(view, store, c2_path, cache_dir)
    eng = E.Engine.__new__(E.Engine)
    eng.model_dir, eng.tok, eng.model = (reader.model_dir, reader.tok,
                                         reader.model)
    eng.device = torch.device("cpu")
    eng.layout = layout
    eng.inv_freq = reader.model.model.rotary_emb.inv_freq.float()
    eng.n_layers = reader.model.config.num_hidden_layers
    eng._header = None
    with reader.turn():
        n.iface = interfaces.load(eng, "modular", c2_path)
    n.engine = eng
    n.identity = {"compiler": "006.7 C2 under header %s" % tag}
    n.key_suffix = "%s.%s" % (n.iface.identity()["sha256"][:12], tag)
    os.makedirs(cache_dir, exist_ok=True)
    n.state = "ready"
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True)
    ap.add_argument("--stores", required=True,
                    help="dir with w<seed>/store.db (copied, not modified)")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--backends", default="text,c2")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--max-new", type=int, default=128)
    ap.add_argument("--fresh-stores", action="store_true",
                    help="build world stores from the suite instead of "
                         "copying archived ones")
    a = ap.parse_args(argv)

    from ivik_alpha import config, ledger, query
    from ivik_alpha.neural import Neural
    from ivik_alpha.reader import Layout, Reader, render_memory
    from ivik_alpha.research import scorer2
    from ivik_alpha.research.replay_verify import request
    from ivik_alpha.store import Store

    arms = a.arms.split(",")
    for arm in arms:
        parts(arm)
    wanted = a.backends.split(",")
    suite = json.load(open(a.suite))
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            r = json.loads(line)
            done.add((r["item"], r["arm"], r["backend"]))
    cfg = config.load({})
    reader = Reader(cfg["model_dir"], a.threads, a.max_new)
    reader.load()
    assert reader.state == "ready", reader.error
    screen = os.path.join(os.path.dirname(__file__), "..", "..", "samples",
                          "experiment-006.7")
    sys.path.insert(0, os.path.abspath(screen))
    import screen as S0067
    layout_0067 = Layout(reader.tok, system=S0067.SYSTEM)
    out = open(a.out, "a")
    for w in suite["worlds"]:
        todo = [(it, arm, b) for it in w["items"] for arm in arms
                for b in backends_for(arm, wanted)
                if (it["id"], arm, b) not in done]
        if not todo:
            continue
        wdir = os.path.join(a.work, "w%d" % w["seed"])
        os.makedirs(wdir, exist_ok=True)
        db = os.path.join(wdir, "store.db")
        if not os.path.exists(db):
            if a.fresh_stores:
                from ivik_alpha.research.probes2 import build_store
                build_store(Store(db), w).close()
            else:
                shutil.copyfile(os.path.join(a.stores, "w%d" % w["seed"],
                                             "store.db"), db)
        store = Store(db)
        neural = {}
        if any(b == "c2" and "h0067" not in parts(arm) for _, arm, b in todo):
            neural["alpha"] = Neural(reader, store, cfg["c2_path"],
                                     os.path.join(wdir, "art_c2"))
            neural["alpha"].load()
            assert neural["alpha"].state == "ready", neural["alpha"].error
        if any("h0067" in parts(arm) for _, arm, _ in todo):
            neural["0067"] = c2_under(reader, store, cfg["c2_path"],
                                      os.path.join(wdir, "art_c2_0067"),
                                      layout_0067, "hdr0067")
        if any(b == "untrained" for _, _, b in todo):
            from ivik_alpha.research.probes import _control
            neural["untrained"] = _control(reader, store,
                                           os.path.join(wdir, "art_u"))
        for it, arm, b in todo:
            p = parts(arm)
            ev = query.evidence(store, request(it))
            sel, withheld = query.select_for_reader(ev, 6)
            order = list(reversed(sel)) if "order" in p else list(sel)
            pre = []
            if "ledger_v" in p:
                pre.append(ledger.ledger(ev, sel, values=True))
            if "ledger_r" in p:
                pre.append(ledger.ledger(ev, sel, values=False))
            if "rules" in p:
                pre.append(ledger.RULES)
            if "h0067" in p:
                pre.append(ledger.FORMAT_0067)
            preamble = "\n\n".join(x for x in pre if x) or None
            max_new = 256 if "h0067" in p else a.max_new
            q = "%s (Answer for %s.)" % (it["question"], ev["at"][:10])
            mems = [ev["memories"][i] for i in order]
            t0 = time.perf_counter()
            if b == "text":
                docs = [] if "nodocs" in p else [render_memory(m)
                                                 for m in mems]
                with reader.turn():
                    gen = reader.answer_text(docs, q, preamble=preamble,
                                             max_new=max_new)
            else:
                n = neural["0067" if "h0067" in p else
                           ("untrained" if b == "untrained" else "alpha")]
                gen = n.answer(mems, q, preamble=preamble, max_new=max_new)
            delivered = [] if "nodocs" in p else order
            body, cited, abst = query.parse_answer(gen["text"], ev,
                                                   delivered)
            v = query.verify("contract", body, cited, abst, delivered, ev,
                             ev["as_of"])
            label, flags = scorer2.score(it, gen["text"])
            row = {"item": it["id"], "cell": it["cell"], "arm": arm,
                   "backend": b, "raw": gen["text"], "label": label,
                   "verification": v["outcome"],
                   "failed_checks": [c["check"] for c in v["checks"]
                                     if not c["ok"] and
                                     c.get("severity") != "note"],
                   "notes": [c["check"] for c in v["checks"]
                             if not c["ok"] and c.get("severity") == "note"],
                   "delivered": len(delivered),
                   "preamble_chars": len(preamble or ""),
                   "wall_s": round(time.perf_counter() - t0, 3),
                   **{k: gen.get(k) for k in (
                       "ttft_s", "total_s", "new_tokens", "prompt_tokens",
                       "truncated", "timed_out", "prepare_s")}}
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(json.dumps({k: row[k] for k in ("item", "arm", "backend",
                                                  "label", "verification")}
                             | {"answer": body[:70]}), flush=True)
        store.close()
    out.close()


if __name__ == "__main__":
    main()
