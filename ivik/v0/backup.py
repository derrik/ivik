"""Backup and restore operations for IVIK V0 stores."""

from dataclasses import dataclass
import errno
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from typing import Callable, Dict, List, Optional, Tuple, Union

from ivik.v0.errors import V0Error
from ivik.v0.store import (
    VALID_KINDS,
    RevisionRecord,
    SourceEntry,
    SourceStore,
    _ensure_private_dir,
    _fsync_dir,
    validate_author,
    validate_date,
    validate_source_id,
    validate_timestamp,
)


@dataclass(frozen=True)
class BackupSummary:
    """Counts reported by backup and restore operations."""

    sources: int
    revisions: int
    deleted: int


def _is_inside(path: Union[str, Path], parent: Union[str, Path]) -> bool:
    """Return True if path is equal to or inside parent (resolving symlinks)."""
    real_path = os.path.realpath(str(path))
    real_parent = os.path.realpath(str(parent))
    return real_path == real_parent or real_path.startswith(
        real_parent.rstrip(os.sep) + os.sep
    )


def _check_target_absent_or_empty(target: Path, target_str: str) -> bool:
    """Verify target is absent or an empty directory.

    Returns True if target already exists as an empty directory, False if absent.
    Raises V0Error('target not empty: <target>') otherwise.
    """
    if target.is_symlink():
        raise V0Error(f"target not empty: {target_str}")
    if target.exists():
        if not target.is_dir():
            raise V0Error(f"target not empty: {target_str}")
        try:
            with os.scandir(target) as it:
                if any(True for _ in it):
                    raise V0Error(f"target not empty: {target_str}")
        except OSError:
            raise V0Error(f"target not empty: {target_str}")
        return True
    return False


