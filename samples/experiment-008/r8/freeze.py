"""Freeze manifest for the preregistered test run.

usage: python -m r8.freeze write    # writes freeze.json beside PREREGISTRATION.md
       python -m r8.freeze check    # exits 1 if anything frozen has changed

Covers the code (r8/, tests/, pyproject.toml, uv.lock, run-test.sh), the
model revisions in the local Hugging Face cache, the extraction prompt, the
split, the installed package versions and the test arm list.
"""
import hashlib
import json
import sys
from importlib import metadata
from pathlib import Path

from .acquire import PROMPT_VERSION, prompt_sha
from .common import SPLIT_SHA256
from .confirm import ARMS, PRIMARY, SECONDARY
from .neural import DENSE, RERANKER

HERE = Path(__file__).resolve().parent.parent
FILES = ["pyproject.toml", "uv.lock", "run-test.sh"]
PACKAGES = ["torch", "transformers", "sentence-transformers", "numpy", "pyarrow", "huggingface-hub"]


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def manifest():
    code = {str(p.relative_to(HERE)): _sha(p) for d in ("r8", "tests") for p in sorted((HERE / d).glob("*.py"))}
    code.update({f: _sha(HERE / f) for f in FILES if (HERE / f).exists()})
    models = {}
    for m in (DENSE, RERANKER):
        ref = Path.home() / ".cache/huggingface/hub" / f"models--{m.replace('/', '--')}" / "refs" / "main"
        models[m] = ref.read_text().strip() if ref.exists() else None
    return {"code": code, "models": models, "extraction_prompt": {"version": PROMPT_VERSION, "sha": prompt_sha()},
            "split_sha256": SPLIT_SHA256, "packages": {p: metadata.version(p) for p in PACKAGES},
            "test_arms": ARMS, "primary": PRIMARY, "secondary": SECONDARY}


def main():
    path = HERE / "freeze.json"
    m = manifest()
    if sys.argv[1:] == ["write"]:
        path.write_text(json.dumps(m, indent=1) + "\n")
        print(f"wrote {path}")
    elif sys.argv[1:] == ["check"]:
        old = json.loads(path.read_text())
        old["primary"] = [tuple(x) for x in old["primary"]]
        old["secondary"] = [tuple(x) for x in old["secondary"]]
        bad = [k for k in m if m[k] != old.get(k)]
        if bad:
            for k in bad:
                if isinstance(m[k], dict):
                    for kk in sorted(set(m[k]) | set(old.get(k, {}))):
                        if m[k].get(kk) != old.get(k, {}).get(kk):
                            print(f"changed: {k}/{kk}")
                else:
                    print(f"changed: {k}")
            sys.exit(1)
        print("freeze check: unchanged")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
