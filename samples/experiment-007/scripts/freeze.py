#!/usr/bin/env python3
"""Write frozen.json: digests of everything the held-out run depends on."""
import hashlib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import run  # noqa: E402

FILES = ["samples/experiment-007/" + f for f in (
    "suite.py", "validate.py", "mechanisms.py", "run.py", "analyze.py",
    "test_suite.py", "scripts/run-detached.sh")] + [
    "ivik/acquisition/schema.py", "ivik/acquisition/clients.py",
    "ivik/llm/prompt.py", "ivik/narrative/benchmark.py",
    "ivik/narrative/render.py", "ivik/narrative/families.py",
    "ivik/narrative/contract.py", "ivik/knowledge/corpus.py",
    "ivik/knowledge/grammar.py", "ivik/pathfinder/rank.py"]


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


out = {"files": {f: sha_file(os.path.join(ROOT, f)) for f in FILES},
       "prompts": run.prompt_digests(),
       "world_args": run.suite.WORLD_ARGS, "per_cell": run.PER_CELL,
       "retrieve_k": run.M.RETRIEVE_K,
       "heldout_seeds": list(range(7301, 7311)),
       "git_head": subprocess.check_output(
           ["git", "-C", ROOT, "rev-parse", "HEAD"]).decode().strip()}
if len(sys.argv) > 1:
    out["model"] = {"path": sys.argv[1], "bytes": os.path.getsize(sys.argv[1]),
                    "sha256": sha_file(sys.argv[1])}
json.dump(out, open(os.path.join(HERE, "frozen.json"), "w"), indent=1)
print(json.dumps(out["prompts"], indent=1))
