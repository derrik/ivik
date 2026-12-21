"""Authoritative versioned source store for IVIK V0."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Dict, List, Optional, Tuple, Union

from ivik.v0.errors import V0Error

ID_RE = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")
TS_RE = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z\Z")
DATE_RE = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})\Z")
VALID_KINDS = ("document", "conversation")


def utc_now() -> str:
    """Return the current UTC time formatted as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_source_id(source_id: str) -> str:
    if not isinstance(source_id, str) or not ID_RE.match(source_id):
        raise V0Error(f"invalid source id: {source_id}")
    return source_id


def validate_timestamp(value: str) -> str:
    if not isinstance(value, str):
        raise V0Error(f"invalid time: {value}")
    match = TS_RE.match(value)
    if not match:
        raise V0Error(f"invalid time: {value}")
    year, month, day, hour, minute, second = (int(g) for g in match.groups())
    try:
        datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
    except ValueError:
        raise V0Error(f"invalid time: {value}")
    return value


def validate_date(value: str) -> str:
    if not isinstance(value, str):
        raise V0Error(f"invalid date: {value}")
    match = DATE_RE.match(value)
    if not match:
        raise V0Error(f"invalid date: {value}")
    year, month, day = (int(g) for g in match.groups())
    try:
        date(year, month, day)
    except ValueError:
        raise V0Error(f"invalid date: {value}")
    return value


def validate_author(author: str) -> str:
    if (
        not isinstance(author, str)
        or not (1 <= len(author) <= 64)
        or any(ch.isspace() for ch in author)
    ):
        raise V0Error(f"invalid author: {author}")
    return author


def validate_conversation(text: str) -> None:
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        if ": " not in line:
            raise V0Error(f"invalid conversation line {lineno}")
        speaker, turn_text = line.split(": ", 1)
        if not (1 <= len(speaker) <= 64) or not speaker.strip() or not turn_text.strip():
            raise V0Error(f"invalid conversation line {lineno}")


@dataclass(frozen=True)
class RevisionRecord:
    source_id: str
    revision: int
    kind: str
    observed: str
    effective: Optional[str]
    author: Optional[str]
    sha256: str
    bytes: int


@dataclass
class SourceEntry:
    source_id: str
    kind: str
    revisions: List[RevisionRecord] = field(default_factory=list)
    deleted: bool = False
    deleted_at: Optional[str] = None

    @property
    def latest(self) -> RevisionRecord:
        return self.revisions[-1]

    @property
    def revision_count(self) -> int:
        return len(self.revisions)

    def get_revision(self, rev_num: int) -> Optional[RevisionRecord]:
        for rev in self.revisions:
            if rev.revision == rev_num:
                return rev
        return None

    def visible_revision(self, as_of: Optional[str] = None) -> Optional[RevisionRecord]:
        if not self.revisions:
            return None
        if as_of is None:
            return self.revisions[-1]
        chosen: Optional[RevisionRecord] = None
        for rev in self.revisions:
            if rev.observed <= as_of:
                chosen = rev
        return chosen


