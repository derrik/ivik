"""Authoritative knowledge store (SQLite, WAL, synchronous=FULL).

A memory is one statement (``text``) with optional structured fields
(``subject``, ``attribute``, ``value``) that the epistemic contract can
reason over, a modality, a basis, validity times and provenance.

Lifecycle guarantees:

* **Acknowledged means durable.** Every mutation is one transaction,
  committed before the call returns.
* **Idempotent ingestion.** Each submission carries an idempotency key
  (or one is derived from its source and content). A replayed key
  returns the outcome first recorded for it.
* **Deduplication.** A submission equal to an active memory (same
  normalised text or same structured key and value, same modality) is
  merged into it as extra provenance, not stored twice.
* **Forgetting.** Deletion removes the memory, its revisions, its
  provenance and its compile jobs, and records a *tombstone* holding no
  content: only salted hashes of the content, the structured key and the
  source references. Automatic re-ingestion is suppressed when it
  replays a deleted source, or when it was observed before the deletion
  and matches the deleted content or key. A statement observed after the
  deletion is new knowledge: it is accepted and linked to the tombstone
  ("restates a forgotten memory"). A tombstone with ``block_future``
  also suppresses later automatic statements about the same subject and
  attribute until the block is lifted; explicit (user-requested) adds
  are never blocked.
"""

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading

KINDS = ("fact", "preference", "decision", "experience", "correction",
         "open_question")
MODALITIES = ("asserted", "hedged", "reported", "disputed", "denied")
BASES = ("stated", "inferred")
ORIGINS = ("explicit", "automatic")
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY, version INTEGER NOT NULL, kind TEXT NOT NULL,
    text TEXT NOT NULL, text_norm TEXT NOT NULL,
    subject TEXT, attribute TEXT, value TEXT,
    subject_key TEXT, attribute_key TEXT, value_key TEXT,
    modality TEXT NOT NULL, basis TEXT NOT NULL, origin TEXT NOT NULL,
    valid_from TEXT, valid_to TEXT, observed_at TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    supersedes TEXT, restates_tombstone TEXT);
CREATE INDEX IF NOT EXISTS memories_key
    ON memories (subject_key, attribute_key);
