"""Ingestion and query cost records, one JSON line per measured step."""
import json
import platform
import time

from .common import HOME


def record(name, cost):
    path = HOME / "costs" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    cost = dict(cost, set=name, at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                host=platform.node())
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(cost) + "\n")


def read(name):
    path = HOME / "costs" / f"{name}.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
