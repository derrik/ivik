"""Authoritative versioned source store for IVIK V0."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import errno
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import threading
import time
from typing import Callable, Dict, Iterator, List, Optional, Tuple, Union

from ivik.v0.errors import V0Error

ID_RE = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")
TS_RE = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z\Z")
DATE_RE = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})\Z")
VALID_KINDS = ("document", "conversation")
DEFAULT_LOCK_TIMEOUT = 10.0


def _parse_lock_timeout() -> float:
    raw = os.environ.get("IVIK_V0_LOCK_TIMEOUT")
    if raw is None:
        return DEFAULT_LOCK_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        raise V0Error(f"invalid IVIK_V0_LOCK_TIMEOUT: {raw}")
    if math.isnan(value) or math.isinf(value) or value < 0.0:
        raise V0Error(f"invalid IVIK_V0_LOCK_TIMEOUT: {raw}")
    return value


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
    delete_pending: bool = False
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


@dataclass(frozen=True)
class CheckResult:
    """Integrity report produced by SourceStore.check_integrity()."""

    corrupt: List[Tuple[str, int]]
    orphans: List[str]
    residuals: List[Tuple[str, str]]
    active_count: int
    active_revisions: int
    deleted_count: int

    @property
    def ok(self) -> bool:
        return not (self.corrupt or self.orphans or self.residuals)


def _fsync_dir(path: Path) -> None:
    """Fsync a directory so renames, links, and unlinks are durable."""
    fd = os.open(str(path), os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    os.close(fd)


def _fsync_file(path: Path) -> None:
    """Fsync an existing regular file so its contents and metadata are durable."""
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(str(path), flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
        os.fsync(fd)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    os.close(fd)


def _ensure_private_dir(path: Path) -> bool:
    """Ensure directory exists, creating missing directories with mode 0700.

    Returns True if `path` itself was created by this call.
    """
    if path.is_dir():
        return False
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"Not a directory: {path}")
    missing: List[Path] = []
    cur = path
    while not cur.exists() and not cur.is_symlink():
        missing.append(cur)
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    created_target = False
    for directory in reversed(missing):
        try:
            os.mkdir(directory, 0o700)
        except FileExistsError:
            if not directory.is_dir():
                raise
            continue
        try:
            os.chmod(directory, 0o700)
            _fsync_dir(directory.parent)
        except OSError:
            try:
                os.rmdir(directory)
            except OSError:
                pass
            raise
        if directory == path:
            created_target = True
    return created_target


class SourceStore:
    """Append-only metadata ledger and immutable revision files under IVIK_V0_STORE."""

    # The CLI historically reports unreadable revisions as failed verification.
    distinguish_io_errors = False

    def __init__(self, root: Optional[Union[str, Path]] = None):
        if root is None:
            env_root = os.environ.get("IVIK_V0_STORE")
            root = env_root if env_root else "./.ivik_v0"
        self.root_str = str(root)
        self.root = Path(root)
        self.ledger_path = self.root / "ledger.jsonl"
        self.sources_dir = self.root / "sources"
        self.index_dir = self.root / "index"
        self.on_index_build: Optional[Callable[[float], None]] = None
        self._lock_local = threading.local()

    def _access_error(self, code: str = "unavailable") -> V0Error:
        return V0Error(
            f"cannot access store: {self.root_str}",
            code=code,
            public_message="cannot access store",
        )

    def _missing_ledger_error(self) -> V0Error:
        return V0Error(
            f"missing ledger: {self.root_str}",
            code="corrupt",
            public_message="missing ledger",
        )

    def _durability_unknown_error(self) -> V0Error:
        return V0Error(
            f"durability outcome unknown: {self.root_str}",
            code="unknown",
            public_message="durability outcome unknown",
        )

    def _busy_error(self) -> V0Error:
        return V0Error(
            f"store busy: {self.root_str}", code="busy", public_message="store busy"
        )

    @contextmanager
    def locked(self, *, create: bool = False) -> Iterator[None]:
        """Acquire a reentrant exclusive flock on the store directory."""
        depth = getattr(self._lock_local, "depth", 0)
        if depth > 0:
            self._lock_local.depth = depth + 1
            try:
                yield
            finally:
                self._lock_local.depth = depth
            return

        timeout = _parse_lock_timeout()
        deadline = time.monotonic() + timeout

        fd: Optional[int] = None
        created_root = False
        while True:
            created_root = False
            if create:
                try:
                    created_root = _ensure_private_dir(self.root)
                except OSError:
                    raise self._access_error()
            try:
                fd = os.open(str(self.root), os.O_RDONLY | os.O_DIRECTORY)
            except FileNotFoundError:
                if not create:
                    yield
                    return
                if time.monotonic() >= deadline:
                    raise self._access_error()
                time.sleep(0.005)
                continue
            except OSError:
                raise self._access_error()

            acquired = False
            sleep_s = 0.005
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    acquired = True
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0.0:
                        break
                    time.sleep(min(sleep_s, remaining))
                    sleep_s = min(sleep_s * 1.5, 0.05)
                except OSError:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                    raise self._access_error()

            if not acquired:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise self._busy_error()

            # Verify the locked fd still refers to the current directory at self.root.
            try:
                fd_stat = os.fstat(fd)
                path_stat = os.stat(self.root)
            except OSError:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                try:
                    os.close(fd)
                except OSError:
                    pass
                if not create:
                    yield
                    return
                if time.monotonic() >= deadline:
                    raise self._busy_error()
                continue

            if (fd_stat.st_dev, fd_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino):
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                try:
                    os.close(fd)
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise self._busy_error()
                continue
            break

        self._lock_local.depth = 1
        failed = False
        try:
            yield
        except BaseException:
            failed = True
            raise
        finally:
            self._lock_local.depth = 0
            if failed and created_root:
                try:
                    os.rmdir(self.root)
                    _fsync_dir(self.root.parent)
                except OSError:
                    pass
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    def _atomic_write_bytes(self, target: Path, data: bytes) -> None:
        tmp_path: Optional[str] = None
        try:
            _ensure_private_dir(target.parent)
            fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
        except OSError:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            raise self._access_error()

        try:
            _fsync_dir(target.parent)
        except OSError:
            raise self._durability_unknown_error()

    def _append_ledger_event(self, event: dict) -> None:
        try:
            if self.root.exists() and not self.root.is_dir():
                raise self._access_error()
            _ensure_private_dir(self.root)
            existing = b""
            if self.ledger_path.is_symlink():
                raise self._access_error("corrupt")
            if self.ledger_path.exists():
                if self.ledger_path.is_dir():
                    raise self._access_error("corrupt")
                existing = self.ledger_path.read_bytes()
        except OSError:
            raise self._access_error()

        line = (
            json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
            + b"\n"
        )
        if existing and not existing.endswith(b"\n"):
            existing += b"\n"
        self._atomic_write_bytes(self.ledger_path, existing + line)

    def _validate_absent_ledger(self) -> None:
        """Verify an absent ledger is genuine initialization, not lost metadata.

        An absent ledger.jsonl is accepted only when the store root does not
        exist, is an empty directory, or contains solely leftover '.tmp-*'
        regular staging files from an uncommitted first-write interruption.
        Any surviving sources/, index/, or other entries fail closed as corrupt.
        """
        if self.ledger_path.is_symlink():
            raise self._missing_ledger_error()
        if not self.root.exists() and not self.root.is_symlink():
            return
        if not self.root.is_dir():
            raise self._access_error()
        try:
            entries = list(self.root.iterdir())
        except OSError:
            raise self._access_error()
        for child in entries:
            if child.is_symlink() or not child.is_file() or not child.name.startswith(".tmp-"):
                raise self._missing_ledger_error()

    def ledger_digest(self) -> str:
        """Return SHA-256 hex digest of ledger.jsonl (or empty bytes if absent)."""
        try:
            if self.root.exists() and not self.root.is_dir():
                raise self._access_error()
            if not self.ledger_path.exists():
                self._validate_absent_ledger()
                return hashlib.sha256(b"").hexdigest()
            if self.ledger_path.is_symlink() or self.ledger_path.is_dir():
                raise self._access_error("corrupt")
            return hashlib.sha256(self.ledger_path.read_bytes()).hexdigest()
        except OSError:
            raise self._access_error()

    def load_ledger(self) -> Dict[str, SourceEntry]:
        try:
            if self.root.exists() and not self.root.is_dir():
                raise self._access_error()
            if not self.ledger_path.exists():
                self._validate_absent_ledger()
                return {}
            if self.ledger_path.is_symlink() or self.ledger_path.is_dir():
                raise self._access_error("corrupt")
            raw = self.ledger_path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            raise self._access_error("corrupt")
        except OSError:
            raise self._access_error()

        sources: Dict[str, SourceEntry] = {}
        for line in raw.splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                raise self._access_error("corrupt")
            if not isinstance(event, dict):
                raise self._access_error("corrupt")
            kind_evt = event.get("event")
            source_id = event.get("id")
            if not isinstance(source_id, str) or not ID_RE.fullmatch(source_id):
                raise self._access_error("corrupt")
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
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise self._access_error("corrupt")
                entry = sources.get(source_id)
                if entry is None:
                    entry = SourceEntry(source_id=source_id, kind=rec.kind)
                    sources[source_id] = entry
                elif entry.deleted:
                    raise self._access_error("corrupt")
                entry.revisions.append(rec)
            elif kind_evt == "delete_pending":
                entry = sources.get(source_id)
                if entry is None:
                    raise self._access_error("corrupt")
                entry.deleted = True
                entry.delete_pending = True
                entry.deleted_at = event.get("observed")
            elif kind_evt == "delete":
                entry = sources.get(source_id)
                if entry is None:
                    raise self._access_error("corrupt")
                entry.deleted = True
                entry.delete_pending = False
                entry.deleted_at = event.get("observed")
            else:
                raise self._access_error("corrupt")
        return sources

    def revision_path(self, source_id: str, revision: int) -> Path:
        return self.sources_dir / source_id / f"{revision}.txt"

    def _verify_revision_bytes(self, source_id: str, rev: RevisionRecord) -> Optional[bytes]:
        path = self.revision_path(source_id, rev.revision)
        try:
            if path.is_symlink() or not path.is_file():
                return None
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            if self.distinguish_io_errors:
                raise self._access_error()
            return None
        if len(data) != rev.bytes:
            return None
        if hashlib.sha256(data).hexdigest() != rev.sha256:
            return None
        return data

    def read_revision_bytes(self, source_id: str, rev: RevisionRecord) -> bytes:
        data = self._verify_revision_bytes(source_id, rev)
        if data is None:
            raise V0Error(f"source corrupted: {source_id} revision {rev.revision}", code="corrupt")
        return data

    def read_revision_text(self, source_id: str, rev: RevisionRecord) -> str:
        data = self.read_revision_bytes(source_id, rev)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise V0Error(f"source corrupted: {source_id} revision {rev.revision}", code="corrupt")

    def _cleanup_tmp_files(self, directory: Path) -> None:
        """Best-effort removal of leftover .tmp-* staging files in directory."""
        try:
            if not directory.is_dir():
                return
            for child in directory.iterdir():
                if child.name.startswith(".tmp-") and child.is_file():
                    try:
                        child.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def _remove_tree(self, target: Path) -> None:
        """Remove a file or directory tree, raising V0Error on failure."""
        if not target.exists() and not target.is_symlink():
            return
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
            _fsync_dir(target.parent)
        except OSError:
            raise self._access_error()
        if target.exists() or target.is_symlink():
            raise self._access_error()

    def _index_has_residual_for_source(self, source_id: str) -> bool:
        """Return True if index/ may still hold derived data for source_id."""
        if not self.index_dir.exists() and not self.index_dir.is_symlink():
            return False
        if not self.index_dir.is_dir() or self.index_dir.is_symlink():
            return True
        prefix = f"{source_id}:"
        try:
            for dirpath, dirnames, filenames in os.walk(self.index_dir):
                if dirnames:
                    return True
                for fname in filenames:
                    fpath = Path(dirpath) / fname
                    if fpath != self.index_dir / "bm25.json":
                        return True
                    try:
                        data = json.loads(fpath.read_bytes().decode("utf-8"))
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                        return True
                    if not isinstance(data, dict) or not isinstance(data.get("revisions"), dict):
                        return True
                    if any(
                        isinstance(key, str) and key.startswith(prefix)
                        for key in data["revisions"]
                    ):
                        return True
        except OSError:
            return True
        return False

    def _source_has_residuals(self, source_id: str, entry: SourceEntry) -> bool:
        if entry.delete_pending:
            return True
        src_dir = self.sources_dir / source_id
        if src_dir.exists() or src_dir.is_symlink():
            return True
        return self._index_has_residual_for_source(source_id)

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
        """Store a source revision or return UNCHANGED for an idempotent retry.

        Unchanged / metadata-only revision policy:
        - When bytes match the latest revision, omitted metadata flags (author=None,
          effective=None) or values equal to the latest revision return UNCHANGED,
          regardless of whether --observed was defaulted to the current UTC second
          or explicitly supplied. This preserves idempotent retries.
        - When bytes match the latest revision AND an explicitly supplied --author
          or --effective differs from the latest revision, a new revision is stored
          to preserve the provenance/temporal correction. Omitted fields on a
          metadata-only revision carry forward the latest revision's value so
          correcting one metadata field does not erase the other.
        """

        def read_file() -> bytes:
            try:
                with open(file_path, "rb") as handle:
                    data = handle.read()
                data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                raise V0Error(f"cannot read file: {file_path}")
            return data

        return self._put(
            source_id,
            read_file,
            kind=kind,
            author=author,
            observed=observed,
            effective=effective,
        )

    def put_bytes(
        self,
        source_id: str,
        data: bytes,
        *,
        kind: Optional[str] = None,
        author: Optional[str] = None,
        observed: Optional[str] = None,
        effective: Optional[str] = None,
        expected_revision: Optional[int] = None,
    ) -> Tuple[str, RevisionRecord]:
        """Store UTF-8 bytes under the same rules as ``put``.

        ``expected_revision`` is the latest revision the caller saw (0 when the
        source was absent) and is compared under the lock that covers the write.
        If it differs from the latest revision L the call fails with a conflict,
        unless it is L-1 and the request matches revision L: that is a retry of
        the write that created L and returns UNCHANGED.
        """
        return self._put(
            source_id,
            lambda: data,
            kind=kind,
            author=author,
            observed=observed,
            effective=effective,
            expected_revision=expected_revision,
        )

    @staticmethod
    def _matches_latest(
        latest: RevisionRecord,
        digest: str,
        byte_count: int,
        author: Optional[str],
        effective: Optional[str],
    ) -> bool:
        """Return True if a put of these bytes and metadata would change nothing."""
        return (
            digest == latest.sha256
            and byte_count == latest.bytes
            and (author is None or author == latest.author)
            and (effective is None or effective == latest.effective)
        )

    def _confirm_unchanged(
        self, source_id: str, latest: RevisionRecord, data: bytes
    ) -> Tuple[str, RevisionRecord]:
        """Verify stored revision bytes and directory durability before returning UNCHANGED."""
        stored = self.read_revision_bytes(source_id, latest)
        if stored != data:
            raise V0Error(
                f"source corrupted: {source_id} revision {latest.revision}",
                code="corrupt",
            )
        rev_dir = self.revision_path(source_id, latest.revision).parent
        try:
            _fsync_dir(rev_dir)
            _fsync_dir(self.root)
        except OSError:
            raise self._durability_unknown_error()
        return ("UNCHANGED", latest)

    def _ledger_confirmed_unchanged(
        self, pre_ledger_bytes: Optional[bytes], exc: BaseException
    ) -> bool:
        """Return True only when ledger.jsonl is confirmed unchanged after a failed append."""
        if isinstance(exc, V0Error) and exc.code == "unknown":
            return False
        if pre_ledger_bytes is None:
            return False
        try:
            if self.ledger_path.is_symlink() or not self.ledger_path.is_file():
                return False
            return self.ledger_path.read_bytes() == pre_ledger_bytes
        except OSError:
            return False

    def _rollback_uncommitted_put(
        self,
        rev_path: Path,
        *,
        unlink_rev: bool,
        parent_existed: bool,
        sources_dir_existed: bool,
        created_empty_ledger: bool,
    ) -> None:
        """Best-effort cleanup of an uncommitted put after confirming ledger did not advance."""
        try:
            if unlink_rev and rev_path.exists():
                rev_path.unlink()
                try:
                    _fsync_dir(rev_path.parent)
                except OSError:
                    pass
            if not parent_existed and rev_path.parent.is_dir():
                try:
                    rev_path.parent.rmdir()
                    _fsync_dir(self.sources_dir)
                except OSError:
                    pass
            if not sources_dir_existed and self.sources_dir.is_dir():
                try:
                    self.sources_dir.rmdir()
                    _fsync_dir(self.root)
                except OSError:
                    pass
            if (
                created_empty_ledger
                and not self.sources_dir.exists()
                and self.ledger_path.is_file()
                and self.ledger_path.stat().st_size == 0
            ):
                try:
                    self.ledger_path.unlink()
                    _fsync_dir(self.root)
                except OSError:
                    pass
        except OSError:
            pass

    def _put(
        self,
        source_id: str,
        read_data: Callable[[], bytes],
        *,
        kind: Optional[str],
        author: Optional[str],
        observed: Optional[str],
        effective: Optional[str],
        expected_revision: Optional[int] = None,
    ) -> Tuple[str, RevisionRecord]:
        # 1. ID
        validate_source_id(source_id)

        with self.locked(create=True):
            # 2. Deleted
            sources = self.load_ledger()
            existing = sources.get(source_id)
            if existing is not None and existing.deleted:
                raise V0Error(f"source deleted: {source_id}", code="deleted")

            # 3. Content
            data = read_data()
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise V0Error("source text is not valid UTF-8")
            digest = hashlib.sha256(data).hexdigest()
            byte_count = len(data)

            # 4. Empty text
            if not text.strip():
                raise V0Error("source text is empty")

            # Optimistic concurrency (service only)
            latest_num = 0 if existing is None else existing.latest.revision
            if expected_revision is not None and expected_revision != latest_num:
                if author is not None:
                    validate_author(author)
                if observed is not None:
                    validate_timestamp(observed)
                if effective is not None:
                    validate_date(effective)
                is_retry = (
                    existing is not None
                    and expected_revision == latest_num - 1
                    and (kind is None or kind == existing.kind)
                    and (observed or utc_now()) >= existing.latest.observed
                    and self._matches_latest(
                        existing.latest, digest, byte_count, author, effective
                    )
                )
                if not is_retry:
                    raise V0Error(
                        f"revision conflict: {source_id} latest {latest_num}",
                        code="conflict",
                    )
                return self._confirm_unchanged(source_id, existing.latest, data)

            # 5. Kind
            if existing is None:
                effective_kind = kind if kind is not None else "document"
            else:
                if kind is not None and kind != existing.kind:
                    raise V0Error(f"source kind cannot change: {source_id}", code="conflict")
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
                        f"observed time precedes revision {latest.revision} of {source_id}",
                        code="conflict",
                    )

            # 10. Unchanged vs. metadata-only revision check
            stored_author = author
            stored_effective = effective
            if existing is not None:
                latest = existing.latest
                if digest == latest.sha256 and byte_count == latest.bytes:
                    if self._matches_latest(latest, digest, byte_count, author, effective):
                        return self._confirm_unchanged(source_id, latest, data)
                    # Preserve untouched provenance field on metadata-only correction.
                    if stored_author is None:
                        stored_author = latest.author
                    if stored_effective is None:
                        stored_effective = latest.effective

            # 11. Initialize ledger durably before creating any sources/ entry so
            #     an absent ledger with surviving sources/ is always distinguishable
            #     from an uncommitted first-write interruption.
            created_empty_ledger = False
            if not self.ledger_path.exists():
                try:
                    self._atomic_write_bytes(self.ledger_path, b"")
                except V0Error as exc:
                    if exc.code == "unknown":
                        try:
                            if (
                                self.ledger_path.is_file()
                                and self.ledger_path.stat().st_size == 0
                            ):
                                self.ledger_path.unlink()
                        except OSError:
                            pass
                        raise self._access_error()
                    raise
                created_empty_ledger = True

            # 12. Store revision atomically and commit ledger event without
            #     removing committed revision bytes if ledger replacement may have happened.
            rev_num = 1 if existing is None else existing.latest.revision + 1
            rev_path = self.revision_path(source_id, rev_num)
            sources_dir_existed = self.sources_dir.exists()
            parent_existed = rev_path.parent.exists()
            rev_existed = rev_path.exists()
            try:
                self._atomic_write_bytes(rev_path, data)
            except V0Error as exc:
                self._rollback_uncommitted_put(
                    rev_path,
                    unlink_rev=(not rev_existed) or (exc.code == "unknown"),
                    parent_existed=parent_existed,
                    sources_dir_existed=sources_dir_existed,
                    created_empty_ledger=created_empty_ledger,
                )
                raise self._access_error()

            event = {
                "event": "put",
                "id": source_id,
                "kind": effective_kind,
                "revision": rev_num,
                "observed": effective_observed,
                "effective": stored_effective,
                "author": stored_author,
                "sha256": digest,
                "bytes": byte_count,
            }
            try:
                pre_ledger_bytes: Optional[bytes] = self.ledger_path.read_bytes()
            except OSError:
                pre_ledger_bytes = None
            try:
                self._append_ledger_event(event)
            except Exception as exc:
                if self._ledger_confirmed_unchanged(pre_ledger_bytes, exc):
                    self._rollback_uncommitted_put(
                        rev_path,
                        unlink_rev=True,
                        parent_existed=parent_existed,
                        sources_dir_existed=sources_dir_existed,
                        created_empty_ledger=created_empty_ledger,
                    )
                raise
            self._cleanup_tmp_files(rev_path.parent)
            self._cleanup_tmp_files(self.root)
            record = RevisionRecord(
                source_id=source_id,
                revision=rev_num,
                kind=effective_kind,
                observed=effective_observed,
                effective=stored_effective,
                author=stored_author,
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
        with self.locked():
            sources = self.load_ledger()
            entry = sources.get(source_id)
            if entry is None:
                raise V0Error(f"source not found: {source_id}", code="not_found")
            if entry.deleted:
                raise V0Error(f"source deleted: {source_id}", code="deleted")
            if revision is not None:
                rev = entry.get_revision(revision)
                if rev is None:
                    raise V0Error(f"revision not found: {source_id} {revision}", code="not_found")
            elif as_of is not None:
                rev = entry.visible_revision(as_of)
                if rev is None:
                    raise V0Error(f"source not visible at {as_of}: {source_id}", code="not_found")
            else:
                rev = entry.latest
            text = self.read_revision_text(source_id, rev)
            return (entry, rev, text)

    def list_sources(self) -> List[SourceEntry]:
        with self.locked():
            sources = self.load_ledger()
            return [sources[source_id] for source_id in sorted(sources)]

    def _confirm_ledger_durable(self) -> None:
        """Confirm ledger.jsonl and its parent directory entry are durable."""
        _fsync_file(self.ledger_path)
        _fsync_dir(self.root)

    def delete(self, source_id: str, *, observed: Optional[str] = None) -> int:
        """Erase a source and its derived index copies with crash-safe recovery.

        Deletion uses a recoverable two-phase ledger protocol:
        1. Append ``delete_pending`` and confirm ledger/root directory durability
           so readers immediately treat the source as deleted before any files
           are removed.
        2. After confirming tombstone durability (including on retries and
           startup recovery), idempotently remove ``sources/<id>`` and
           ``index/``. Any failure raises ``V0Error`` without reporting erasure
           success.
        3. Append the finalizing ``delete`` tombstone once files and derived
           copies are confirmed absent and durable.

        Retrying ``delete`` on a ``delete_pending`` source or a tombstoned source
        with residual files/index entries finishes cleanup idempotently; once
        cleanly erased, further calls raise ``source deleted: <id>``.
        """
        result, revisions = self.delete_idempotent(source_id, observed=observed)
        if result == "already_deleted":
            raise V0Error(f"source deleted: {source_id}", code="deleted")
        return revisions

    def delete_idempotent(
        self, source_id: str, *, observed: Optional[str] = None
    ) -> Tuple[str, int]:
        """Like ``delete``, but report a finished deletion as a result.

        Returns ("deleted" | "already_deleted", revision count).
        """
        validate_source_id(source_id)
        if observed is not None:
            validate_timestamp(observed)
        with self.locked():
            effective_observed = observed if observed is not None else utc_now()
            sources = self.load_ledger()
            entry = sources.get(source_id)
            if entry is None:
                raise V0Error(f"source not found: {source_id}", code="not_found")

            has_residuals = self._source_has_residuals(source_id, entry)
            if entry.deleted and not has_residuals:
                try:
                    if self.sources_dir.is_dir() and not self.sources_dir.is_symlink():
                        _fsync_dir(self.sources_dir)
                    self._confirm_ledger_durable()
                except OSError:
                    raise self._durability_unknown_error()
                return ("already_deleted", entry.revision_count)

            if not entry.deleted:
                tombstone_observed = effective_observed
                try:
                    self._append_ledger_event(
                        {
                            "event": "delete_pending",
                            "id": source_id,
                            "observed": tombstone_observed,
                        }
                    )
                except V0Error as exc:
                    if exc.code == "unknown":
                        # delete_pending replaced ledger.jsonl, but dir fsync failed;
                        # cleanup has not run yet so deletion is incomplete.
                        exc.code = "incomplete"
                    raise
                needs_finalize = True
            else:
                # Confirm the existing tombstone (delete_pending or delete) in
                # ledger.jsonl is durable before any destructive cleanup.
                try:
                    self._confirm_ledger_durable()
                except OSError:
                    err = self._durability_unknown_error()
                    err.code = "incomplete"
                    raise err
                tombstone_observed = entry.deleted_at or effective_observed
                needs_finalize = entry.delete_pending

            src_dir = self.sources_dir / source_id
            try:
                if self.sources_dir.is_symlink():
                    raise self._access_error()
                self._remove_tree(src_dir)
                if self.sources_dir.is_dir():
                    try:
                        _fsync_dir(self.sources_dir)
                    except OSError:
                        raise self._access_error()
                self._remove_tree(self.index_dir)
                try:
                    _fsync_dir(self.root)
                except OSError:
                    raise self._access_error()

                if needs_finalize:
                    try:
                        self._append_ledger_event(
                            {
                                "event": "delete",
                                "id": source_id,
                                "observed": tombstone_observed,
                            }
                        )
                    except V0Error as exc:
                        if exc.code == "unknown":
                            raise
                        exc.code = "incomplete"
                        raise
            except V0Error as exc:
                if exc.code != "unknown":
                    # The source already reads as deleted; only the cleanup is pending.
                    exc.code = "incomplete"
                raise
            self._cleanup_tmp_files(self.root)
            return ("deleted", entry.revision_count)

    def _collect_paths(self, path: Path) -> List[str]:
        """Collect sorted POSIX-style relative paths under path (or path itself if empty/file)."""
        rel = path.relative_to(self.root).as_posix()
        if path.is_symlink() or not path.is_dir():
            return [rel]
        collected: List[str] = []
        for dirpath, dirnames, filenames in os.walk(path):
            dirnames.sort()
            filenames.sort()
            cur = Path(dirpath)
            for fname in filenames:
                collected.append((cur / fname).relative_to(self.root).as_posix())
            if not dirnames and not filenames and cur != path:
                collected.append(cur.relative_to(self.root).as_posix())
        if not collected:
            collected.append(rel)
        return sorted(collected)

    def check_integrity(self) -> CheckResult:
        """Verify active revisions, detect orphan files and residual deleted content."""
        with self.locked():
            return self._check_integrity_unlocked()

    def _check_integrity_unlocked(self) -> CheckResult:
        sources = self.load_ledger()
        corrupt: List[Tuple[str, int]] = []
        orphans: List[str] = []
        residuals: List[Tuple[str, str]] = []
        active_count = 0
        active_revisions = 0
        deleted_count = 0

        for source_id in sorted(sources):
            entry = sources[source_id]
            if entry.deleted:
                deleted_count += 1
                if entry.delete_pending:
                    residuals.append((source_id, "delete-incomplete"))
                continue
            active_count += 1
            for rev in sorted(entry.revisions, key=lambda r: r.revision):
                active_revisions += 1
                if self._verify_revision_bytes(source_id, rev) is None:
                    corrupt.append((source_id, rev.revision))

        # Detect leftover temporary files in store root.
        try:
            if self.root.is_dir():
                for child in sorted(self.root.iterdir(), key=lambda p: p.name):
                    if child.name.startswith(".tmp-"):
                        orphans.extend(self._collect_paths(child))
        except OSError:
            raise self._access_error()

        # Scan sources/ for orphan revision files and residual deleted content.
        try:
            if self.sources_dir.exists() or self.sources_dir.is_symlink():
                if not self.sources_dir.is_dir() or self.sources_dir.is_symlink():
                    orphans.append("sources")
                else:
                    for child in sorted(self.sources_dir.iterdir(), key=lambda p: p.name):
                        sid = child.name
                        if not child.is_dir() or child.is_symlink():
                            orphans.append(child.relative_to(self.root).as_posix())
                            continue
                        entry = sources.get(sid)
                        if entry is None:
                            orphans.extend(self._collect_paths(child))
                        elif entry.deleted:
                            for rel in self._collect_paths(child):
                                residuals.append((sid, rel))
                        else:
                            expected = {f"{rev.revision}.txt" for rev in entry.revisions}
                            for item in sorted(child.iterdir(), key=lambda p: p.name):
                                if item.is_file() and not item.is_symlink() and item.name in expected:
                                    continue
                                orphans.extend(self._collect_paths(item))
        except OSError:
            raise self._access_error()

        # Scan index/ for leftover temp files and residual deleted-source entries.
        deleted_ids = [sid for sid in sorted(sources) if sources[sid].deleted]
        current_digest = self.ledger_digest() if deleted_ids else ""
        try:
            if self.index_dir.exists() or self.index_dir.is_symlink():
                if not self.index_dir.is_dir() or self.index_dir.is_symlink():
                    if deleted_ids:
                        residuals.append(("*", "index"))
                    else:
                        orphans.append("index")
                else:
                    for dirpath, dirnames, filenames in os.walk(self.index_dir):
                        dirnames.sort()
                        filenames.sort()
                        cur = Path(dirpath)
                        for fname in filenames:
                            fpath = cur / fname
                            rel = fpath.relative_to(self.root).as_posix()
                            if fname.startswith(".tmp-"):
                                orphans.append(rel)
                                continue
                            if not deleted_ids:
                                continue
                            if fpath == self.index_dir / "bm25.json":
                                try:
                                    data = json.loads(fpath.read_bytes().decode("utf-8"))
                                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                                    residuals.append(("*", rel))
                                    continue
                                if not isinstance(data, dict) or not isinstance(data.get("revisions"), dict):
                                    residuals.append(("*", rel))
                                    continue
                                rev_keys = [
                                    k for k in data["revisions"] if isinstance(k, str)
                                ]
                                for sid in deleted_ids:
                                    prefix = f"{sid}:"
                                    if any(k.startswith(prefix) for k in rev_keys):
                                        residuals.append((sid, rel))
                                    elif (
                                        sources[sid].delete_pending
                                        and data.get("ledger_digest") != current_digest
                                    ):
                                        residuals.append((sid, rel))
                            else:
                                residuals.append(("*", rel))
        except OSError:
            raise self._access_error()

        corrupt.sort()
        orphans.sort()
        residuals.sort()
        return CheckResult(
            corrupt=corrupt,
            orphans=orphans,
            residuals=residuals,
            active_count=active_count,
            active_revisions=active_revisions,
            deleted_count=deleted_count,
        )

    def check(self) -> Tuple[List[Tuple[str, int]], int, int, int]:
        report = self.check_integrity()
        return (
            report.corrupt,
            report.active_count,
            report.active_revisions,
            report.deleted_count,
        )