CREATE INDEX IF NOT EXISTS memories_norm ON memories (text_norm);
CREATE TABLE IF NOT EXISTS sources (
    memory_id TEXT NOT NULL, idem_hash TEXT NOT NULL, system TEXT,
    ref TEXT, actor TEXT, origin TEXT NOT NULL, observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL, outcome TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sources_memory ON sources (memory_id);
CREATE TABLE IF NOT EXISTS revisions (
    memory_id TEXT NOT NULL, version INTEGER NOT NULL, snapshot TEXT NOT NULL,
    changed_at TEXT NOT NULL, change TEXT NOT NULL,
    PRIMARY KEY (memory_id, version));
CREATE TABLE IF NOT EXISTS tombstones (
    id TEXT PRIMARY KEY, memory_id TEXT NOT NULL, deleted_at TEXT NOT NULL,
    reason TEXT NOT NULL, actor TEXT, block_future INTEGER NOT NULL,
    block_lifted_at TEXT, content_hash TEXT NOT NULL, key_hash TEXT,
    block_hash TEXT, source_hashes TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ingest_log (
    idem_hash TEXT PRIMARY KEY, outcome TEXT NOT NULL, memory_id TEXT,
    tombstone_id TEXT, reason TEXT, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS compile_queue (
    memory_id TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, error TEXT,
    enqueued_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY (memory_id, version));
"""


class StoreError(ValueError):
    """Invalid request (maps to HTTP 400)."""


class NotFound(KeyError):
    """Unknown memory or tombstone (maps to HTTP 404)."""


# -- normalisation and time ----------------------------------------------------
def norm(text):
    if text is None:
        return None
    t = " ".join(str(text).casefold().split())
    return re.sub(r"[.!?;:,]+$", "", t).strip() or None


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ts(value, field="time"):
    """Canonical UTC ISO-8601 (sortable as text). Accepts a date
    (YYYY-MM-DD) or a datetime with or without offset (naive = UTC)."""
    if value is None or value == "":
        return None
    s = str(value).strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            d = dt.datetime.strptime(s, "%Y-%m-%d").replace(
                tzinfo=dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise StoreError("%s is not an ISO-8601 date or time: %r" % (field, s))


def _new_id(prefix):
    return prefix + secrets.token_hex(6)


# -- store -----------------------------------------------------------------------
class Watch:
    """Deletions observed during one in-flight query (``Store.watch``)."""

    def __init__(self):
        self.deleted = set()
        self.event = threading.Event()
        self._ids = set()
        self._lock = threading.Lock()

    def notify(self, deleted):
        with self._lock:
            self.deleted.update(deleted)
            if self._ids & self.deleted:
                self.event.set()

    def watch_ids(self, ids):
        with self._lock:
            self._ids = set(ids)
            if self._ids & self.deleted:
                self.event.set()

    def hit(self, ids):
        with self._lock:
            return sorted(set(ids) & self.deleted)


class Store:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False,
                                  isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.on_forget = []          # callbacks(memory_id) for derived data
        self._watches = set()        # in-flight queries (see watch)
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA foreign_keys=ON")
            # forgetting is a hard delete: zero freed content, and (see
            # delete) checkpoint the WAL so old page images do not linger
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.executescript(SCHEMA)
            if self._meta("schema_version") is None:
                self._set_meta("schema_version", str(SCHEMA_VERSION))
                self._set_meta("salt", secrets.token_hex(16))
                self._set_meta("generation", "0")
        self.salt = self._meta("salt")

    @contextlib.contextmanager
    def watch(self):
        """Track deletions while a query is in flight. Register before
        reading evidence; set ``ids`` once the delivered memories are
        known. ``deleted`` collects every memory forgotten meanwhile;
        ``event`` is set when one of ``ids`` is."""
        w = Watch()
        with self.lock:
            self._watches.add(w)
        try:
            yield w
        finally:
            with self.lock:
                self._watches.discard(w)

    def close(self):
        with self.lock:
            self.db.close()

    # meta
    def _meta(self, key):
        row = self.db.execute("SELECT value FROM meta WHERE key=?",
                              (key,)).fetchone()
        return row["value"] if row else None

    def _set_meta(self, key, value):
        self.db.execute("INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT"
                        "(key) DO UPDATE SET value=excluded.value",
                        (key, value))

    def generation(self):
        """Bumped by every mutation: derived caches key on it."""
        with self.lock:
            return int(self._meta("generation"))

    def _bump(self):
        self._set_meta("generation", str(self.generation() + 1))

    def _h(self, *parts):
        data = "\x1f".join("" if p is None else str(p) for p in parts)
        return hashlib.sha256((self.salt + "\x1e" + data).encode()).hexdigest()

    # -- validation -------------------------------------------------------------
    def _clean(self, m):
        if not isinstance(m, dict):
            raise StoreError("a memory must be a JSON object")
        text = m.get("text")
        if not isinstance(text, str) or not text.strip():
            raise StoreError("text is required")
        out = {"text": " ".join(text.split())}
        out["kind"] = m.get("kind") or "fact"
        out["modality"] = m.get("modality") or "asserted"
        out["basis"] = m.get("basis") or "stated"
        out["origin"] = m.get("origin") or "automatic"
        for field, allowed in (("kind", KINDS), ("modality", MODALITIES),
                               ("basis", BASES), ("origin", ORIGINS)):
            if out[field] not in allowed:
                raise StoreError("%s must be one of %s" % (
                    field, ", ".join(allowed)))
        for field in ("subject", "attribute", "value"):
            v = m.get(field)
            out[field] = " ".join(str(v).split()) if v not in (None, "") else None
        if out["attribute"] and not out["subject"]:
            raise StoreError("attribute requires subject")
        out["valid_from"] = ts(m.get("valid_from"), "valid_from")
        out["valid_to"] = ts(m.get("valid_to"), "valid_to")
        out["observed_at"] = ts(m.get("observed_at"), "observed_at") or now()
        src = m.get("source") or {}
        if not isinstance(src, dict):
            raise StoreError("source must be an object")
        out["source"] = {"system": src.get("system"), "ref": src.get("ref"),
                         "actor": src.get("actor")}
        out["supersedes"] = m.get("supersedes")
        out["id"] = m.get("id")
        key = m.get("idempotency_key")
        if key is None:
            key = "|".join(str(x) for x in (
                out["source"]["system"], out["source"]["ref"], norm(text),
                norm(out["subject"]), norm(out["attribute"]),
                norm(out["value"]), out["modality"], out["valid_from"],
                out["id"]))
        out["idem_hash"] = self._h("idem", key)
        return out

    def _hashes(self, rec):
        content = self._h("content", norm(rec["text"]))
        key = block = None
        if rec.get("subject") and rec.get("attribute"):
            block = self._h("block", norm(rec["subject"]), norm(rec["attribute"]))
            if rec.get("value"):
                key = self._h("key", norm(rec["subject"]),
                              norm(rec["attribute"]), norm(rec["value"]))
        return content, key, block

    def _source_hash(self, system, ref):
        return self._h("source", system, ref) if ref else None

    # -- add / revise -------------------------------------------------------------
    def add(self, memory):
        """Acquire or revise one memory. Returns
        ``{outcome, id, version, replayed, ...}`` with outcome one of
        added, revised, merged, suppressed."""
        m = self._clean(memory)
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                result = self._add(m)
                self.db.execute("COMMIT")
                return result
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def _log(self, m, outcome, memory_id=None, tomb=None, reason=None):
        self.db.execute(
            "INSERT INTO ingest_log VALUES (?, ?, ?, ?, ?, ?)",
            (m["idem_hash"], outcome, memory_id, tomb, reason, now()))

    def _add(self, m):
        prior = self.db.execute("SELECT * FROM ingest_log WHERE idem_hash=?",
                                (m["idem_hash"],)).fetchone()
        if prior is not None:
            out = {"outcome": prior["outcome"], "replayed": True,
                   "id": prior["memory_id"]}
            if prior["outcome"] in ("deleted", "suppressed"):
                out.update(outcome="suppressed", id=None,
                           reason=prior["reason"] or "source_deleted",
                           tombstone=prior["tombstone_id"])
            return out
        content_h, key_h, block_h = self._hashes(m)
        src_h = self._source_hash(m["source"]["system"], m["source"]["ref"])
        restates = None
        if not m["id"]:
            for t in self.db.execute("SELECT * FROM tombstones "
                                     "ORDER BY deleted_at"):
                same = content_h == t["content_hash"] or (
                    key_h is not None and key_h == t["key_hash"])
                if src_h and src_h in json.loads(t["source_hashes"]):
                    reason = "source_deleted"
                elif (m["origin"] == "automatic" and t["block_future"]
                      and not t["block_lifted_at"] and block_h
                      and block_h == t["block_hash"]):
                    reason = "blocked"
                elif (m["origin"] == "automatic" and same
                      and m["observed_at"] <= t["deleted_at"]):
                    reason = "observed_before_deletion"
                else:
                    if same:
                        restates = t["id"]
                    continue
                self._log(m, "suppressed", None, t["id"], reason)
                self._bump()
                return {"outcome": "suppressed", "id": None, "reason": reason,
                        "tombstone": t["id"], "replayed": False}
        if m["supersedes"]:
            if not self._row(m["supersedes"]):
                raise NotFound("supersedes: unknown memory %s" % m["supersedes"])
        if m["id"]:
            return self._revise(m)
        dup = self._duplicate(m)
        if dup is not None:
            self._source(dup["id"], m, "merged")
            self._log(m, "merged", dup["id"])
            self._bump()
            return {"outcome": "merged", "id": dup["id"],
                    "version": dup["version"], "replayed": False}
        mid = _new_id("m_")
        t = now()
        self.db.execute(
            "INSERT INTO memories VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
            " ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, m["kind"], m["text"], norm(m["text"]), m["subject"],
             m["attribute"], m["value"], norm(m["subject"]),
             norm(m["attribute"]), norm(m["value"]), m["modality"],
             m["basis"], m["origin"], m["valid_from"], m["valid_to"],
             m["observed_at"], t, t, m["supersedes"], restates))
        self._snapshot(mid, "add")
        self._source(mid, m, "added")
        self._enqueue(mid, 1)
        self._log(m, "added", mid)
        self._bump()
        out = {"outcome": "added", "id": mid, "version": 1, "replayed": False}
        if restates:
            out["restates_forgotten"] = self._tomb_public(restates)
        return out

    def _duplicate(self, m):
        if m["subject"] and m["attribute"] and m["value"]:
            row = self.db.execute(
                "SELECT * FROM memories WHERE subject_key=? AND attribute_key=?"
                " AND value_key=? AND modality=? AND kind=? AND "
                "IFNULL(valid_from,'')=IFNULL(?,'')",
                (norm(m["subject"]), norm(m["attribute"]), norm(m["value"]),
                 m["modality"], m["kind"], m["valid_from"])).fetchone()
            if row:
                return row
        return self.db.execute(
            "SELECT * FROM memories WHERE text_norm=? AND modality=? AND kind=?"
            " AND IFNULL(subject_key,'')=IFNULL(?,'') AND "
            "IFNULL(attribute_key,'')=IFNULL(?,'') AND "
            "IFNULL(valid_from,'')=IFNULL(?,'')",
            (norm(m["text"]), m["modality"], m["kind"], norm(m["subject"]),
             norm(m["attribute"]), m["valid_from"])).fetchone()

    def _revise(self, m):
        row = self._row(m["id"])
        if row is None:
            raise NotFound("unknown memory %s" % m["id"])
        version = row["version"] + 1
        self.db.execute(
            "UPDATE memories SET version=?, kind=?, text=?, text_norm=?, "
            "subject=?, attribute=?, value=?, subject_key=?, attribute_key=?, "
            "value_key=?, modality=?, basis=?, valid_from=?, valid_to=?, "
            "observed_at=?, updated_at=?, supersedes=? WHERE id=?",
            (version, m["kind"], m["text"], norm(m["text"]), m["subject"],
             m["attribute"], m["value"], norm(m["subject"]),
             norm(m["attribute"]), norm(m["value"]), m["modality"],
             m["basis"], m["valid_from"], m["valid_to"], m["observed_at"],
             now(), m["supersedes"], m["id"]))
        self._snapshot(m["id"], "revise")
        self._source(m["id"], m, "revised")
        self.db.execute("DELETE FROM compile_queue WHERE memory_id=?",
                        (m["id"],))
        self._enqueue(m["id"], version)
        self._log(m, "revised", m["id"])
        self._bump()
        for fn in self.on_forget:            # old artifacts are obsolete
            fn(m["id"])
        return {"outcome": "revised", "id": m["id"], "version": version,
                "replayed": False}

    def _snapshot(self, mid, change):
        row = self._row(mid)
        snap = {k: row[k] for k in (
            "kind", "text", "subject", "attribute", "value", "modality",
            "basis", "valid_from", "valid_to", "observed_at", "supersedes")}
        self.db.execute("INSERT INTO revisions VALUES (?, ?, ?, ?, ?)",
                        (mid, row["version"], json.dumps(snap), now(), change))

    def _source(self, mid, m, outcome):
        s = m["source"]
        self.db.execute(
            "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, m["idem_hash"], s["system"], s["ref"], s["actor"],
             m["origin"], m["observed_at"], now(), outcome))

    def _enqueue(self, mid, version):
        t = now()
        self.db.execute(
            "INSERT OR IGNORE INTO compile_queue VALUES (?, ?, 'pending', 0, "
            "NULL, ?, ?)", (mid, version, t, t))

    # -- delete -----------------------------------------------------------------
    def delete(self, ids=None, subject=None, attribute=None,
               reason="user_request", actor=None, block_future=False):
        """Forget memories by id, or every memory with a subject (and
        attribute). Returns ``{deleted: [...], tombstones: [...]}``."""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                targets = list(ids or [])
                if subject:
                    q = "SELECT id FROM memories WHERE subject_key=?"
                    args = [norm(subject)]
                    if attribute:
                        q += " AND attribute_key=?"
                        args.append(norm(attribute))
                    targets += [r["id"] for r in self.db.execute(q, args)]
                if not targets and not (block_future and subject and attribute):
                    raise StoreError("nothing to delete: give ids or a subject")
                tombs, deleted = [], []
                for mid in dict.fromkeys(targets):
                    row = self._row(mid)
                    if row is None:
                        raise NotFound("unknown memory %s" % mid)
                    tombs.append(self._forget(row, reason, actor, block_future))
                    deleted.append(mid)
                if not deleted:          # a block on a key with no memories
                    tombs.append(self._block_only(subject, attribute, reason,
                                                  actor))
                self._bump()
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            if deleted:      # drop pre-delete page images from the WAL
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            for w in list(self._watches):
                w.notify(deleted)
        for mid in deleted:
            for fn in self.on_forget:
                fn(mid)
        return {"deleted": deleted, "tombstones": tombs}

    def _forget(self, row, reason, actor, block_future):
        mid = row["id"]
        content_h, key_h, block_h = self._hashes(dict(row))
        srcs = [self._source_hash(r["system"], r["ref"]) for r in
                self.db.execute("SELECT system, ref FROM sources WHERE "
                                "memory_id=?", (mid,))]
        tid = _new_id("t_")
        self.db.execute(
            "INSERT INTO tombstones VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?)",
            (tid, mid, now(), reason, actor, int(bool(block_future)),
             content_h, key_h, block_h,
             json.dumps(sorted({s for s in srcs if s}))))
        for table in ("memories", "revisions", "sources", "compile_queue"):
            col = "id" if table == "memories" else "memory_id"
            self.db.execute("DELETE FROM %s WHERE %s=?" % (table, col), (mid,))
        self.db.execute("UPDATE memories SET supersedes=NULL WHERE "
                        "supersedes=?", (mid,))
        self.db.execute("UPDATE ingest_log SET outcome='deleted', "
                        "tombstone_id=?, reason='source_deleted' WHERE "
                        "memory_id=?", (tid, mid))
        return tid

    def _block_only(self, subject, attribute, reason, actor):
        tid = _new_id("t_")
        block_h = self._h("block", norm(subject), norm(attribute))
        self.db.execute(
            "INSERT INTO tombstones VALUES (?, '', ?, ?, ?, 1, NULL, '', NULL,"
            " ?, '[]')", (tid, now(), reason, actor, block_h))
        return tid

    def lift_block(self, tombstone_id):
        with self.lock:
            cur = self.db.execute(
                "UPDATE tombstones SET block_lifted_at=? WHERE id=? AND "
                "block_future=1 AND block_lifted_at IS NULL",
                (now(), tombstone_id))
            if cur.rowcount == 0:
                raise NotFound("no active block %s" % tombstone_id)
            self._bump()
        return {"lifted": tombstone_id}

    # -- read -----------------------------------------------------------------
    def _row(self, mid):
        return self.db.execute("SELECT * FROM memories WHERE id=?",
                               (mid,)).fetchone()

    @staticmethod
    def public(row):
        return {k: row[k] for k in (
            "id", "version", "kind", "text", "subject", "attribute", "value",
            "modality", "basis", "origin", "valid_from", "valid_to",
            "observed_at", "created_at", "updated_at", "supersedes")}

    def _tomb_public(self, tid):
        t = self.db.execute("SELECT * FROM tombstones WHERE id=?",
                            (tid,)).fetchone()
        if t is None:
            return None
        return {"tombstone": t["id"], "deleted_at": t["deleted_at"],
                "reason": t["reason"]}

    def get(self, mid):
        with self.lock:
            row = self._row(mid)
            return self.public(row) if row else None

    def all_active(self):
        """Every memory, with ``observations``: the observation times of
        every submission that added or merged into it (a statement made
        again later is observed again)."""
        with self.lock:
            obs = {}
            for r in self.db.execute(
                    "SELECT memory_id, observed_at FROM sources WHERE "
                    "outcome IN ('added', 'merged', 'revised')"):
                obs.setdefault(r[0], set()).add(r[1])
            out = []
            for r in self.db.execute(
                    "SELECT * FROM memories ORDER BY created_at, id"):
                m = self.public(r)
                m["observations"] = sorted(obs.get(m["id"], ()))
                out.append(m)
            return out

    def inspect(self, mid):
        with self.lock:
            row = self._row(mid)
            if row is None:
                raise NotFound("unknown memory %s" % mid)
            out = self.public(row)
            out["revisions"] = [
                {"version": r["version"], "change": r["change"],
                 "changed_at": r["changed_at"],
                 "snapshot": json.loads(r["snapshot"])}
                for r in self.db.execute(
                    "SELECT * FROM revisions WHERE memory_id=? ORDER BY "
                    "version", (mid,))]
            out["provenance"] = [
                {k: r[k] for k in ("system", "ref", "actor", "origin",
                                   "observed_at", "received_at", "outcome")}
                for r in self.db.execute(
                    "SELECT * FROM sources WHERE memory_id=? ORDER BY "
                    "received_at", (mid,))]
            out["superseded_by"] = [r["id"] for r in self.db.execute(
                "SELECT id FROM memories WHERE supersedes=?", (mid,))]
            out["restates_forgotten"] = (self._tomb_public(
                row["restates_tombstone"]) if row["restates_tombstone"]
                else None)
            out["compile"] = [
                {"version": r["version"], "state": r["state"],
                 "attempts": r["attempts"], "error": r["error"]}
                for r in self.db.execute(
                    "SELECT * FROM compile_queue WHERE memory_id=?", (mid,))]
            return out

    def list(self, kind=None, subject=None, attribute=None, modality=None,
             limit=50, offset=0):
        q, args = "SELECT * FROM memories WHERE 1=1", []
        for col, v in (("kind", kind), ("subject_key", norm(subject)),
                       ("attribute_key", norm(attribute)),
                       ("modality", modality)):
            if v:
                q += " AND %s=?" % col
                args.append(v)
        q += " ORDER BY created_at DESC, id LIMIT ? OFFSET ?"
        args += [int(limit), int(offset)]
        with self.lock:
            rows = [self.public(r) for r in self.db.execute(q, args)]
            total = self.db.execute(
                q.replace("SELECT *", "SELECT COUNT(*) AS n").split(
                    " ORDER BY")[0], args[:-2]).fetchone()["n"]
        return {"memories": rows, "total": total, "limit": int(limit),
                "offset": int(offset)}

    def stats(self):
        with self.lock:
            q = self.db.execute
            by_kind = {r["kind"]: r["n"] for r in q(
                "SELECT kind, COUNT(*) AS n FROM memories GROUP BY kind")}
            by_mod = {r["modality"]: r["n"] for r in q(
                "SELECT modality, COUNT(*) AS n FROM memories GROUP BY "
                "modality")}
            queue = {r["state"]: r["n"] for r in q(
                "SELECT state, COUNT(*) AS n FROM compile_queue GROUP BY state")}
            return {
                "memories": sum(by_kind.values()), "by_kind": by_kind,
                "by_modality": by_mod,
                "tombstones": q("SELECT COUNT(*) AS n FROM tombstones")
                .fetchone()["n"],
                "active_blocks": q("SELECT COUNT(*) AS n FROM tombstones "
                                   "WHERE block_future=1 AND block_lifted_at "
                                   "IS NULL").fetchone()["n"],
                "compile_queue": queue, "generation": self.generation(),
                "db_bytes": os.path.getsize(self.path)
                if os.path.exists(self.path) else 0}

    def export(self):
        """Authoritative knowledge as JSON-serialisable records: memories
        with revisions and provenance, plus content-free tombstones."""
        with self.lock:
            ids = [r["id"] for r in self.db.execute(
                "SELECT id FROM memories ORDER BY created_at, id")]
            out = [dict(self.inspect(i), record="memory") for i in ids]
            for t in self.db.execute("SELECT * FROM tombstones ORDER BY "
                                     "deleted_at"):
                out.append({"record": "tombstone", "id": t["id"],
                            "deleted_at": t["deleted_at"],
                            "reason": t["reason"],
                            "block_future": bool(t["block_future"]),
                            "block_lifted_at": t["block_lifted_at"]})
            return out

    # -- compile queue (durable; drained by the neural worker) -------------
    def recover_compile_queue(self):
        """Jobs left 'running' by an interrupted process go back to
        'pending'. Returns how many were recovered."""
        with self.lock:
            return self.db.execute(
                "UPDATE compile_queue SET state='pending', updated_at=? "
                "WHERE state='running'", (now(),)).rowcount

    def claim_compile(self):
        """The oldest pending job, marked running, with its memory; or
        None."""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                job = self.db.execute(
                    "SELECT q.memory_id, q.version, q.attempts FROM "
                    "compile_queue q JOIN memories m ON m.id=q.memory_id AND "
                    "m.version=q.version WHERE q.state='pending' ORDER BY "
                    "q.enqueued_at, q.rowid LIMIT 1").fetchone()
                if job is None:
                    self.db.execute("COMMIT")
                    return None
                self.db.execute(
                    "UPDATE compile_queue SET state='running', attempts="
                    "attempts+1, updated_at=? WHERE memory_id=? AND "
                    "version=?", (now(), job["memory_id"], job["version"]))
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            return {"memory": self.public(self._row(job["memory_id"])),
                    "attempts": job["attempts"] + 1}

    def finish_compile(self, mid, version, ok=True, error=None,
                       max_attempts=3):
        """Mark a job done, or failed (retried while attempts remain).
        A job whose memory was deleted or revised meanwhile is gone and
        this is a no-op."""
        with self.lock:
            if ok:
                state = "done"
            else:
                row = self.db.execute(
                    "SELECT attempts FROM compile_queue WHERE memory_id=? "
                    "AND version=?", (mid, version)).fetchone()
                state = "failed" if row is None or \
                    row["attempts"] >= max_attempts else "pending"
            self.db.execute(
                "UPDATE compile_queue SET state=?, error=?, updated_at=? "
                "WHERE memory_id=? AND version=?",
                (state, (error or "")[:300] or None, now(), mid, version))
            return state

    def is_current(self, mid, version):
        with self.lock:
            row = self.db.execute("SELECT version FROM memories WHERE id=?",
                                  (mid,)).fetchone()
            return row is not None and row["version"] == version

    def active_versions(self):
        with self.lock:
            return {r["id"]: r["version"] for r in self.db.execute(
                "SELECT id, version FROM memories")}

    def integrity(self):
        with self.lock:
            return self.db.execute("PRAGMA integrity_check").fetchone()[0]
