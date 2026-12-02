"""Persistent registry: run directories and registry.jsonl."""

import json
import os
import re


def home():
    return os.environ.get("IVIK_HOME") or os.path.join(os.getcwd(), ".ivik_home")


def next_run_id(base):
    runs = os.path.join(base, "runs")
    top = 0
    if os.path.isdir(runs):
        for entry in os.listdir(runs):
            m = re.fullmatch(r"run-(\d{4,})", entry)
            if m:
                top = max(top, int(m.group(1)))
    return "run-%04d" % (top + 1)


def run_dir(base, run_id):
    return os.path.join(base, "runs", run_id)


def record_result(base, run_id, result):
    """Write result.json and append the identical line to registry.jsonl."""
    line = json.dumps(result, sort_keys=True) + "\n"
    path = os.path.join(run_dir(base, run_id), "result.json")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(line)
    with open(os.path.join(base, "registry.jsonl"), "a", encoding="utf-8") as handle:
        handle.write(line)
    return path


def read_registry(base):
    path = os.path.join(base, "registry.jsonl")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(l) for l in handle if l.strip()]


def list_runs(base):
    """Return list of run records sorted by run_id."""
    registry = read_registry(base)
    return sorted(registry, key=lambda r: r.get("run_id", ""))
