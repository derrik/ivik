"""Local JSON API over a Unix-domain socket for an IVIK V0 store.

The service adds transport, authentication and schema checks only: every
operation calls the same ``ivik.v0`` functions as the CLI, under the same store
lock. Request content is never written to stdout or stderr, and no request can
name a host file.
"""

from contextlib import contextmanager
from dataclasses import dataclass
import errno
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import socketserver
import stat
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterator, Optional, Set, Tuple
from urllib.parse import unquote

from ivik.v0.telemetry import Telemetry, log_event
from ivik.v0.assess import AssessmentResponse, assess_bundle, parse_records
from ivik.v0.errors import V0Error
from ivik.v0.evidence import DEFAULT_BUDGET, DEFAULT_LIMIT, retrieve_evidence
from ivik.v0.store import (
    VALID_KINDS,
    SourceStore,
    _ensure_private_dir,
    _fsync_dir,
    _parse_lock_timeout,
    utc_now,
    validate_source_id,
)

DEFAULT_SOCKET = "./.ivik_v0.sock"
DEFAULT_TOKEN_FILE = "./.ivik_v0_token"
DEFAULT_MAX_BODY = 1048576
MIN_TOKEN_CHARS = 32
SOCKET_TIMEOUT = 30.0
MAX_HANDLER_THREADS = 128
MAX_REQUEST_LINE = 65536
# After refusing a request without reading its body, discard at most this much
# of it so that the client can finish sending and read the response.
DRAIN_BYTES = 64 * 1024 * 1024
DRAIN_SECONDS = 5.0
# How long a request that is still arriving may take to finish at shutdown.
SHUTDOWN_READ_GRACE = 1.0

HTTP_STATUS = {
    "invalid_request": (400, "Bad Request"),
    "unauthorized": (401, "Unauthorized"),
    "not_found": (404, "Not Found"),
    "method_not_allowed": (405, "Method Not Allowed"),
    "conflict": (409, "Conflict"),
    "deleted": (410, "Gone"),
    "too_large": (413, "Content Too Large"),
    "corrupt": (500, "Internal Server Error"),
    "incomplete": (500, "Internal Server Error"),
    "unknown": (500, "Internal Server Error"),
    "overloaded": (503, "Service Unavailable"),
    "busy": (503, "Service Unavailable"),
    "unavailable": (503, "Service Unavailable"),
}
SUCCESS_REASON = {200: "OK", 201: "Created"}


# --- Configuration -------------------------------------------------------


def socket_path_from_env() -> str:
    return os.environ.get("IVIK_V0_SOCKET") or DEFAULT_SOCKET


def token_path_from_env() -> str:
    return os.environ.get("IVIK_V0_TOKEN_FILE") or DEFAULT_TOKEN_FILE


def _max_concurrency_from_env() -> int:
    raw = os.environ.get("IVIK_V0_MAX_CONCURRENCY", "8")
    if not re.fullmatch(r"[0-9]{1,18}", raw) or not 1 <= int(raw) <= 64:
        raise V0Error(f"invalid IVIK_V0_MAX_CONCURRENCY: {raw}")
    return int(raw)


def _max_body_from_env() -> int:
    raw = os.environ.get("IVIK_V0_MAX_BODY")
    if raw is None:
        return DEFAULT_MAX_BODY
    if not re.fullmatch(r"[0-9]{1,18}", raw) or int(raw) < 1:
        raise V0Error(f"invalid IVIK_V0_MAX_BODY: {raw}")
    return int(raw)


