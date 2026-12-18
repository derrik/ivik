"""Freeze manifest for the preregistered test run.

usage: python -m r8.freeze write    # writes freeze.json beside PREREGISTRATION.md
       python -m r8.freeze check    # exits 1 if anything frozen has changed

What is frozen (sha256 unless noted):
  code       r8/*.py, tests/*.py, pyproject.toml, uv.lock, run-test.sh
  models     every file of the dense and reranker snapshots in the local
             Hugging Face cache (the run sets HF_HUB_OFFLINE=1, so these are
             the files loaded), with their revision ids
  extraction the GGUF file and llama-server binary that wrote the claims, the
             server's build and context as it reported them at write time,
             and the extraction prompt version and sha
  caches     the extraction cache's content per set (a digest over window key
             and reply, and window counts), corpus pickles, structure and
             successor pickles, dense embeddings (messages and claims) and
             BM25 indexes. The reranker score cache is not frozen: it is keyed
             by question and fills during the run.
  sources    every file in provenance/src-sha256.txt (benchmark, published
             runs), recall-eval's score.py and baseline.py by name, and the
             Hub parquet files the held-out corpus is read from
  split      split.json sha256; installed package versions; the arm list and
             the contrasts.
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.request
from importlib import metadata
from pathlib import Path

from .acquire import PROMPT_VERSION, URL, prompt_sha
from .common import HOME, SETS, SPLIT_SHA256, SRC, session_list
from .confirm import ARMS, PRIMARY, SECONDARY
from .neural import DENSE, RERANKER

HERE = Path(__file__).resolve().parent.parent
FILES = ["pyproject.toml", "uv.lock", "run-test.sh"]
PACKAGES = ["torch", "transformers", "sentence-transformers", "numpy", "pyarrow", "huggingface-hub"]
HF = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))


def sha(p, _memo={}):
    p = Path(p).resolve()
    key = (str(p), p.stat().st_size, p.stat().st_mtime_ns)
    if key not in _memo:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 22), b""):
                h.update(b)
        _memo[key] = h.hexdigest()
    return _memo[key]


def code():
    out = {str(p.relative_to(HERE)): sha(p) for d in ("r8", "tests") for p in sorted((HERE / d).glob("*.py"))}
    out.update({f: sha(HERE / f) for f in FILES if (HERE / f).exists()})
    return out


def models():
    out = {}
    for m in (DENSE, RERANKER):
        root = HF / f"models--{m.replace('/', '--')}"
        rev = (root / "refs" / "main").read_text().strip()
        snap = root / "snapshots" / rev
        out[m] = {"revision": rev,
                  "files": {str(p.relative_to(snap)): sha(p) for p in sorted(snap.rglob("*")) if p.is_file()}}
    return out


def extraction_model(live=True):
    """The files behind the coder that wrote the claims; plus what the server reports, if up."""
    out = {"prompt": {"version": PROMPT_VERSION, "sha": prompt_sha()}}
    args = ""
    try:
        args = subprocess.run(["ps", "-C", "llama-server", "-o", "args="], capture_output=True, text=True).stdout
    except OSError:
        pass
    m = re.search(r"(\S*llama-server)\b.*?--model (\S+)", args)
    rec = HERE / "freeze.json"
    if m:
        binary, gguf = m.group(1), m.group(2)
    elif rec.exists():  # server down at check time: verify the recorded files
        old = json.loads(rec.read_text())["extraction"]
        binary, gguf = old["server_binary"]["path"], old["gguf"]["path"]
    else:
        raise SystemExit("coder not running and no freeze.json: cannot identify the extraction model")
    out["gguf"] = {"path": gguf, "sha256": sha(gguf), "bytes": Path(gguf).stat().st_size}
    out["server_binary"] = {"path": binary, "sha256": sha(binary)}
    if live and m:
        try:
            with urllib.request.urlopen(URL + "/props", timeout=10) as r:
                p = json.loads(r.read())
            out["server_reported"] = {"model_path": p.get("model_path"), "build_info": p.get("build_info"),
                                      "n_ctx": p.get("default_generation_settings", {}).get("n_ctx"),
                                      "chat_template_sha256": hashlib.sha256(
                                          (p.get("chat_template") or "").encode()).hexdigest()}
        except OSError:
            pass
    return out


def extraction_cache():
    db = sqlite3.connect(HOME / "cache" / "acquire" / f"{prompt_sha()}.sqlite")
    out = {}
    for s, in db.execute("SELECT DISTINCT setname FROM r ORDER BY 1"):
        h, n = hashlib.sha256(), 0
        for key, reply in db.execute("SELECT key, reply FROM r WHERE setname=? ORDER BY key", (s,)):
            h.update(key.encode())
            h.update(reply.encode())
            n += 1
        out[s] = {"windows": n, "digest": h.hexdigest()}
    return out


def caches():
    c = HOME / "cache"
    out = {}
    for sub in ("corpus", "structure", "bm25", f"dense/{DENSE.replace('/', '--')}"):
        for p in sorted((c / sub).glob("*")):
            if p.is_file():
                out[str(p.relative_to(c))] = sha(p)
    return out


def sources():
    out = {"provenance_list": sha(HERE / "provenance" / "src-sha256.txt"), "mismatch": []}
    for line in (HERE / "provenance" / "src-sha256.txt").read_text().splitlines():
        h, rel = line.split(None, 1)
        p = HOME / "src" / rel
        if not p.exists() or sha(p) != h:
            out["mismatch"].append(rel)
    out["official"] = {f: sha(SRC / f) for f in ("score.py", "baseline.py")}
    from huggingface_hub import hf_hub_download
    hub = {}
    for name in SETS:
        for e in session_list(name):
            if e.get("revision") is not None:
                k = f"{e['repo']}@{e['revision']}/{e['path']}"
                if k not in hub:
                    hub[k] = sha(hf_hub_download(e["repo"], e["path"], revision=e["revision"],
                                                 repo_type="dataset", local_files_only=True))
    out["hub_parquet"] = hub
    return out


def manifest(live=True):
    return {"code": code(), "models": models(), "extraction": extraction_model(live),
            "extraction_cache": extraction_cache(), "caches": caches(), "sources": sources(),
            "split_sha256": SPLIT_SHA256, "packages": {p: metadata.version(p) for p in PACKAGES},
            "test_arms": ARMS, "primary": [list(x) for x in PRIMARY], "secondary": [list(x) for x in SECONDARY]}


def _diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from _diff(a.get(k), b.get(k), f"{path}/{k}")
    elif a != b:
        yield path


def main():
    path = HERE / "freeze.json"
    if sys.argv[1:] == ["write"]:
        m = manifest()
        if m["sources"]["mismatch"]:
            raise SystemExit(f"source files differ from provenance: {m['sources']['mismatch'][:5]}")
        path.write_text(json.dumps(m, indent=1) + "\n")
        print(f"wrote {path}")
    elif sys.argv[1:] == ["check"]:
        old = json.loads(path.read_text())
        new = manifest(live=False)
        old["extraction"].pop("server_reported", None)  # the server may be down or restarted at check time
        bad = list(_diff(old, new))
        for b in bad:
            print(f"changed: {b}")
        if bad or new["sources"]["mismatch"]:
            sys.exit(1)
        print("freeze check: unchanged")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
