"""IVIK Alpha step 0: CPU feasibility spike for the 006.7 C2 neural path.

Runs the unmodified 006.7 Engine and C2 compiler on CPU (CUDA hidden),
verifies checkpoint identities, compiles six fictional memories and
answers questions with text, C2-neural and untrained-modular delivery,
under the trained header and a neutral memory-reader header.
Prints one JSON line per measurement; nothing here is hardcoded output.
"""
import os
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import hashlib, json, resource, subprocess, sys, time

THREADS = int(os.environ.get("SPIKE_THREADS", "4"))
import torch
torch.set_num_threads(THREADS)
torch.cuda.synchronize = lambda *a, **k: None      # CPU port: no-op
assert not torch.cuda.is_available()

EXP = os.path.expanduser("~/Code/ivik/samples/experiment-006.7")
sys.path.insert(0, EXP)
import screen  # noqa: E402
import engine as E  # noqa: E402
import interfaces  # noqa: E402

MODEL = os.path.expanduser("~/.local/share/ivik/exp0066/models/qwen3-4b-instruct-2507")
JOINT = os.path.expanduser("~/.local/share/ivik/exp0067/joint.pt")
META = json.load(open(JOINT + ".json"))
MAX_NEW = int(os.environ.get("SPIKE_MAX_NEW", "160"))


def rss_gib():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 2**20


def peak_gib():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20


def gpu_mib():
    out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                          "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout
    return sum(int(l.split(",")[1]) for l in out.splitlines()
               if l.split(",")[0].strip() == str(os.getpid()))


def emit(**kw):
    kw.update(rss_gib=round(rss_gib(), 2), peak_gib=round(peak_gib(), 2))
    print(json.dumps(kw), flush=True)


MEMORIES = [
    "Marlo Venn's favourite tea is smoked lapsang.",
    "Marlo Venn lives in the harbour town of Quessel.",
    "Quessel is a town on the island of Dravik.",
    "Marlo Venn's sister is called Ilsa Venn.",
    "Ilsa Venn works as a lighthouse keeper.",
    "In March, Marlo Venn decided to stop drinking coffee.",
]
QUESTIONS = [
    ("What is Marlo Venn's favourite tea?", "smoked lapsang"),
    ("On which island does Marlo Venn live?", "Dravik"),
    ("What does Marlo Venn's sister do for work?", "lighthouse keeper"),
    ("What is Marlo Venn's favourite ice cream?", "(not in memory)"),
]
HEADERS = {
    "trained": screen.SYSTEM,
    "memory": ("You answer questions using the provided documents. If the "
               "documents do not contain the answer, say you do not know. "
               "Answer briefly."),
}

t0 = time.perf_counter()
eng = E.Engine(MODEL, device="cpu")
emit(event="model_loaded", seconds=round(time.perf_counter() - t0, 1),
     threads=THREADS, dtype=str(next(eng.model.parameters()).dtype),
     device=str(next(eng.model.parameters()).device), gpu_mib=gpu_mib())

t0 = time.perf_counter()
pd = eng.parameter_digest()
emit(event="backbone_digest", seconds=round(time.perf_counter() - t0, 1),
     match=pd == META["parameter_sha256"])

t0 = time.perf_counter()
c2 = interfaces.load(eng, "modular", JOINT)
c2_id = c2.identity()
emit(event="compiler_loaded", seconds=round(time.perf_counter() - t0, 1),
     compiler_sha_match=c2_id["sha256"] == META["compiler_sha256"],
     file_sha256=c2_id["file_sha256"], parameters=c2_id["parameters"])

for hname, system in HEADERS.items():
    screen.SYSTEM = system
    eng.layout = screen.Layout(eng.tok)
    eng._header = None
    t0 = time.perf_counter()
    eng.header_kv()
    emit(event="header", header=hname, tokens=len(eng.layout.header_ids),
         seconds=round(time.perf_counter() - t0, 2))
    arts = {}
    for arm in ("c2", "untrained"):
        arts[arm] = []
        for m in MEMORIES:
            t0 = time.perf_counter()
            if arm == "c2":
                kv, start = c2.compile_doc(m)
            else:
                kv, start = eng.compile_doc(m), len(eng.layout.header_ids)
            arts[arm].append((kv, start))
            emit(event="compile", header=hname, arm=arm,
                 tokens=len(eng.layout.doc_ids(m)),
                 seconds=round(time.perf_counter() - t0, 3),
                 kv_mib=round(E.Engine.nbytes(kv) / 2**20, 2))
    for q, expected in QUESTIONS:
        q_ids = eng.layout.question_ids(q)
        ids, _ = eng.bundle_ids(MEMORIES)
        full = ids + q_ids
        for arm in ("text", "c2", "untrained"):
            t0 = time.perf_counter()
            past = None
            if arm != "text":
                past = (c2.assemble(arts["c2"]) if arm == "c2"
                        else eng.assemble_at(arts["untrained"]))
            asm = time.perf_counter() - t0
            text, ttft, total, n = eng.generate(full, past=past, max_new=MAX_NEW)
            emit(event="answer", header=hname, arm=arm, question=q,
                 expected=expected, assemble_s=round(asm, 3),
                 prompt_tokens=len(full), ttft_s=round(ttft, 2),
                 total_s=round(total, 2), new_tokens=n,
                 tok_per_s=round((n - 1) / max(total - ttft, 1e-6), 2),
                 answer=text.strip()[-300:], gpu_mib=gpu_mib())
emit(event="done")
