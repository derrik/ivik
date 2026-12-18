"""Paths, sets, the frozen split and its test lock.

Test questions are readable only when R8_UNLOCK_TEST holds the sha256 of
PREREGISTRATION.md beside this package, and that file exists. Ingestion
code never imports the question loaders (see corpus.py).
"""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("R8_HOME", Path.home() / ".local/share/ivik-research/008"))
SRC = HOME / "src" / "huggingface_recall-eval"
SPLIT = HERE / "split" / "split.json"
SPLIT_SHA256 = "5e0b3fa5727e92e9a888579aa2f4a9a44505589baa32c6b687c28017d7545bbf"

# set -> (question file, session list), relative to SRC
SETS = {
    "funes-memory": ("funes-memory/questions.jsonl", "funes-memory/sessions.jsonl"),
    "sharegpt-en": ("sharegpt/questions-en.jsonl", "sharegpt/sessions-en.jsonl"),
    "sharegpt-zh": ("sharegpt/questions-zh.jsonl", "sharegpt/sessions-zh.jsonl"),
    "swe-chat-zh": ("swe-chat/questions-zh.jsonl", "swe-chat/sessions-zh.jsonl"),
    "swe-chat-pt": ("swe-chat/questions-pt.jsonl", "swe-chat/sessions-pt.jsonl"),
    "thomasmustier-pi-sessions": ("thomasmustier-pi-sessions/questions.jsonl",
                                  "thomasmustier-pi-sessions/sessions.jsonl"),
}
DEV_SETS = [s for s in SETS if s != "thomasmustier-pi-sessions"]
LANG = {"funes-memory": "en", "sharegpt-en": "en", "sharegpt-zh": "zh", "swe-chat-zh": "zh",
        "swe-chat-pt": "pt", "thomasmustier-pi-sessions": "en"}


class Locked(Exception):
    pass


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def session_list(name):
    """The sessions a set ingests: question-independent."""
    return read_jsonl(SRC / SETS[name][1])


def _split():
    if sha256_file(SPLIT) != SPLIT_SHA256:
        raise Locked("split.json does not match its frozen sha256")
    return json.loads(SPLIT.read_text())["split"]


def _test_unlocked():
    prereg = HERE / "PREREGISTRATION.md"
    key = os.environ.get("R8_UNLOCK_TEST")
    return bool(key) and prereg.exists() and sha256_file(prereg) == key


def questions(name, split="dev"):
    """A set's questions of one half. Test needs the preregistration unlock."""
    if split not in ("dev", "test"):
        raise ValueError(split)
    if split == "test" and not _test_unlocked():
        raise Locked("test questions are locked until preregistration")
    ids = set(_split()[name][split])
    return [q for q in read_jsonl(SRC / SETS[name][0]) if q["id"] in ids]


def scoring_files(name, split="dev"):
    """A question file holding one half, with its session list beside it,
    so the official score.py scores the half and checks the sessions."""
    qs = questions(name, split)
    d = HOME / "scoring" / split / name
    write_jsonl(d / "questions.jsonl", qs)
    write_jsonl(d / "sessions.jsonl", session_list(name))
    return d / "questions.jsonl"
