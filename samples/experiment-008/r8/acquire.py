"""Factor K: knowledge acquisition at ingestion (005G.2 moved to real traces).

A local LLM reads one exchange at a time (a user turn and everything until
the next user turn) and writes claims: decisions, findings, outcomes, changes
and answers, each self-contained and citing the message positions it rests on.

Question-independent by construction: this module never imports or reads a
question file. Replies are cached per exchange window (keyed by prompt
version and window content), so runs resume and later experiments reuse them.
The coder server is shared: before each call we yield while another client's
request is in flight, and pause while anvil runs anything on the local `pi`
harness.
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request

from .common import HOME

URL = os.environ.get("R8_LLM_URL", "http://127.0.0.1:8082")
PROMPT_VERSION = "r8-acquire-v1"
WINDOW_TOKENS = 6000
MAX_TOKENS = 2000
PER_MESSAGE = {"user": 4000, "assistant": 4000, "tool": 400, "system": 0, "developer": 0}
CJK = re.compile("[぀-ヿ㐀-䶿一-鿿豈-﫿]")

SYSTEM = """You build a long-term memory of past coding-agent sessions and programming chats.
You read one exchange: a user's turn and the assistant's work until the next user turn. Each message
is numbered [position] and labelled by role.

Record what someone might need to recall about this exchange weeks later, as claims:
- decision: a choice, approval, rejection or ruling the user stated, including picking one of the
  assistant's proposals; say what was chosen, in full words, not "option 2" or "yes".
- finding: what an investigation, explanation, measurement or review concluded.
- outcome: the result of a test, build, CI run, benchmark, deployment or command that mattered.
- change: what was implemented, fixed or changed, and why.
- answer: what an assistant reply gave in response to a request (code, explanation, design).

Rules:
- Each statement must stand alone: name the project, component, PR, file or tool it is about, and
  resolve references such as "it", "that", "the second approach" to what they mean.
- Keep the specific names, numbers, versions, errors and identifiers that make it findable.
- Only record what the exchange says. Mark proposals that were not accepted as "proposed", and
  uncertain or hedged conclusions as "uncertain".
- Write each statement in the language the user writes in.
- sources: the positions of the messages that state it, the most direct first.
- Skip routine tool chatter. Record at most 12 claims; an exchange with nothing worth recalling
  has none."""

SCHEMA = {
    "type": "object",
    "properties": {"claims": {"type": "array", "maxItems": 12, "items": {
        "type": "object",
        "properties": {
            "kind": {"enum": ["decision", "finding", "outcome", "change", "answer"]},
            "status": {"enum": ["stated", "proposed", "rejected", "uncertain"]},
            "subject": {"type": "string"},
            "statement": {"type": "string"},
            "sources": {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 6},
        },
        "required": ["kind", "status", "subject", "statement", "sources"],
    }}},
    "required": ["claims"],
}


def prompt_sha():
    return hashlib.sha256(json.dumps([PROMPT_VERSION, SYSTEM, SCHEMA, PER_MESSAGE, WINDOW_TOKENS],
                                     sort_keys=True).encode()).hexdigest()[:16]


def est_tokens(text):
    cjk = len(CJK.findall(text))
    return cjk + (len(text) - cjk) // 4 + 1


def render(c, i):
    role = c.role[i] or "?"
    cap = PER_MESSAGE.get(role, 400)
    t = c.text[i]
    if not cap or not t:
        return None
    if len(t) > cap:
        t = t[:cap] + f" […{len(c.text[i]) - cap} more chars]"
    return f"[{c.pos[i]}] {role}: {t}"


def exchanges(c):
    """(session, first row, end row) of every exchange; rows are contiguous per session."""
    out, i, n = [], 0, len(c)
    while i < n:
        if c.ex_start[i] < 0:
            i += 1
            continue
        j = i
        while j < n and c.sid[j] == c.sid[i] and c.ex_start[j] == c.ex_start[i]:
            j += 1
        out.append((c.sid[i], i, j))
        i = j
    return out


def windows(c, ex):
    """Split an exchange into windows under WINDOW_TOKENS; each later window
    repeats the user's turn (shortened) as context."""
    _, a, b = ex
    head = render(c, a) or ""
    parts = [(i, render(c, i)) for i in range(a, b)]
    parts = [(i, p) for i, p in parts if p]
    out, cur, tok = [], [], 0
    for i, p in parts:
        t = est_tokens(p)
        if cur and tok + t > WINDOW_TOKENS:
            out.append(cur)
            ctx = head[:1500] + " […]" if i != a else head
            cur, tok = [(a, ctx)], est_tokens(ctx)
        cur.append((i, p))
        tok += t
    if cur:
        out.append(cur)
    return out