def _create_token_file(path: str) -> None:
    """Create the token file atomically; an existing file is left alone."""
    directory = os.path.dirname(os.path.abspath(path))
    try:
        _ensure_private_dir(Path(directory))
        fd, tmp_path = tempfile.mkstemp(prefix=".tmp-token-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(secrets.token_hex(32).encode("ascii") + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(tmp_path, path)
            except FileExistsError:
                pass
        finally:
            os.unlink(tmp_path)
        _fsync_dir(Path(directory))
    except OSError:
        raise V0Error(f"cannot write token file: {path}")


def load_or_create_token(path: str) -> bytes:
    """Return the bearer token, creating the file when it is absent."""
    if not os.path.lexists(path):
        _create_token_file(path)
    try:
        with open(path, "rb") as handle:
            info = os.fstat(handle.fileno())
            token = handle.read().strip()
    except OSError:
        raise V0Error(f"cannot read token file: {path}")
    if stat.S_IMODE(info.st_mode) & 0o077 or len(token) < MIN_TOKEN_CHARS:
        raise V0Error(f"insecure token file: {path}")
    return token


def _prepare_store_dir(store: SourceStore) -> None:
    try:
        _ensure_private_dir(store.root)
        os.chmod(store.root, 0o700)
        with os.scandir(store.root):
            pass
    except OSError:
        raise store._access_error()


# --- Socket ownership ----------------------------------------------------


def _check_socket_free(path: str) -> bool:
    """Raise if ``path`` is unusable; return True if a dead socket is there."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        raise V0Error(f"cannot bind socket: {path}")
    if not stat.S_ISSOCK(info.st_mode):
        raise V0Error(f"socket path is not a socket: {path}")
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        # Non-blocking, so a live server with a full backlog reports EAGAIN.
        probe.setblocking(False)
        probe.connect(path)
    except (ConnectionRefusedError, FileNotFoundError):
        return True
    except OSError as exc:
        if exc.errno not in (errno.EAGAIN, errno.EACCES, errno.EPERM):
            raise V0Error(f"cannot bind socket: {path}")
    finally:
        probe.close()
    raise V0Error(f"socket already in use: {path}")


@contextmanager
def _startup_guard(path: str) -> Iterator[None]:
    """Serialize servers starting in one directory, so that two of them cannot
    both judge a socket dead and replace each other's. Best effort."""
    try:
        fd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        yield
        return
    try:
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.01)
        yield
    finally:
        os.close(fd)


# --- Requests ------------------------------------------------------------


def _is_str(value: Any) -> bool:
    return isinstance(value, str)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_revision(value: Any) -> bool:
    return _is_int(value) and value >= 0


def _is_object(value: Any) -> bool:
    return isinstance(value, dict)


@dataclass(frozen=True)
class Field:
    check: Callable[[Any], bool]
    expected: str
    required: bool = False


STRING = Field(_is_str, "a string")
REQUIRED_STRING = Field(_is_str, "a string", required=True)
INTEGER = Field(_is_int, "an integer")


