import json, sys, time, collections, torch
sys.path.insert(0, ".")
import realrun, reuse
from engine import Engine
import interfaces as ifaces
acc = collections.Counter(); cnt = collections.Counter()
def wrap(obj, name, label):
    f = getattr(obj, name)
    def g(*a, **k):
        torch.cuda.synchronize(); t = time.perf_counter()
        r = f(*a, **k)
        torch.cuda.synchronize(); acc[label] += time.perf_counter() - t; cnt[label] += 1
        return r
    setattr(obj, name, g)
H6 = "/home/derrik/.local/share/ivik/exp0066"; H7 = "/home/derrik/.local/share/ivik/exp0067"
M = H6 + "/models/qwen3-4b-instruct-2507"
sc = {"stream":"ivik","retriever":"sqlite-bm25","width":24,"mode":"sessions","repeat":0.3,"revise":0.05,"limit":200}
trace = json.load(open(H7 + "/traces/ivik.json")); stream = reuse.build(trace, sc)
texts = {"%d/%s" % (w["seed"], n): d["text"] for w in trace["worlds"] for n, d in w["documents"].items()}
cd = json.load(open("runs/phase2/costmodel.json")); cd["fits"].pop("compile_batched", None); cost = reuse.Cost(cd)
e = Engine(M); comp = ifaces.load(e, "modular", H6 + "/modular.pt").c
wrap(realrun.Store, "moved", "moved"); wrap(realrun, "cat", "cat"); wrap(realrun, "first_token", "first_token")
wrap(e, "encode", "encode"); wrap(e.layout, "doc_ids", "doc_ids"); wrap(e, "bundle_ids", "bundle_ids"); wrap(e, "assemble_at", "assemble"); wrap(comp, "compile_doc", "compile_doc")
for arm in sys.argv[1].split(","):
    realrun.run_arm(e, comp, cost, stream[:2], texts, arm, 1e9, 4e9, False)
    acc.clear(); cnt.clear()
    r = realrun.run_arm(e, comp, cost, stream, texts, arm, 1e9, 4e9, False)
    sim = reuse.simulate(cost, stream, arm, 1e9, 4e9, copy="hf")
    print(arm, "real %.2fs sim %.2fs" % (r["total_s"], sim["total_s"]), {k: "%.2fs/%d" % (v, cnt[k]) for k, v in acc.items()}, flush=True)
    torch.cuda.empty_cache()