def _write_private_file(path: Path, data: bytes) -> None:
    """Create a new file with mode 0600, write data, and fsync it."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    handle = None
    try:
        handle = os.fdopen(fd, "wb")
        os.fchmod(handle.fileno(), 0o600)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    except BaseException:
        if handle is not None:
            handle.close()
        else:
            os.close(fd)
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    else:
        handle.close()


def _mkdir_private(path: Path) -> None:
    """Create a directory with mode 0700 regardless of umask."""
    os.mkdir(path, 0o700)
    os.chmod(path, 0o700)


def _build_store_tree(
    staging: Path,
    ledger_bytes: bytes,
    active_entries: List[SourceEntry],
    read_rev: Callable[[str, RevisionRecord], bytes],
) -> None:
    """Populate staging directory with ledger.jsonl and active source revisions."""
    _write_private_file(staging / "ledger.jsonl", ledger_bytes)
    if active_entries:
        sources_dir = staging / "sources"
        _mkdir_private(sources_dir)
        for entry in active_entries:
            src_dir = sources_dir / entry.source_id
            _mkdir_private(src_dir)
            for rev in sorted(entry.revisions, key=lambda r: r.revision):
                data = read_rev(entry.source_id, rev)
                _write_private_file(src_dir / f"{rev.revision}.txt", data)
            _fsync_dir(src_dir)
        _fsync_dir(sources_dir)
    _fsync_dir(staging)


def _commit_staging(
    staging: Path,
    abs_target: Path,
    target_str: str,
    existed_empty: bool,
    *,
    io_error_msg: str,
) -> None:
    """Atomically rename staging directory into abs_target without overwriting data."""
    if not existed_empty and (abs_target.exists() or abs_target.is_symlink()):
        raise V0Error(f"target not empty: {target_str}")
    try:
        os.rename(staging, abs_target)
    except OSError as exc:
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOTDIR):
            raise V0Error(f"target not empty: {target_str}")
        raise V0Error(io_error_msg)
    try:
        _fsync_dir(abs_target.parent)
    except OSError:
        raise V0Error(io_error_msg)


def _is_corrupt_ledger(store: SourceStore) -> bool:
    """Return True if ledger.jsonl exists and is readable as bytes (so parse failed), or is a dir."""
    try:
        if not store.root.is_dir():
            return False
        if not store.ledger_path.exists() and not store.ledger_path.is_symlink():
            return False
        if store.ledger_path.is_dir():
            return True
        store.ledger_path.read_bytes()
        return True
    except OSError:
        return False


def backup_store(store: SourceStore, out_dir: Union[str, Path]) -> BackupSummary:
    """Back up a healthy V0 store into an absent or empty directory outside the store."""
    out_str = str(out_dir)
    out_path = Path(out_str)

    if _is_inside(out_path, store.root):
        raise V0Error(f"invalid target: {out_str}")

    existed_empty = _check_target_absent_or_empty(out_path, out_str)

    with store.locked():
        try:
            sources = store.load_ledger()
        except V0Error as exc:
            if exc.code == "corrupt" or _is_corrupt_ledger(store):
                raise V0Error(f"store not healthy: {store.root_str}")
            raise

        report = store._check_integrity_unlocked()
        if report.corrupt or report.residuals:
            raise V0Error(f"store not healthy: {store.root_str}")

        if store.ledger_path.exists():
            try:
                ledger_bytes = store.ledger_path.read_bytes()
            except OSError:
                raise V0Error(f"cannot access store: {store.root_str}")
        else:
            ledger_bytes = b""

        active_entries = [
            sources[sid] for sid in sorted(sources) if not sources[sid].deleted
        ]

        abs_out = Path(os.path.abspath(out_str))
        staging: Optional[Path] = None
        try:
            _ensure_private_dir(abs_out.parent)
            staging = Path(
                tempfile.mkdtemp(prefix=".tmp-backup-", dir=str(abs_out.parent))
            )
            os.chmod(staging, 0o700)

            def _read_rev(source_id: str, rev: RevisionRecord) -> bytes:
                data = store._verify_revision_bytes(source_id, rev)
                if data is None:
                    raise V0Error(f"store not healthy: {store.root_str}")
                return data

            _build_store_tree(staging, ledger_bytes, active_entries, _read_rev)
            _commit_staging(
                staging,
                abs_out,
                out_str,
                existed_empty,
                io_error_msg=f"cannot write backup: {out_str}",
            )
            staging = None
        except V0Error:
            raise
        except OSError:
            raise V0Error(f"cannot write backup: {out_str}")
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)

    return BackupSummary(
        sources=report.active_count,
        revisions=report.active_revisions,
        deleted=report.deleted_count,
    )


def _read_and_verify_backup_revision(
    from_path: Path, from_str: str, source_id: str, rev: RevisionRecord
) -> bytes:
    """Read and verify a revision file from a backup directory."""
    rev_path = from_path / "sources" / source_id / f"{rev.revision}.txt"
    try:
        if rev_path.is_symlink() or not rev_path.is_file():
            raise V0Error(f"invalid backup: {from_str}")
        data = rev_path.read_bytes()
    except OSError:
        raise V0Error(f"invalid backup: {from_str}")
    if len(data) != rev.bytes:
        raise V0Error(f"invalid backup: {from_str}")
    if hashlib.sha256(data).hexdigest() != rev.sha256:
        raise V0Error(f"invalid backup: {from_str}")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise V0Error(f"invalid backup: {from_str}")
    return data


def _validate_backup(
    from_path: Path, from_str: str
) -> Tuple[bytes, Dict[str, SourceEntry]]:
    """Validate backup directory, ledger, and every active revision."""
    if not from_path.is_dir():
        raise V0Error(f"invalid backup: {from_str}")

    ledger_path = from_path / "ledger.jsonl"
    if ledger_path.is_symlink() or not ledger_path.is_file():
        raise V0Error(f"invalid backup: {from_str}")

    try:
        ledger_bytes = ledger_path.read_bytes()
    except OSError:
        raise V0Error(f"invalid backup: {from_str}")

    backup_view = SourceStore(from_path)
    try:
        sources = backup_view.load_ledger()
    except V0Error:
        raise V0Error(f"invalid backup: {from_str}")

    for source_id, entry in sorted(sources.items()):
        try:
            validate_source_id(source_id)
        except V0Error:
            raise V0Error(f"invalid backup: {from_str}")

        if entry.delete_pending:
            raise V0Error(f"invalid backup: {from_str}")

        if not entry.revisions:
            raise V0Error(f"invalid backup: {from_str}")

        for expected_rev, rev in enumerate(entry.revisions, start=1):
            if rev.revision != expected_rev:
                raise V0Error(f"invalid backup: {from_str}")
            if rev.kind not in VALID_KINDS or rev.kind != entry.kind:
                raise V0Error(f"invalid backup: {from_str}")
            if rev.bytes < 0:
                raise V0Error(f"invalid backup: {from_str}")
            try:
                validate_timestamp(rev.observed)
                if rev.effective is not None:
                    validate_date(rev.effective)
                if rev.author is not None:
                    validate_author(rev.author)
            except V0Error:
                raise V0Error(f"invalid backup: {from_str}")

        if entry.deleted:
            deleted_dir = from_path / "sources" / source_id
            if deleted_dir.exists() or deleted_dir.is_symlink():
                raise V0Error(f"invalid backup: {from_str}")
        else:
            for rev in entry.revisions:
                _read_and_verify_backup_revision(from_path, from_str, source_id, rev)

    return ledger_bytes, sources


def restore_store(store: SourceStore, from_dir: Union[str, Path]) -> BackupSummary:
    """Validate a backup and atomically restore it into an absent or empty store."""
    from_str = str(from_dir)
    from_path = Path(from_str)

    existed_empty = _check_target_absent_or_empty(store.root, store.root_str)
    ledger_bytes, sources = _validate_backup(from_path, from_str)

    active_entries = [
        sources[sid] for sid in sorted(sources) if not sources[sid].deleted
    ]
    active_count = len(active_entries)
    active_revisions = sum(len(entry.revisions) for entry in active_entries)
    deleted_count = sum(1 for entry in sources.values() if entry.deleted)

    abs_target = Path(os.path.abspath(store.root_str))
    staging: Optional[Path] = None
    try:
        _ensure_private_dir(abs_target.parent)
        staging = Path(
            tempfile.mkdtemp(prefix=".tmp-restore-", dir=str(abs_target.parent))
        )
        os.chmod(staging, 0o700)

        def _read_rev(source_id: str, rev: RevisionRecord) -> bytes:
            return _read_and_verify_backup_revision(from_path, from_str, source_id, rev)

        _build_store_tree(staging, ledger_bytes, active_entries, _read_rev)
        _commit_staging(
            staging,
            abs_target,
            store.root_str,
            existed_empty,
            io_error_msg=f"cannot access store: {store.root_str}",
        )
        staging = None
    except V0Error:
        raise
    except OSError:
        raise V0Error(f"cannot access store: {store.root_str}")
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)

    return BackupSummary(
        sources=active_count,
        revisions=active_revisions,
        deleted=deleted_count,
    )