class Cache:
    def __init__(self):
        p = HOME / "cache" / "acquire" / f"{prompt_sha()}.sqlite"
        p.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(p)
        self.db.execute("CREATE TABLE IF NOT EXISTS r (key TEXT PRIMARY KEY, setname TEXT, sid TEXT, "
                        "first INTEGER, last INTEGER, reply TEXT, meta TEXT)")

    def get(self, key):
        r = self.db.execute("SELECT reply, meta FROM r WHERE key=?", (key,)).fetchone()
        return (json.loads(r[0]), json.loads(r[1])) if r else None

    def put(self, key, setname, sid, first, last, reply, meta):
        self.db.execute("INSERT OR REPLACE INTO r VALUES (?,?,?,?,?,?,?)",
                        (key, setname, sid, first, last, json.dumps(reply, ensure_ascii=False), json.dumps(meta)))
        self.db.commit()


# ------------------------------------------------------------- shared GPU

_last_anvil = [0.0, False]


def _anvil_busy_on_local():
    """True when anvil is running something and its config can use the local pi harness."""
    now = time.time()
    if now - _last_anvil[0] < 300:
        return _last_anvil[1]
    busy = False
    try:
        cfg = open(os.path.expanduser("~/.local/share/anvil/config.json")).read()
        uses_local = '"pi"' in cfg
        out = subprocess.run(["anvil", "status", "--all"], capture_output=True, text=True, timeout=60).stdout
        running = sum(int(m) for m in re.findall(r"(\d+) running", out))
        busy = uses_local and running > 0
    except Exception:
        busy = False
    _last_anvil[:] = [now, busy]
    return busy


COOLDOWN_S = 120


def wait_for_gpu(log=print):
    """Block while another client uses the coder or anvil runs on it. After yielding, resume
    only once the server has been idle for COOLDOWN_S, so bursty interactive sessions keep it."""
    waited, idle_since = 0, None
    while True:
        try:
            with urllib.request.urlopen(URL + "/slots", timeout=10) as r:
                slots = json.loads(r.read())
            other = any(s.get("is_processing") for s in slots)
        except (OSError, ValueError):
            other = True
        free = not other and not _anvil_busy_on_local()
        if free and (not waited or (idle_since is not None and time.time() - idle_since >= COOLDOWN_S)):
            if waited:
                log(f"  resumed after yielding {waited}s")
            return waited
        idle_since = (idle_since or time.time()) if free else None
        time.sleep(10)
        waited += 10


def call(user):
    body = {"model": "qwen4-35b-a3b",
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            "temperature": 0, "seed": 0, "max_tokens": MAX_TOKENS, "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "claims", "schema": SCHEMA}}}
    req = urllib.request.Request(URL + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read())
    ms = (time.time() - t0) * 1000
    ch = data["choices"][0]
    u = data.get("usage") or {}
    meta = {"ms": round(ms), "in": u.get("prompt_tokens"), "out": u.get("completion_tokens"),
            "finish": ch.get("finish_reason"), "timings": data.get("timings")}
    return ch["message"]["content"], meta


def validate(reply_text, window_positions):
    """Parsed claims whose sources are messages of the window; counts what was dropped."""
    try:
        claims = json.loads(reply_text)["claims"]
    except (ValueError, KeyError, TypeError):
        return [], {"parse_error": 1}
    kept, bad = [], 0
    for cl in claims:
        src = [s for s in cl.get("sources", []) if s in window_positions]
        if not src or not (cl.get("statement") or "").strip():
            bad += 1
            continue
        kept.append(dict(cl, sources=src))
    return kept, {"claims": len(claims), "dropped": bad}


def acquire(c, exs, log=print):
    """Extract claims for the given exchanges (resumable). Returns per-window records."""
    cache = Cache()
    out = []
    for ex in exs:
        for win in windows(c, ex):
            first, last = win[0][0], win[-1][0]
            user = "\n\n".join(p for _, p in win)
            key = hashlib.sha256(f"{prompt_sha()}|{c.sid[first]}|{user}".encode()).hexdigest()
            hit = cache.get(key)
            tries = 0
            while hit is None:
                yielded = wait_for_gpu(log)
                try:
                    text, meta = call(user)
                except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                    tries += 1
                    if tries >= 5:
                        raise
                    log(f"  call failed ({e}); retrying in 60s")
                    time.sleep(60)
                    continue
                meta["yielded_s"] = yielded
                positions = {c.pos[i] for i, _ in win}
                claims, check = validate(text, positions)
                meta.update(check)
                cache.put(key, c.name, c.sid[first], c.pos[first], c.pos[last], {"claims": claims, "raw": text}, meta)
                hit = ({"claims": claims, "raw": text}, meta)
            reply, meta = hit
            out.append({"sid": c.sid[first], "first": c.pos[first], "last": c.pos[last],
                        "rows": [i for i, _ in win], "claims": reply["claims"], "meta": meta,
                        "est_tokens": sum(est_tokens(p) for _, p in win)})
    return out