def _parse_json(raw: bytes) -> Any:
    def reject_constant(_name: str) -> None:
        raise ValueError

    try:
        value = json.loads(raw.decode("utf-8"), parse_constant=reject_constant)
        if b"\\ud" in raw.lower():
            # Unpaired surrogates are valid JSON escapes but not storable text.
            json.dumps(value, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        raise V0Error("invalid JSON body")
    return value


def _check_body(raw: bytes, fields: Dict[str, Field]) -> Dict[str, Any]:
    body = _parse_json(raw) if raw else {}
    if not isinstance(body, dict):
        raise V0Error("request body must be a JSON object")
    for name in body:
        if name not in fields:
            raise V0Error("unknown field in request body")
    for name, field in fields.items():
        if name not in body:
            if field.required:
                raise V0Error(f"missing field: {name}")
        elif not field.check(body[name]):
            raise V0Error(f"field {name} must be {field.expected}")
    return body


def _check_query(raw: str, allowed: Tuple[str, ...]) -> Dict[str, str]:
    params: Dict[str, str] = {}
    if not raw:
        return params
    for part in raw.split("&"):
        name, _, value = part.partition("=")
        name = unquote(name)
        if name not in allowed:
            raise V0Error("unknown query parameter")
        if name in params:
            raise V0Error(f"repeated query parameter: {name}")
        params[name] = unquote(value)
    return params


@dataclass(frozen=True)
class Request:
    source_id: str
    query: Dict[str, str]
    body: Dict[str, Any]


Result = Tuple[int, Dict[str, Any] | str]


class ServiceStore(SourceStore):
    distinguish_io_errors = True

    def __init__(self):
        super().__init__()
        self.telemetry = Telemetry()
        self.on_index_build = self.telemetry.index_built

    def recover(self):
        started = time.monotonic()
        try:
            with self.locked():
                sources = self.load_ledger()
                for directory, _, files in os.walk(self.root, onerror=_log_fault):
                    removed_any = False
                    for name in files:
                        if name.startswith(".tmp-"):
                            try:
                                (Path(directory) / name).unlink()
                                removed_any = True
                            except OSError as exc:
                                _log_fault(exc)
                    if removed_any:
                        try:
                            _fsync_dir(Path(directory))
                        except OSError as exc:
                            _log_fault(exc)
                for entry in sources.values():
                    if entry.delete_pending:
                        try:
                            self.delete_idempotent(entry.source_id)
                        except (V0Error, OSError) as exc:
                            _log_fault(exc)
                self.telemetry.recovery_seconds = time.monotonic() - started
                self.sample()
        except Exception as exc:
            self.telemetry.sample_health(False)
            self.telemetry.recovery_seconds = time.monotonic() - started
            _log_fault(exc)
        self.telemetry.export()

    def sample(self):
        """Publish health in the same order as the integrity checks."""
        try:
            with self.locked():
                if not self.root.is_dir():
                    raise self._access_error()
                report = self.check_integrity()
                if report.corrupt:
                    state = "corrupt"
                elif report.residuals:
                    state = "incomplete"
                elif report.orphans:
                    state = "orphans"
                else:
                    state = "ok"
                self.telemetry.sample_health(state in ("ok", "orphans"))
        except V0Error:
            self.telemetry.sample_health(False)
            raise
        return state, report, {
            "sources": report.active_count,
            "revisions": report.active_revisions,
            "deleted": report.deleted_count,
        }


def _health_ready(store: ServiceStore, req: Request) -> Result:
    try:
        state, _, counts = store.sample()
    except V0Error as exc:
        state = "corrupt" if exc.code == "corrupt" else "unavailable"
        counts = {"sources": 0, "revisions": 0, "deleted": 0}
    ready = state in ("ok", "orphans")
    return (200 if ready else 503), {
        "status": "ready" if ready else "unready", "store": state, **counts,
    }


def _check(store: ServiceStore, req: Request) -> Result:
    _, report, counts = store.sample()
    return 200, {
        "ok": report.ok,
        "corrupt": [{"id": sid, "revision": rev} for sid, rev in report.corrupt],
        "orphans": report.orphans,
        "residuals": [{"id": sid, "detail": detail} for sid, detail in report.residuals],
        **counts,
    }


def _metrics(store: ServiceStore, req: Request) -> Result:
    return 200, store.telemetry.render()


def _health_live(store: SourceStore, req: Request) -> Result:
    return 200, {"status": "live"}


def _sources_list(store: SourceStore, req: Request) -> Result:
    entries = store.list_sources()
    deleted = sum(1 for entry in entries if entry.deleted)
    return 200, {
        "sources": [
            {
                "id": entry.source_id,
                "kind": entry.kind,
                "revisions": entry.revision_count,
                "status": "deleted" if entry.deleted else "active",
            }
            for entry in entries
        ],
        "active": len(entries) - deleted,
        "deleted": deleted,
    }


def _source_put(store: SourceStore, req: Request) -> Result:
    body = req.body
    kind = body.get("kind")
    if kind is not None and kind not in VALID_KINDS:
        raise V0Error(f"invalid source kind: {kind}")
    status, rec = store.put_bytes(
        req.source_id,
        body["text"].encode("utf-8"),
        kind=kind,
        author=body.get("author"),
        observed=body.get("observed"),
        effective=body.get("effective"),
        expected_revision=body.get("expected_revision"),
    )
    return (201 if status == "STORED" else 200), {
        "result": status.lower(),
        "id": rec.source_id,
        "revision": rec.revision,
        "sha256": rec.sha256,
        "bytes": rec.bytes,
    }


def _source_get(store: SourceStore, req: Request) -> Result:
    raw_revision = req.query.get("revision")
    as_of = req.query.get("as_of")
    if raw_revision is not None and as_of is not None:
        raise V0Error("revision and as_of cannot be combined")
    revision = None
    if raw_revision is not None:
        if not re.fullmatch(r"-?[0-9]{1,18}", raw_revision):
            raise V0Error("invalid revision")
        revision = int(raw_revision)
    entry, rev, text = store.show(req.source_id, revision=revision, as_of=as_of)
    return 200, {
        "id": entry.source_id,
        "kind": entry.kind,
        "revision": rev.revision,
        "of": entry.revision_count,
        "observed": rev.observed,
        "effective": rev.effective,
        "author": rev.author,
        "sha256": rev.sha256,
        "bytes": rev.bytes,
        "text": text,
    }


def _source_delete(store: SourceStore, req: Request) -> Result:
    result, revisions = store.delete_idempotent(
        req.source_id, observed=req.body.get("observed")
    )
    return 200, {"result": result, "id": req.source_id, "revisions": revisions}


def _evidence(store: SourceStore, req: Request) -> Result:
    body = req.body
    response = retrieve_evidence(
        store,
        body["query"],
        limit=body.get("limit", DEFAULT_LIMIT),
        budget=body.get("budget", DEFAULT_BUDGET),
        as_of=body.get("as_of"),
        source_id=body.get("source"),
    )
    return 200, {
        "status": "unassessed",
        "as_of": response.as_of,
        "sources": response.sources,
        "segments": response.segments,
        "matched": response.matched,
        "chars": response.chars,
        "budget": response.budget,
        "truncated": response.truncated,
        "hits": [
            {
                "rank": hit.rank,
                "source": hit.source_id,
                "revision": hit.revision,
                "observed": hit.observed,
                "hit": [hit.hit_start, hit.hit_end],
                "context": [hit.context_start, hit.context_end],
                "score": float("%.4f" % hit.score),
                "lines": [
                    {"line": lineno, "text": text} for lineno, text in hit.context_lines
                ],
            }
            for hit in response.hits
        ],
    }


def _assess_reason(response: AssessmentResponse) -> Optional[Dict[str, Any]]:
    if response.reason_code is None:
        return None
    reason: Dict[str, Any] = {"code": response.reason_code}
    if response.reason_code == "coverage-incomplete":
        reason["missing"] = list(response.coverage_missing)
    elif response.reason_code == "coverage-invalid":
        reason["missing_source"] = list(response.missing_source_ids)
        reason["stale_revision"] = list(response.stale_revision_ids)
    return reason


def _assess(store: SourceStore, req: Request) -> Result:
    body = req.body
    response = assess_bundle(
        store,
        parse_records(body["bundle"]),
        subject=body["subject"],
        relation=body["relation"],
        as_of=body.get("as_of"),
    )
    records = []
    for decision in response.decisions:
        rec = decision.record
        excluded = decision.excluded_reason is not None
        records.append(
            {
                "id": rec.id,
                "decision": "excluded" if excluded else "support",
                "reason": decision.excluded_reason,
                "source": rec.source,
                "revision": rec.revision,
                "modality": None if excluded else rec.modality,
                "value": None if excluded else rec.value,
            }
        )
    return 200, {
        "status": response.status,
        "subject": response.subject,
        "relation": response.relation,
        "as_of": response.as_of,
        "value": response.value if response.status == "supported" else None,
        "reason": _assess_reason(response),
        "records": records,
    }


@dataclass(frozen=True)
class Route:
    label: str
    run: Callable[[ServiceStore, Request], Result]
    fields: Dict[str, Field]
    query: Tuple[str, ...] = ()


SOURCE_PREFIX = "/v1/sources/"
SOURCE_PATTERN = SOURCE_PREFIX + "{id}"

ROUTES: Dict[str, Dict[str, Route]] = {
    "/v1/health/ready": {"GET": Route("health_ready", _health_ready, {})},
    "/v1/check": {"GET": Route("check", _check, {})},
    "/v1/metrics": {"GET": Route("metrics", _metrics, {})},
    "/v1/health/live": {"GET": Route("health_live", _health_live, {})},
    "/v1/sources": {"GET": Route("sources_list", _sources_list, {})},
    SOURCE_PATTERN: {
        "PUT": Route(
            "source_put",
            _source_put,
            {
                "text": REQUIRED_STRING,
                "kind": STRING,
                "author": STRING,
                "observed": STRING,
                "effective": STRING,
                "expected_revision": Field(_is_revision, "an integer >= 0"),
            },
        ),
        "GET": Route("source_get", _source_get, {}, ("revision", "as_of")),
        "DELETE": Route("source_delete", _source_delete, {"observed": STRING}),
    },
    "/v1/evidence": {
        "POST": Route(
            "evidence",
            _evidence,
            {
                "query": REQUIRED_STRING,
                "limit": INTEGER,
                "budget": INTEGER,
                "as_of": STRING,
                "source": STRING,
            },
        )
    },
    "/v1/assess": {
        "POST": Route(
            "assess",
            _assess,
            {
                "bundle": Field(_is_object, "an object", required=True),
                "subject": REQUIRED_STRING,
                "relation": REQUIRED_STRING,
                "as_of": STRING,
            },
        )
    },
}


def _match_path(path: str) -> Tuple[Optional[Dict[str, Route]], str]:
    """Return (routes by method, decoded source id) for a request path."""
    if path.startswith(SOURCE_PREFIX):
        segment = path[len(SOURCE_PREFIX):]
        if segment and "/" not in segment:
            return ROUTES[SOURCE_PATTERN], unquote(segment)
        return None, ""
    if path == SOURCE_PATTERN:
        return None, ""
    return ROUTES.get(path), ""


# --- HTTP ----------------------------------------------------------------


def _log_fault(exc: Optional[BaseException]) -> None:
    """Record an unexpected fault by type only; messages may hold content."""
    log_event("fault", type=type(exc).__name__)


class _Handler(BaseHTTPRequestHandler):
    """Serves exactly one request per connection."""

    protocol_version = "HTTP/1.1"
    timeout = SOCKET_TIMEOUT
    server: "ServiceServer"

    def handle(self) -> None:
        self.close_connection = True
        self.command = ""
        self.label = "unmatched"
        self.admitted = False
        self.started = None
        self.unread_body = True
        self.expects_continue = False
        try:
            self.raw_requestline = self.rfile.readline(MAX_REQUEST_LINE + 1)
            if not self.raw_requestline:
                return
            self.started = time.monotonic()
            self.server.store.telemetry.begin()
            if len(self.raw_requestline) > MAX_REQUEST_LINE:
                self.send_error(400)
            elif self.parse_request():
                self.unread_body = bool(
                    self.headers.get("Transfer-Encoding")
                    or self.headers.get("Content-Length", "0").strip() != "0"
                )
                self._respond(*self._process())
            self.server.reading_done(self.connection)
            if self.unread_body:
                self._drain()
        except OSError:
            pass  # The peer went away or stopped sending or receiving.
        finally:
            if self.started is not None:
                self._record(400, "invalid_request")

    def _record(self, status, outcome):
        elapsed = time.monotonic() - self.started
        self.started = None
        if self.admitted:
            self.server.knowledge.release()
        self.server.store.telemetry.finish(self.label, status, outcome, elapsed)

    def _process(self) -> Result:
        try:
            return self._dispatch()
        except V0Error as exc:
            code = exc.code if exc.code in HTTP_STATUS else "unknown"
            return self._error(code, exc.public_message)
        except OSError as exc:
            _log_fault(exc)
            return self._error("unavailable", "I/O error")
        except Exception as exc:
            _log_fault(exc)
            return self._error("unknown", "unexpected fault")

    @staticmethod
    def _error(code: str, message: str) -> Result:
        return HTTP_STATUS[code][0], {"error": {"code": code, "message": message}}

    def _dispatch(self) -> Result:
        path, _, raw_query = self.path.partition("?")
        methods, source_id = _match_path(path)
        route = methods.get(self.command) if methods else None
        if route:
            self.label = route.label
        if not self._authorized():
            return self._error("unauthorized", "unauthorized")
        if methods is None:
            return self._error("not_found", "route not found")
        if route is None:
            return self._error("method_not_allowed", "method not allowed")
        if route.label not in ("health_live", "health_ready", "metrics"):
            self.admitted = self.server.knowledge.acquire(blocking=False)
            if not self.admitted:
                return self._error("overloaded", "overloaded")
        if methods is ROUTES[SOURCE_PATTERN]:
            validate_source_id(source_id)
        query = _check_query(raw_query, route.query)
        length = self._content_length()
        if length > self.server.max_body:
            return self._error("too_large", "request body too large")
        body = _check_body(self._read_body(length), route.fields)
        self.server.reading_done(self.connection)
        return route.run(self.server.store, Request(source_id, query, body))

    def _authorized(self) -> bool:
        values = self.headers.get_all("Authorization", [])
        if len(values) != 1:
            return False
        scheme, _, credentials = values[0].partition(" ")
        given = credentials.strip().encode("latin-1", "replace")
        return hmac.compare_digest(given, self.server.token) and scheme.lower() == "bearer"

    def _content_length(self) -> int:
        if self.headers.get_all("Transfer-Encoding"):
            raise V0Error("transfer encoding is not supported")
        values = self.headers.get_all("Content-Length", [])
        if not values:
            return 0
        if len(values) != 1 or not re.fullmatch(r"[0-9]+", values[0].strip()):
            raise V0Error("invalid Content-Length")
        digits = values[0].strip().lstrip("0")
        # Avoid converting absurdly long numbers; they are over any limit.
        return int(digits or "0") if len(digits) <= 18 else sys.maxsize

    def _read_body(self, length: int) -> bytes:
        if length and self.expects_continue:
            self.wfile.write(b"HTTP/1.1 100 Continue\r\n\r\n")
        try:
            raw = self.rfile.read(length) if length else b""
        except TimeoutError:
            raise V0Error("incomplete request body")
        if len(raw) != length:
            raise V0Error("incomplete request body")
        self.unread_body = False
        return raw

    def handle_expect_100(self) -> bool:
        # Answered in _read_body, once the request is authorized and in bounds.
        self.expects_continue = True
        return True

    def _respond(self, status: int, payload: Dict[str, Any] | str) -> None:
        if isinstance(payload, str):
            content_type = "text/plain; version=0.0.4; charset=utf-8"
            body = payload.encode("ascii")
            outcome = "ok"
        else:
            content_type = "application/json"
            body = json.dumps(payload, separators=(",", ":")).encode("ascii")
            outcome = payload["error"]["code"] if "error" in payload else "ok"
            if status == 503 and self.label == "health_ready" and "store" in payload:
                outcome = payload["store"]
        reason = SUCCESS_REASON.get(status)
        if reason is None:
            reason = next(text for code, text in HTTP_STATUS.values() if code == status)
        head = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Date: {self.date_time_string()}\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Cache-Control: no-store\r\n"
            "Connection: close\r\n"
        )
        if status == 401:
            head += "WWW-Authenticate: Bearer\r\n"
        data = head.encode("ascii") + b"\r\n"
        if self.command != "HEAD":
            data += body
        self._record(status, outcome)
        self.wfile.write(data)

    def _drain(self) -> None:
        """Discard the rest of a refused request without keeping it."""
        self.connection.shutdown(socket.SHUT_WR)
        self.server.reading_started(self.connection)
        deadline = time.monotonic() + DRAIN_SECONDS
        remaining = DRAIN_BYTES
        while remaining > 0:
            wait = deadline - time.monotonic()
            if wait <= 0:
                return
            self.connection.settimeout(wait)
            chunk = self.connection.recv(65536)
            if not chunk:
                return
            remaining -= len(chunk)

    def send_error(self, code, message=None, explain=None) -> None:
        # Called by parse_request; its messages quote the request.
        self._respond(*self._error("invalid_request", "malformed HTTP request"))

    def log_message(self, format, *args) -> None:
        pass


class ServiceServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Unix-socket server with a bounded number of handler threads."""

    daemon_threads = False
    block_on_close = True
    request_queue_size = 256

    def __init__(self, path: str, store: ServiceStore, token: bytes, max_body: int, max_concurrency: int):
        self.path = path
        self.store = store
        self.token = token
        self.max_body = max_body
        self.knowledge = threading.BoundedSemaphore(max_concurrency)
        self._slots = threading.BoundedSemaphore(MAX_HANDLER_THREADS)
        self._stopping = threading.Event()
        self._reading: Set[socket.socket] = set()
        self._reading_changed = threading.Condition()
        self._inode: Optional[Tuple[int, int]] = None
        super().__init__(path, _Handler)

    def server_bind(self) -> None:
        # Created with mode 0600, so there is no moment when others can connect.
        # No other thread is running yet that the umask could affect.
        previous = os.umask(0o177)
        try:
            super().server_bind()
        finally:
            os.umask(previous)
        info = os.lstat(self.path)
        self._inode = (info.st_dev, info.st_ino)

    def reading_started(self, conn: socket.socket) -> None:
        """Mark a connection as waiting on its peer, so shutdown may cut it."""
        with self._reading_changed:
            self._reading.add(conn)
            if self._stopping.is_set():
                self._stop_reading(conn)

    def reading_done(self, conn: socket.socket) -> None:
        with self._reading_changed:
            self._reading.discard(conn)
            self._reading_changed.notify_all()

    @staticmethod
    def _stop_reading(conn: socket.socket) -> None:
        try:
            conn.shutdown(socket.SHUT_RD)
        except OSError:
            pass

    def process_request(self, request, client_address) -> None:
        while not self._slots.acquire(timeout=0.1):
            if self._stopping.is_set():
                self.shutdown_request(request)
                return
        with self._reading_changed:
            self._reading.add(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.reading_done(request)
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.reading_done(request)
            self._slots.release()

    def handle_error(self, request, client_address) -> None:
        _log_fault(sys.exc_info()[1])

    def stop(self) -> None:
        """Stop accepting, let received requests finish, release the socket."""
        self._stopping.set()
        self.shutdown()
        # Unlinked before the listener closes: a server that starts from now on
        # binds a new file, which must not be the one removed here.
        self.remove_socket()
        self.socket.close()
        with self._reading_changed:
            self._reading_changed.wait_for(
                lambda: not self._reading, timeout=SHUTDOWN_READ_GRACE
            )
            for conn in self._reading:
                self._stop_reading(conn)
        self.server_close()

    def remove_socket(self) -> None:
        try:
            info = os.lstat(self.path)
            if (info.st_dev, info.st_ino) == self._inode:
                os.unlink(self.path)
        except OSError:
            pass


def _bind(path: str, store: ServiceStore, token: bytes, max_body: int, max_concurrency: int) -> ServiceServer:
    try:
        _ensure_private_dir(Path(os.path.abspath(path)).parent)
    except OSError:
        raise V0Error(f"cannot bind socket: {path}")
    with _startup_guard(path):
        try:
            if _check_socket_free(path):
                os.unlink(path)
            return ServiceServer(path, store, token, max_body, max_concurrency)
        except OSError:
            raise V0Error(f"cannot bind socket: {path}")


def serve() -> None:
    """Run the service until SIGTERM or SIGINT. Startup errors raise V0Error."""
    # Blocked in every thread and collected with sigwait, so a stop request is
    # never lost and no handler interrupts a store operation.
    stop_signals = {signal.SIGTERM, signal.SIGINT}
    previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, stop_signals)
    try:
        path = socket_path_from_env()
        _parse_lock_timeout()
        max_body = _max_body_from_env()
        max_concurrency = _max_concurrency_from_env()
        _check_socket_free(path)
        token = load_or_create_token(token_path_from_env())
        store = ServiceStore()
        _prepare_store_dir(store)
        server = _bind(path, store, token, max_body, max_concurrency)
        store.recover()
        accepting = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.1}, name="accept"
        )
        accepting.start()
        try:
            sys.stdout.write(f"SERVING socket={path}\n")
            sys.stdout.flush()
            signal.sigwait(stop_signals)
        finally:
            server.stop()
            accepting.join()
            store.telemetry.export()
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