class SourceStore:
    """Append-only metadata ledger and immutable revision files under IVIK_V0_STORE."""

    def __init__(self, root: Optional[Union[str, Path]] = None):
        if root is None:
            env_root = os.environ.get("IVIK_V0_STORE")
            root = env_root if env_root else "./.ivik_v0"
        self.root_str = str(root)
        self.root = Path(root)
        self.ledger_path = self.root / "ledger.jsonl"
        self.sources_dir = self.root / "sources"
        self.index_dir = self.root / "index"

    def _atomic_write_bytes(self, target: Path, data: bytes) -> None:
        tmp_path: Optional[str] = None
        try:
            os.makedirs(target.parent, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
            except Exception:
                raise
            os.replace(tmp_path, target)
            tmp_path = None
        except OSError:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            raise V0Error(f"cannot access store: {self.root_str}")

    def _append_ledger_event(self, event: dict) -> None:
        try:
            if self.root.exists() and not self.root.is_dir():
                raise V0Error(f"cannot access store: {self.root_str}")
            os.makedirs(self.root, exist_ok=True)
            existing = b""
            if self.ledger_path.exists():
                if self.ledger_path.is_dir():
                    raise V0Error(f"cannot access store: {self.root_str}")
                existing = self.ledger_path.read_bytes()
        except OSError:
            raise V0Error(f"cannot access store: {self.root_str}")

        line = (
            json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
            + b"\n"
        )
        if existing and not existing.endswith(b"\n"):
            existing += b"\n"
        self._atomic_write_bytes(self.ledger_path, existing + line)

    def ledger_digest(self) -> str:
        """Return SHA-256 hex digest of ledger.jsonl (or empty bytes if absent)."""
        try:
            if self.root.exists() and not self.root.is_dir():
                raise V0Error(f"cannot access store: {self.root_str}")
            if not self.ledger_path.exists():
                return hashlib.sha256(b"").hexdigest()
            if self.ledger_path.is_dir():
                raise V0Error(f"cannot access store: {self.root_str}")
            return hashlib.sha256(self.ledger_path.read_bytes()).hexdigest()
        except OSError:
            raise V0Error(f"cannot access store: {self.root_str}")

    def load_ledger(self) -> Dict[str, SourceEntry]:
        try:
            if self.root.exists() and not self.root.is_dir():
                raise V0Error(f"cannot access store: {self.root_str}")
            if not self.ledger_path.exists():
                return {}
            if self.ledger_path.is_dir():
                raise V0Error(f"cannot access store: {self.root_str}")
            raw = self.ledger_path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            raise V0Error(f"cannot access store: {self.root_str}")

        sources: Dict[str, SourceEntry] = {}
        for line in raw.splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                raise V0Error(f"cannot access store: {self.root_str}")
            if not isinstance(event, dict):
                raise V0Error(f"cannot access store: {self.root_str}")
            kind_evt = event.get("event")
            source_id = event.get("id")
            if not isinstance(source_id, str):
                raise V0Error(f"cannot access store: {self.root_str}")
            if kind_evt == "put":
                try:
                    rec = RevisionRecord(
                        source_id=source_id,
                        revision=int(event["revision"]),
                        kind=str(event["kind"]),
                        observed=str(event["observed"]),
                        effective=event.get("effective"),
                        author=event.get("author"),
                        sha256=str(event["sha256"]),
                        bytes=int(event["bytes"]),
                    )
                except (KeyError, TypeError, ValueError):
                    raise V0Error(f"cannot access store: {self.root_str}")
                entry = sources.get(source_id)
                if entry is None:
                    entry = SourceEntry(source_id=source_id, kind=rec.kind)
                    sources[source_id] = entry
                entry.revisions.append(rec)
            elif kind_evt == "delete":
                entry = sources.get(source_id)
                if entry is None:
                    raise V0Error(f"cannot access store: {self.root_str}")
                entry.deleted = True
                entry.deleted_at = event.get("observed")
            else:
                raise V0Error(f"cannot access store: {self.root_str}")
        return sources

    def revision_path(self, source_id: str, revision: int) -> Path:
        return self.sources_dir / source_id / f"{revision}.txt"

    def _verify_revision_bytes(self, source_id: str, rev: RevisionRecord) -> Optional[bytes]:
        path = self.revision_path(source_id, rev.revision)
        try:
            if not path.is_file():
                return None
            data = path.read_bytes()
        except OSError:
            return None
        if len(data) != rev.bytes:
            return None
        if hashlib.sha256(data).hexdigest() != rev.sha256:
            return None
        return data

    def read_revision_bytes(self, source_id: str, rev: RevisionRecord) -> bytes:
        data = self._verify_revision_bytes(source_id, rev)
        if data is None:
            raise V0Error(f"source corrupted: {source_id} revision {rev.revision}")
        return data

    def read_revision_text(self, source_id: str, rev: RevisionRecord) -> str:
        data = self.read_revision_bytes(source_id, rev)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise V0Error(f"source corrupted: {source_id} revision {rev.revision}")

    def put(
        self,
        source_id: str,
        file_path: str,
        *,
        kind: Optional[str] = None,
        author: Optional[str] = None,
        observed: Optional[str] = None,
        effective: Optional[str] = None,
    ) -> Tuple[str, RevisionRecord]:
        # 1. ID
        validate_source_id(source_id)

        # 2. Deleted
        sources = self.load_ledger()
        existing = sources.get(source_id)
        if existing is not None and existing.deleted:
            raise V0Error(f"source deleted: {source_id}")

        # 3. File
        try:
            with open(file_path, "rb") as handle:
                data = handle.read()
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            raise V0Error(f"cannot read file: {file_path}")

        # 4. Empty text
        if not text.strip():
            raise V0Error("source text is empty")

        # 5. Kind
        if existing is None:
            effective_kind = kind if kind is not None else "document"
        else:
            if kind is not None and kind != existing.kind:
                raise V0Error(f"source kind cannot change: {source_id}")
            effective_kind = existing.kind
        if effective_kind not in VALID_KINDS:
            raise V0Error(f"invalid source kind: {effective_kind}")

        # 6. Author
        if author is not None:
            validate_author(author)

        # 7. Time/date formats
        if observed is not None:
            validate_timestamp(observed)
            effective_observed = observed
        else:
            effective_observed = utc_now()
        if effective is not None:
            validate_date(effective)

        # 8. Conversation lines
        if effective_kind == "conversation":
            validate_conversation(text)

        # 9. Observed order
        if existing is not None:
            latest = existing.latest
            if effective_observed < latest.observed:
                raise V0Error(
                    f"observed time precedes revision {latest.revision} of {source_id}"
                )

        # 10. Unchanged check
        digest = hashlib.sha256(data).hexdigest()
        byte_count = len(data)
        if existing is not None:
            latest = existing.latest
            if digest == latest.sha256 and byte_count == latest.bytes:
                return ("UNCHANGED", latest)

        # 11. Store revision atomically
        rev_num = 1 if existing is None else existing.latest.revision + 1
        rev_path = self.revision_path(source_id, rev_num)
        self._atomic_write_bytes(rev_path, data)
        event = {
            "event": "put",
            "id": source_id,
            "kind": effective_kind,
            "revision": rev_num,
            "observed": effective_observed,
            "effective": effective,
            "author": author,
            "sha256": digest,
            "bytes": byte_count,
        }
        self._append_ledger_event(event)
        record = RevisionRecord(
            source_id=source_id,
            revision=rev_num,
            kind=effective_kind,
            observed=effective_observed,
            effective=effective,
            author=author,
            sha256=digest,
            bytes=byte_count,
        )
        return ("STORED", record)

    def show(
        self,
        source_id: str,
        *,
        revision: Optional[int] = None,
        as_of: Optional[str] = None,
    ) -> Tuple[SourceEntry, RevisionRecord, str]:
        validate_source_id(source_id)
        if as_of is not None:
            validate_timestamp(as_of)
        sources = self.load_ledger()
        entry = sources.get(source_id)
        if entry is None:
            raise V0Error(f"source not found: {source_id}")
        if entry.deleted:
            raise V0Error(f"source deleted: {source_id}")
        if revision is not None:
            rev = entry.get_revision(revision)
            if rev is None:
                raise V0Error(f"revision not found: {source_id} {revision}")
        elif as_of is not None:
            rev = entry.visible_revision(as_of)
            if rev is None:
                raise V0Error(f"source not visible at {as_of}: {source_id}")
        else:
            rev = entry.latest
        text = self.read_revision_text(source_id, rev)
        return (entry, rev, text)

    def list_sources(self) -> List[SourceEntry]:
        sources = self.load_ledger()
        return [sources[source_id] for source_id in sorted(sources)]

    def delete(self, source_id: str, *, observed: Optional[str] = None) -> int:
        validate_source_id(source_id)
        if observed is not None:
            validate_timestamp(observed)
            effective_observed = observed
        else:
            effective_observed = utc_now()
        sources = self.load_ledger()
        entry = sources.get(source_id)
        if entry is None:
            raise V0Error(f"source not found: {source_id}")
        if entry.deleted:
            raise V0Error(f"source deleted: {source_id}")

        self._append_ledger_event(
            {
                "event": "delete",
                "id": source_id,
                "observed": effective_observed,
            }
        )
        src_dir = self.sources_dir / source_id
        if src_dir.exists():
            try:
                shutil.rmtree(src_dir)
            except OSError:
                raise V0Error(f"cannot access store: {self.root_str}")
        if self.index_dir.exists():
            try:
                shutil.rmtree(self.index_dir)
            except OSError:
                raise V0Error(f"cannot access store: {self.root_str}")
        return entry.revision_count

    def check(self) -> Tuple[List[Tuple[str, int]], int, int, int]:
        sources = self.load_ledger()
        corrupt: List[Tuple[str, int]] = []
        active_count = 0
        active_revisions = 0
        deleted_count = 0
        for source_id in sorted(sources):
            entry = sources[source_id]
            if entry.deleted:
                deleted_count += 1
                continue
            active_count += 1
            for rev in sorted(entry.revisions, key=lambda r: r.revision):
                active_revisions += 1
                if self._verify_revision_bytes(source_id, rev) is None:
                    corrupt.append((source_id, rev.revision))
        return (corrupt, active_count, active_revisions, deleted_count)
