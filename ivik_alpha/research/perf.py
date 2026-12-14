"""IVIK Alpha performance benchmark (local, opt-in; own process and store).

    perf.py --out perf.json [--threads 4,8] [--coder-load]

Measures on this machine, with the real reader and 006.7 C2 compiler on
CPU: load time and resident memory; compile latency and artifact size
by memory length; prefill (time to first token) for text and neural
delivery with 1, 3 and 6 memories; decode rate; artifact fetch cost
(RAM, disk, inline compile); 4 vs 8 threads; and optionally the effect
of concurrent load on the GPU coder (only if its single slot is idle
when the segment starts).
"""

import argparse
import json
import os
import statistics
import threading
import time
import urllib.request

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

WORDS = ("harbour lantern ferry glass cartographer rope bellows tide "
         "archive herbal clock sail beacon orchard cellar quay").split()


def memory_text(i, n_words):
    w = [WORDS[(i * 7 + k) % len(WORDS)] for k in range(n_words)]
    return "Note %d: Ilsa Venn keeps a record of the %s." % (i, " ".join(w))


def rss_gib():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return round(int(line.split()[1]) / 2**20, 2)


def med(xs):
    return round(statistics.median(xs), 4)


def coder_idle():
    try:
        with urllib.request.urlopen("http://localhost:8082/slots",
                                    timeout=3) as r:
            return not any(s.get("is_processing") for s in json.load(r))
    except Exception:
        return None


class CoderLoad(threading.Thread):
    """Back-to-back bounded completions to the coder until stopped."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.requests = 0

    def run(self):
        body = json.dumps({"model": "qwen4-35b-a3b", "max_tokens": 200,
                           "messages": [{"role": "user", "content":
                                         "Count slowly from 1 to 300."}]})
        while not self.stop.is_set():
            req = urllib.request.Request(
                "http://localhost:8082/v1/chat/completions",
                data=body.encode(), headers={"Content-Type":
                                             "application/json"})
            try:
                urllib.request.urlopen(req, timeout=120).read()
                self.requests += 1
            except Exception:
                time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--threads", default="4,8")
    ap.add_argument("--coder-load", action="store_true")
    ap.add_argument("--reps", type=int, default=3)
    a = ap.parse_args()
    import torch
    from ivik_alpha import config
    from ivik_alpha.neural import Neural
    from ivik_alpha.reader import Reader, render_memory
    from ivik_alpha.store import Store

    res = {"machine": {"cpu_count": os.cpu_count(),
                       "torch": torch.__version__,
                       "cuda_visible": torch.cuda.is_available()},
           "notes": []}
    cfg = config.load({"data_dir": a.data_dir})
    rss0 = rss_gib()
    reader = Reader(cfg["model_dir"], 4, 64)
    reader.load()
    res["load"] = {"seconds": reader.load_seconds, "rss_before_gib": rss0,
                   "rss_after_gib": rss_gib()}
    store = Store(os.path.join(a.data_dir, "store.db"))
    neural = Neural(reader, store, cfg["c2_path"],
                    os.path.join(a.data_dir, "art"))
    neural.load()
    assert neural.state == "ready", neural.error
    res["load"]["rss_after_neural_gib"] = rss_gib()

    # memories of three lengths
    lengths = {"short": 3, "medium": 25, "long": 90}
    mems = {}
    for lname, nw in lengths.items():
        mems[lname] = []
        for i in range(8):
            r = store.add({"text": memory_text(i + 100 * nw, nw)})
            mems[lname].append(store.get(r["id"]))

    def segment(label):
        out = {}
        # compile latency and size
        comp = {}
        for lname, ms in mems.items():
            times, toks, sizes = [], [], []
            for m in ms[:a.reps + 1]:
                neural.forget(m["id"])
                with reader.turn():
                    t0 = time.perf_counter()
                    kv, _ = neural.compile(m)
                    times.append(time.perf_counter() - t0)
                n = kv[0][0].shape[2]
                toks.append(n)
                sizes.append(sum(k.numel() * k.element_size() * 2
                                 for k, _ in kv))
            comp[lname] = {"tokens": med(toks), "compile_s": med(times[1:]),
                           "kib": round(med(sizes) / 1024, 1),
                           "kib_per_token": round(med(sizes) / 1024 /
                                                  med(toks), 1)}
        out["compile"] = comp
        # prefill (TTFT) text vs neural, k memories of medium length
        q = "What does Ilsa Venn keep a record of?"
        pre = {}
        for k in (1, 3, 6):
            sel = mems["medium"][:k]
            docs = [render_memory(m) for m in sel]
            tt, tn, prep = [], [], []
            for _ in range(a.reps):
                with reader.turn():
                    g = reader.generate(reader.prompt_ids(docs, q),
                                        max_new=1)
                tt.append(g["ttft_s"])
                g = neural.answer(sel, q)          # artifacts in RAM
                tn.append(g["ttft_s"])
                prep.append(g["prepare_s"])
            pre[str(k)] = {"prompt_tokens": len(reader.prompt_ids(docs, q)),
                           "text_ttft_s": med(tt), "neural_ttft_s": med(tn),
                           "neural_prepare_s": med(prep)}
        out["prefill"] = pre
        # decode rate: fixed 48 steps, EOS ignored via a long prompt reply
        with reader.turn():
            ids = reader.prompt_ids([render_memory(m) for m in
                                     mems["short"][:3]],
                                    "List every word in the notes, one per "
                                    "line, then repeat the list.")
            g = reader.generate(ids, max_new=48)
        out["decode"] = {"new_tokens": g["new_tokens"],
                         "tokens_per_s": g["tok_per_s"]}
        # artifact fetch: RAM hit, disk hit, inline compile (6 x medium)
        sel = mems["medium"][:6]
        fetch = {}
        for how in ("ram", "disk", "compiled"):
            if how == "disk":
                with neural.clock:
                    neural.ram.clear()
                    neural.ram_bytes = 0
            if how == "compiled":
                for m in sel:
                    neural.forget(m["id"])
            g = neural.answer(sel, q)
            fetch[how] = {"prepare_s": g["prepare_s"],
                          "artifacts": g["artifacts"]}
        out["fetch_6_medium"] = fetch
        out["coder_idle_at_end"] = coder_idle()
        out["rss_gib"] = rss_gib()
        res[label] = out
        print(json.dumps({label: out}), flush=True)

    threads = [int(t) for t in a.threads.split(",")]
    for t in threads:
        torch.set_num_threads(t)
        reader.threads = t
        res.setdefault("segments", []).append("threads_%d" % t)
        res["coder_idle_before_threads_%d" % t] = coder_idle()
        segment("threads_%d" % t)
    if a.coder_load:
        torch.set_num_threads(threads[0])
        if coder_idle():
            load = CoderLoad()
            load.start()
            time.sleep(3)
            segment("threads_%d_coder_busy" % threads[0])
            load.stop.set()
            load.join(timeout=150)
            res["coder_load_requests"] = load.requests
        else:
            res["notes"].append("coder busy or unreachable: coder-load "
                                "segment skipped")
    json.dump(res, open(a.out, "w"), indent=1)
    store.close()


if __name__ == "__main__":
    main()
