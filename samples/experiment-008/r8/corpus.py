"""Ingestion input: a set's listed sessions as messages. Question-independent.

The message text is built exactly as recall-eval's baseline.py builds it
(reasoning, content, then each tool call's name and arguments), so every arm
reads the same text as the official baseline.
"""
import bisect
import collections
import json
import pickle
import time

import pyarrow.parquet as pq

from .common import HOME, SRC, session_list

SELF = "huggingface/recall-eval"


def text_of(message):
    """baseline.py's text_of, verbatim."""
    parts = [message.get("reasoning_content"), message.get("content")]
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        parts += [function.get("name"), function.get("arguments")]
    return "\n".join(p if isinstance(p, str) else json.dumps(p, ensure_ascii=False) for p in parts if p)


def _project(meta):
    for k in ("repo_id", "cwd", "workdir"):
        v = meta.get(k)
        if v:
            v = str(v).replace("\\/", "/").rstrip("/")
            return v.split("/")[-1].split("-dev-")[-1] if k != "repo_id" else v
    return None


def _sessions(listed):
    from huggingface_hub import hf_hub_download
    files = collections.defaultdict(set)
    for e in listed:
        files[e["repo"], e["revision"], e["path"]].add(e["session_id"])
    for (repo, revision, path), ids in files.items():
        local = (SRC / path) if (repo == SELF and revision is None) else hf_hub_download(
            repo, path, revision=revision, repo_type="dataset")
        cols = ["session_id", "messages", "metadata", "sent_at", "harness"]
        t = pq.read_table(local, columns=cols, filters=[("session_id", "in", sorted(ids))])
        found = t.column("session_id").to_pylist()
        if sorted(found) != sorted(ids):
            raise SystemExit(f"{repo}/{path}: holds {len(found)} of {len(ids)} sessions listed")
        for row in t.to_pylist():
            meta = row["metadata"]
            meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
            yield repo, row, meta


class Corpus:
    """Messages of a set. Rows are parallel lists; `row[(sid, pos)]` finds one."""

    def __init__(self, name, sid, pos, role, text, ex_start, ex_end, sessions):
        self.name, self.sid, self.pos, self.role, self.text = name, sid, pos, role, text
        self.ex_start, self.ex_end, self.sessions = ex_start, ex_end, sessions
        self.row = {(s, p): i for i, (s, p) in enumerate(zip(sid, pos))}

    def __len__(self):
        return len(self.sid)

    def chars(self, s, p):
        i = self.row.get((s, p))
        return len(self.text[i]) if i is not None else 0


def build(name):
    t0, c0 = time.time(), time.process_time()
    sid, pos, role, text, ex_start, ex_end, sessions = [], [], [], [], [], [], {}
    for order, (repo, row, meta) in enumerate(_sessions(session_list(name))):
        msgs = [json.loads(m) for m in row["messages"]]
        s = row["session_id"]
        project = _project(meta) or repo.split("/")[-1]
        sessions[s] = {"project": project, "sent_at": row["sent_at"], "harness": row["harness"],
                       "n": len(msgs), "repo": repo}
        users = [i for i, m in enumerate(msgs) if m.get("role") == "user"]
        for i, m in enumerate(msgs):
            k = bisect.bisect_right(users, i)
            sid.append(s)
            pos.append(i)
            role.append(m.get("role"))
            text.append(text_of(m))
            ex_start.append(users[k - 1] if k else -1)
            ex_end.append(users[k] if k < len(users) else len(msgs))
    c = Corpus(name, sid, pos, role, text, ex_start, ex_end, sessions)
    cost = {"step": "corpus", "wall_s": round(time.time() - t0, 1),
            "cpu_s": round(time.process_time() - c0, 1), "messages": len(c),
            "sessions": len(sessions), "chars": sum(map(len, text))}
    return c, cost


def load(name):
    path = HOME / "cache" / "corpus" / f"{name}.pkl"
    if path.exists():
        with open(path, "rb") as f:
            return pickle.load(f)
    c, cost = build(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(c, f, protocol=pickle.HIGHEST_PROTOCOL)
    from .costs import record
    record(name, cost)
    return c
